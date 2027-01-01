"""Front suspension builder for Pink Thunder 23 V3 (scan mm).

Exports build_fork(scan, parts, packer, cfg) called after splits & trimming,
before packing scan meshes. Cleans static fork/seal/hose fragments from Frame
between t_guard and t_seal, trims inner-tube slivers from Slider while keeping
pink guard UVs/textures, and packs Slider, LeftStanchion, RightStanchion,
FrontGuardCuff, and ForkSeals.
"""

import bike_wheels as wheels
import numpy as np
from mathutils import Vector

FRONT = (-654.0, 303.2)
FORK_SLOPE = 0.490
TRAVEL_MIN = -25.0
TRAVEL_MAX = 64.0
STEER_LIMIT = 0.27
CHROME = wheels.mat("Fork stanchion chrome", (0.82, 0.84, 0.87), 0.96, 0.14)


def _fork_frame(slope):
    norm = float(np.hypot(1.0, slope))
    ax = np.array([slope, 1.0], dtype=float) / norm
    nx = np.array([1.0, -slope], dtype=float) / norm
    denom = 1.0 + slope * slope
    y_seal = (577.0 - slope * (-470.52 - 600.0 * slope + 487.7)) / denom
    x_seal = -470.52 + slope * (y_seal - 600.0)
    p_seal = np.array([x_seal, y_seal], dtype=float)
    s_guard = ((525.0 - y_seal) + slope * (-507.3 - x_seal)) / norm
    return ax, nx, p_seal, float(s_guard)


def _coords(xy, p_seal, ax, nx):
    d = xy - p_seal
    return d @ nx, d @ ax  # (u, s) in mm; u<0 front, s>0 above t_seal


def _to_mm(u, s, z, p_seal, ax, nx):
    xy = p_seal + u * nx + s * ax
    return Vector((float(xy[0]), float(xy[1]), float(z)))


def _fit_leg(u, s, z, steer_mask, side_sign):
    z_lo, z_hi = (52.0, 128.0) if side_sign > 0 else (-128.0, -52.0)
    sel = steer_mask & (s >= 18.0) & (s <= 68.0) & (np.abs(u) < 42.0) & (z > z_lo) & (z < z_hi)
    if np.count_nonzero(sel) < 40:
        return 0.0, side_sign * 90.9, 25.5, 19.0
    us, zs = u[sel], z[sel]
    u_c = float(np.clip(0.5 * (np.percentile(us, 10) + np.percentile(us, 90)), -5.0, 5.0))
    zc_lo, zc_hi = (86.0, 96.0) if side_sign > 0 else (-96.0, -86.0)
    z_c = float(np.clip(0.5 * (np.percentile(zs, 10) + np.percentile(zs, 90)), zc_lo, zc_hi))
    rad = np.hypot(us - u_c, zs - z_c)
    rad = rad[(rad >= 18.0) & (rad <= 34.0)]
    if len(rad) < 20:
        return u_c, z_c, 25.5, 19.0
    r_out = float(np.clip(np.percentile(rad, 65), 23.0, 30.0))
    r_in = float(np.clip(min(19.0, r_out - 3.5), 17.0, 19.0))
    return u_c, z_c, r_out, r_in


def _clean_frame(parts, y, z, u, s, s_guard):
    width = np.abs(z)
    in_gap = (s >= s_guard - 4.0) & (s < 6.0) & (y < 612.0)
    legs = in_gap & (np.abs(u) < 44.0) & (width > 48.0) & (width < 126.0)
    left_hose = in_gap & (z > 50.0) & (z < 124.0) & (u > -88.0) & (u < -30.0)
    right_lip = in_gap & (z < -48.0) & (z > -126.0) & (u > -54.0) & (u < -30.0)
    drop = legs | left_hose | right_lip
    removed = int(np.count_nonzero(parts["Frame"] & drop))
    parts["Frame"] &= ~drop
    near_leg = (np.abs(u) < 53) & (width > 46) & (width < 141) & (s > s_guard - 14) & (s < 90)
    parts["Steering"] |= parts["Frame"] & near_leg & (s >= 0)
    parts["Frame"] &= ~near_leg
    return removed


def _guards(scan, parts, packer, legs, p_seal, ax, nx):
    """Reproject the two original fork graphics onto continuous, radiused guards."""
    import tempfile
    from pathlib import Path

    import bpy
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform
    from pink_tyres import image_texture

    data = packer.g
    img = data["images"][0]
    view = data["bufferViews"][img["bufferView"]]
    start = view.get("byteOffset", 0)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pink.webp"
        path.write_bytes(packer.data[start : start + view["byteLength"]])
        original = bpy.data.images.load(str(path))
        original.colorspace_settings.name = "Non-Color"
        width, height = original.size
        pixels = np.empty(width * height * 4, "f")
        original.pixels.foreach_get(pixels)
        tex = np.flipud(pixels.reshape(height, width, 4))[:, :, :3]
        bpy.data.images.remove(original)
    src = scan.faces[parts["Slider"]]
    used, idx = np.unique(src, return_inverse=True)
    idx = idx.reshape(-1, 3)
    verts = [Vector(v) for v in scan.points[used]]
    tree = BVHTree.FromPolygons(verts, idx.tolist(), all_triangles=True)
    fmt = data["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["extensions"][
        "KHR_texture_transform"
    ]
    uv = scan.uv[used] / 65535 * np.array(fmt["scale"]) + fmt["offset"]
    uv = [Vector((a, b, 0)) for a, b in uv]

    def frame(leg, angle, s):
        u, z = leg[:2]
        pt = _to_mm(u, s, z, p_seal, ax, nx)
        d = Vector((-np.cos(angle) * nx[0], -np.cos(angle) * nx[1], np.sign(z) * np.sin(angle)))
        return pt, d

    w, h = 128, 256
    atlas = np.full((h, 2 * w, 3), [29, 20, 33], dtype="u1")
    shell = wheels.Batch()
    coords = []
    n = 50
    for side, leg in enumerate(legs):
        for i, angle in enumerate(np.linspace(-0.68, 1.52, w)):
            for j, s in enumerate(np.linspace(-235, -65, h)):
                pt, d = frame(leg, angle, s)
                hit, _, f, _ = tree.ray_cast(pt + 48 * d, -d, 23)
                if f is not None:
                    a, b, c = idx[f]
                    u, v, _ = barycentric_transform(
                        hit, verts[a], verts[b], verts[c], uv[a], uv[b], uv[c]
                    )
                    atlas[j, i + side * w] = np.rint(
                        255 * tex[int(v * height) % height, int(u * width) % width]
                    )
        # Wrapped shell with a return on each end and a rolled upper lip.
        profile = [
            (-244, 30),
            (-233, 31),
            (-170, 35),
            (-96, 37),
            (-66, 38),
            (-64, 37),
            (-64, 35),
            (-66, 34),
            (-96, 34),
            (-170, 32),
            (-233, 28),
            (-244, 27),
        ]
        base = len(shell.vertices)
        for t, r in profile:
            for j, angle in enumerate(np.linspace(-0.68, 1.52, n + 1)):
                taper = max(0, abs(j / n - 0.5) - 0.36) / 0.14
                s = t - 13 * taper**2 * max(0, (t + 96) / 32)
                pt, d = frame(leg, angle, s)
                shell.vertices.append(pt + r * d)
                coords.append(((side + 0.02 + 0.96 * j / n) * 0.5, np.clip((s + 235) / 170, 0.01, 0.99)))
        for k in range(len(profile)):
            a = base + k * (n + 1)
            b = base + ((k + 1) % len(profile)) * (n + 1)
            for j in range(n):
                face = (a + j, a + j + 1, b + j + 1, b + j)
                shell.face(face[::-1] if side else face, wheels.pinkGuard, True)
        # Close the two longitudinal edges.
        for j in (0, n):
            for k in range(5):
                a = base + k * (n + 1) + j
                b = base + (len(profile) - 1 - k) * (n + 1) + j
                face = (a, a + n + 1, b - n - 1, b)
                shell.face(face[::-1] if bool(side) ^ (j == n) else face, wheels.pinkGuard)
    mesh, _ = shell.make("Slider")
    material = packer.material_id("Pink Thunder guards", (1, 1, 1), 0.04, 0.36)
    data["materials"][material]["pbrMetallicRoughness"]["baseColorTexture"] = image_texture(
        packer, "Stock fork graphics", atlas
    )
    # Consistent outward normals on both mirrored shells.
    import bmesh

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


def _build_guard_cuff(cfg, left_leg, front, p_seal, ax, nx):
    u_l, z_l, _r_out, r_in = left_leg
    p0_cfg = np.array(cfg.guard_cuff_p0[:2], dtype=float) + np.array(front, dtype=float)
    s0 = float((p0_cfg - p_seal) @ ax)
    off = Vector((front[0], front[1], 0.0))
    p0_w = _to_mm(u_l, s0, z_l, p_seal, ax, nx) - off
    p1_w = _to_mm(u_l, s0 + 42.0, z_l, p_seal, ax, nx) - off
    r_bore = max(19.6, r_in + 0.6)
    profile = [
        (max(r_bore + 1.0, 27.6), 0.0),
        (29.0, 1.0),
        (29.3, 4.0),
        (29.3, 40.0),
        (28.6, 42.0),
        (r_bore, 42.0),
        (r_bore, 0.0),
    ]
    b = wheels.Batch()
    b.sweep(p0_w, p1_w, profile, wheels.black, 64)
    b.sweep(p0_w, p1_w, [(28, 30), (29.9, 30), (29.9, 34), (28, 34)], wheels.pink, 64)
    if cfg.guard_cuff_z_min < z_l - r_bore - 0.2:
        for vert in b.vertices:
            vert.z = max(vert.z, cfg.guard_cuff_z_min)
    # The flexible line feeds through a sleeve. The two spans overlap at full droop.
    start = Vector(cfg.front_hose_pts[-1])
    elbow = _to_mm(-67, -216, 79, p_seal, ax, nx) - off
    sleeve = _to_mm(-67, -184, 75, p_seal, ax, nx) - off
    tip = _to_mm(-67, -88, 75, p_seal, ax, nx) - off
    last = start
    for t in np.linspace(0, 1, 21)[1:]:
        curve = start * (1 - t) ** 2 + elbow * (2 * t * (1 - t)) + sleeve * t * t
        b.rod(last, curve, 3.8, wheels.rubber, 14)
        last = curve
    # Two short bosses hold the brake line on the forward face of the guard.
    for pos in [-165, -111]:
        clip = _to_mm(-67, pos, 75, p_seal, ax, nx) - off
        tab = _to_mm(-24, pos, 80, p_seal, ax, nx) - off
        b.rod(clip + (tab - clip).normalized() * 5.3, tab, 3.3, wheels.black, 12)
        vec = Vector((ax[0], ax[1], 0)) * 3.5
        b.rod(clip - vec, clip + vec, 6.15, wheels.black, 20, 0.35, 4.8)
    b.rod(sleeve, tip, 5, wheels.rubber, 20, 0, 4.0)
    b.rod(tip, tip + Vector((ax[0], ax[1], 0)) * 6, 5.5, wheels.polish, 20, 0.5, 4.0)
    return b.make("FrontGuardCuff")


def _build_seals(legs, p_seal, ax, nx):
    b = wheels.Batch()
    for u_c, z_c, r_out, r_in in legs:
        p0 = _to_mm(u_c, -16.0, z_c, p_seal, ax, nx)
        p1 = _to_mm(u_c, 10.0, z_c, p_seal, ax, nx)
        r_lip = r_in + 0.35
        r_body = min(27.2, max(r_out + 0.2, r_in + 6.5))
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
        b.sweep(g0, g1, [(r_g, 0.0), (r_g + 1.0, 0.4), (r_g + 1.0, 1.6), (r_g, 2.0)], wheels.polish, 48)
        b.sweep(
            p0,
            p1,
            [
                (r_in + 0.6, 23),
                (26, 23),
                (28.5, 26),
                (28.5, 42),
                (28, 43),
                (26, 43),
                (24, 39),
                (r_in + 0.6, 39),
            ],
            wheels.alloy,
            56,
        )
        b.sweep(p0, p1, [(27.9, 29), (28.9, 29), (28.9, 31), (27.9, 31)], wheels.black, 56)
    b.rod(
        _to_mm(-67, -115, 75, p_seal, ax, nx),
        _to_mm(-67, -17, 75, p_seal, ax, nx),
        3.15,
        wheels.rubber,
        16,
    )
    b.rod(
        _to_mm(-67, -17, 75, p_seal, ax, nx),
        _to_mm(-67, 33, 69, p_seal, ax, nx),
        3.15,
        wheels.rubber,
        16,
    )
    return b.make("ForkSeals")


def build_fork(scan, parts, packer, cfg=None):
    cfg = cfg or wheels.WheelSpec()
    front = tuple(getattr(cfg, "front", FRONT))
    slope = float(getattr(cfg, "fork_slope", FORK_SLOPE))
    ax, nx, p_seal, s_guard = _fork_frame(slope)
    x, y, z = scan.points[scan.faces].mean(1).T
    u, s = _coords(np.column_stack((x, y)), p_seal, ax, nx)

    frame_removed = _clean_frame(parts, y, z, u, s, s_guard)
    left_leg = _fit_leg(u, s, z, parts["Steering"], 1.0)
    right_leg = _fit_leg(u, s, z, parts["Steering"], -1.0)
    legs = (left_leg, right_leg)

    # Replace the fused end of the outer legs and any remnants of the old guide.
    strip = (s < 21) & (s > -125) & (abs(z) > 25) & (abs(z) < 146) & (u > -88) & (u < 50)
    parts["Steering"] &= ~strip
    parts["Frame"] &= ~strip
    _guards(scan, parts, packer, legs, p_seal, ax, nx)
    world_center = [0.0, -0.55, 0.0]
    wheel_center = [front[0] * 0.001, front[1] * 0.001 - 0.55, 0.0]
    # s=-276 sits inside FrontAxle lug socket; s=+36 keeps 11 mm inside at full extension.
    s_bot, s_top = -276.0, 36.0
    for name, (u_c, z_c, _r_out, r_in) in (("LeftStanchion", left_leg), ("RightStanchion", right_leg)):
        packer.hardware(
            *_build_stanchion(name, u_c, z_c, r_in, s_bot, s_top, p_seal, ax, nx), world_center
        )
    packer.hardware(*_build_guard_cuff(cfg, left_leg, front, p_seal, ax, nx), wheel_center)
    packer.hardware(*_build_seals(legs, p_seal, ax, nx), world_center)

    return {
        "frame_removed": frame_removed,
        "left": left_leg,
        "right": right_leg,
        "s_guard": s_guard,
        "s_bot": s_bot,
        "s_top": s_top,
        "travel": (TRAVEL_MIN, TRAVEL_MAX),
        "steer_limit": STEER_LIMIT,
        "axis": (float(ax[0]), float(ax[1]), 0.0),
        "extra_meshes": ("ForkSeals",),
    }
