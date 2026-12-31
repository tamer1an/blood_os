"""Draws the logo files in docs/brand from what the kernel uses: its palette, the curve of the mascot
and its own title font. Run `python -m scripts.brand` after changing one of them."""
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "brand"
FONT = ROOT / "blood" / "assets" / "fonts" / "u8g2_font_logisoso58_tf.u8g2font"
TIP = 1.8


def palette() -> dict[str, str]:
    """Name to `#rrggbb`, from blood/common/palette.blood."""
    text = (ROOT / "blood" / "common" / "palette.blood").read_text(encoding="utf-8")
    colours = re.findall(r"pub const (\w+): Rgb = rgb\((\d+), (\d+), (\d+)\)", text)
    return {name: "#%02x%02x%02x" % (int(r), int(g), int(b)) for name, r, g, b in colours}


def half_width(r: float, dy: float) -> float:
    """The same shape as `half_width` in blood/os/mascot.blood."""
    if dy >= 0:
        return math.sqrt(max(r * r - dy * dy, 0))
    t = max(dy + r * TIP, 0) / (r * TIP)
    return r * (t * t * (3 - 2 * t) * 0.6 + t * (2 - t) * 0.4)


def drop(cx: float, cy: float, r: float, dx: float = 0, dy: float = 0) -> str:
    """SVG path of the drop, moved by (dx, dy)."""
    rows = [-r * TIP + i * r * TIP / 48 for i in range(49)] + [r * math.sin(i * math.pi / 48) for i in range(1, 25)]
    right = [(cx + dx + half_width(r, y), cy + dy + y) for y in rows]
    left = [(2 * (cx + dx) - x, y) for x, y in reversed(right)]
    return "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in right + left) + " Z"


def ellipse(cx: float, cy: float, rx: float, ry: float, fill: str) -> str:
    return f'<ellipse cx="{cx:.2f}" cy="{cy:.2f}" rx="{rx:.2f}" ry="{ry:.2f}" fill="{fill}"/>'


def mascot(cx: float, cy: float, r: float, name: str, face: bool = True) -> str:
    """Kraplia, full and happy, or only the drop."""
    c = palette()
    ink = r / 11
    parts = [
        f'<clipPath id="{name}"><path d="{drop(cx, cy, r)}"/></clipPath>',
        f'<path d="{drop(cx, cy, r + ink)}" fill="{c["INK"]}"/>',
        f'<path d="{drop(cx, cy, r + ink, ink / 3, ink / 3)}" fill="{c["INK"]}"/>',
        f'<path d="{drop(cx, cy, r)}" fill="{c["BLOOD_SHADE"]}"/>',
        f'<path d="{drop(cx, cy, r, -r / 6, -r / 7)}" fill="{c["BLOOD"]}" clip-path="url(#{name})"/>',
        ellipse(cx - r * 0.46, cy - r * 0.5, r / 9, r / 5, c["TEXT"]),
        ellipse(cx - r * 0.62, cy - r * 0.14, r / 16, r / 12, c["TEXT"]),
    ]
    if face:
        line = ink * 2 / 3
        rx, ry = r * 0.19, r * 0.27
        for side in (-1, 1):
            x, y = cx + side * r * 0.3, cy + r * 0.06
            parts += [
                ellipse(x, y, rx + line, ry + line, c["INK"]), ellipse(x, y, rx, ry, c["WHITE"]),
                ellipse(x + rx / 5, y - ry / 10, rx * 0.6, ry * 0.6, c["INK"]),
                ellipse(x, y - ry * 0.35, rx / 5, ry / 6, c["WHITE"]),
                ellipse(cx + side * r * 0.6, cy + r * 0.42, r / 9, r / 15, c["BLOOD_LIGHT"]),
            ]
        w, top, deep = r * 0.2, cy + r * 0.5, r * 0.24
        parts += [
            f'<path d="M{cx - w:.2f} {top:.2f} H{cx + w:.2f} A{w:.2f} {deep:.2f} 0 0 1 {cx - w:.2f} {top:.2f} Z" fill="{c["INK"]}"/>',
            ellipse(cx, top + deep * 0.62, w * 0.55, deep * 0.26, c["BLOOD_LIGHT"]),
        ]
    return "\n".join(parts)


class Font:
    """Reads a u8g2 font; the format is described in blood/os/font.blood."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.zero, self.one, self.w, self.h, self.x, self.y, self.d = data[2:9]
        self.glyphs = {}
        at = 23
        while data[at + 1]:
            self.glyphs[data[at]] = at + 2
            at += data[at + 1]

    def glyph(self, char: str) -> tuple[list[tuple[int, int, int]], int]:
        """Runs (x, y, length) relative to the baseline, and how far the next letter is."""
        bits = int.from_bytes(self.data[self.glyphs[ord(char)]:][:2000], "little")

        def take(count: int, signed: bool = False) -> int:
            nonlocal bits
            value = bits & ((1 << count) - 1)
            bits >>= count
            return value - (1 << (count - 1)) if signed else value

        width, height = take(self.w), take(self.h)
        left, bottom, advance = take(self.x, True), take(self.y, True), take(self.d, True)
        runs, x, y = [], 0, 0
        while y < height:
            blank, lit = take(self.zero), take(self.one)
            while True:
                for length, ink in ((blank, False), (lit, True)):
                    while length and y < height:
                        part = min(length, width - x)
                        if ink:
                            runs.append((left + x, y - height - bottom, part))
                        x, length = x + part, length - part
                        if x == width:
                            x, y = 0, y + 1
                if not take(1):
                    break
        return runs, advance


def lettering(text: str, x: float, y: float, scale: float, colour: str) -> tuple[str, float]:
    """Text as the boot screen draws it: stamped in ink around and to the lower right, then in colour."""
    font, pen, path = Font(FONT.read_bytes()), 0, ""
    for char in text:
        runs, advance = font.glyph(char)
        path += "".join(f"M{pen + rx} {ry}h{length}v1h-{length}z" for rx, ry, length in runs)
        pen += advance
    around = [(-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, -2), (-2, 2), (2, 2), (4, 4), (5, 5), (6, 6)]
    ink = "".join(f'<path d="{path}" transform="translate({dx} {dy})"/>' for dx, dy in around)
    body = f'<g fill="{palette()["INK"]}">{ink}</g><path d="{path}" fill="{colour}"/>'
    return f'<g transform="translate({x} {y}) scale({scale})">{body}</g>', pen * scale


def svg(width: int, height: int, title: str, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{title}">\n'
            f"<title>{title}</title>\n{body}\n</svg>\n")


def wordmark(x: float, y: float, scale: float) -> tuple[str, float]:
    c = palette()
    left, first = lettering("Blood", x, y, scale, c["BLOOD"])
    right, second = lettering("OS", x + first + 14 * scale, y, scale, c["TEXT"])
    return left + right, first + second + 14 * scale


def files() -> dict[str, str]:
    c = palette()
    words, width = wordmark(196, 146, 1.4)
    total = round(196 + width + 24)
    disc = f'<circle cx="128" cy="128" r="124" fill="{c["SURFACE"]}" stroke="{c["INK"]}" stroke-width="8"/>'
    return {
        "mascot.svg": svg(256, 256, "Kraplia, the Blood OS mascot", mascot(128, 158, 80, "body")),
        "icon.svg": svg(256, 256, "Blood OS", disc + mascot(128, 152, 66, "body")),
        "drop.svg": svg(64, 64, "Blood OS", mascot(32, 41, 19, "body", face=False)),
        "logo.svg": svg(total, 220, "Blood OS", mascot(98, 134, 66, "body") + words),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in files().items():
        (OUT / name).write_text(text, encoding="utf-8")
        print(OUT / name)


if __name__ == "__main__":
    main()
