"""Prepare a bounded, self-contained SVG for the local vector renderer."""
import base64
from io import BytesIO
import re
from xml.etree import ElementTree as ET

from PIL import Image

SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"
STATIC = "Choose a static SVG without scripts or linked files, or export the drawing as a PDF."
COMPLEX = "This SVG is too complex to review. Export a simplified SVG or PDF."
STYLES = "This SVG uses unsupported styling. Export it with inline styles or as a PDF."


class SvgError(ValueError):
    pass


class DrawingTree(ET.TreeBuilder):
    depth = count = 0

    def doctype(self, name, pubid, system):
        raise SvgError(STATIC)

    def pi(self, target, text):
        raise SvgError(STATIC)

    def start(self, tag, attrs):
        self.count += 1
        self.depth += 1
        if self.count > 100_000 or self.depth > 64 or len(attrs) > 128:
            raise SvgError(COMPLEX)
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)


def class_styles(root):
    # MuPDF reads inline declarations but can silently lose class-based strokes.
    rules = {}
    order = 0
    for node in root.iter("style"):
        css = re.sub(r"/\*.*?\*/", "", node.text or "", flags=re.S).strip()
        for rule in css.split("}"):
            order += 1
            if not rule.strip():
                continue
            selectors, _, declarations = rule.partition("{")
            if not declarations or re.search(r"[@\\{}!]|url\s*\(", declarations, re.I):
                raise SvgError(STYLES)
            for selector in selectors.split(","):
                if not re.fullmatch(r"\.[\w-]+", selector.strip()):
                    raise SvgError(STYLES)
                rules.setdefault(selector.strip()[1:], []).append((order, declarations))
        node.clear()
    return rules


def prepare_svg(data: bytes) -> bytes:
    root = ET.fromstring(data, parser=ET.XMLParser(target=DrawingTree()))
    if root.tag not in ("svg", SVG + "svg"):
        raise SvgError("The file does not contain an SVG drawing.")
    for node in root.iter():
        node.tag = node.tag.removeprefix(SVG)
    rules = class_styles(root)
    ids, links = {}, {}
    pixels = style_size = 0
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1].lower()
        if tag in {"script", "foreignobject", "iframe", "object", "embed", "set",
                   "audio", "video"} or tag.startswith("animate"):
            raise SvgError(STATIC)
        if tag in {"filter", "mask", "pattern"}:
            raise SvgError(STYLES)
        if node.get("id"):
            if node.get("id") in ids:
                raise SvgError("This SVG has duplicate symbol IDs. Export it again as an SVG or PDF.")
            ids[node.get("id")] = node
        if XLINK in node.attrib:
            if "href" in node.attrib:
                raise SvgError(STATIC)
            node.set("href", node.attrib.pop(XLINK))
        classes = set(node.get("class", "").split())
        styles = sorted(rule for name in classes for rule in rules.get(name, ()))
        if styles:
            style_size += sum(len(value) + 1 for _, value in styles)
            if style_size > 16_000_000:
                raise SvgError(COMPLEX)
            node.set("style", ";".join([*(value for _, value in styles), node.get("style", "")]))
        for key, value in node.attrib.items():
            name = key.rsplit("}", 1)[-1].lower()
            if name.startswith("on") or name in {"base", "src"}:
                raise SvgError(STATIC)
            if name == "href":
                if key != "href":
                    raise SvgError(STATIC)
                if tag == "image" and value.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
                    raw = base64.b64decode(value.split(",", 1)[1], validate=True)
                    with Image.open(BytesIO(raw), formats=["PNG", "JPEG"]) as image:
                        pixels += image.width * image.height
                        if pixels > 40_000_000:
                            raise SvgError(COMPLEX)
                        image.verify()
                elif tag == "use" and re.fullmatch(r"#[\w.:-]+", value):
                    links[node] = value[1:]
                else:
                    raise SvgError(STATIC)
            elif re.search(r"url\s*\(|@import|\\", value, re.I):
                raise SvgError(STYLES)

    # Count expanded symbol instances, including nested reuse, before rendering.
    remaining, budget = 150_000, 32_000_000

    def visit(node, depth):
        nonlocal remaining, budget
        remaining -= 1
        budget -= sum(map(len, node.attrib.values())) + len(node.text or "")
        if depth > 64 or remaining < 0 or budget < 0:
            raise SvgError(COMPLEX)
        if node in links:
            target = ids.get(links[node])
            if target is None:
                raise SvgError("This SVG has missing symbols. Export a self-contained SVG or PDF.")
            visit(target, depth + 1)
        for child in node:
            visit(child, depth + 1)

    visit(root, 1)
    return ET.tostring(root, encoding="utf-8")
