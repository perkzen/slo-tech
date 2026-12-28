"""The smallest glTF file Bloodshot will read: one mesh, one picture."""
import json
import struct
from pathlib import Path

import numpy as np


def write_glb(path: Path, name: str, mesh: tuple[np.ndarray, ...], picture: bytes) -> None:
    """Save positions, normals, texture coordinates and faces with one embedded PNG."""
    p, n, t, idx = mesh
    chunks, views = [], []
    for data in (p.tobytes(), n.tobytes(), t.tobytes(), idx.tobytes(), picture):
        views.append({"buffer": 0, "byteOffset": sum(map(len, chunks)), "byteLength": len(data)})
        chunks.append(data + b"\0" * (-len(data) % 4))
    body = b"".join(chunks)
    scene = {
        "asset": {"version": "2.0", "generator": "SLO TECH tools"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}],
        "meshes": [{"name": name, "primitives": [{
            "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0, "mode": 4}]}],
        "materials": [{"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1], "baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 0.65}}],
        "images": [{"bufferView": 4, "mimeType": "image/png"}],
        "samplers": [{"wrapS": 33071, "wrapT": 33071}], "textures": [{"source": 0, "sampler": 0}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(p), "type": "VEC3", "min": p.min(0).tolist(), "max": p.max(0).tolist()},
            {"bufferView": 1, "componentType": 5126, "count": len(n), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": len(t), "type": "VEC2"},
            {"bufferView": 3, "componentType": 5125, "count": idx.size, "type": "SCALAR"}],
        "bufferViews": views, "buffers": [{"byteLength": len(body)}]}
    head = json.dumps(scene, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    size = 12 + 8 + len(head) + 8 + len(body)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, size) + struct.pack("<I4s", len(head), b"JSON") + head
                     + struct.pack("<I4s", len(body), b"BIN\0") + body)
