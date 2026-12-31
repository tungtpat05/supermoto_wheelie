"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-ktm.py
Requires Node and the project dependencies for the editable chain.
Split the fused KTM EXC 450 scan in millimetres, preserve quantized attributes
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
scan = GlbScan(assets / "bike/ktm_exc_450.glb")
x, y, z = scan.points[scan.faces].mean(1).T
width = np.abs(z)
front = (-654.2, 276.5)
rear = (650.5, 280.1)
fork_slope = 0.517
rf = np.hypot(x - front[0], y - front[1])
rr = np.hypot(x - rear[0], y - rear[1])
parts = {}
free = np.ones(len(scan.faces), bool)


def split(name, mask):
    parts[name] = free & mask
    free[mask] = False


# Keep FrontCaliper behind the orange fork guard (z < 75, x > -562) so the guard is never notched.
split("FrontCaliper", (x > -564) & (x < -490) & (y > 215) & (y < 370) & (z > 20) & (z < 76))
split("RearCaliper", (x > 475) & (x < 645) & (y > 260) & (y < 420) & (z < -24))

for side, r, rim, bead, limit, half, extra in [
    ("Front", rf, 208, 237, 307, 45, y < 572),
    ("Rear", rr, 182, 206, 292, 52, x > 362),
]:
    wheel = (r < limit) & (width < half) & extra
    split(side + "Tyre", wheel & (r >= bead))
    split(side + "Rim", wheel & (r >= rim))
    split(side + "Spokes", (r < rim) & (width < np.where(r < 72, 43, 35)))

split("FrontDisc", (rf < 130) & (z > 28) & (z < 66))
split("RearDisc", (rr < 126) & (z < -28) & (z > -76))
split("RearSprocket", (rr < 112) & (z > 28) & (z < 72))
chain_top = (x > 312) & (x < 675) & (y > 370) & (abs(y - (-0.0646 * x + 426.2)) < 16)
chain_bot = (x > 250) & (x < 675) & (y < 318) & (abs(y - (-0.2621 * x + 386.7)) < 16)
split("ChainStock", (chain_top | chain_bot | (rr < 132)) & (z > 35) & (z < 72))
split("RearAxle", (rr < 30) & (width > 65))
split(
    "Swingarm",
    ((x > 256) & (x < 712) & (abs(y - 295 - 0.27 * (650 - x)) < 68) & (width > 48) & (y > 322))
    | ((x > 318) & (x < 712) & (y > 200) & (y < 415) & (width > 42))
    | ((rr < 135) & (width > 60))
    | ((x > 460) & (rr < 185) & (z < -28) & (y < 410)),
)
split("FrontAxle", ((rf < 72) & (width > 34)) | ((y < 335) & (x > -725) & (x < -535) & (width > 34)))
fork = x + 446.1 - fork_slope * (y - 600)
t_seal = (y - 541) + fork_slope * (x + 476.6)
# Consume the entire lower fork/inner-stanchion region before Frame so no stray
# fragments remain stationary; trim Slider back to the orange guard afterwards.
slider = ((t_seal < 0) | ((t_seal < 25) & (fork < -32.5))) & (y > 235) & (x < -410) & (width > 34)
split("Slider", slider & (abs(fork) < 76))
split(
    "Steering",
    ((x < -430) & (y > 620) & (width < 105))
    | ((x < -380) & (y > 765) & (width < 92))
    | ((abs(fork) < 46) & (t_seal >= 0) & (y < 960) & (width > 48) & (width < 115))
    | ((abs(fork) < 44) & (y >= 650) & (y < 960) & (width < 92))
    | ((y > 765) & (x < fork_slope * (y - 600) - 365) & (width < 105))
    | (y > 935),
)
split("Frame", free)

parts["RearRim"] &= (rr > 186) | (width > 19)
parts["FrontRim"] &= (rf > 212) | (width > 19)
parts["Swingarm"] &= (x < 312) & (y > 323)
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (fork < 0) & np.where(z > 0, dy + fork_slope * (dx - 41) > 62, dy > 28)


def deform_slider(vs, _vertices):
    # Blend the trimmed orange fork protector into its new cuff and relieve the
    # inner face around the front brake rotor.
    center = np.array([*front, 0])
    q = scan.points[vs] - center
    dx_v, dy_v, dz_v = q.T
    denom = np.hypot(1, fork_slope)
    u = (dx_v - 41 - fork_slope * dy_v) / denom
    t = (dy_v + fork_slope * (dx_v - 41)) / denom
    wt = np.where((dz_v > 0) & (u < 52), np.clip((89 - t) / 21, 0, 1), 0)
    change = wt * np.clip(1 - 26 / np.maximum(0.01, np.hypot(u, dz_v - 87.4)), 0, 1)
    dx_v -= u * change / denom
    dy_v += fork_slope * u * change / denom
    dz_v += (87.4 - dz_v) * change
    dz_v += np.where(
        dz_v > 0, np.maximum(68 - dz_v, 0) * np.clip((156 - np.hypot(dx_v, dy_v)) / 26, 0, 1), 0
    )
    return np.rint((q + center - scan.origin) / scan.scale).astype("<u2")


def ktm_swingarm_section(pos_x, sign):
    t = max(0, (-pos_x - 140) / 210)
    outset = (20 if sign > 0 else 17) * t * t * (2 - t)
    outer = 105.5 - outset
    inner = max(65 if sign > 0 else 58, outer - 29)
    if pos_x < -150:
        top, bottom = 79 - 0.305 * (pos_x + 150), 12 - 0.175 * (pos_x + 150)
    else:
        top, bottom = 29 - pos_x / 3, -19 - 0.206 * pos_x
    if pos_x > 20:
        top, bottom = {21: (22, -23), 26: (19, -20), 30: (16, -17), 32: (12, -13)}[pos_x]
    return top, bottom, outer, inner


ktm_wheels = wheels.WheelSpec(
    front_seat=217,
    rear_seat=189,
    front_channel=211,
    rear_channel=183,
    front_lug_z=90,
    front_axle_face_z=110,
    rear_end_z=105.5,
    adjuster_z=108.5,
    adjuster_mat=wheels.ktmOrange,
    guard_cuff_mat=wheels.ktmGuard,
    guard_cuff_p0=(54.5, 30, 87.4),
    guard_cuff_p1=(64.8, 50, 87.4),
    guard_cuff_z_min=68.0,
    front_hose_pts=((93, 31, 76), (88, 66, 82), (83, 102, 85)),
    front_hose_clip0=((93, 31, 76), (90, 46, 79)),
    front_hose_clip1=((85, 85, 84), (82, 105, 85)),
    rear_hose_pts=((-147, 46, -78), (-245, 76, -78)),
    swingarm_section=ktm_swingarm_section,
)


def build(out_path=assets / "rigged/ktm_exc_450.glb"):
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
        for part, materials in wheels.wheel_parts(prefix, ktm_wheels):
            packer.hardware(part, materials, [center[0] * 0.001, center[1] * 0.001 - 0.55, 0])
        half_w = 96 if prefix == "Front" else 92
        packer.lathe(
            prefix + "Spindle",
            [*center, 0],
            [(13, -half_w), (13, half_w), (1, half_w), (1, -half_w)],
            wheels.steel,
        )
    packer.hardware(*wheels.chain_link(), [0, 0, 0])
    for side, z_pos in [("Left", 87.4), ("Right", -87.4)]:
        packer.lathe(
            side + "Stanchion",
            [-510.7, 475, z_pos],
            [(18.5, -175), (18.5, 180), (14.5, 180), (14.5, -175)],
            wheels.steel,
            32,
            fork_slope,
        )
    return packer.write(out_path)


if __name__ == "__main__":
    assembly(
        build(),
        root / "artifacts/ktm/game/KTM-EXC450-V2.blend",
        root,
        (-290, 860),
        front,
        (205, 405),
        rear,
        fork_slope=fork_slope,
        stanchions_on_slider=True,
    )
