# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "scikit-image", "scipy", "shapely>=2.0", "mapbox-earcut>=1.0", "resvg-py"]
# ///
"""Cut a company mark out of its own artwork and save it as a raised sign.

    uv run tools/make_sign.py codeplain artwork/codeplain.svg
    uv run tools/make_sign.py frontera artwork/frontera.png --ink 2D2D2D

The model is one unit wide, keeps the mark's aspect ratio and runs from z = 0
to z = 1, so `inlay` can load it and `Batch.logo` can set any size and depth.
The source image becomes the texture. Its transparency becomes the outline.
"""
import argparse
import io
from pathlib import Path

import mapbox_earcut as earcut
import numpy as np
from PIL import Image
from scipy import ndimage
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient
from skimage.measure import find_contours

from glb import write_glb

ROOT = Path(__file__).resolve().parent.parent
TRACE = 2048  # outline resolution in pixels across the mark
PRINT = 1024  # texture width


def load(path: Path) -> Image.Image:
    if path.suffix.lower() == ".svg":
        import resvg_py
        image = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_path=str(path), width=3000))))
    else:
        image = Image.open(path)
    return image.convert("RGBA")


def trim(image: Image.Image) -> Image.Image:
    box = image.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
    if box is None:
        raise SystemExit("the artwork is empty or fully transparent")
    return image.crop(box)


def bleed(rgba: np.ndarray) -> np.ndarray:
    """Spread each solid colour past its edge, so the cut never shows a fringe."""
    solid = rgba[..., 3] > 235
    if not solid.any():
        solid = rgba[..., 3] > 110
    index = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    return rgba[..., :3][tuple(index)]


def outlines(alpha: np.ndarray, tolerance: float) -> list[Polygon]:
    padded = np.pad(alpha.astype(float) / 255.0, 2)
    rings = [r for r in find_contours(padded, 0.5) if len(r) > 5]
    shapes = [Polygon(np.c_[r[:, 1] - 2.0, r[:, 0] - 2.0]).buffer(0) for r in rings]
    shapes = sorted((s for s in shapes if s.area > 5.0), key=lambda s: -s.area)
    total = Polygon()
    # Contours nest: ink, then its counters, then ink inside a counter.
    for shape in shapes:
        total = total.symmetric_difference(shape)
    total = total.simplify(tolerance).buffer(0)
    parts = total.geoms if isinstance(total, MultiPolygon) else [total]
    return [orient(p) for p in parts if p.area > 5.0]


def model(parts: list[Polygon], w: int, h: int) -> tuple[np.ndarray, ...]:
    pos, nor, tex, tri = [], [], [], []

    def vertex(p, z, n):
        pos.append((p[0] / w - 0.5, (h * 0.5 - p[1]) / w, z))
        nor.append(n)
        tex.append((min(max(p[0] / w, 0.0), 1.0), min(max(p[1] / h, 0.0), 1.0)))
        return len(pos) - 1

    for part in parts:
        rings = [np.array(r.coords)[:-1] for r in [part.exterior, *part.interiors]]
        flat = np.concatenate(rings)
        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        faces = earcut.triangulate_float64(flat, ends).reshape(-1, 3)
        base = len(pos)
        for p in flat:
            vertex(p, 1.0, (0.0, 0.0, 1.0))
        for a, b, c in faces:
            u, v = flat[b] - flat[a], flat[c] - flat[a]
            ccw = u[0] * v[1] - u[1] * v[0] < 0.0  # image rows run downward
            tri.append((base + a, base + b, base + c) if ccw else (base + a, base + c, base + b))
        for ring in rings:
            for p, q in zip(ring, np.roll(ring, -1, axis=0)):
                d = q - p
                n = np.array([d[1], d[0], 0.0]) / max(np.hypot(*d), 1e-9)
                i = [vertex(p, 0.0, n), vertex(q, 0.0, n), vertex(q, 1.0, n), vertex(p, 1.0, n)]
                tri += [(i[0], i[2], i[1]), (i[0], i[3], i[2])]
    p, n, idx = np.array(pos, "<f4"), np.array(nor, "<f4"), np.array(tri, "<u4")
    # The wall normals above assume one ring direction. Settle it from the faces.
    face = np.cross(p[idx[:, 1]] - p[idx[:, 0]], p[idx[:, 2]] - p[idx[:, 0]])
    flip = np.einsum("ij,ij->i", face, n[idx[:, 0]]) < 0.0
    idx[flip] = idx[flip][:, ::-1]
    return p, n, np.array(tex, "<f4"), idx


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("name", help="file name for assets/logos, without the extension")
    cli.add_argument("artwork", type=Path, help="SVG, PNG or WebP with a transparent background")
    cli.add_argument("--ink", help="print the whole mark in one colour, for example 1A1A2E")
    cli.add_argument("--tolerance", type=float, default=0.42, help="outline tolerance in trace pixels")
    cli.add_argument("--out", type=Path, default=ROOT / "assets/logos")
    args = cli.parse_args()

    art = trim(load(args.artwork))
    if args.ink:
        solid = Image.new("RGBA", art.size, f"#{args.ink.lstrip('#')}")
        solid.putalpha(art.getchannel("A"))
        art = solid
    # Resize with premultiplied alpha, or dark halos creep in from empty pixels.
    traced = art.convert("RGBa").resize((TRACE, max(1, round(TRACE * art.height / art.width))), Image.LANCZOS).convert("RGBA")
    parts = outlines(np.array(traced)[..., 3], args.tolerance)
    mesh = model(parts, *traced.size)
    rgb = Image.fromarray(bleed(np.array(traced))).resize((PRINT, max(1, round(PRINT * traced.height / traced.width))), Image.LANCZOS)
    picture = io.BytesIO()
    rgb.save(picture, "PNG", optimize=True)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{args.name}.glb"
    write_glb(path, args.name, mesh, picture.getvalue())
    cover = sum(p.area for p in parts) / max((np.array(traced)[..., 3] / 255.0).sum(), 1.0)
    print(f"{args.name}: {len(mesh[3])} triangles, height {traced.height / traced.width:.3f}, coverage {cover:.3f}, {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
