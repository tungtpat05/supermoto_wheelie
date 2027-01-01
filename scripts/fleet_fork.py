"""Parameterized V3 USD front suspension builder for fleet bikes (scan mm).

Generalizes pink_fork.py: cleans static fork/seal fragments from Frame, fits
left/right leg centers around per-bike measured defaults, reprojects each bike's
own original fork-guard graphics onto continuous radiused Slider shells, and
builds chrome LeftStanchion/RightStanchion, PBR ForkSeals, and FrontGuardCuff
using the bike's own FleetPalette (zero pink colors on non-Pink bikes).
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

import bike_wheels as wheels
import bmesh
import bpy
import fleet_hardware as fh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
from pink_tyres import image_texture

CHROME = wheels.mat("Fork stanchion chrome", (0.82, 0.84, 0.87), 0.96, 0.14)
TRAVEL_MIN = -25.0
TRAVEL_MAX = 64.0
STEER_LIMIT = 0.27


@dataclass(frozen=True)
class ForkSpec:
    """Per-bike USD fork coordinates (scan mm, axis anchored at seal center)."""

    front: tuple
    fork_slope: float
    u_seal: float  # perpendicular offset from front axle to fork-leg centerline
    s_seal: float  # along-axis distance from front axle to bottom of dust seal
    s_guard: float = -52.0  # top of fork guard relative to seal (negative)
    z_left: float = 84.0
    z_right: float = -84.0
    u_left: float = 0.0
    u_right: float = 0.0
    r_out: float = 25.0
    r_in: float = 19.0
    s_bot: float = -270.0
    s_top: float = 40.0
    guard_s_lo: float = -235.0
    guard_s_hi: float = -65.0
    cuff_s0: float = -265.0  # start of cuff collar relative to seal
    cuff_z_min: float = 66.0
    hose_u_rel: float = -62.0  # front brake hose offset in front of left leg center
    hollow_bore: bool = False  # clear solid scan interior inside outer fork tube bore
    strip_upper_s_top: float = 21.0  # upper scan-strip limit along fork axis (mm from seal)
    strip_upper_u_max: float = 50.0  # upper scan-strip limit behind leg centerline
    strip_frame_upper: bool = False  # also remove bent upper tubes/scraps from Frame
    upper_tube_mat: tuple = None  # rebuild straight coaxial USD outer tubes when set
    upper_tube_s_bot: float = 26.0
    upper_tube_s_top: float = 340.0
    upper_tube_r_out: float = 25.5
    seal_ring_mat: tuple = None  # optional anodized ring finish between seal and upper tube
    solid_guard_mat: tuple = None  # optional solid PBR finish for straight lower guards


def _fork_frame(spec: ForkSpec):
    norm = float(np.hypot(1.0, spec.fork_slope))
    ax = np.array([spec.fork_slope, 1.0], dtype=float) / norm
    nx = np.array([1.0, -spec.fork_slope], dtype=float) / norm
    p_seal = np.array(spec.front, dtype=float) + spec.u_seal * nx + spec.s_seal * ax
    return ax, nx, p_seal, float(spec.s_guard)


def _coords(xy, p_seal, ax, nx):
    d = xy - p_seal
    return d @ nx, d @ ax


def _to_mm(u, s, z, p_seal, ax, nx):
    xy = p_seal + u * nx + s * ax
    return Vector((float(xy[0]), float(xy[1]), float(z)))


def _clean_frame(parts, y, z, u, s, s_guard):
    width = np.abs(z)
    y_ceil = float(y[s < 6.0].max()) + 1.0 if np.any(s < 6.0) else 612.0
    in_gap = (s >= s_guard - 4.0) & (s < 6.0) & (y < min(650.0, y_ceil))
    legs = in_gap & (np.abs(u) < 46.0) & (width > 42.0) & (width < 130.0)
    left_hose = in_gap & (z > 44.0) & (z < 126.0) & (u > -90.0) & (u < -28.0)
    right_lip = in_gap & (z < -42.0) & (z > -128.0) & (u > -56.0) & (u < -28.0)
    drop = legs | left_hose | right_lip
    removed = int(np.count_nonzero(parts["Frame"] & drop))
    parts["Frame"] &= ~drop
    near_leg = (np.abs(u) < 53.0) & (width > 42.0) & (width < 141.0) & (s > s_guard - 14.0) & (s < 90.0)
    parts["Steering"] |= parts["Frame"] & near_leg & (s >= 0.0)
    parts["Frame"] &= ~near_leg
    return removed


def _guards(scan, parts, packer, legs, p_seal, ax, nx, spec: ForkSpec, palette: fh.FleetPalette):
    """Reproject the bike's own scan fork-guard graphics onto continuous radiused shells."""
    data = packer.g
    img = data["images"][0]
    view = data["bufferViews"][img["bufferView"]]
    start = view.get("byteOffset", 0)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "src.webp"
        path.write_bytes(packer.data[start : start + view["byteLength"]])
        original = bpy.data.images.load(str(path))
        original.colorspace_settings.name = "Non-Color"
        width, height = original.size
        pixels = np.empty(width * height * 4, "f")
        original.pixels.foreach_get(pixels)
        tex = np.flipud(pixels.reshape(height, width, 4))[:, :, :3]
        bpy.data.images.remove(original)

    src = scan.faces[parts["Slider"]]
    tree = None
    verts = None
    idx = None
    uv = None
    if len(src) > 0:
        used, idx = np.unique(src, return_inverse=True)
        idx = idx.reshape(-1, 3)
        verts = [Vector(v) for v in scan.points[used]]
        tree = BVHTree.FromPolygons(verts, idx.tolist(), all_triangles=True)
        fmt = (
            data["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]
            .get("extensions", {})
            .get("KHR_texture_transform", {"offset": [0.0, 0.0], "scale": [1.0, 1.0]})
        )
        uv_arr = scan.uv[used] / 65535.0 * np.array(fmt["scale"]) + np.array(fmt["offset"])
        uv = [Vector((a, b, 0.0)) for a, b in uv_arr]

    def frame(leg, angle, s):
        u_l, z_l = leg[:2]
        pt = _to_mm(u_l, s, z_l, p_seal, ax, nx)
        d = Vector((-np.cos(angle) * nx[0], -np.cos(angle) * nx[1], np.sign(z_l) * np.sin(angle)))
        return pt, d

    s_lo, s_hi = spec.guard_s_lo, spec.guard_s_hi
    s_span = max(20.0, s_hi - s_lo)
    r_g = max(28.0, spec.r_in + 12.0)

    def _to_srgb_u8(rgb):
        return tuple(
            int(round(255.0 * (12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055)))
            for c in rgb
        )

    use_solid_guard = spec.solid_guard_mat is not None
    w, h = 128, 256
    fill_rgb = _to_srgb_u8(spec.solid_guard_mat[1]) if use_solid_guard else palette.guard_fallback_rgb
    atlas = np.full((h, 2 * w, 3), fill_rgb, dtype="u1") if not use_solid_guard else np.full((4, 8, 3), fill_rgb, dtype="u1")
    shell = wheels.Batch()
    coords = []
    n = 50
    for side, leg in enumerate(legs):
        if tree is not None and not use_solid_guard:
            for i, angle in enumerate(np.linspace(-0.68, 1.52, w)):
                for j, s in enumerate(np.linspace(s_lo, s_hi, h)):
                    pt, d = frame(leg, angle, s)
                    hit, _, f, _ = tree.ray_cast(pt + 52.0 * d, -d, 28.0)
                    if f is not None:
                        a, b, c = idx[f]
                        bu, bv, _ = barycentric_transform(
                            hit, verts[a], verts[b], verts[c], uv[a], uv[b], uv[c]
                        )
                        atlas[j, i + side * w] = np.rint(
                            255.0 * tex[int(bv * height) % height, int(bu * width) % width]
                        )
        # Wrapped shell scaled to guard_s_lo..guard_s_hi and tube radius.
        t_vals = [
            (s_lo - 9.0, r_g - 1.0),
            (s_lo + 2.0, r_g),
            (s_lo + 0.38 * s_span, r_g + 4.0),
            (s_hi - 31.0, r_g + 6.0),
            (s_hi - 1.0, r_g + 7.0),
            (s_hi + 1.0, r_g + 6.0),
            (s_hi + 1.0, r_g + 4.0),
            (s_hi - 1.0, r_g + 3.0),
            (s_hi - 31.0, r_g + 3.0),
            (s_lo + 0.38 * s_span, r_g + 1.0),
            (s_lo + 2.0, r_g - 3.0),
            (s_lo - 9.0, r_g - 4.0),
        ]
        base = len(shell.vertices)
        for t, r in t_vals:
            for j, angle in enumerate(np.linspace(-0.68, 1.52, n + 1)):
                taper = max(0.0, abs(j / n - 0.5) - 0.36) / 0.14
                s = t - 13.0 * taper**2 * max(0.0, (t - (s_hi - 31.0)) / 32.0)
                pt, d = frame(leg, angle, s)
                shell.vertices.append(pt + r * d)
                coords.append(
                    (
                        (side + 0.02 + 0.96 * j / n) * 0.5,
                        np.clip((s - s_lo) / s_span, 0.01, 0.99),
                    )
                )
        for k in range(len(t_vals)):
            a = base + k * (n + 1)
            b = base + ((k + 1) % len(t_vals)) * (n + 1)
            for j in range(n):
                face = (a + j, a + j + 1, b + j + 1, b + j)
                shell.face(face[::-1] if side else face, wheels.ivory, True)
        for j in (0, n):
            for k in range(5):
                a = base + k * (n + 1) + j
                b = base + (len(t_vals) - 1 - k) * (n + 1) + j
                face = (a, a + n + 1, b - n - 1, b)
                shell.face(face[::-1] if bool(side) ^ (j == n) else face, wheels.ivory)

    mesh, _ = shell.make("Slider")
    # Relieve inner left guard face around the front rotor so Slider never grazes FrontTrack.
    disc_z_min = float(getattr(spec, "cuff_z_min", 66.0)) - 1.0
    fx, fy = spec.front
    for v in mesh.vertices:
        mx, my, mz = v.co.x * 1000.0, v.co.y * 1000.0, v.co.z * 1000.0
        if mz > 0.0 and mz < disc_z_min and np.hypot(mx - fx, my - fy) < 126.0:
            v.co.z = disc_z_min * 0.001
    mesh.update()
    guard_metal = spec.solid_guard_mat[2] if use_solid_guard else 0.04
    guard_rough = spec.solid_guard_mat[3] if use_solid_guard else 0.36
    material = packer.material_id(f"{palette.name} guards", (1, 1, 1), guard_metal, guard_rough)
    data["materials"][material]["pbrMetallicRoughness"]["baseColorTexture"] = image_texture(
        packer, f"{palette.name} fork graphics", atlas
    )
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    vertices = np.array([v.co[:] for v in mesh.vertices], dtype="<f4")
    attrs = {
        "POSITION": packer.attribute(
            vertices, "VEC3", 5126, min=vertices.min(0).tolist(), max=vertices.max(0).tolist()
        ),
        "NORMAL": packer.attribute(
            np.rint(np.array([v.normal[:] for v in mesh.vertices]) * 127).astype("i1"),
            "VEC3",
            5120,
            normalized=True,
        ),
        "TEXCOORD_0": packer.attribute(
            np.rint(np.array(coords) * 65535).astype("<u2"), "VEC2", 5123, normalized=True
        ),
    }
    faces = np.array([f.vertices[:] for f in mesh.loop_triangles])
    packer.add_mesh("Slider", attrs, [(material, faces)], len(vertices), translation=[0, -0.55, 0])


def _build_stanchion(name, u_c, z_c, r_in, s_bot, s_top, p_seal, ax, nx):
    p0 = _to_mm(u_c, s_bot, z_c, p_seal, ax, nx)
    p1 = _to_mm(u_c, s_top, z_c, p_seal, ax, nx)
    length = (p1 - p0).length
    r_bore = max(12.0, r_in - 3.5)
    profile = [
        (r_in - 0.8, 0.0),
        (r_in, 0.8),
        (r_in, length - 0.8),
        (r_in - 0.8, length),
        (r_bore, length),
        (r_bore, 0.0),
    ]
    b = wheels.Batch()
    b.sweep(p0, p1, profile, CHROME, 40)
    return b.make(name)


def _build_guard_cuff(cfg, left_leg, spec: ForkSpec, palette: fh.FleetPalette, p_seal, ax, nx):
    u_l, z_l, _r_out, r_in = left_leg
    off = Vector((spec.front[0], spec.front[1], 0.0))
    p0_w = _to_mm(u_l, spec.cuff_s0, z_l, p_seal, ax, nx) - off
    p1_w = _to_mm(u_l, spec.cuff_s0 + 42.0, z_l, p_seal, ax, nx) - off
    r_bore = max(r_in + 0.6, 18.0)
    r_out_c = max(r_bore + 2.5, r_in + 9.8)
    profile = [
        (r_out_c - 1.5, 0.0),
        (r_out_c - 0.3, 1.0),
        (r_out_c, 4.0),
        (r_out_c, 40.0),
        (r_out_c - 0.7, 42.0),
        (r_bore, 42.0),
        (r_bore, 0.0),
    ]
    b = wheels.Batch()
    b.sweep(p0_w, p1_w, profile, wheels.black, 64)
    b.sweep(
        p0_w,
        p1_w,
        [(r_out_c - 1.3, 30.0), (r_out_c + 0.6, 30.0), (r_out_c + 0.6, 34.0), (r_out_c - 1.3, 34.0)],
        palette.cuff_band,
        64,
    )
    # Clip sleeve inner wall so it always clears the front rotor face.
    for vert in b.vertices:
        if vert.z < spec.cuff_z_min:
            vert.z = spec.cuff_z_min

    hose_u = u_l + spec.hose_u_rel
    hose_z = z_l - 13.0
    start = Vector(cfg.front_hose_pts[-1])
    s_sleeve = min(-186.0, spec.guard_s_lo + 40.0)
    s_elbow = s_sleeve - 20.0
    s_tip = -88.0
    elbow = _to_mm(hose_u, s_elbow, hose_z + 3.0, p_seal, ax, nx) - off
    sleeve = _to_mm(hose_u, s_sleeve, hose_z, p_seal, ax, nx) - off
    tip = _to_mm(hose_u, s_tip, hose_z, p_seal, ax, nx) - off
    last = start
    for t in np.linspace(0.0, 1.0, 21)[1:]:
        curve = start * (1.0 - t) ** 2 + elbow * (2.0 * t * (1.0 - t)) + sleeve * t * t
        b.rod(last, curve, 3.8, wheels.rubber, 14)
        last = curve

    for frac in (0.38, 0.72):
        pos = spec.guard_s_lo + frac * (spec.guard_s_hi - spec.guard_s_lo)
        clip = _to_mm(hose_u, pos, hose_z, p_seal, ax, nx) - off
        tab = _to_mm(u_l - 22.0, pos, hose_z + 4.0, p_seal, ax, nx) - off
        b.rod(clip + (tab - clip).normalized() * 5.3, tab, 3.3, wheels.black, 12)
        vec = Vector((ax[0], ax[1], 0.0)) * 3.5
        b.rod(clip - vec, clip + vec, 6.15, wheels.black, 20, 0.35, 4.8)

    b.rod(sleeve, tip, 5.0, wheels.rubber, 20, 0.0, 4.05)
    b.rod(tip, tip + Vector((ax[0], ax[1], 0.0)) * 6.0, 5.5, fh.SILVER_CNC, 20, 0.5, 4.05)
    return b.make("FrontGuardCuff")


def _build_seals(legs, spec: ForkSpec, palette: fh.FleetPalette, p_seal, ax, nx):
    b = wheels.Batch()
    for u_c, z_c, r_out, r_in in legs:
        p0 = _to_mm(u_c, -16.0, z_c, p_seal, ax, nx)
        p1 = _to_mm(u_c, 10.0, z_c, p_seal, ax, nx)
        r_lip = r_in + 0.35
        r_body = max(r_out + 0.2, r_in + 6.0)
        r_top = r_body + 0.6
        profile = [
            (r_lip, 0.0),
            (r_in + 2.6, 1.2),
            (r_in + 4.4, 5.0),
            (r_body, 10.0),
            (r_body, 16.0),
            (r_top, 16.8),
            (r_top, 25.0),
            (r_top - 0.8, 26.0),
            (r_lip + 0.2, 26.0),
            (r_lip, 25.0),
        ]
        b.sweep(p0, p1, profile, wheels.rubber, 48)
        g0 = _to_mm(u_c, -11.8, z_c, p_seal, ax, nx)
        g1 = _to_mm(u_c, -9.8, z_c, p_seal, ax, nx)
        r_g = r_in + 4.1
        b.sweep(g0, g1, [(r_g, 0.0), (r_g + 1.0, 0.4), (r_g + 1.0, 1.6), (r_g, 2.0)], fh.SILVER_CNC, 48)
        r_col = max(r_top + 1.2, r_out + 2.6)
        collar_mat = spec.seal_ring_mat if spec.seal_ring_mat is not None else palette.seal_collar
        b.sweep(
            p0,
            p1,
            [
                (r_in + 0.6, 23.0),
                (r_col - 2.5, 23.0),
                (r_col, 26.0),
                (r_col, 42.0),
                (r_col - 0.5, 43.0),
                (r_col - 2.5, 43.0),
                (r_col - 4.5, 39.0),
                (r_in + 0.6, 39.0),
            ],
            collar_mat,
            56,
        )
        b.sweep(
            p0,
            p1,
            [(r_col - 0.6, 29.0), (r_col + 0.4, 29.0), (r_col + 0.4, 31.0), (r_col - 0.6, 31.0)],
            wheels.black,
            56,
        )
        if spec.upper_tube_mat is not None:
            s_u0 = float(spec.upper_tube_s_bot)
            s_u1 = float(spec.upper_tube_s_top)
            r_u = float(spec.upper_tube_r_out)
            r_bore = max(r_in + 3.0, r_u - 6.0)
            u_len = s_u1 - s_u0
            t0 = _to_mm(u_c, s_u0, z_c, p_seal, ax, nx)
            t1 = _to_mm(u_c, s_u1, z_c, p_seal, ax, nx)
            # Straight coaxial USD outer tube seated on the orange ring collar up into triple clamp.
            tube_profile = [
                (r_u - 1.2, 0.0),
                (r_u, 2.0),
                (r_u, u_len * 0.72),
                (r_u + 1.2, u_len * 0.78),
                (r_u + 1.2, u_len),
                (r_bore, u_len),
                (r_bore, 0.0),
            ]
            b.sweep(t0, t1, tube_profile, spec.upper_tube_mat, 56)
            # Subtle anodized black retaining ring groove between upper tube and orange ring.
            b.sweep(
                t0,
                t1,
                [(r_u - 0.4, 0.0), (r_u + 0.5, 0.0), (r_u + 0.5, 2.4), (r_u - 0.4, 2.4)],
                wheels.black,
                56,
            )

    u_l, z_l = legs[0][:2]
    hose_u = u_l + spec.hose_u_rel
    hose_z = z_l - 13.0
    b.rod(
        _to_mm(hose_u, -115.0, hose_z, p_seal, ax, nx),
        _to_mm(hose_u, -17.0, hose_z, p_seal, ax, nx),
        2.95,
        wheels.rubber,
        16,
    )
    b.rod(
        _to_mm(hose_u, -17.0, hose_z, p_seal, ax, nx),
        _to_mm(hose_u, 33.0, hose_z - 5.0, p_seal, ax, nx),
        2.95,
        wheels.rubber,
        16,
    )
    return b.make("ForkSeals")


def build_fork(scan, parts, packer, cfg, spec: ForkSpec, palette: fh.FleetPalette):
    ax, nx, p_seal, s_guard = _fork_frame(spec)
    x, y, z = scan.points[scan.faces].mean(1).T
    u, s = _coords(np.column_stack((x, y)), p_seal, ax, nx)

    frame_removed = _clean_frame(parts, y, z, u, s, s_guard)
    left_leg = (spec.u_left, spec.z_left, spec.r_out, spec.r_in)
    right_leg = (spec.u_right, spec.z_right, spec.r_out, spec.r_in)
    legs = (left_leg, right_leg)

    # Remove fused ends of the outer tubes and old hose guide where ForkSeals sit.
    strip_lower = (
        (s < 21.0) & (s > s_guard - 70.0) & (np.abs(z) > 25.0) & (np.abs(z) < 146.0) & (u > -88.0) & (u < 50.0)
    )
    parts["Steering"] &= ~strip_lower
    parts["Frame"] &= ~strip_lower
    if spec.strip_upper_s_top > 21.0:
        strip_upper = (
            (s >= 21.0)
            & (s < spec.strip_upper_s_top)
            & (np.abs(z) > 38.0)
            & (np.abs(z) < 138.0)
            & (u > -88.0)
            & (u < spec.strip_upper_u_max)
        )
        parts["Steering"] &= ~strip_upper
        if spec.strip_frame_upper:
            parts["Frame"] &= ~strip_upper
    if spec.hollow_bore:
        for u_c, z_c, _r_out, r_in in legs:
            bore = (s >= 20.0) & (s < spec.s_top + 68.0) & (np.hypot(u - u_c, z - z_c) < r_in + 1.5)
            parts["Steering"] &= ~bore
            parts["Frame"] &= ~bore

    _guards(scan, parts, packer, legs, p_seal, ax, nx, spec, palette)
    world_center = [0.0, -0.55, 0.0]
    wheel_center = [spec.front[0] * 0.001, spec.front[1] * 0.001 - 0.55, 0.0]

    for name, (u_c, z_c, _r_out, r_in) in (("LeftStanchion", left_leg), ("RightStanchion", right_leg)):
        packer.hardware(
            *_build_stanchion(name, u_c, z_c, r_in, spec.s_bot, spec.s_top, p_seal, ax, nx), world_center
        )
    packer.hardware(*_build_guard_cuff(cfg, left_leg, spec, palette, p_seal, ax, nx), wheel_center)
    packer.hardware(*_build_seals(legs, spec, palette, p_seal, ax, nx), world_center)

    return {
        "frame_removed": frame_removed,
        "left": left_leg,
        "right": right_leg,
        "s_guard": s_guard,
        "s_bot": spec.s_bot,
        "s_top": spec.s_top,
        "travel": (TRAVEL_MIN, TRAVEL_MAX),
        "steer_limit": STEER_LIMIT,
        "axis": (float(ax[0]), float(ax[1]), 0.0),
    }
