"""Extract OpenCV centerlines in source pixels in the existing CPU environment."""
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np


def chains(mask):
    skeleton = cv2.ximgproc.thinning(mask, thinningType=cv2.ximgproc.THINNING_GUOHALL)
    y, x = np.nonzero(skeleton)
    if len(x) > 100_000:
        raise ValueError("Excessive centerline detail")
    points = set(zip(x.tolist(), y.tolist()))
    adjacent = {}
    for x, y in points:
        adjacent[x, y] = {(x+dx, y+dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                          if (dx or dy) and (x+dx, y+dy) in points
                          and not (dx and dy and ((x+dx, y) in points or (x, y+dy) in points))}
    # Follow each edge once, stopping at branches. Closed isolated outlines
    # are ambiguous equipment symbols and are deliberately left out.
    ends = {p for p in points if len(adjacent[p]) != 2}
    for start in sorted(ends):
        while adjacent[start]:
            path = [start]
            current = start
            while adjacent[current]:
                nxt = adjacent[current].pop()
                adjacent[nxt].remove(current)
                path.append(nxt)
                current = nxt
                if current in ends:
                    break
            if len(path) >= 4 and current != start:
                yield cv2.approxPolyDP(np.array(path, np.int32), 1.1, False).reshape(-1, 2)


def extract(image):
    height, width = image.shape[:2]
    scale = min(1., math.sqrt(9_000_000 / (height * width)))
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sy, sx = height / image.shape[0], width / image.shape[1]
    hue, saturation, value = cv2.split(cv2.cvtColor(image, cv2.COLOR_BGR2HSV))
    colored = ((saturation >= 65) & (value >= 65)).astype(np.uint8) * 255
    lines = []

    def add(a, b, rgb, thickness):
        if len(lines) >= 25000:
            raise ValueError("Excessive raster detail")
        lines.append([[float(a[0])*sx, float(a[1])*sy], [float(b[0])*sx, float(b[1])*sy],
                      rgb, float(thickness) * scale ** -1])

    # Long neutral horizontal/vertical strokes are dimension candidates only.
    dark = ((value < 205) & (saturation < 60)).astype(np.uint8) * 255
    size = max(11, round(min(image.shape[:2]) / 40))
    for horizontal in (True, False):
        kernel = np.ones((1, size) if horizontal else (size, 1), np.uint8)
        for contour in cv2.findContours(cv2.morphologyEx(dark, cv2.MORPH_OPEN, kernel),
                                        cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            x, y, w, h = cv2.boundingRect(contour)
            if horizontal and w > 4*h:
                mid = y + (h-1)/2
                add((x, mid), (x+w-1, mid), [0]*3, h)
            elif not horizontal and h > 4*w:
                mid = x + (w-1)/2
                add((mid, y), (mid, y+h-1), [0]*3, w)

    # Discover colors from this image. Hue wraps through zero in OpenCV.
    for _ in range(32):
        hist = cv2.calcHist([hue], [0], colored, [180], [0, 180])
        peak = int(hist.argmax())
        if hist[peak, 0] < 4:
            break
        delta = cv2.absdiff(hue, peak)
        mask = ((colored != 0) & ((delta <= 4) | (delta >= 176))).astype(np.uint8) * 255
        colored[mask != 0] = 0
        count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        if count > 40000:
            raise ValueError("Fragmented raster")
        for i in range(1, count):
            x, y, w, h, area = map(int, stats[i])
            if max(w, h) < 8 or (area > .35*w*h and max(w, h) < 3*min(w, h)):
                continue
            roi = labels[y:y+h, x:x+w] == i
            rgb = np.median(image[y:y+h, x:x+w][roi], axis=0)[::-1].astype(int).tolist()
            # Pad the crop so thinning can process all four boundary pixels.
            for chain in chains(np.pad(roi.astype(np.uint8)*255, 1)):
                chain += (x-1, y-1)
                for a, b in zip(chain, chain[1:]):
                    add(a, b, rgb, 1)
    return lines


if __name__ == "__main__":
    cv2.setNumThreads(2)
    folder = Path(sys.argv[1])
    image = cv2.imdecode(np.fromfile(folder / "sheet.png", np.uint8), cv2.IMREAD_COLOR)
    (folder / "geometry.json").write_text(json.dumps(extract(image)), encoding="utf8")
