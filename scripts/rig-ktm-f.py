"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-ktm-f.py
Requires Node and the project dependencies for the editable chain.
Split the fused KTM EXC-F 450 scan in millimetres, preserve quantized attributes
and WebP maps, and attach shared V2 CNC running gear with KTM orange accents.
"""

from pathlib import Path
import sys
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(root / "scripts"))
import bike_wheels as wheels
from rig_common import GlbScan, RigPacker, assembly

assets = root / "src/assets/glbmodel"
scan = GlbScan(assets / "bike/ktm_exc_f_450.glb")
x, y, z = scan.points[scan.faces].mean(1).T
width = np.abs(z)
front = (-647.1, 292.6)
rear = (654.0, 293.4)
fork_slope = 0.5551
rf = np.hypot(x - front[0], y - front[1])
rr = np.hypot(x - rear[0], y - rear[1])
parts = {}
free = np.ones(len(scan.faces), bool)


def split(name, mask):
    parts[name] = free & mask
    free[mask] = False


split("FrontCaliper", (x > -575) & (x < -480) & (y > 220) & (y < 395) & (z > 20) & (z < 76))
split("RearCaliper", (x > 460) & (x < 660) & (y > 260) & (y < 450) & (z < -24))

for side, r, rim, bead, limit, half, extra in [
    ("Front", rf, 223, 248, np.where(y < 500, 312, 309), 51, y < 610),
    ("Rear", rr, 203, 230, 300, np.where((x > 495) | (y < 245) | (y > 490), 62, 59), (x > 362) & (y < 595)),
]:
    wheel = (r < limit) & (width < half) & extra
    split(side + "Tyre", wheel & (r >= bead))
    split(side + "Rim", wheel & (r >= rim))
    split(side + "Spokes", (r < rim) & (width < np.where(r < 72, 43, 35)))

split("FrontDisc", (rf < 142) & (z > 25) & (z < 68))
split("RearDisc", (rr < 152) & (z < -24) & (z > -84))
split("RearSprocket", (rr < 126) & (z > 26) & (z < 75))
chain_top = (x > 268) & (x < 685) & (y > 380) & (y < 455 - 0.04 * (x - 268)) & (y > 395 - 0.09 * (x - 268))
chain_bot = (x > 255) & (x < 685) & (y < 340) & (abs(y - (318 - 0.25 * (x - 255))) < 40)
split("ChainStock", (chain_top | chain_bot | (rr < 162)) & (z > 28) & (z < 78))
split("RearAxle", (rr < 34) & (width > 62))
split(
    "Swingarm",
    ((x > 264) & (x < 720) & (y > 260) & (y < 465) & (width > 52))
    | ((x > 314) & (x < 720) & (y > 200) & (y < 455) & (width > 42))
    | ((rr < 155) & (width > 58))
    | ((x > 460) & (rr < 185) & (z < -26) & (y < 445)),
)
split("FrontAxle", ((rf < 72) & (width > 34)) | ((y < 345) & (x > -725) & (x < -492) & (width > 34)))
fork = x + 442.2 - fork_slope * (y - 600)
t_seal = (y - 540) + fork_slope * (x + 475.5)
# Consume the entire lower fork/inner-stanchion region before Frame so no stray
# fragments remain stationary; trim Slider back to the orange guard afterwards.
slider = ((t_seal < 0) | ((t_seal < 30) & (fork < -32.5))) & (y > 240) & (x < -405) & (width > 34)
split("Slider", slider & (abs(fork) < 76))
split(
    "Steering",
    ((x < -435) & (y > 670) & (width < 105))
    | ((x < -380) & (y > 765) & (width < 92))
    | ((abs(fork) < 48) & (t_seal >= 0) & (y < 960) & (width > 48) & (width < 115))
    | ((abs(fork) < 46) & (y >= 650) & (y < 960) & (width < 92))
    | ((y > 765) & (x < fork_slope * (y - 600) - 365) & (width < 105))
    | (y > 930),
)
split("Frame", free)

parts["RearRim"] &= (rr > 207) | (width > 19)
parts["FrontRim"] &= (rf > 227) | (width > 19)
parts["RearTyre"] &= ~(
    (
        (x > 355)
        & (x < 430)
        & (abs(y - (280 - 0.20 * (x - 370))) < 14)
        & (z > np.where(x < 388, 45, 55))
        & (z < 78)
    )
    | ((x < 398) & (y > 345) & (y < 450) & ((rr > 286) | ((rr > 282) & (width > 45))))
    | ((x < 396) & (y > 380) & (y < 422) & (rr > 279))
)
parts["Swingarm"] &= (x < 312) & (y > 342)
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (fork < 0) & np.where(z > 0, dy + fork_slope * (dx - 41) > 62, dy > 28)


def deform_slider(vs, _vertices):
    center = np.array([*front, 0])
    q = scan.points[vs] - center
    dx_v, dy_v, dz_v = q.T
    denom = np.hypot(1, fork_slope)
    u = (dx_v - 41 - fork_slope * dy_v) / denom
    t = (dy_v + fork_slope * (dx_v - 41)) / denom
    wt = np.where((dz_v > 0) & (u < 52), np.clip((89 - t) / 21, 0, 1), 0)
    change = wt * np.clip(1 - 26 / np.maximum(0.01, np.hypot(u, dz_v - 88.5)), 0, 1)
    dx_v -= u * change / denom
    dy_v += fork_slope * u * change / denom
    dz_v += (88.5 - dz_v) * change
    dz_v += np.where(
        dz_v > 0, np.maximum(68 - dz_v, 0) * np.clip((156 - np.hypot(dx_v, dy_v)) / 26, 0, 1), 0
    )
    return np.rint((q + center - scan.origin) / scan.scale).astype("<u2")


def ktmf_swingarm_section(pos_x, sign):
    t = max(0, (-pos_x - 140) / 210)
    outset = (15 if sign > 0 else 13) * t * t * (2 - t)
    outer = 114.0 - outset
    inner = max(66 if sign > 0 else 58, outer - 32)
    if pos_x < -150:
        top, bottom = 79 - 0.315 * (pos_x + 150), 12 - 0.25 * (pos_x + 150)
    else:
        top, bottom = 29 - pos_x / 3, -19 - 0.206 * pos_x
    if pos_x > 20:
        top, bottom = {21: (22, -23), 26: (19, -20), 30: (16, -17), 32: (12, -13)}[pos_x]
    return top, bottom, outer, inner


ktmf_wheels = wheels.WheelSpec(
    front_seat=231,
    rear_seat=211,
    front_channel=225,
    rear_channel=205,
    front_lug_z=90,
    front_axle_face_z=110,
    rear_end_z=114.0,
    adjuster_z=117.0,
    adjuster_mat=wheels.ktmOrange,
    guard_cuff_mat=wheels.ktmGuard,
    guard_cuff_p0=(55.2, 30, 88.5),
    guard_cuff_p1=(66.3, 50, 88.5),
    guard_cuff_z_min=68.0,
    front_hose_pts=((93, 31, 76), (88, 66, 83), (83, 102, 86)),
    front_hose_clip0=((93, 31, 76), (90, 46, 80)),
    front_hose_clip1=((85, 85, 85), (82, 105, 86)),
    rear_hose_pts=((-147, 46, -80), (-245, 76, -80)),
    swingarm_section=ktmf_swingarm_section,
)


def build(out_path=assets / "rigged/ktm_exc_f_450.glb"):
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
            material_override=wheels.armFinish if name == "Swingarm" else None,
            deform=deform_slider if name == "Slider" else None,
        )
    for prefix, center in [("Front", front), ("Rear", rear)]:
        for part, materials in wheels.wheel_parts(prefix, ktmf_wheels):
            packer.hardware(part, materials, [center[0] * 0.001, center[1] * 0.001 - 0.55, 0])
        half_w = 96 if prefix == "Front" else 100
        packer.lathe(
            prefix + "Spindle",
            [*center, 0],
            [(13, -half_w), (13, half_w), (1, half_w), (1, -half_w)],
            wheels.steel,
        )
    packer.hardware(*wheels.chain_link(), [0, 0, 0])
    for side, z_pos in [("Left", 88.5), ("Right", -88.5)]:
        packer.lathe(
            side + "Stanchion",
            [-511.6, 475, z_pos],
            [(18.5, -180), (18.5, 180), (14.5, 180), (14.5, -180)],
            wheels.steel,
            32,
            fork_slope,
        )
    return packer.write(out_path)


if __name__ == "__main__":
    assembly(
        build(),
        root / "artifacts/ktm/game/KTM-EXCF450-V2.blend",
        root,
        (-275, 860),
        front,
        (210, 412),
        rear,
        fork_slope=fork_slope,
        stanchions_on_slider=True,
    )
