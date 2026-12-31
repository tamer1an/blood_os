"""The palette, the brand guide and the logo files have to agree, and text has to stay readable."""
import re
from pathlib import Path

import pytest

from scripts import brand

ROOT = Path(__file__).resolve().parents[1]
COLOURS = brand.palette()
TEXT = ["TEXT", "ACCENT", "TITLE", "MUTED", "FAINT", "SUCCESS", "WARNING", "ERROR"]
BEHIND = ["BACKGROUND", "MOON", "MOON_SHADE", "HILL_FAR", "HILL_MID", "HILL_NEAR"]
# On buttons, menus and marked text only these are used.
ON_SURFACE = ["TEXT", "ACCENT", "SUCCESS", "MUTED"]


def light(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one: str, other: str) -> float:
    high, low = sorted((light(COLOURS[one]), light(COLOURS[other])), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("text", TEXT)
@pytest.mark.parametrize("behind", BEHIND)
def test_text_is_readable_on_the_landscape(text: str, behind: str) -> None:
    assert contrast(text, behind) >= 4.5


@pytest.mark.parametrize("text", ON_SURFACE)
@pytest.mark.parametrize("behind", ["SURFACE", "SELECTION"])
def test_text_is_readable_on_buttons_and_marks(text: str, behind: str) -> None:
    assert contrast(text, behind) >= 4.5


def test_ink_is_readable_on_a_pressed_button() -> None:
    assert contrast("INK", "ACCENT") >= 7


def test_brand_guide_lists_the_palette() -> None:
    guide = (ROOT / "docs" / "BRAND.md").read_text(encoding="utf-8")
    listed = {name: colour.lower() for name, colour in re.findall(r"\| `(\w+)` \| `(#\w{6})` \|", guide)}
    assert listed == COLOURS


def test_logo_files_are_what_the_script_draws() -> None:
    for name, text in brand.files().items():
        assert (brand.OUT / name).read_text(encoding="utf-8") == text, f"run python -m scripts.brand: {name}"
