"""Find aligned color keys and repeated compact marks with matching appearance."""
from colorsys import rgb_to_hsv
from io import BytesIO

from PIL import Image, ImageChops, ImageFilter


def color_key(png: bytes, bounds: tuple[float, float, float, float] | None = None) -> list[dict]:
    with Image.open(BytesIO(png)) as source:
        image = source.convert("RGB")
    if not bounds:
        image.thumbnail((512, 512))
    w, h = image.size
    # Keep the high-resolution pass in Pillow instead of allocating a Python
    # tuple for every RGB pixel in the full drawing.
    r, g, b = image.split()
    high = ImageChops.lighter(ImageChops.lighter(r, g), b)
    low = ImageChops.darker(ImageChops.darker(r, g), b)
    mask = ImageChops.subtract(high, low).point(lambda v: 255 if v > 60 else 0)
    # Erode thin colored leaders before finding connected symbol interiors.
    interior = mask.filter(ImageFilter.MinFilter(3))
    if interior.histogram()[255] > 150_000:
        return []
    active = {i for i, value in enumerate(interior.tobytes()) if value}
    pixels = image.load()
    marks = []
    while active:
        start = active.pop()
        component = [start]
        for point in component:
            for neighbor in (point - w, point + w, point - 1, point + 1):
                if neighbor in active and abs(neighbor % w - point % w) <= 1:
                    active.remove(neighbor)
                    component.append(neighbor)
        xs = [p % w for p in component]
        ys = [p // w for p in component]
        width, height = max(xs)-min(xs)+1, max(ys)-min(ys)+1
        if min(width, height) < 3 or max(width, height) > min(w,h)*0.08:
            continue
        fill = len(component)/(width*height)
        if fill < 0.40 or not 0.65 <= width/height <= 1.5:
            continue
        rgb = tuple(sum(pixels[p % w, p // w][k] for p in component)//len(component) for k in range(3))
        hue = rgb_to_hsv(*(channel/255 for channel in rgb))[0]
        marks.append(((min(xs)+max(xs))/2, (min(ys)+max(ys))/2, width, height, hue, rgb, fill))
    if not 6 <= len(marks) <= 400:
        return []
    if bounds:
        return match_table_key(marks, w, h, bounds)
    candidates = []
    for axis, extent in enumerate((w, h)):
        for end in (min, max):
            edge = end(m[axis] for m in marks)
            key = [m for m in marks if abs(m[axis]-edge) <= 2]
            key.sort(key=lambda mark: mark[1-axis])
            rest = [m for m in marks if m not in key]
            if len(key) < 3 or not rest or min(abs(m[axis]-edge) for m in rest) < extent*0.08:
                continue
            groups = [[] for _ in key]
            for mark in rest:
                matches = [i for i, swatch in enumerate(key)
                           if min(abs(mark[4]-swatch[4]), 1-abs(mark[4]-swatch[4])) < 0.04
                           and max(abs(a-b) for a,b in zip(mark[5], swatch[5])) <= 42
                           and 0.55 <= mark[2]/swatch[2] <= 1.9 and 0.55 <= mark[3]/swatch[3] <= 1.9
                           and abs(mark[6]-swatch[6]) < 0.22]
                if len(matches) != 1:
                    break
                groups[matches[0]].append(mark)
            else:
                if sum(bool(group) for group in groups) >= 3:
                    candidates.append([dict(x=round(m[0]/w*100), y=round(m[1]/h*100),
                                            rgb=m[5], count=len(group)) for m, group in zip(key, groups)])
    return candidates[0] if len(candidates) == 1 else []


def match_table_key(marks, w, h, bounds):
    """Only use unique matches to compact swatches inside the located legend."""
    left, top, right, bottom = bounds
    key = [m for m in marks if left <= m[0]/w <= right and top <= m[1]/h <= bottom]
    if not 2 <= len(key) <= 24:
        return []
    key.sort(key=lambda m: (m[1], m[0]))
    counts = [0] * len(key)
    for mark in marks:
        if mark in key:
            continue
        matches = []
        for i, swatch in enumerate(key):
            aspect_ratio = (mark[2] / mark[3]) / (swatch[2] / swatch[3])
            if (max(abs(a - b) for a, b in zip(mark[5], swatch[5])) <= 32
                    and .82 <= aspect_ratio <= 1.22 and abs(mark[6] - swatch[6]) < .14
                    and .5 <= mark[2]/swatch[2] <= 2 and .5 <= mark[3]/swatch[3] <= 2):
                matches.append(i)
        if len(matches) > 1:
            return []
        if matches:
            counts[matches[0]] += 1
    if not all(counts):
        return []
    return [dict(x=round(m[0]/w*100, 1), y=round(m[1]/h*100, 1), rgb=m[5], count=n)
            for m, n in zip(key, counts)]
