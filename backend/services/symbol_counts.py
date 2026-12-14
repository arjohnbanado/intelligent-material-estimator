"""Find aligned color keys and repeated compact marks with matching appearance."""
from colorsys import rgb_to_hsv
from io import BytesIO

from PIL import Image, ImageFilter


def color_key(png: bytes) -> list[dict]:
    with Image.open(BytesIO(png)) as source:
        image = source.convert("RGB")
    image.thumbnail((512, 512))
    w, h = image.size
    pixels = list(image.getdata())
    mask = Image.new("L", image.size)
    mask.putdata([255 if max(rgb) - min(rgb) > 60 else 0 for rgb in pixels])
    # Erode thin colored leaders before finding connected symbol interiors.
    active = {i for i, value in enumerate(mask.filter(ImageFilter.MinFilter(3)).getdata()) if value}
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
        rgb = tuple(sum(pixels[p][k] for p in component)//len(component) for k in range(3))
        hue = rgb_to_hsv(*(channel/255 for channel in rgb))[0]
        marks.append(((min(xs)+max(xs))/2, (min(ys)+max(ys))/2, width, height, hue, rgb, fill))
    if not 6 <= len(marks) <= 400:
        return []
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
