"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-pink23.py
Requires Node and the project dependencies for the editable chain.
Split the fused Pink Thunder 23 (YZ250 2-stroke) scan in millimetres, preserve
quantized attributes and WebP maps, and attach shared V2 CNC running gear with pink accents.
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
scan = GlbScan(assets / "bike/pink_thunder_23.glb")
x, y, z = scan.points[scan.faces].mean(1).T
width = np.abs(z)
front = (-654.0, 303.2)
rear = (676.4, 296.4)
fork_slope = 0.490
rf = np.hypot(x - front[0], y - front[1])
rr = np.hypot(x - rear[0], y - rear[1])
parts = {}
free = np.ones(len(scan.faces), bool)


def split(name, mask):
    parts[name] = free & mask
    free[mask] = False


split("FrontCaliper", (x > -615) & (x < -490) & (y > 225) & (y < 410) & (z > 20) & (z < 85))
split("RearCaliper", (x > 520) & (x < 685) & (y > 265) & (y < 445) & (z < -26))

for side, r, rim, bead, limit, half, extra in [
    ("Front", rf, 215, 238, 307.5, 56, (y < 612) & (~((x > -565) & (y > 575) & (z > 18)))),
    (
        "Rear",
        rr,
        189,
        210,
        289.5,
        np.where((x > 490) | (y < 245) | (y > 470), 56, 51),
        (x > 400) & (y < 583),
    ),
]:
    wheel = (r < limit) & (width < half) & extra
    split(side + "Tyre", wheel & (r >= bead))
    split(side + "Rim", wheel & (r >= rim))
    split(side + "Spokes", (r < rim) & (width < np.where(r < 72, 43, 35)))

split("FrontDisc", (rf < 150) & (z > 24) & (z < 68))
split("RearDisc", (rr < 130) & (z < -26) & (z > -84))
split("RearSprocket", (rr < 126) & (z > 26) & (z < 80))
chain_top = (x > 290) & (x < 685) & (y > 375) & (abs(y - (0.021 * x + 402)) < 26)
chain_bot = (x > 290) & (x < 685) & (y < 330) & (abs(y - (-0.355 * x + 423)) < 36)
split("ChainStock", (chain_top | chain_bot | (rr < 145)) & (z > 32) & (z < 84))
split("RearAxle", (rr < 34) & (width > 62))
split(
    "Swingarm",
    ((x > 304) & (x < 720) & (y > 265) & (y < 465) & (width > 46))
    | ((x > 330) & (x < 720) & (y > 200) & (y < 455) & (width > 42))
    | ((rr < 145) & (width > 58))
    | ((x > 480) & (rr < 170) & (z < -28) & (y < 430)),
)
split("FrontAxle", ((rf < 72) & (width > 34)) | ((y < 350) & (x > -725) & (x < -515) & (width > 34)))
fork = x + 470.52 - fork_slope * (y - 600)
t_seal = (y - 577) + fork_slope * (x + 487.7)
t_guard = (y - 525) + fork_slope * (x + 507.3)
# Consume lower fork/inner-stanchion area so no fragments stay on Frame, then trim Slider to pink fork guard.
slider = ((t_seal < 0) | ((t_seal < 25) & (fork < -32))) & (y > 240) & (x < -420) & (width > 34)
split("Slider", slider & (t_guard < 0) & ((abs(fork) < 76) | ((fork > -95) & (z > 55))))
split(
    "Steering",
    ((x < -440) & (y > 612) & (width < 110))
    | ((x < -380) & (y > 765) & (width < 98))
    | ((abs(fork) < 48) & (t_seal >= 0) & (y < 960) & (width > 50) & (width < 118))
    | ((fork > -95) & (fork < -45) & (t_guard >= 0) & (y < 660) & (z > 50) & (z < 96))
    | ((abs(fork) < 46) & (y >= 650) & (y < 960) & (width < 98))
    | ((y > 765) & (x < fork_slope * (y - 600) - 365) & (width < 110))
    | (y > 930),
)
# Sweep leftover interior spoke wraps & non-tyre front fender/hose underside so zero slivers remain on Frame.
split("WheelInteriorDiscard", (((rf < 224) | (rr < 196)) & (width < 56)) | ((x > -565) & (x < -515) & (y > 575) & (y < 605) & (z > 18)))
split("Frame", free)

parts["RearRim"] &= (rr > 201) | ((rr > 195) & (width > 22) & (width < 34))
parts["FrontRim"] &= (rf > 228) | ((rf > 222) & (width > 22) & (width < 34))
# Discard mudflap & lower chain guide bleed from RearTyre so zero fragments rotate with the rear wheel.
parts["RearTyre"] &= ~(
    ((x < 448) & (y > 315) & (y < 438) & ((rr > 282) | ((rr > 276) & (width > 44))))
    | ((x > 395) & (x < 495) & (abs(y - (-0.355 * x + 423)) < 16) & (z > 44) & (z < 84))
)
parts["Swingarm"] &= x < 335
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (fork < 0) & (t_guard < 0) & np.where(
    z > 0, dy + fork_slope * (dx - 35.8) > 58, dy > 28
)


def deform_slider(vs, _vertices):
    center = np.array([*front, 0])
    q = scan.points[vs] - center
    dx_v, dy_v, dz_v = q.T
    denom = np.hypot(1, fork_slope)
    u = (dx_v - 35.8 - fork_slope * dy_v) / denom
    t = (dy_v + fork_slope * (dx_v - 35.8)) / denom
    wt = np.where((dz_v > 0) & (u < 52), np.clip((89 - t) / 21, 0, 1), 0)
    change = wt * np.clip(1 - 26 / np.maximum(0.01, np.hypot(u, dz_v - 90.9)), 0, 1)
    dx_v -= u * change / denom
    dy_v += fork_slope * u * change / denom
    dz_v += (90.9 - dz_v) * change
    dz_v += np.where(
        dz_v > 0, np.maximum(68 - dz_v, 0) * np.clip((156 - np.hypot(dx_v, dy_v)) / 26, 0, 1), 0
    )
    return np.rint((q + center - scan.origin) / scan.scale).astype("<u2")


def pink_swingarm_section(pos_x, sign):
    t = min(1.0, max(0.0, (-pos_x - 30) / 320))
    outer = 104.0 + 15.0 * t
    inner = max(72 if sign > 0 else 65, outer - 29)
    if pos_x < -150:
        top, bottom = 91.5 - 0.265 * (pos_x + 150), 12.0 - 0.205 * (pos_x + 150)
    else:
        top, bottom = 31.0 - 0.405 * pos_x, -16.0 - 0.185 * pos_x
    if pos_x > 20:
        top, bottom = {21: (22, -23), 26: (19, -20), 30: (16, -17), 32: (12, -13)}[pos_x]
    return top, bottom, outer, inner


pink_wheels = wheels.WheelSpec(
    front_seat=224,
    rear_seat=197,
    front_channel=215,
    rear_channel=189,
    front_lug_z=92,
    front_axle_face_z=112,
    rear_end_z=104.0,
    adjuster_z=107.0,
    adjuster_mat=wheels.pink,
    guard_cuff_mat=wheels.pinkGuard,
    guard_cuff_p0=(50.5, 30, 90.9),
    guard_cuff_p1=(60.3, 50, 90.9),
    guard_cuff_z_min=68.0,
    front_hose_pts=((98, 31, 78), (94, 66, 85), (89, 102, 88)),
    front_hose_clip0=((98, 31, 78), (95, 46, 82)),
    front_hose_clip1=((91, 85, 87), (88, 105, 88)),
    rear_hose_pts=((-147, 46, -80), (-245, 76, -80)),
    swingarm_section=pink_swingarm_section,
)


def build(out_path=assets / "rigged/pink_thunder_23.glb"):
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
            deform=deform_slider if name == "Slider" else None,
        )
    for prefix, center in [("Front", front), ("Rear", rear)]:
        for part, materials in wheels.wheel_parts(prefix, pink_wheels):
            packer.hardware(part, materials, [center[0] * 0.001, center[1] * 0.001 - 0.55, 0])
        half_w = 98 if prefix == "Front" else 90
        packer.lathe(
            prefix + "Spindle",
            [*center, 0],
            [(13, -half_w), (13, half_w), (1, half_w), (1, -half_w)],
            wheels.steel,
        )
    packer.hardware(*wheels.chain_link(), [0, 0, 0])
    for side, z_pos in [("Left", 90.9), ("Right", -90.9)]:
        packer.lathe(
            side + "Stanchion",
            [-531.8, 475, z_pos],
            [(19.5, -180), (19.5, 180), (15.5, 180), (15.5, -180)],
            wheels.steel,
            32,
            fork_slope,
        )
    return packer.write(out_path)


if __name__ == "__main__":
    assembly(
        build(),
        root / "artifacts/ktm/game/PINK23-V2.blend",
        root,
        (-342, 860),
        front,
        (215, 415),
        rear,
        fork_slope=fork_slope,
        stanchions_on_slider=True,
    )
