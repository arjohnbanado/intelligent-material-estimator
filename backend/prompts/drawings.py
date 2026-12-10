"""Load the version-controlled Ollama instructions once, independent of the working directory."""
from pathlib import Path


def _read(name: str) -> str:
    return Path(__file__).with_name(name).read_text(encoding="utf-8-sig").strip()


VALIDATE_SHEET = _read("validate_sheet.md")
EXTRACT_MATERIALS = _read("extract_materials.md")
COLOR_KEY_INSTRUCTIONS = _read("color_key.md")
SUMMARIZE_BOM = _read("summarize_bom.md")
