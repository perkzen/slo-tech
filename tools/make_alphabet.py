# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools", "shapely>=2.0"]
# ///
"""Convert a font to letter outlines that Blood can extrude.

    uv run tools/make_alphabet.py ArchivoBlack-Regular.ttf

Writes src/geometry/alphabet.blood. Coordinates are thousandths of the capital
height, with the pen starting at x = 0.
"""
import argparse
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parent.parent
LETTERS = "ABCČDEFGHIJKLMNOPRSŠTUVWXYZŽabcčdefghijklmnoprsštuvwxyzž0123456789.,:;!?+-–/%&()="


def flatten(glyph, glyphs, scale: float) -> list[list[tuple[float, float]]]:
    pen = DecomposingRecordingPen(glyphs)
    glyph.draw(pen)
    rings, ring, at = [], [], (0.0, 0.0)
    for verb, pts in pen.value:
        if verb == "moveTo":
            ring = [pts[0]]
        elif verb == "lineTo":
            ring.append(pts[0])
        elif verb == "qCurveTo":
            # Consecutive off-curve points imply an on-curve point halfway between them.
            offs, end = list(pts[:-1]), pts[-1]
            if end is None:
                end = ((offs[-1][0] + offs[0][0]) / 2, (offs[-1][1] + offs[0][1]) / 2)
                ring = [end]
            for i, c in enumerate(offs):
                a = ring[-1]
                b = end if i == len(offs) - 1 else ((c[0] + offs[i + 1][0]) / 2, (c[1] + offs[i + 1][1]) / 2)
                ring += [tuple((1 - t) ** 2 * a[k] + 2 * t * (1 - t) * c[k] + t * t * b[k] for k in (0, 1)) for t in (0.25, 0.5, 0.75, 1.0)]
        elif verb == "curveTo":
            a, (b, c, d) = ring[-1], pts
            ring += [tuple((1 - t) ** 3 * a[k] + 3 * t * (1 - t) ** 2 * b[k] + 3 * t * t * (1 - t) * c[k] + t**3 * d[k] for k in (0, 1)) for t in (i / 6 for i in range(1, 7))]
        elif verb in ("closePath", "endPath"):
            rings.append([(x * scale, y * scale) for x, y in ring])
    return rings


def solids(rings) -> list[Polygon]:
    shape = Polygon()
    for ring in sorted((Polygon(r).buffer(0) for r in rings if len(r) > 2), key=lambda p: -p.area):
        shape = shape.symmetric_difference(ring)
    shape = shape.simplify(3.2).buffer(0)
    return [orient(p) for p in (shape.geoms if isinstance(shape, MultiPolygon) else [shape]) if p.area > 60]


def ring(coords) -> str:
    return "[" + ", ".join(f"{round(x)}, {round(y)}" for x, y in list(coords)[:-1]) + "]"


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("font", type=Path)
    cli.add_argument("--out", type=Path, default=ROOT / "src/geometry/alphabet.blood")
    args = cli.parse_args()
    font = TTFont(args.font)
    glyphs, names, scale = font.getGlyphSet(), font.getBestCmap(), 1000 / font["OS/2"].sCapHeight
    lines = [
        "/// Archivo Black by Omnibus-Type, SIL Open Font License 1.1, as outlines in",
        "/// thousandths of the capital height. Written by tools/make_alphabet.py.",
        "namespace bloodshot.slotech", "",
        "pub struct Letter { pub advance: i32, pub parts: Vec<Glyph> }", "",
        "pub fn letter(c: u32) -> Letter {", "    match c {"]
    for c in LETTERS:
        glyph = glyphs[names[ord(c)]]
        parts = ", ".join(f"Glyph {{ outer: {ring(p.exterior.coords)}, holes: [{', '.join(ring(h.coords) for h in p.interiors)}] }}" for p in solids(flatten(glyph, glyphs, scale)))
        lines.append(f"        {ord(c)} => Letter {{ advance: {round(glyph.width * scale)}, parts: [{parts}] }}")
    lines += ["        _ => Letter { advance: 330, parts: [] }", "    }", "}", ""]
    args.out.write_text("\n".join(lines))
    print(f"{args.out.relative_to(ROOT)}: {len(LETTERS)} letters, {args.out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
