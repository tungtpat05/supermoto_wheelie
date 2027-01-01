"""Resample the actual Pink Thunder scan around each spindle, in scan millimetres."""

import math
import struct
import zlib

import numpy as np
from mathutils.bvhtree import BVHTree


def image_texture(packer, name, pixels):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    h, w, _ = pixels.shape
    rows = np.pad(pixels.reshape(h, -1), ((0, 0), (1, 0)))
    png = (
        bytes.fromhex("89504e470d0a1a0a")
        + chunk(b"IHDR", struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows.tobytes()))
        + chunk(b"IEND", b"")
    )
    g = packer.g
    g["images"].append({"name": name, "bufferView": packer.view(png), "mimeType": "image/png"})
    g["textures"].append({"source": len(g["images"]) - 1})
    return {"index": len(g["textures"]) - 1}


def rubber(packer):
    # Fine grain in the rubber is separate from the relief of the actual tread.
    rng = np.random.default_rng(23)
    noise = rng.normal(0, 1, (128, 1024, 1))
    base = np.clip([43, 41, 40] + noise * 2.1, 0, 255).astype("u1")
    normal = np.full(base.shape, 255, dtype="u1")
    normal[:, :, :2] = np.rint(128 + rng.normal(0, 5, normal[:, :, :2].shape)).astype("u1")
    index = packer.material_id("MX rubber", (1, 1, 1), 0.015, 0.57)
    mat = packer.g["materials"][index]
    mat["pbrMetallicRoughness"]["baseColorTexture"] = image_texture(packer, "Rubber grain", base)
    mat["normalTexture"] = image_texture(packer, "Rubber micro relief", normal)
    return index


def roll_filter(arr, width, op):
    return op([np.roll(arr, k, 0) for k in range(-width, width + 1)], axis=0)


def tyre(packer, side, center, material):
    # Cast from inside the tyre towards its outer skin. This keeps the scanned
    # knobs and prevents a nearby hose or mud flap becoming the outside surface.
    front = side == "Front"
    bead, target, half = (238, 297.9, 33.7) if front else (210, 279.3, 32.7)
    scan = packer.scan
    v = scan.points - [*center, 0]
    x, y, z = v.T
    rr = np.hypot(x, y)
    faces = scan.faces[((rr > bead - 9) & (rr < target + 16) & (abs(z) < 61))[scan.faces].all(1)]
    used, f = np.unique(faces, return_inverse=True)
    tree = BVHTree.FromPolygons(v[used].tolist(), f.reshape(-1, 3).tolist(), all_triangles=True)
    n, m = 792, 81
    alpha = np.arange(n) * math.tau / n
    beta = np.linspace(-1.95, 1.95, m)
    cos, sin = np.cos(alpha), np.sin(alpha)
    c, s = np.cos(beta), np.sin(beta)
    mid = bead + 14
    raw = np.zeros((n, m))
    for i, (cx, cy) in enumerate(zip(cos, sin)):
        start = (mid * cx, mid * cy, 0)
        for j, (u, w) in enumerate(zip(c, s)):
            raw[i, j] = tree.ray_cast(start, (cx * u, cy * u, w), 68)[3] or np.nan
    # At the original contact patches the scan joined the tyre to stationary
    # parts. Take those profiles from the clear side of the same scan.
    deg = np.degrees(alpha)[:, None]
    if front:
        defect = (deg > 52) & (deg < 85) & (beta > 0.43)
    else:
        defect = (deg > 130) & (deg < 202) & (beta > 0.50)
    raw = np.where(defect, raw[:, ::-1], raw)
    median = np.nanmedian(raw, axis=0)
    d = np.where(np.isfinite(raw), raw, median)
    d = np.clip(d, median - 13, median + 13)
    r = mid + d * c
    z = d * s
    # Fit a low-frequency circular datum to adjacent lug tops; do not smooth
    # over the individual gaps. Keep the bead fixed on the rim.
    env = roll_filter(r.max(1), 18, np.max)
    trend = roll_filter(env, 14, np.mean)
    r += (target - trend[:, None]) * np.clip((r - bead - 3) / (target - bead - 15), 0, 1)
    for j, sign in [(0, -1), (-1, 1)]:
        r[:, j] = bead - 3
        z[:, j] = sign * (half - 2)
    # The sidewall near the bead is smooth even at the old hose junction.
    t = np.clip((r - bead) / 23, 0, 1)
    z = (1 - t) * np.sign(z) * (half + np.clip((r - bead) * 0.62, -2, 12)) + t * z
    points = np.stack([r * cos[:, None], r * sin[:, None], z], axis=-1)
    a = np.roll(points, -1, 0) - np.roll(points, 1, 0)
    normal = np.cross(a, np.gradient(points, axis=1))
    normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 0.00001)

    def seam(a):
        return np.concatenate((a, a[:1])).reshape(-1, 3)

    vertices = (seam(points) * 0.001).astype("<f4")
    uv = np.stack(np.meshgrid(np.arange(n + 1) / n, np.linspace(0.02, 0.98, m), indexing="ij"), axis=-1)
    attrs = {
        "POSITION": packer.attribute(
            vertices, "VEC3", 5126, min=vertices.min(0).tolist(), max=vertices.max(0).tolist()
        ),
        "NORMAL": packer.attribute(
            np.rint(seam(normal) * 127).astype("i1"), "VEC3", 5120, normalized=True
        ),
        "TEXCOORD_0": packer.attribute(
            np.rint(uv.reshape(-1, 2) * 65535).astype("<u2"), "VEC2", 5123, normalized=True
        ),
    }
    ids = np.arange(n * m).reshape(n, m)[:, :-1].reshape(-1, 1)
    faces = ids + [0, m, m + 1, 0, m + 1, 1]
    packer.add_mesh(
        side + "Tyre",
        attrs,
        [(material, faces)],
        len(vertices),
        translation=[center[0] * 0.001, center[1] * 0.001 - 0.55, 0],
    )
    print(side, "missing rays", np.isnan(raw).sum(), "radii", r.max(1).min(), r.max())
