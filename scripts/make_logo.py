"""Build the PMDco checker logo files in brand/ (SVG with the text as paths, so no font is needed, plus PNGs).

    python3 scripts/make_logo.py

The icon is the favicon (checker/report.py FAVICON_SVG): a body-centred cubic unit cell whose centre atom is green.
The wordmark is set in Share, the navigation font of the Platform MaterialDigital (brand/fonts, SIL Open Font
License), and converted to outlines. Colours: MaterialDigital blue #27529c and green #80a733.
"""
import re
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from checker.report import FAVICON_SVG  # noqa: E402

BRAND = ROOT / "brand"
FONTS = BRAND / "fonts"
INK, ACCENT = "#161c2d", "#27529c"  # Platform MaterialDigital ink and blue
INK_DARK, ACCENT_DARK = "#e6eaf2", "#8fb0ec"


def text_path(text: str, font: Path, size: float, x: float, baseline: float) -> tuple[str, float]:
    """SVG path data for text set at (x, baseline); returns (d, x after the text)."""
    f = TTFont(font)
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f["hmtx"]
    scale = size / f["head"].unitsPerEm
    d = []
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            continue
        pen = SVGPathPen(gs)
        gs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, baseline)))
        d.append(pen.getCommands())
        x += hmtx[name][0] * scale
    return " ".join(d), x


def icon(size: int = 64, x: float = 0, y: float = 0) -> str:
    inner = re.sub(r"^<svg[^>]*>|</svg>$", "", FAVICON_SVG)
    return f'<g transform="translate({x} {y}) scale({size / 64})">{inner}</g>'


def wordmark(ink: str, accent: str, x: float, baseline: float, size: float) -> tuple[str, float]:
    a, x2 = text_path("PMDco", FONTS / "Share-Bold.ttf", size, x, baseline)
    b, x3 = text_path("checker", FONTS / "Share-Regular.ttf", size, x2 + size * 0.22, baseline)
    return f'<path d="{a}" fill="{ink}"/><path d="{b}" fill="{accent}"/>', x3


def horizontal(ink: str, accent: str) -> str:
    """Icon left, wordmark right; 64 units high."""
    words, end = wordmark(ink, accent, 80, 45, 38)
    w = round(end + 4)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 64" width="{w}" height="64" '
            f'role="img" aria-label="PMDco checker">{icon()}{words}</svg>')


def stacked(ink: str, accent: str) -> str:
    """Icon above the wordmark, centred."""
    words, end = wordmark(ink, accent, 0, 0, 30)
    w = round(end)
    width = max(w, 96) + 16
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 132" width="{width}" height="132" '
            f'role="img" aria-label="PMDco checker">{icon(80, (width - 80) / 2, 0)}'
            f'<g transform="translate({(width - w) / 2} 122)">{words}</g></svg>')


def png(svg: Path, out: Path, height: int):
    from playwright.sync_api import sync_playwright
    w, h = (float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text()).groups())
    width = round(w * height / h)
    html = (f'<html><body style="margin:0;background:transparent">'
            f'<img src="{svg.as_uri()}" style="width:{width}px;height:{height}px;display:block"></body></html>')
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": width, "height": height})
        pg.set_content(html)
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(out), omit_background=True)
        b.close()


def main():
    BRAND.mkdir(exist_ok=True)
    files = {
        "icon.svg": FAVICON_SVG,
        "logo.svg": horizontal(INK, ACCENT),
        "logo-dark.svg": horizontal(INK_DARK, ACCENT_DARK),
        "logo-stacked.svg": stacked(INK, ACCENT),
        "logo-stacked-dark.svg": stacked(INK_DARK, ACCENT_DARK),
    }
    for name, svg in files.items():
        (BRAND / name).write_text(svg)
    for name, height in (("icon.svg", 512), ("logo.svg", 256), ("logo-dark.svg", 256),
                         ("logo-stacked.svg", 512), ("logo-stacked-dark.svg", 512)):
        png(BRAND / name, BRAND / name.replace(".svg", f"-{height}.png"), height)
    print("\n".join(sorted(p.name for p in BRAND.iterdir() if p.is_file())))


if __name__ == "__main__":
    main()
