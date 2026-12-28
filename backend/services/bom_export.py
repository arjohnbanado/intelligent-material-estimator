"""Build one paginated report and use its pages for both download formats."""
from html import escape
from io import BytesIO
from zipfile import ZipFile

import pymupdf
from PIL import Image

from schemas.bom import BomDetail, MaterialRow
from services.plan_validation import pdf_lock, render_sheet, svg_pdf


def report_html(bom: BomDetail) -> str:
    columns = list(MaterialRow.model_fields)
    materials = "<p>No materials were identified in this drawing.</p>"
    if bom.rows:
        headings = "".join(f"<th>{escape(key.title())}</th>" for key in columns)
        rows = []
        groups = {}
        for row in bom.rows:
            groups.setdefault(" ".join(row.category.casefold().split()), []).append(row)
        for first_in_group, row in ((i == 0, row) for group in groups.values() for i, row in enumerate(group)):
            cells = []
            for key in columns:
                value = getattr(row, key)
                if key == "category" and not first_in_group:
                    value = ""
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
                cells.append(f"<td>{escape(str(value))}</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
        materials = f"<table><thead><tr>{headings}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    summary = "<br>".join(escape(line) for line in bom.summary.splitlines())
    return (
        f"<div class='hero'><p class='project'><b>SpecPlan</b> &nbsp; / &nbsp; {escape(bom.project_name)}</p>"
        f"<h1>Bill of Materials</h1><p><b>{escape(bom.display_name or bom.filename)}</b></p>"
        "<p>Materials and quantities identified in the referenced drawing.</p></div>"
        f"<div class='panel'><h2>Materials</h2>{materials}</div>"
        f"<div class='panel'><h2>AI summary</h2><p>{summary}</p></div>"
    )


def export_report(bom: BomDetail, drawing: bytes, fmt: str) -> tuple[bytes, str, str]:
    page_rect = pymupdf.paper_rect("a4")
    body = page_rect + (36, 34, -36, -42)
    with pdf_lock:
        story = pymupdf.Story(html=report_html(bom), user_css="""
            body { font-family: sans-serif; color: #22231f; font-size: 10.5pt }
            .hero { background-color: #29352c; color: #fff8ed; padding: 18pt }
            .hero p { color: #e0e5d8; margin: 5pt 0 }
            .hero .project { color: #efb794; font-size: 10pt }
            h1 { color: #fff8ed; font-family: serif; font-weight: normal; font-size: 32pt; margin: 9pt 0 }
            .panel { background-color: #fffdf7; border: 0.7pt solid #d5d2c8; margin-top: 12pt; padding: 12pt }
            h2 { font-size: 15pt; margin: 0 0 8pt }
            p { margin: 4pt 0 }
            table { width: 100%; border-collapse: collapse }
            th { background-color: #efefe6; color: #465241; text-align: left; font-size: 9pt }
            td, th { padding: 7pt; border-bottom: 0.6pt solid #d5d2c8 }
        """)
        buffer = BytesIO()
        writer = pymupdf.DocumentWriter(buffer)
        story.write(writer, lambda *_: (page_rect, body, None))
        writer.close()
        with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
            for index in range(bom.pages):
                page = doc.new_page(width=page_rect.width, height=page_rect.height)
                header = pymupdf.Rect(body.x0, body.y0, body.x1, body.y0 + 44)
                page.draw_rect(header, color=None, fill=pymupdf.sRGB_to_pdf(0x29352C))
                page.insert_text((header.x0 + 14, header.y0 + 29), "Reference drawing", fontname="tiro",
                                 fontsize=23, color=pymupdf.sRGB_to_pdf(0xFFF8ED))
                page.insert_text((header.x1 - 70, header.y0 + 26), f"Sheet {index + 1} of {bom.pages}",
                                 fontsize=9, color=pymupdf.sRGB_to_pdf(0xE0E5D8))
                frame = body + (0, 56, 0, 0)
                page.draw_rect(frame, color=pymupdf.sRGB_to_pdf(0xD5D2C8), fill=(1, 1, 1), width=0.7)
                target = frame + (8, 8, -8, -8)
                if bom.filename.lower().endswith((".pdf", ".svg")):
                    source = svg_pdf(drawing) if bom.filename.lower().endswith(".svg") else drawing
                    with pymupdf.open(stream=source, filetype="pdf") as original:
                        page.show_pdf_page(target, original, index, keep_proportion=True)
                else:
                    _, png = render_sheet(drawing, bom.filename, index, 2400)
                    page.insert_image(target, stream=png)
            for page in doc:
                page.draw_rect(page.rect, color=None, fill=pymupdf.sRGB_to_pdf(0xF7F5EE), overlay=False)
                page.draw_line((36, page.rect.height - 33), (body.x1, page.rect.height - 33),
                               color=pymupdf.sRGB_to_pdf(0xD5D2C8), width=0.6)
                page.insert_text((36, page.rect.height - 20),
                                 f"SpecPlan    /    {page.number + 1} of {len(doc)}", fontsize=9)
            if fmt == "pdf":
                return doc.tobytes(deflate=True), "application/pdf", "pdf"
            return render_png(doc)


def render_png(doc: pymupdf.Document) -> tuple[bytes, str, str]:
    output = BytesIO()
    # Bound the memory required for a single stitched image on long reports.
    if len(doc) > 8:
        with ZipFile(output, "w") as archive:
            for page in doc:
                archive.writestr(f"page-{page.number + 1:03}.png", page.get_pixmap(dpi=144).tobytes("png"))
        return output.getvalue(), "application/zip", "zip"
    width, height = doc[0].rect.irect.br
    with Image.new("RGB", (int(width * 2), int(height * 2) * len(doc)), "white") as combined:
        for page in doc:
            pix = page.get_pixmap(dpi=144)
            with Image.frombytes("RGB", (pix.width, pix.height), pix.samples) as sheet:
                combined.paste(sheet, (0, page.number * pix.height))
        combined.save(output, format="PNG")
    return output.getvalue(), "image/png", "png"
