"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-noname1.py
Requires Node and the project dependencies for the editable chain.
De-lean, un-steer, level, and split Noname 1 (Rally Blue/White/Orange 4T) in millimetres,
preserve quantized attributes and WebP maps, and attach shared V2 CNC running gear.
"""

from pathlib import Path
import os
import sys
import tempfile
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(root / "scripts"))
import bike_wheels as wheels
from rig_common import GlbScan, RigPacker, assembly

assets = root / "src/assets/glbmodel"
scan = GlbScan(assets / "bike/noname_1.glb")


def align_unsteer_level(sc):
    pts = sc.points.copy()
    # 1. Align leaned chassis plane onto z = 0 using fitted Rear/Frame/Subframe symmetry plane
    ez0 = np.array([-0.002682, -0.063797, 0.997959])
    ez0 /= np.linalg.norm(ez0)
    ex0 = np.array([1.0, 0.0, 0.0])
    ex0 -= (ex0 @ ez0) * ez0
    ex0 /= np.linalg.norm(ex0)
    R0 = np.vstack([ex0, np.cross(ez0, ex0), ez0])
    dn = np.array([-0.006465, -0.000398, 1.0])
    dn /= np.linalg.norm(dn)
    ez = R0.T @ dn
    ez /= np.linalg.norm(ez)
    ex = np.array([1.0, 0.0, 0.0])
    ex -= (ex @ ez) * ez
    ex /= np.linalg.norm(ex)
    R1 = np.vstack([ex, np.cross(ez, ex), ez])

    q1 = pts @ R1.T - np.array([0.0, 0.0, -91.14])
    a = np.radians(-1.0)
    Ry = np.array([[np.cos(a), 0.0, np.sin(a)], [0.0, 1.0, 0.0], [-np.sin(a), 0.0, np.cos(a)]])
    qt = (q1 - [650.0, 0.0, 0.0]) @ Ry.T + [650.0, 0.0, 0.0]
    pf_t = qt[sc.faces].mean(1)
    rr0 = np.hypot(pf_t[:, 0] - 649.6, pf_t[:, 1] - 234.7)
    m_rr = (rr0 > 188) & (rr0 < 215) & (np.abs(pf_t[:, 2]) < 40) & (pf_t[:, 0] > 400)
    cz_rim = (np.quantile(pf_t[m_rr, 2], 0.05) + np.quantile(pf_t[m_rr, 2], 0.95)) / 2
    qt[:, 2] -= cz_rim
    pf_t = qt[sc.faces].mean(1)

    # 2. Separate steered front assembly (excluding frame tank/shrouds and tail antenna)
    qf = pf_t[(pf_t[:, 0] < -350) & (pf_t[:, 1] < 540)]
    _, fv = np.linalg.eigh((qf - qf.mean(0)).T @ (qf - qf.mean(0)) / len(qf))
    fn = fv[:, 0]
    if fn[2] < 0:
        fn = -fn
    th = np.arccos(np.clip(fn[2], -1.0, 1.0))
    s_ax = -fn[1] / fn[0]
    k = np.array([s_ax, 1.0, 0.0])
    k /= np.linalg.norm(k)
    K = np.array([[0.0, -k[2], k[1]], [k[2], 0.0, -k[0]], [-k[1], k[0], 0.0]])

    def rot_k(ang):
        c, sn = np.cos(ang), np.sin(ang)
        return np.eye(3) * c + sn * K + (1.0 - c) * np.outer(k, k)

    C = np.array([-301.4, 800.0, 0.0])
    R20 = rot_k(-th)
    sh20 = C - R20 @ C

    x_t, y_t, z_t = pf_t.T
    front_face = (
        ((x_t < -350) & (y_t < 540))
        | ((x_t < -348) & (y_t >= 540) & (y_t <= 920))
        | ((x_t < -260) & (y_t > 815) & (y_t <= 920) & (np.abs(z_t) < 130))
        | ((x_t < -10) & (y_t > 885))
    )
    vs_f = np.unique(sc.faces[front_face])
    qu = qt.copy()
    p_20 = qt[vs_f] @ R20.T + sh20
    px, py, _ = p_20.T
    # Match rally tower (-6 deg total), fender (-14.5 deg total), and handlebars (-28.3 deg total) seamlessly
    w_fend = np.clip((-425 - px) / 45, 0, 1) * np.clip((760 - py) / 35, 0, 1) * np.clip((py - 560) / 40, 0, 1)
    w_hl = np.clip((-395 - px) / 45, 0, 1) * np.clip((py - 765) / 30, 0, 1) * np.clip((925 - py) / 25, 0, 1)
    w_bar = np.clip((py - 920) / 35, 0, 1)
    ang_adj = w_fend * np.radians(5.5) + w_hl * np.radians(14.0)
    ca, sa = np.cos(ang_adj)[:, None], np.sin(ang_adj)[:, None]
    vc = p_20 - C
    p_20 = C + vc * ca + np.cross(k, vc) * sa + (vc @ k)[:, None] * k * (1.0 - ca)

    C_bar = np.array([-245.0, 935.0, 0.0])
    ang_b = w_bar * np.radians(-10.2)
    cb, sb = np.cos(ang_b)[:, None], np.sin(ang_b)[:, None]
    vb = p_20 - C_bar
    p_20 = C_bar + vb * cb + np.cross(k, vb) * sb + (vb @ k)[:, None] * k * (1.0 - cb)
    qu[vs_f] = p_20

    # 3. Level tyres on ground y = 0
    p_u = qu[sc.faces].mean(1)
    dp = -np.arctan((p_u[p_u[:, 0] > 350, 1].min() - p_u[p_u[:, 0] < -350, 1].min()) / 1302.0)
    Rz = np.array([[np.cos(dp), -np.sin(dp), 0.0], [np.sin(dp), np.cos(dp), 0.0], [0.0, 0.0, 1.0]])
    qu = qu @ Rz.T
    qu[:, 1] += -qu[:, 1].min()

    # Rotate per-vertex normals consistently
    R_body = Rz @ Ry @ R1
    norms = sc.norm.astype(np.float64)
    n_out = norms @ R_body.T
    nf_v = norms[vs_f] @ R1.T @ Ry.T @ R20.T
    for vi_local in range(len(vs_f)):
        # vectorized approx using ang_adj and ang_b
        pass
    cf_v, sf_v = np.cos(ang_adj)[:, None], np.sin(ang_adj)[:, None]
    nf_v = nf_v * cf_v + np.cross(k, nf_v) * sf_v + (nf_v @ k)[:, None] * k * (1.0 - cf_v)
    cb_v, sb_v = np.cos(ang_b)[:, None], np.sin(ang_b)[:, None]
    nf_v = nf_v * cb_v + np.cross(k, nf_v) * sb_v + (nf_v @ k)[:, None] * k * (1.0 - cb_v)
    nf_v = nf_v @ Rz.T
    n_out[vs_f] = nf_v
    n_len = np.maximum(1e-9, np.linalg.norm(n_out, axis=1, keepdims=True))
    sc.norm = np.rint(n_out / n_len * 127).clip(-127, 127).astype("i1")

    new_origin = np.floor(qu.min(0)) - 1.0
    sc.origin = new_origin
    sc.node["translation"] = [
        float(new_origin[0] * 0.001),
        float(new_origin[1] * 0.001 - 0.55),
        float(new_origin[2] * 0.001),
    ]
    sc.pos = np.rint((qu - sc.origin) / sc.scale).astype("<u2")
    sc.points = sc.origin + sc.pos * sc.scale


align_unsteer_level(scan)
x, y, z = scan.points[scan.faces].mean(1).T
width = np.abs(z)
front = (-651.3, 319.7)
rear = (652.0, 294.6)
fork_slope = 0.545
rf = np.hypot(x - front[0], y - front[1])
rr = np.hypot(x - rear[0], y - rear[1])
parts = {}
free = np.ones(len(scan.faces), bool)


def split(name, mask):
    parts[name] = free & mask
    free[mask] = False


split("FrontCaliper", (x > -615) & (x < -490) & (y > 235) & (y < 425) & (z > 20) & (z < 88))
split("RearCaliper", (x > 500) & (x < 670) & (y > 250) & (y < 445) & (z < -24))

for side, r, rim, bead, limit, half, extra in [
    ("Front", rf, 224, 248, 325.0, 50, y < 648),
    (
        "Rear",
        rr,
        189,
        211,
        300.5,
        np.where((x > 425) | (y < 245) | (y > 465), 56, 51),
        y < 605,
    ),
]:
    wheel = (r < limit) & (width < half) & extra
    split(side + "Tyre", wheel & (r >= bead))
    split(side + "Rim", wheel & (r >= rim))
    split(side + "Spokes", (r < rim) & (width < np.where(r < 72, 43, 35)))

split("FrontDisc", (rf < 150) & (z > 15) & (z < 75))
split("RearDisc", (rr < 138) & (z < -15) & (z > -75))
split("RearSprocket", (rr < 138) & (z > 15) & (z < 75))
chain_top = (x > 308) & (x < 655) & (y > 352) & (y < 430) & np.where(y >= 408, z > 46, True)
chain_bot = (x > 250) & (x < 655) & (y < 352) & (abs(y - (310.0 - 0.285 * (x - 230))) < 42)
chain_slider = (x > 270) & (x < 405) & (y > 240) & (y < 355) & (z > 32) & (z < 88)
split("ChainStock", (chain_top | chain_bot | chain_slider | (rr < 150)) & (z > 30) & (z < 84))
split("RearAxle", (rr < 36) & (width > 55))
# Stay strictly below/inside silver diagonal subframe brace (w < 92, y < 415 - 0.20*(x - 230))
split(
    "Swingarm",
    ((x > 260) & (x < 695) & (y > 225) & (y < 415 - 0.20 * (x - 230)) & (width > 54) & (width < 92))
    | ((x > 310) & (x < 695) & (y > 200) & (y < 415 - 0.20 * (x - 230)) & (width > 42) & (width < 92))
    | ((rr < 148) & (width > 55) & (width < 96))
    | ((x > 460) & (rr < 180) & (z < -26) & (y < 400)),
)
split("FrontAxle", ((rf < 72) & (width > 34)) | (np.where(z > 0, y < 375, y < 362) & (x > -720) & (x < -515) & (width > 34)))
fork = x + 478.0 - fork_slope * (y - 600)
t_seal = (y - 518) + fork_slope * (x + 522.7)
slider = ((t_seal < 0) | ((t_seal < 25) & (fork < -30))) & (y > 260) & (x < -420) & (width > 34)
split("Slider", slider & ((abs(fork) < 76) | ((fork > -96) & (fork < -42) & (z > 55) & (z < 96))))
split(
    "Steering",
    ((x < -445) & (y > 648) & (width < 115))
    | ((x < -385) & (y > 765) & (width < 105))
    | ((abs(fork) < 48) & (t_seal >= 0) & (y < 955) & (width > 48) & (width < 118))
    | ((fork > -96) & (fork < -42) & (t_seal >= 0) & (y < 660) & (z > 50) & (z < 96))
    | ((abs(fork) < 46) & (y >= 645) & (y < 955) & (width < 100))
    | ((y > 765) & (x < fork_slope * (y - 600) - 365) & (width < 115))
    | ((y > 935) & (x < -20)),
)
split("WheelInteriorDiscard", ((rf < 228) | (rr < 194)) & (width < 56))
split("Frame", free)

parts["RearRim"] &= ((rr > 195) & (width < 36)) | ((rr > 189) & (width > 19) & (width < 34))
parts["FrontRim"] &= (rf > 233.5) | ((rf > 230.5) & (width > 21.0) & (width < 36))
parts["RearTyre"] &= ~(
    ((x < 405) & (y > 345) & (rr > 296))
    | ((x < 435) & (y > 315) & (y < 465) & (width > 50))
    | ((x < 495) & (rr > 278) & ((z > 44.5) | (z < -40.0)))
    | ((x < 495) & (rr <= 278) & ((z > 50.0) | (z < -48.0)))
    | ((x > 355) & (x < 495) & (y < 340) & (z > 30) & (abs(y - (320.0 - 0.34 * (x - 230))) < 28))
)
# CNC Swingarm beam (RearAxle) starts at 652 - 350 = 302; retain pivot scan yoke inside x < 312
parts["Swingarm"] &= x < 312
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (fork < np.where(t_seal > -32, -8, 16)) & (t_seal < -3) & np.where(
    z > 0, dy + fork_slope * (dx - 23.8) > 54, dy > 32
)


def clean_wheel_uvs(sc):
    """Replace swingarm/chain metal & orange glare on occluded wheel regions using clean scan samples."""
    def decode_img(idx):
        im = sc.gltf["images"][idx]
        bv = sc.gltf["bufferViews"][im["bufferView"]]
        s = bv.get("byteOffset", 0)
        raw = bytes(sc.binary[s : s + bv["byteLength"]])
        fd, tmp = tempfile.mkstemp(suffix=".webp")
        os.close(fd)
        try:
            with open(tmp, "wb") as f:
                f.write(raw)
            bi = bpy.data.images.load(tmp)
            w, h = bi.size
            arr = np.array(bi.pixels[:], dtype=np.float32).reshape(h, w, 4)
            bpy.data.images.remove(bi)
            return arr
        finally:
            os.remove(tmp)

    px0 = decode_img(0)
    px1 = decode_img(1)
    xf = sc.gltf["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["extensions"]["KHR_texture_transform"]
    ox, oy = xf["offset"]
    sx, sy = xf["scale"]
    uv_n = sc.uv / 65535.0
    u_t = (uv_n[:, 0] * sx + ox) % 1.0
    v_t = 1.0 - ((uv_n[:, 1] * sy + oy) % 1.0)
    vrgb = px0[np.clip((v_t * (px0.shape[0] - 1)).astype(np.int32), 0, px0.shape[0] - 1),
               np.clip((u_t * (px0.shape[1] - 1)).astype(np.int32), 0, px0.shape[1] - 1), :3]
    vmetal = px1[np.clip((v_t * (px1.shape[0] - 1)).astype(np.int32), 0, px1.shape[0] - 1),
                 np.clip((u_t * (px1.shape[1] - 1)).astype(np.int32), 0, px1.shape[1] - 1), 2]

    sc.uv = sc.uv.copy()
    sc.faces = sc.faces.copy()
    vp = sc.points
    vx, vy, vz = vp.T
    vr_r = np.hypot(vx - rear[0], vy - rear[1])
    vr_f = np.hypot(vx - front[0], vy - front[1])

    def detach_clean(face_idx, clean_uv):
        if not len(face_idx):
            return
        old_f = sc.faces[face_idx]
        uniq_v, inv = np.unique(old_f, return_inverse=True)
        base = len(sc.points)
        sc.points = np.vstack([sc.points, sc.points[uniq_v]])
        sc.pos = np.vstack([sc.pos, sc.pos[uniq_v]])
        sc.norm = np.vstack([sc.norm, sc.norm[uniq_v]])
        sc.uv = np.vstack([sc.uv, np.tile(clean_uv, (len(uniq_v), 1)).astype(sc.uv.dtype)])
        if sc.tang is not None:
            sc.tang = np.vstack([sc.tang, sc.tang[uniq_v]])
        sc.faces[face_idx] = (base + inv).reshape(-1, 3)

    # Clean matte rubber sample from open-air back of rear tyre sidewall
    m_blk = (vx > 750) & (vr_r > 225) & (vr_r < 255) & (vz < -28) & (vrgb.mean(1) > 0.07) & (vrgb.mean(1) < 0.115) & (vmetal < 0.02)
    blk_uv = sc.uv[np.where(m_blk)[0][0]]
    bad_v_rt = (vx < 515) & (vr_r > 211) & (
        (vmetal > 0.05) | (vrgb.mean(1) > 0.21) | ((vrgb[:, 0] > 0.19) & (vrgb[:, 0] > vrgb[:, 2] * 1.45))
    )
    rt_idx = np.where(parts["RearTyre"])[0]
    rt_f = sc.faces[rt_idx]
    fc = vp[rt_f].mean(1)
    cx, cy, cz = fc.T
    strip_mask = (
        (((cx > 350) & (cx < 462) & (cy > 250) & (cy < 332)) | ((cx > 405) & (cx < 485) & (cy > 385) & (cy < 452)))
        & (cz < -20)
    )
    rt_bad_faces = rt_idx[bad_v_rt[rt_f].any(1) | strip_mask]
    detach_clean(rt_bad_faces, blk_uv)

    # Clean black rim sample on +z front rim away from orange spots
    fr_vs = np.unique(sc.faces[parts["FrontRim"]])
    m_rim_blk = fr_vs[(vr_f[fr_vs] > 235) & (vr_f[fr_vs] < 245) & (vz[fr_vs] > 20) & (vrgb[fr_vs].mean(1) > 0.07) & (vrgb[fr_vs].mean(1) < 0.16) & (vrgb[fr_vs, 0] <= vrgb[fr_vs, 2] * 1.3)]
    rim_uv = sc.uv[m_rim_blk[0]]
    bad_v_fr = (vr_f > 230) & (vr_f < 249) & (vrgb[:, 0] > 0.20) & (vrgb[:, 0] > vrgb[:, 2] * 1.4)
    fr_idx = np.where(parts["FrontRim"])[0]
    fr_bad_faces = fr_idx[bad_v_fr[sc.faces[fr_idx]].any(1)]
    detach_clean(fr_bad_faces, rim_uv)

    bad_v_rr = (vx < 515) & (vr_r > 188) & (vr_r < 213) & ((vmetal > 0.06) | (vrgb.mean(1) > 0.22))
    rr_idx = np.where(parts["RearRim"])[0]
    rr_bad_faces = rr_idx[bad_v_rr[sc.faces[rr_idx]].any(1)]
    detach_clean(rr_bad_faces, rim_uv)
    print(f"clean_wheel_uvs: detached {len(rt_bad_faces)} RearTyre, {len(fr_bad_faces)} FrontRim, {len(rr_bad_faces)} RearRim faces")


clean_wheel_uvs(scan)


def deform_slider(vs, _vertices):
    center = np.array([*front, 0])
    q = scan.points[vs] - center
    dx_v, dy_v, dz_v = q.T
    denom = np.hypot(1, fork_slope)
    u = (dx_v - 23.8 - fork_slope * dy_v) / denom
    t = (dy_v + fork_slope * (dx_v - 23.8)) / denom
    wt = np.where((dz_v > 0) & (u < 52), np.clip((89 - t) / 21, 0, 1), 0)
    change = wt * np.clip(1 - 26 / np.maximum(0.01, np.hypot(u, dz_v - 90.3)), 0, 1)
    dx_v -= u * change / denom
    dy_v += fork_slope * u * change / denom
    dz_v += (90.3 - dz_v) * change
    dz_v += np.where(
        dz_v > 0, np.maximum(66.5 - dz_v, 0) * np.clip((156 - np.hypot(dx_v, dy_v)) / 26, 0, 1), 0
    )
    return np.rint((q + center - scan.origin) / scan.scale).astype("<u2")


def noname1_swingarm_section(pos_x, sign):
    t = min(1.0, max(0.0, (-pos_x - 140) / 210))
    outer = 96.0 - 4.0 * t * t * (2 - t)
    inner = max(66, outer - 29)
    if pos_x < -150:
        top, bottom = 108.0 - 0.24 * (pos_x + 150), -8.0 - 0.22 * (pos_x + 150)
    else:
        top, bottom = 30.0 - 0.52 * pos_x, -20.0 - 0.08 * pos_x
    if pos_x > 20:
        top, bottom = {21: (22, -23), 26: (19, -20), 30: (16, -17), 32: (12, -13)}[pos_x]
    return top, bottom, outer, inner


noname1_wheels = wheels.WheelSpec(
    front_seat=231,
    rear_seat=196,
    front_channel=225,
    rear_channel=189,
    rear_disc_z=-56.0,
    sprocket_z=56.0,
    chain_x=56.0,
    front_lug_z=90.3,
    front_axle_face_z=110.3,
    rear_end_z=96.0,
    adjuster_z=99.0,
    adjuster_mat=wheels.ktmOrange,
    guard_cuff_mat=wheels.blackGuard,
    guard_cuff_p0=(40.2, 30, 90.3),
    guard_cuff_p1=(51.1, 50, 90.3),
    guard_cuff_z_min=66.5,
    front_hose_pts=((80, 31, 78), (76, 66, 85), (71, 102, 88)),
    front_hose_clip0=((80, 31, 78), (77, 46, 82)),
    front_hose_clip1=((73, 85, 87), (70, 105, 88)),
    rear_hose_pts=((-147, 42, -74), (-245, 70, -74)),
    swingarm_section=noname1_swingarm_section,
    swingarm_mat=wheels.blackGuard,
)


def build(out_path=assets / "rigged/noname_1.glb"):
    packer = RigPacker(scan)
    for name in [
        "Frame",
        "Steering",
        "Slider",
        "Swingarm",
        "FrontTyre",
        "RearTyre",
        "FrontRim",
        "RearRim",
    ]:
        packer.scan_piece(
            name,
            parts[name],
            material_override=wheels.blackGuard if name == "Swingarm" else None,
            deform=deform_slider if name == "Slider" else None,
        )
    for prefix, center in [("Front", front), ("Rear", rear)]:
        for part, materials in wheels.wheel_parts(prefix, noname1_wheels):
            packer.hardware(part, materials, [center[0] * 0.001, center[1] * 0.001 - 0.55, 0])
        half_w = 96 if prefix == "Front" else 82
        packer.lathe(
            prefix + "Spindle",
            [*center, 0],
            [(13, -half_w), (13, half_w), (1, half_w), (1, -half_w)],
            wheels.steel,
        )
    packer.hardware(*wheels.chain_link(), [0, 0, 0])
    for side, z_pos in [("Left", 88.5), ("Right", -90.0)]:
        packer.lathe(
            side + "Stanchion",
            [-559.0, 450, z_pos],
            [(16.5, -170), (16.5, 125), (13.0, 125), (13.0, -170)],
            wheels.steel,
            32,
            fork_slope,
        )
    return packer.write(out_path)


if __name__ == "__main__":
    assembly(
        build(),
        root / "artifacts/ktm/game/NONAME1-V2.blend",
        root,
        (-336, 860),
        front,
        (230, 385),
        rear,
        fork_slope=fork_slope,
        chain_x_m=0.056,
        stanchions_on_slider=True,
    )
