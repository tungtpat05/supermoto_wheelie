"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-fantic.py
Requires Node and the project dependencies for the editable chain.
Split the fused Fantic scan in millimetres. Keep the original quantized attributes,
UV seams and embedded WebP maps. Also produce an editable Blender assembly.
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
scan = GlbScan(assets / "bike/fantic_xxf_450.glb")
x, y, z = scan.points[scan.faces].mean(1).T
width = abs(z + 2)
front = (-649.4, 302.9)
rear = (652.7, 294.9)
rf = np.hypot(x - front[0], y - front[1])
rr = np.hypot(x - rear[0], y - rear[1])
parts = {}
free = np.ones(len(scan.faces), bool)


def split(name, mask):
    parts[name] = free & mask
    free[mask] = False


split("FrontCaliper", (x > -555) & (x < -481) & (y > 262) & (y < 355) & (z > 19))
split("RearCaliper", (x > 500) & (x < 603) & (y > 185) & (y < 287) & (z < -29))

# The sidewalls, rim lips and spoke roots are continuous surfaces on this scan.
# Cut by distance to the axle, then rejoin the coincident edges on one carrier.
for side, r, rim, bead, limit, half in [
    ("Front", rf, 220, 243, 309, 44),
    ("Rear", rr, 191, 215, 305, 52),
]:
    wheel = (r < limit) & (width < half)
    split(side + "Tyre", wheel & (r >= bead))
    split(side + "Rim", wheel & (r >= rim))
    split(side + "Spokes", (r < rim) & (width < np.where(r < 60, 43, 35)))

# Reserve the fused areas for the new hardware. Only the tyre and outer rim survive.
split("FrontDisc", (rf < 108) & (z > 32) & (z < 66))
split("RearDisc", (rr < 122) & (z < -34) & (z > -76))
split("RearSprocket", (rr < 88) & (z > 31) & (z < 72))
chain = (x > 203) & (x < 677) & ((abs(y - 474 + 0.115 * x) < 10) | (abs(y - 447 + 0.396 * x) < 10))
split("ChainStock", (chain | (rr < 130)) & (z > 42) & (z < 71))
split("RearAxle", (rr < 28) & (width > 70))
split(
    "Swingarm",
    ((x > 221) & (x < 707) & (abs(y - 295 - 0.26 * (652 - x)) < 46) & (width > 52))
    | ((rr < 129) & (width > 67))
    | ((x > 476) & (rr < 175) & (z < -38) & (y < 290)),
)
split("FrontAxle", (rf < 32) & (width > 40))
fork = x + 447 - 0.505 * (y - 600)
slider = (y + 0.505 * (x + 460) < 553) & (y > 255) & (x < -416) & (width > 35)
split("Slider", slider & (abs(fork) < 76))
split(
    "Steering",
    ((x < -375) & (y > 440))
    | ((abs(fork) < 52) & (y > 525) & (y < 976) & (width > 44) & (width < 116))
    | ((x < -204) & (width < 58) & (y > 552) & (y < 795) & (x < 25 - 0.4 * y))
    | ((y > 761) & (x < 0.48 * y - 681) & (width < 119))
    | (y > 936)
    | ((y > 911) & (x < -80) & (width < 35)),
)
split("Frame", free)

# Remove the old spoke roots, axle slots and the bridge fused to the hose.
parts["RearRim"] &= (rr > 195) | (width > 19)
parts["FrontRim"] &= (rf > 224) | (width > 19)
parts["Swingarm"] &= x < 319
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= np.where(z > 0, dy + 0.505 * (dx - 39) > 62, dy > 28) & (
    (dx < 72 + 0.505 * dy) | (dy > 75) | (z < 0)
)


def deform_slider(vs, _vertices):
    # Blend the trimmed fork protector into its new cuff and relieve the
    # inner face around the rotor. Work in the front axle coordinate frame.
    center = np.array([*front, 0])
    q = scan.points[vs] - center
    dx_v, dy_v, dz_v = q.T
    u, t = (dx_v - 39 - 0.505 * dy_v) / 1.12, (dy_v + 0.505 * (dx_v - 39)) / 1.12
    wt = np.where((dz_v > 0) & (u < 51), np.clip((89 - t) / 21, 0, 1), 0)
    change = wt * np.clip(1 - 26 / np.maximum(0.01, np.hypot(u, dz_v - 79)), 0, 1)
    dx_v -= u * change / 1.12
    dy_v += 0.505 * u * change / 1.12
    dz_v += (79 - dz_v) * change
    dz_v += np.where(
        dz_v > 0, np.maximum(66 - dz_v, 0) * np.clip((156 - np.hypot(dx_v, dy_v)) / 26, 0, 1), 0
    )
    return np.rint((q + center - scan.origin) / scan.scale).astype("<u2")


def build(out_path=assets / "rigged/fantic_xxf_450.glb"):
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
        for part, materials in wheels.wheel_parts(prefix):
            packer.hardware(part, materials, [center[0] * 0.001, center[1] * 0.001 - 0.55, 0])
        packer.lathe(
            prefix + "Spindle",
            [*center, 0],
            [(13, -89), (13, 89), (1, 89), (1, -89)],
            wheels.steel,
        )
    packer.hardware(*wheels.chain_link(), [0, 0, 0])
    for side, z_pos in [("Left", 74), ("Right", -78)]:
        packer.lathe(
            side + "Stanchion",
            [-469, 555, z_pos],
            [(19, -75), (19, 42), (15, 42), (15, -75)],
            wheels.steel,
            32,
            0.505,
        )
    return packer.write(out_path)


if __name__ == "__main__":
    assembly(
        build(),
        root / "artifacts/fantic/game/Fantic-XXF450-V2.blend",
        root,
        (-330, 860),
        front,
        (195, 413),
        rear,
        fork_slope=0.505,
    )
