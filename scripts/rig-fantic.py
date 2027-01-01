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
import fleet_hardware as fh
from fleet_fork import ForkSpec, build_fork
from fleet_tyres import resample_tyre, rubber
from rig_common import GlbScan, RigPacker, assembly

assets = root / "src/assets/glbmodel"
scan = GlbScan(assets / "bike/fantic_xxf_450.glb")
x, y, z = scan.points[scan.faces].mean(1).T
width = abs(z + 2)
front = (-649.4, 302.9)
rear = (652.7, 294.9)
fork_slope = 0.505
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

# Reserve the fused areas for the new hardware. Only the tyre tread is resampled.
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
fork = x + 447 - fork_slope * (y - 600)
slider = (y + fork_slope * (x + 460) < 553) & (y > 255) & (x < -416) & (width > 35)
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
# Drop any interior spoke-root remnants inside the rolled rim bore so zero debris stays on Frame.
split("WheelInteriorDiscard", ((rf < 224) | (rr < 195)) & (width < 48))
split("Frame", free)

parts["Swingarm"] &= x < 319
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= np.where(z > 0, dy + fork_slope * (dx - 39) > 62, dy > 28) & (
    (dx < 72 + fork_slope * dy) | (dy > 75) | (z < 0)
)

fantic_wheels = wheels.WheelSpec(front_disc_z=53.0)
fantic_fork = ForkSpec(
    front=front,
    fork_slope=fork_slope,
    u_seal=42.5,
    s_seal=308.6,
    s_guard=-52.0,
    z_left=74.5,
    z_right=-78.2,
    r_out=22.8,
    r_in=17.0,
    s_bot=-270.0,
    s_top=36.0,
    guard_s_lo=-230.0,
    guard_s_hi=-65.0,
    cuff_s0=-264.0,
    cuff_z_min=60.5,
)


def prepare_scene(scene):
    seals = scene.objects["ForkSeals"]
    seals.parent = scene.objects["Headstock"]
    seals.matrix_parent_inverse = seals.parent.matrix_world.inverted()


def build(out_path=assets / "rigged/fantic_xxf_450.glb"):
    packer = RigPacker(scan)
    print("Fork fit", build_fork(scan, parts, packer, fantic_wheels, fantic_fork, fh.FANTIC_PALETTE))
    for name in ["Frame", "Steering", "Swingarm"]:
        packer.scan_piece(
            name,
            parts[name],
            material_override=wheels.armFinish if name == "Swingarm" else None,
        )
    rubber_id = rubber(packer)
    for prefix, center, bead, target, half, bore in [
        ("Front", front, 243, 302.0, 34.0, 220),
        ("Rear", rear, 215, 296.0, 40.5, 191),
    ]:
        origin = [center[0] * 0.001, center[1] * 0.001 - 0.55, 0]
        resample_tyre(packer, prefix, center, rubber_id, bead, target, half)
        packer.hardware(*fh.rim(prefix, bead, bore, half, fh.FANTIC_PALETTE), origin)
        for part, materials in wheels.wheel_parts(prefix, fantic_wheels):
            if part.name.startswith("FrontGuardCuff"):
                continue
            packer.hardware(*fh.finish(part, materials, fh.FANTIC_PALETTE), origin)
        packer.lathe(
            prefix + "Spindle",
            [*center, 0],
            [(13, -89), (13, 89), (1, 89), (1, -89)],
            wheels.steel,
        )
    packer.hardware(*fh.finish_gold_chain(*wheels.chain_link()), [0, 0, 0])
    return packer.write(out_path)


if __name__ == "__main__":
    assembly(
        build(),
        root / "artifacts/fleet/Fantic-XXF450-V3.blend",
        root,
        (-330, 860),
        front,
        (195, 413),
        rear,
        fork_slope=fork_slope,
        stanchions_on_slider=True,
        prepare_scene=prepare_scene,
    )
