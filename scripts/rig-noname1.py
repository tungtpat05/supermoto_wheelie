"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-noname1.py
Requires Node and the project dependencies for the editable chain.
De-lean, un-steer, level, and split Noname 1 (Rally Blue/White/Orange 4T) in millimetres,
preserve quantized attributes and WebP maps, and attach shared V2 CNC running gear.
"""

from pathlib import Path
import sys
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(root / "scripts"))
import bike_wheels as wheels
import fleet_hardware as fh
from fleet_fork import ForkSpec, build_fork
from fleet_tyres import resample_tyre, rubber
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
# Remove all residual stock swingarm beams from Frame on both sides, preserving
# blue frame pivot ears (x <= 258), outer silver footpeg stays (|z| >= 95), and upper chain guide.
frame_arm_right = (
    (x > 258)
    & (x < 560)
    & (y > 200)
    & (y < 432 - 0.08 * np.maximum(0.0, x - 340.0))
    & (z > -94.5)
    & (z < -40.0)
)
frame_arm_left = (
    (x > 258)
    & (x < 560)
    & (y > 200)
    & (y < 412 - 0.08 * np.maximum(0.0, x - 260.0))
    & (z > 50.0)
    & (z < 94.5)
)
parts["Frame"] &= ~(frame_arm_right | frame_arm_left)
# Remove residual stock fork-guard scrap fragments on Frame near the lower right fork leg.
parts["Frame"] &= ~(
    (x > -640) & (x < -410) & (y > 420) & (y < 640) & (z < -58.0) & (z > -135.0)
)
# Replace scan Swingarm stub completely with continuous CNC arm pivot-to-axle (zero overlap).
parts["Swingarm"][:] = False
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (fork < np.where(t_seal > -32, -8, 16)) & (t_seal < -3) & np.where(
    z > 0, dy + fork_slope * (dx - 23.8) > 54, dy > 32
)


def noname1_swingarm_section(pos_x, sign):
    t = min(1.0, max(0.0, (-pos_x - 140) / 282.0))
    outer = 96.0 - 4.0 * t * t * (2 - t)
    inner = max(68.0, outer - 24.0)
    # Continuous slim tapered black arm from rear axle (pos_x=0) to pivot (pos_x=-422, y_rel=+90.4).
    s = min(1.0, max(0.0, -pos_x / 422.0))
    yc = 90.4 * s
    half_h = 22.0 + 5.0 * s
    top = yc + half_h
    bottom = yc - half_h
    if pos_x > 20:
        top, bottom = {21: (20, -18), 26: (17, -15), 30: (14, -13), 32: (11, -10)}[pos_x]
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
    swingarm_xs=(-422, -400, -375, -350, *range(-325, -149, 25), -140, -112, -80, -56, -22, 14, 21, 26, 30, 32),
    swingarm_mat=wheels.blackGuard,
)

NONAME1_UPPER_BLUE = wheels.mat("Fork upper tube rally blue", (0.149, 0.290, 0.412), 0.72, 0.28)

noname1_fork = ForkSpec(
    front=front,
    fork_slope=fork_slope,
    u_seal=26.0,
    s_seal=235.7,
    s_guard=-44.0,
    z_left=89.5,
    z_right=-89.5,
    u_left=0.0,
    u_right=0.0,
    r_out=24.0,
    r_in=16.0,
    s_bot=-198.0,
    s_top=40.0,
    guard_s_lo=-175.0,
    guard_s_hi=-56.0,
    cuff_s0=-192.0,
    cuff_z_min=66.5,
    hollow_bore=True,
    strip_upper_s_top=326.0,
    strip_upper_u_max=34.0,
    strip_frame_upper=True,
    upper_tube_mat=NONAME1_UPPER_BLUE,
    upper_tube_s_bot=26.0,
    upper_tube_s_top=340.0,
    upper_tube_r_out=25.5,
    seal_ring_mat=fh.ORANGE_ACCENT,
    solid_guard_mat=wheels.blackGuard,
)


def prepare_scene(scene):
    seals = scene.objects["ForkSeals"]
    seals.parent = scene.objects["Headstock"]
    seals.matrix_parent_inverse = seals.parent.matrix_world.inverted()


def _pivot_yoke():
    """Clean CNC black pivot barrel/yoke sitting at the swingarm pivot (230, 385)."""
    b = wheels.Batch()
    b.rod((230, 385, -93.5), (230, 385, 93.5), 14.5, wheels.blackGuard, 32, 1.0, 0.05)
    b.rod((230, 385, -95.0), (230, 385, -91.5), 11.0, fh.SILVER_CNC, 24, 0.5, 0.05)
    b.rod((230, 385, 91.5), (230, 385, 95.0), 11.0, fh.SILVER_CNC, 24, 0.5, 0.05)
    return b.make("Swingarm")


def build(out_path=assets / "rigged/noname_1.glb"):
    packer = RigPacker(scan)
    print("Fork fit", build_fork(scan, parts, packer, noname1_wheels, noname1_fork, fh.NONAME1_PALETTE))
    for name in ["Frame", "Steering"]:
        packer.scan_piece(name, parts[name])
    packer.hardware(*fh.finish(*_pivot_yoke(), fh.NONAME1_PALETTE), [0.0, -0.55, 0.0])
    rubber_id = rubber(packer)
    for prefix, center, bead, target, half, bore in [
        ("Front", front, 248, 316.6, 36.0, 225),
        ("Rear", rear, 211, 295.7, 40.0, 189),
    ]:
        origin = [center[0] * 0.001, center[1] * 0.001 - 0.55, 0]
        resample_tyre(packer, prefix, center, rubber_id, bead, target, half, ray_max=82.0)
        packer.hardware(*fh.rim(prefix, bead, bore, half, fh.NONAME1_PALETTE), origin)
        for part, materials in wheels.wheel_parts(prefix, noname1_wheels):
            if part.name.startswith("FrontGuardCuff"):
                continue
            packer.hardware(*fh.finish(part, materials, fh.NONAME1_PALETTE), origin)
        half_w = 96 if prefix == "Front" else 82
        packer.lathe(
            prefix + "Spindle",
            [*center, 0],
            [(13, -half_w), (13, half_w), (1, half_w), (1, -half_w)],
            wheels.steel,
        )
    packer.hardware(*wheels.chain_link(), [0, 0, 0])
    return packer.write(out_path)


if __name__ == "__main__":
    assembly(
        build(),
        root / "artifacts/fleet/NONAME1-V3.blend",
        root,
        (-336, 860),
        front,
        (230, 385),
        rear,
        fork_slope=fork_slope,
        chain_x_m=0.056,
        stanchions_on_slider=True,
        prepare_scene=prepare_scene,
    )
