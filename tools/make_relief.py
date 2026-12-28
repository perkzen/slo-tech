# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "scipy", "shapely>=2.0", "mapbox-earcut>=1.0"]
# ///
"""Build the relief map of Slovenia and the Triglav massif from open terrain data.

    uv run tools/make_relief.py --cache .build/terrain

The border and rivers are from Natural Earth. Heights come from the Terrain
Tiles on AWS. Downloads are kept in the cache folder and reused.

`slovenia.glb` lies in the XY plane with north up. It is one unit wide. The
plate ends at z = 0.3 and Triglav reaches z = 1. `triglav.glb` stands on
y = 0, is one unit wide and has its summit at y = 1.
"""
import argparse
import io
import json
import math
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mapbox_earcut as earcut
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import Polygon, box
from shapely.prepared import prep

from glb import write_glb

ROOT = Path(__file__).resolve().parent.parent
NATURAL_EARTH = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/"
STRETCH = math.cos(math.radians(46.15))
PLATE = 0.3  # share of the depth taken by the flat slab under the relief

# Longitude, latitude. Hand-traced at map scale; Natural Earth has no line for these.
SOCA = [(13.73, 46.41), (13.65, 46.37), (13.55, 46.335), (13.48, 46.305), (13.58, 46.245), (13.73, 46.185), (13.745, 46.15), (13.64, 46.088), (13.65, 45.975), (13.62, 45.94)]
SAVINJA = [(14.72, 46.38), (14.83, 46.345), (14.96, 46.34), (15.13, 46.245), (15.27, 46.23), (15.235, 46.155), (15.17, 46.085)]
KRKA = [(14.77, 45.885), (14.93, 45.835), (15.17, 45.80), (15.42, 45.845), (15.59, 45.895)]
MOTORWAYS = [
    [(13.73, 45.548), (13.93, 45.61), (13.97, 45.68), (14.06, 45.756), (14.21, 45.775), (14.31, 45.83), (14.23, 45.915), (14.30, 45.965), (14.47, 46.05), (14.60, 46.14), (14.88, 46.19), (14.95, 46.245), (15.26, 46.24), (15.42, 46.34), (15.57, 46.39), (15.66, 46.54), (15.65, 46.68)],
    [(14.01, 46.46), (14.05, 46.43), (14.16, 46.36), (14.36, 46.23), (14.47, 46.08), (14.47, 46.05), (14.66, 45.955), (14.80, 45.94), (15.01, 45.905), (15.17, 45.83), (15.45, 45.90), (15.59, 45.89), (15.70, 45.85)],
    [(15.70, 46.53), (15.83, 46.57), (16.15, 46.65), (16.43, 46.56), (16.51, 46.51)],
    [(14.06, 45.756), (13.90, 45.885), (13.66, 45.94)],
]
LAKES = [(14.095, 46.364, 0.013), (13.86, 46.284, 0.022), (14.37, 45.755, 0.026)]


def fetch(cache: Path, name: str, url: str) -> bytes:
    path = cache / name
    if not path.exists():
        with urllib.request.urlopen(url, timeout=60) as reply:
            data = reply.read()
        path.write_bytes(data)
    return path.read_bytes()


def tile(lon: float, lat: float, zoom: int) -> tuple[float, float]:
    n = 2**zoom
    return (lon + 180.0) / 360.0 * n, (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n


def elevation(cache: Path, west: float, south: float, east: float, north: float, zoom: int):
    """Return a function that samples metres above the sea at lon, lat arrays."""
    x0, y0 = (int(v) for v in tile(west, north, zoom))
    x1, y1 = (int(v) for v in tile(east, south, zoom))
    spots = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    with ThreadPoolExecutor(8) as pool:
        files = list(pool.map(lambda s: fetch(cache, f"t{zoom}_{s[0]}_{s[1]}.png", f"{TILES}{zoom}/{s[0]}/{s[1]}.png"), spots))
    sheet = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256))
    for (x, y), data in zip(spots, files):
        rgb = np.array(Image.open(io.BytesIO(data)).convert("RGB")).astype(float)
        sheet[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768

    softened = {0.0: sheet}

    def sample(lon, lat, blur=0.0):
        if blur not in softened:
            softened[blur] = ndimage.gaussian_filter(sheet, blur)
        lon, lat, n = np.atleast_1d(lon), np.atleast_1d(lat), 2**zoom
        px = ((lon + 180.0) / 360.0 * n - x0) * 256 - 0.5
        py = ((1.0 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2.0 * n - y0) * 256 - 0.5
        return ndimage.map_coordinates(softened[blur], [py, px], order=1, mode="nearest")
    return sample


def ramp(h: np.ndarray, stops: list[tuple[float, str]]) -> np.ndarray:
    at = [s[0] for s in stops]
    rgb = np.array([[int(s[1][i:i + 2], 16) for i in (0, 2, 4)] for s in stops], float)
    return np.stack([np.interp(h, at, rgb[:, c]) for c in range(3)], -1)


def triangles(shape: Polygon):
    """Ear-clip a polygon, whichever way its rings run."""
    rings = [np.array(r.coords)[:-1] for r in [shape.exterior, *shape.interiors]]
    flat = np.concatenate(rings)
    faces = earcut.triangulate_float64(flat, np.cumsum([len(r) for r in rings]).astype(np.uint32)).reshape(-1, 3)
    for a, b, c in faces:
        u, v = flat[b] - flat[a], flat[c] - flat[a]
        yield (flat[a], flat[b], flat[c]) if u[0] * v[1] > u[1] * v[0] else (flat[a], flat[c], flat[b])


def slovenia(cache: Path, out: Path, cells: int) -> None:
    border = next(f for f in json.loads(fetch(cache, "ne10.geojson", NATURAL_EARTH + "ne_10m_admin_0_countries.geojson"))["features"]
                  if f["properties"]["ADM0_A3"] == "SVN")["geometry"]["coordinates"][0]
    west, east = min(p[0] for p in border), max(p[0] for p in border)
    south, north = min(p[1] for p in border), max(p[1] for p in border)
    unit = (east - west) * STRETCH
    cx, cy = (west + east) / 2, (south + north) / 2
    tall = (north - south) / unit

    def place(lon, lat):
        return (np.asarray(lon) - cx) * STRETCH / unit, (np.asarray(lat) - cy) / unit

    def geo(x, y):
        return np.asarray(x) * unit / STRETCH + cx, np.asarray(y) * unit + cy

    height = elevation(cache, west - 0.05, south - 0.05, east + 0.05, north + 0.05, 9)

    def rise(x, y):
        metres = height(*geo(x, y), blur=1.6)
        return PLATE + (1.0 - PLATE) * (np.clip(metres, 0.0, 2700.0) / 2700.0) ** 0.86

    # The picture: land by altitude, then water, motorways and the lakes.
    wide = 1536
    deep = round(wide * tall)
    gx, gy = np.meshgrid((np.arange(wide) + 0.5) / wide - 0.5, tall * (0.5 - (np.arange(deep) + 0.5) / deep))
    metres = height(*geo(gx, gy), blur=0.7)
    noise = ndimage.gaussian_filter(np.random.default_rng(1991).normal(size=metres.shape), 2.2) * 420
    land = ramp(metres + noise * np.clip(metres / 500, 0.25, 1.0), [
        (0, "D3E487"), (180, "BADB6B"), (330, "98CA52"), (560, "72B245"), (900, "56993F"), (1350, "68965A"),
        (1650, "8E9A7C"), (1950, "C3C1B6"), (2200, "F1F1EE"), (2700, "FFFFFF")])
    dy, dx = np.gradient(ndimage.gaussian_filter(metres, 1.2))
    land *= (1.0 + np.clip((-dx - dy) / 260.0, -0.17, 0.13))[..., None]
    picture = Image.fromarray(np.clip(land, 0, 255).astype("uint8"))
    big = picture.resize((wide * 2, deep * 2), Image.LANCZOS)
    pen = ImageDraw.Draw(big)

    def draw(line, colour, width):
        x, y = place([p[0] for p in line], [p[1] for p in line])
        pts = [((a + 0.5) * wide * 2, (0.5 - b / tall) * deep * 2) for a, b in zip(x, y)]
        pen.line(pts, fill=colour, width=width, joint="curve")
        for p in (pts[0], pts[-1]):
            pen.ellipse((p[0] - width / 2, p[1] - width / 2, p[0] + width / 2, p[1] + width / 2), fill=colour)

    wanted = {"Mur": 17, "Drau": 21, "Sava": 21, "Ljubljanica": 12, "Kupa": 14}
    for name in ("ne_10m_rivers_lake_centerlines.geojson", "ne_10m_rivers_europe.geojson"):
        for f in json.loads(fetch(cache, name.replace("ne_10m_rivers_lake_centerlines", "rivers").replace("ne_10m_rivers_europe", "rivers-eu"), NATURAL_EARTH + name))["features"]:
            if f["geometry"] and f["properties"].get("name") in wanted:
                g = f["geometry"]
                for line in g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]:
                    near = [p for p in line if west - 0.4 < p[0] < east + 0.4 and south - 0.3 < p[1] < north + 0.3]
                    if len(near) > 1:
                        draw(near, "#1F8FD0", wanted[f["properties"]["name"]])
    for line, width in ((SOCA, 17), (SAVINJA, 12), (KRKA, 13)):
        draw(line, "#19B5C9" if line is SOCA else "#1F8FD0", width)
    for lon, lat, r in LAKES:
        x, y = place(lon, lat)
        c, w = ((float(x) + 0.5) * wide * 2, (0.5 - float(y) / tall) * deep * 2), r / unit * wide * 2
        pen.ellipse((c[0] - w, c[1] - w * 0.6, c[0] + w, c[1] + w * 0.6), fill="#1F8FD0")
    for line in MOTORWAYS:
        draw(line, "#7A5A2A", 13)
        draw(line, "#FFE27A", 8)
    picture = big.resize((wide, deep), Image.LANCZOS)

    # The surface: whole grid squares inside, clipped ones along the border.
    outline = Polygon([tuple(map(float, place(*p))) for p in border]).buffer(0).simplify(0.0006)
    inside = prep(outline)
    step = 1.0 / cells
    pos, nor, tex, tri, seen = [], [], [], [], {}

    def surface(p):
        key = (round(float(p[0]), 6), round(float(p[1]), 6))
        if key not in seen:
            seen[key] = len(pos)
            pos.append((key[0], key[1], 0.0))
            nor.append((0.0, 0.0, 1.0))
            tex.append((key[0] + 0.5, 0.5 - key[1] / tall))
        return seen[key]

    for j in range(math.ceil(tall / step)):
        for i in range(cells):
            x, y = -0.5 + i * step, -tall / 2 + j * step
            square = box(x, y, x + step, y + step)
            if inside.contains(square):
                a, b, c, d = (surface(p) for p in ((x, y), (x + step, y), (x + step, y + step), (x, y + step)))
                tri += [(a, b, c), (a, c, d)]
            elif inside.intersects(square):
                piece = outline.intersection(square)
                for part in getattr(piece, "geoms", [piece]):
                    if part.geom_type == "Polygon" and part.area > 1e-9:
                        tri += [tuple(surface(p) for p in t) for t in triangles(part)]
    p = np.array(pos)
    p[:, 2] = rise(p[:, 0], p[:, 1])
    e = 0.5 / cells
    n = np.c_[(rise(p[:, 0] - e, p[:, 1]) - rise(p[:, 0] + e, p[:, 1])) / (2 * e), (rise(p[:, 0], p[:, 1] - e) - rise(p[:, 0], p[:, 1] + e)) / (2 * e), np.ones(len(p))]
    n /= np.linalg.norm(n, axis=1, keepdims=True)

    # A cut edge all round. Its colour is one brown texel strip added below the map.
    ring = np.array(outline.exterior.segmentize(step).coords)
    if outline.exterior.is_ccw:
        ring = ring[::-1]
    strip = 16
    share = deep / (deep + strip)
    t = np.array(tex)
    t[:, 1] *= share
    base = len(p)
    wall_p, wall_n, wall_t = [], [], []
    lip = rise(ring[:, 0], ring[:, 1])
    for a, b, ha, hb in zip(ring[:-1], ring[1:], lip[:-1], lip[1:]):
        d = b - a
        out_dir = np.array([-d[1], d[0], 0.0]) / max(np.hypot(*d), 1e-9)
        k = base + len(wall_p)
        wall_p += [(*a, 0.0), (*b, 0.0), (*b, hb), (*a, ha)]
        wall_n += [out_dir] * 4
        wall_t += [(0.5, 1.0 - 0.2 * strip / (deep + strip))] * 4
        tri += [(k, k + 2, k + 1), (k, k + 3, k + 2)]
    back = base + len(wall_p)
    for a, b, c in triangles(outline):
        wall_p += [(*a, 0.0), (*c, 0.0), (*b, 0.0)]
        wall_n += [(0.0, 0.0, -1.0)] * 3
        wall_t += [(0.5, 1.0 - 0.2 * strip / (deep + strip))] * 3
        tri.append((back, back + 1, back + 2))
        back += 3
    # A pale rim, like the border of a sticker, keeps the outline readable from far away.
    rim, pale = outline.buffer(0.0125, join_style="round").simplify(0.0009), (0.5, 1.0 - 0.8 * strip / (deep + strip))
    edge = np.array(rim.exterior.coords)[:-1]
    if rim.exterior.is_ccw:
        edge = edge[::-1]
    for a, b in zip(edge, np.roll(edge, -1, axis=0)):
        d = b - a
        k = base + len(wall_p)
        wall_p += [(*a, 0.0), (*b, 0.0), (*b, PLATE * 0.72), (*a, PLATE * 0.72)]
        wall_n += [np.array([-d[1], d[0], 0.0]) / max(np.hypot(*d), 1e-9)] * 4
        wall_t += [pale] * 4
        tri += [(k, k + 2, k + 1), (k, k + 3, k + 2)]
    for a, b, c in triangles(rim.difference(outline.buffer(-0.004))):
        k = base + len(wall_p)
        wall_p += [(*q, PLATE * 0.72) for q in (a, b, c)]
        wall_n += [(0.0, 0.0, 1.0)] * 3
        wall_t += [pale] * 3
        tri.append((k, k + 1, k + 2))
    p, n, t, f = np.r_[p, wall_p], np.r_[n, wall_n], np.r_[t, wall_t], np.array(tri)
    face = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    flip = np.einsum("ij,ij->i", face, n[f[:, 0]]) < 0
    f[flip] = f[flip][:, ::-1]
    canvas = Image.new("RGB", (wide, deep + strip), "#8A5A33")
    canvas.paste("#FFF6DC", (0, deep, wide, deep + strip // 2))
    canvas.paste(picture, (0, 0))
    data = io.BytesIO()
    canvas.save(data, "PNG", optimize=True)
    write_glb(out / "slovenia.glb", "slovenia", (p.astype("<f4"), n.astype("<f4"), t.astype("<f4"), f.astype("<u4")), data.getvalue())
    print(f"slovenia: {len(f)} triangles, height {tall:.4f}")
    for name, lon, lat in (("Triglav", 13.8367, 46.3783), ("Ljubljana", 14.5058, 46.0569), ("Maribor", 15.6459, 46.5547), ("Koper", 13.7302, 45.5481),
                           ("Celje", 15.2677, 46.2397), ("Kranj", 14.3556, 46.2389), ("Novo mesto", 15.1710, 45.8011), ("Murska Sobota", 16.1611, 46.6589),
                           ("Nova Gorica", 13.6484, 45.9560), ("Bled", 14.0950, 46.3640), ("Postojna", 14.2137, 45.7749), ("Lipica", 13.8815, 45.6683),
                           ("Kočevje", 14.8590, 45.6430), ("Trbovlje", 15.0533, 46.1550), ("Velika Polana", 16.3480, 46.5720)):
        x, y = place(lon, lat)
        print(f"  {name}: {float(x):.4f}, {float(y):.4f}, {rise(x, y)[0]:.3f}")
    canvas.save(cache / "slovenia-preview.png")


def triglav(cache: Path, out: Path, cells: int) -> None:
    lat, lon, reach = 46.3765, 13.8420, 3.7  # centre and half width in kilometres
    height = elevation(cache, lon - 0.08, lat - 0.06, lon + 0.08, lat + 0.06, 12)
    axis = np.linspace(-1.0, 1.0, cells + 1)
    gx, gz = np.meshgrid(axis, axis)
    rng = np.random.default_rng(2864)
    shift = rng.uniform(-0.38, 0.38, (2, *gx.shape)) * (2.0 / cells)
    shift[:, [0, -1], :] = 0.0
    shift[:, :, [0, -1]] = 0.0
    gx, gz = gx + shift[0], gz + shift[1]
    metres = height(lon + gx * reach / (111.32 * math.cos(math.radians(lat))), lat - gz * reach / 110.57, blur=1.4)
    level = np.clip((metres - 900.0) / (metres.max() - 900.0), 0.0, 1.0) ** 1.35
    edge = np.clip(1.06 - (np.abs(gx) ** 2.6 + np.abs(gz) ** 2.6) ** (1 / 2.6), 0.0, 1.0)
    y = level * np.clip(edge * 2.1, 0.0, 1.0) ** 1.4
    y /= y.max()
    p = np.stack([gx * 0.5, y, gz * 0.5], -1)
    swatches = ["3B7038", "4F8A3D", "6C9B4C", "8C9285", "A7AAA5", "C6C8C5", "FFFFFF", "EEF4FB"]
    pos, nor, tex = [], [], []
    for j in range(cells):
        for i in range(cells):
            a, b, c, d = p[j, i], p[j, i + 1], p[j + 1, i + 1], p[j + 1, i]
            for t in ((a, c, b), (a, d, c)) if (i + j) % 2 else ((a, d, b), (b, d, c)):
                n = np.cross(t[1] - t[0], t[2] - t[0])
                n /= max(np.linalg.norm(n), 1e-12)
                top = sum(q[1] for q in t) / 3 + rng.normal(0.0, 0.022)
                flat = n[1]
                if top < 0.001:
                    continue
                if top > 0.40 and flat > 0.44 - 0.25 * (top - 0.4):
                    ink = 6 + int(rng.random() < 0.35)
                elif top > 0.27:
                    ink = 3 + int(rng.integers(0, 3))
                else:
                    ink = int(rng.integers(0, 3))
                pos += list(t)
                nor += [n] * 3
                tex += [((ink + 0.5) / 8, 0.5)] * 3
    picture = Image.new("RGB", (8, 1))
    for i, s in enumerate(swatches):
        picture.putpixel((i, 0), tuple(int(s[k:k + 2], 16) for k in (0, 2, 4)))
    data = io.BytesIO()
    picture.resize((64, 8), Image.NEAREST).save(data, "PNG")
    mesh = (np.array(pos, "<f4"), np.array(nor, "<f4"), np.array(tex, "<f4"), np.arange(len(pos), dtype="<u4").reshape(-1, 3))
    write_glb(out / "triglav.glb", "triglav", mesh, data.getvalue())
    top = np.unravel_index(y.argmax(), y.shape)
    print(f"triglav: {len(pos) // 3} triangles, summit at {gx[top] * 0.5:.4f}, {gz[top] * 0.5:.4f}, sampled summit {metres.max():.0f} m")
    # A walkable line from the valley to the summit: always the gentlest way up.
    j, i = top
    trail = [(j, i)]
    while y[j, i] > 0.05 and len(trail) < 80:
        near = [(j + dj, i + di) for dj in (-1, 0, 1) for di in (-1, 0, 1) if (dj or di) and 0 <= j + dj <= cells and 0 <= i + di <= cells]
        near = [q for q in near if q not in trail and y[q] < y[j, i] + 0.012]
        if not near:
            break
        j, i = max(near, key=lambda q: y[q] + 0.55 * (gx[q] - gx[top]) + 0.75 * (gz[q] - gz[top]))
        trail.append((j, i))
    print("  trail " + ", ".join(f"v({gx[q] * 0.5:.3f}, {y[q]:.3f}, {gz[q] * 0.5:.3f})" for q in trail[::2]))


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--cache", type=Path, default=ROOT / ".build/terrain")
    cli.add_argument("--out", type=Path, default=ROOT / "assets/models")
    cli.add_argument("--cells", type=int, default=190, help="grid squares across the map")
    args = cli.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    slovenia(args.cache, args.out, args.cells)
    triglav(args.cache, args.out, 46)


if __name__ == "__main__":
    main()
