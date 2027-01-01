"""Reusable scan-preserving tyre resampler for fleet V3 bikes (scan mm).

Reuses the exact ray-cast resampling and rubber PBR grain/normal map helpers
from pink_tyres.py while letting each bike supply its own bead radius, target
outer radius, half-width, and optional defect-sector mirror mask.
"""

import math

import numpy as np
from mathutils.bvhtree import BVHTree
from pink_tyres import image_texture, roll_filter, rubber

__all__ = ["image_texture", "rubber", "resample_tyre"]


def resample_tyre(
    packer,
    side,
    center,
    material,
    bead,
    target,
    half,
    ray_max=76.0,
    z_clip=64.0,
    defect_fn=None,
    n=792,
    m=81,
    d_clip=14.0,
    sidewall_blend=23.0,
):
    """Cast rays from inside the tyre toward its outer skin in scan mm.

    Preserves each bike's original tread knobs and profile, fixes optional
    contact-patch/hose defect zones by mirroring from the clear side, locks
    the bead to the rolled rim seat, and levels low-frequency runout.
    """
    scan = packer.scan
    v = scan.points - [*center, 0]
    x, y, z = v.T
    rr = np.hypot(x, y)
    faces = scan.faces[
        ((rr > bead - 9) & (rr < target + 18) & (np.abs(z) < z_clip))[scan.faces].all(1)
    ]
    used, f = np.unique(faces, return_inverse=True)
    tree = BVHTree.FromPolygons(v[used].tolist(), f.reshape(-1, 3).tolist(), all_triangles=True)

    alpha = np.arange(n) * math.tau / n
    beta = np.linspace(-1.95, 1.95, m)
    cos, sin = np.cos(alpha), np.sin(alpha)
    c, s = np.cos(beta), np.sin(beta)
    mid = bead + 14.0
    raw = np.zeros((n, m))
    for i, (cx, cy) in enumerate(zip(cos, sin)):
        start = (mid * cx, mid * cy, 0.0)
        for j, (u, w) in enumerate(zip(c, s)):
            raw[i, j] = tree.ray_cast(start, (cx * u, cy * u, w), ray_max)[3] or np.nan

    deg = np.degrees(alpha)[:, None]
    if defect_fn is not None:
        defect = defect_fn(deg, beta)
        raw = np.where(defect, raw[:, ::-1], raw)

    # Suppress isolated stationary-part spikes (chain/hose/swingarm bleed) by
    # replacing hits significantly farther than the clean median profile with
    # their mirrored sample when available, else clamping to median +/- d_clip.
    median = np.nanmedian(raw, axis=0)
    mirror = raw[:, ::-1]
    spike = np.isfinite(raw) & (raw > median + 9.0) & (np.abs(beta)[None, :] > 0.25)
    raw_clean = np.where(spike & np.isfinite(mirror) & (mirror <= median + 7.0), mirror, raw)
    d = np.where(np.isfinite(raw_clean), raw_clean, median)
    d = np.clip(d, median - d_clip, median + d_clip)

    r = mid + d * c
    z = d * s

    # Fit a low-frequency circular datum to adjacent lug tops so knob gaps stay
    # sharp while out-of-round contact flats are leveled onto target radius.
    env = roll_filter(r.max(1), 18, np.max)
    trend = roll_filter(env, 14, np.mean)
    scale_zone = np.clip((r - bead - 3.0) / max(1.0, target - bead - 15.0), 0.0, 1.0)
    r += (target - trend[:, None]) * scale_zone

    for j, sign in [(0, -1), (-1, 1)]:
        r[:, j] = bead - 3.0
        z[:, j] = sign * (half - 2.0)

    # Smooth the lower sidewall near the bead so old hose/caliper junctions vanish.
    t = np.clip((r - bead) / sidewall_blend, 0.0, 1.0)
    z = (1.0 - t) * np.sign(z) * (half + np.clip((r - bead) * 0.62, -2.0, 12.0)) + t * z

    points = np.stack([r * cos[:, None], r * sin[:, None], z], axis=-1)
    a = np.roll(points, -1, 0) - np.roll(points, 1, 0)
    normal = np.cross(a, np.gradient(points, axis=1))
    normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-5)

    def seam(arr):
        return np.concatenate((arr, arr[:1])).reshape(-1, 3)

    vertices = (seam(points) * 0.001).astype("<f4")
    uv = np.stack(
        np.meshgrid(np.arange(n + 1) / n, np.linspace(0.02, 0.98, m), indexing="ij"), axis=-1
    )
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
    runout = float(r.max(1).max() - r.max(1).min())
    print(
        f"  {side}Tyre: missing={int(np.isnan(raw).sum())} spikes={int(spike.sum())} "
        f"radii=[{r.max(1).min():.2f}, {r.max():.2f}] runout={runout:.2f}mm target={target:.1f}"
    )
