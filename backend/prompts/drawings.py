"""Load the version-controlled Ollama instructions once, independent of the working directory."""
from pathlib import Path


def _read(name: str) -> str:
    return Path(__file__).with_name(name).read_text(encoding="utf-8-sig").strip()


VALIDATE_SHEET = _read("validate_sheet.md")
EXTRACT_MATERIALS = _read("extract_materials.md")
COLOR_KEY_INSTRUCTIONS = _read("color_key.md")
QWEN_VISION_REQUEST = _read("qwen_vision_request.md")
SUMMARIZE_BOM = _read("summarize_bom.md")
WIRING = _read("wiring.md")
PDF_LABELS = _read("pdf_labels.md")
MATCHED_LEGEND = _read("matched_legend.md")
