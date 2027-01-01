"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-noname2.py
Requires Node and the project dependencies for the editable chain.
Split the fused Noname 2 (Dark Navy / White / Orange Enduro 4T) scan in millimetres,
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
scan = GlbScan(assets / "bike/noname_2.glb")
x, y, z = scan.points[scan.faces].mean(1).T
width = np.abs(z)
front = (-642.1, 276.2)
rear = (646.5, 274.4)
fork_slope = 0.451
rf = np.hypot(x - front[0], y - front[1])
rr = np.hypot(x - rear[0], y - rear[1])
parts = {}
free = np.ones(len(scan.faces), bool)


def split(name, mask):
    parts[name] = free & mask
    free[mask] = False


split("FrontCaliper", (x > -615) & (x < -490) & (y > 205) & (y < 395) & (z > 20) & (z < 88))
split("RearCaliper", (x > 500) & (x < 670) & (y > 235) & (y < 430) & (z < -24))

for side, r, rim, bead, limit, half, extra in [
    ("Front", rf, 224, 247, 321.5, 50, y < 605),
    (
        "Rear",
        rr,
        200,
        220,
        310.5,
        np.where((x > 445) | (y < 245) | (y > 465), 55, 51),
        y < 584,
    ),
]:
    wheel = (r < limit) & (width < half) & extra
    split(side + "Tyre", wheel & (r >= bead))
    split(side + "Rim", wheel & (r >= rim))
    split(side + "Spokes", (r < rim) & (width < np.where(r < 72, 43, 35)))

split("FrontDisc", (rf < 150) & (z > 18) & (z < 68))
split("RearDisc", (rr < 138) & (z < -20) & (z > -82))
split("RearSprocket", (rr < 138) & (z > 20) & (z < 80))
chain_top = (x > 250) & (x < 655) & (y > 350) & (abs(y - (0.0052 * x + 388.6)) < 26)
chain_bot = (x > 250) & (x < 655) & (y < 330) & (abs(y - (-0.3351 * x + 378.5)) < 36)
chain_slider = (x > 265) & (x < 398) & (y > 215) & (y < 308) & (z > 32) & (z < 92)
split("ChainStock", (chain_top | chain_bot | chain_slider | (rr < 155)) & (z > 32) & (z < 84))
split("RearAxle", (rr < 36) & (width > 60))
split(
    "Swingarm",
    ((x > 260) & (x < 700) & (y > 220) & (y < 445) & (width > 54))
    | ((x > 304) & (x < 700) & (y > 195) & (y < 435) & (width > 42))
    | ((rr < 155) & (width > 58))
    | ((x > 460) & (rr < 185) & (z < -26) & (y < 430)),
)
split("FrontAxle", ((rf < 72) & (width > 34)) | ((y < 330) & (x > -710) & (x < -495) & (width > 34)))
fork = x + 456.0 - fork_slope * (y - 600)
t_seal = (y - 548) + fork_slope * (x + 479.5)
slider = ((t_seal < -16) | ((t_seal < 16) & (fork < -30))) & (y > 215) & (x < -410) & (width > 34)
split("Slider", slider & (t_seal < -16) & ((abs(fork) < 76) | ((fork > -96) & (fork < -42) & (z > 55) & (z < 96))))
split(
    "Steering",
    ((x < -445) & (y > 605) & (width < 105))
    | ((x < -385) & (y > 755) & (width < 92))
    | ((abs(fork) < 48) & (t_seal >= np.where(fork < -24, 4, -16)) & (y < 950) & (width > 48) & (width < 116))
    | ((fork > -96) & (fork < -42) & (t_seal >= -16) & (y < 640) & (z > 50) & (z < 96))
    | ((abs(fork) < 46) & (y >= 640) & (y < 950) & (width < 94))
    | ((y > 755) & (x < fork_slope * (y - 600) - 365) & (width < 105))
    | (y > 945),
)
# Sweep leftover interior spoke wraps/nipples & lower chain slider tail so zero fragments stay static on Frame.
split("WheelInteriorDiscard", ((rf < 228) | (rr < 204)) & (width < 56))
split("Frame", free)

parts["Swingarm"] &= x < 306
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (fork < -19.8) & (t_seal < -16) & np.where(
    z > 0, dy + fork_slope * (dx - 40.1) > 54, dy > 36
)


def noname2_swingarm_section(pos_x, sign):
    t = min(1.0, max(0.0, (-pos_x - 140) / 210))
    outer = 107.0 - 13.0 * t * t * (2 - t)
    inner = max(66 if sign > 0 else 60, outer - 26)
    # Sleek tapered hydroformed profile matching original alu swingarm (~46 mm axle -> ~62 mm pivot).
    s = min(1.0, max(0.0, -pos_x / 350.0))
    top = 26.0 + 90.0 * s
    bottom = -20.0 + 74.0 * s
    if pos_x > 20:
        top, bottom = {21: (21, -19), 26: (18, -16), 30: (15, -13), 32: (11, -10)}[pos_x]
    return top, bottom, outer, inner


noname2_wheels = wheels.WheelSpec(
    front_seat=230,
    rear_seat=207,
    front_channel=224,
    rear_channel=201,
    front_lug_z=90,
    front_axle_face_z=110,
    rear_end_z=107.0,
    adjuster_z=110.0,
    adjuster_mat=wheels.ktmOrange,
    guard_cuff_mat=wheels.navyGuard,
    guard_cuff_p0=(53.5, 30, 88.5),
    guard_cuff_p1=(63.0, 50, 88.5),
    guard_cuff_z_min=66.0,
    front_hose_pts=((100, 31, 76), (95, 66, 83), (90, 102, 86)),
    front_hose_clip0=((100, 31, 76), (96, 46, 80)),
    front_hose_clip1=((92, 85, 85), (89, 105, 86)),
    rear_hose_pts=((-147, 46, -80), (-245, 76, -80)),
    swingarm_section=noname2_swingarm_section,
    swingarm_mat=fh.AXLE_METAL_SILVER,
)

noname2_fork = ForkSpec(
    front=front,
    fork_slope=fork_slope,
    u_seal=38.5,
    s_seal=314.6,
    s_guard=-52.0,
    z_left=81.3,
    z_right=-80.3,
    r_out=27.0,
    r_in=19.0,
    s_bot=-276.0,
    s_top=36.0,
    guard_s_lo=-235.0,
    guard_s_hi=-65.0,
    cuff_s0=-270.0,
    cuff_z_min=66.0,
)


def prepare_scene(scene):
    seals = scene.objects["ForkSeals"]
    seals.parent = scene.objects["Headstock"]
    seals.matrix_parent_inverse = seals.parent.matrix_world.inverted()


def build(out_path=assets / "rigged/noname_2.glb"):
    packer = RigPacker(scan)
    print("Fork fit", build_fork(scan, parts, packer, noname2_wheels, noname2_fork, fh.NONAME2_PALETTE))
    for name in ["Frame", "Steering", "Swingarm"]:
        packer.scan_piece(
            name,
            parts[name],
            material_override=fh.AXLE_METAL_SILVER if name == "Swingarm" else None,
        )
    rubber_id = rubber(packer)
    for prefix, center, bead, target, half, bore in [
        ("Front", front, 247, 317.3, 35.5, 224),
        ("Rear", rear, 220, 306.6, 36.0, 201),
    ]:
        origin = [center[0] * 0.001, center[1] * 0.001 - 0.55, 0]
        resample_tyre(packer, prefix, center, rubber_id, bead, target, half, ray_max=82.0)
        packer.hardware(*fh.rim(prefix, bead, bore, half, fh.NONAME2_PALETTE), origin)
        for part, materials in wheels.wheel_parts(prefix, noname2_wheels):
            if part.name.startswith("FrontGuardCuff"):
                continue
            packer.hardware(*fh.finish(part, materials, fh.NONAME2_PALETTE), origin)
        half_w = 96 if prefix == "Front" else 88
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
        root / "artifacts/fleet/NONAME2-V3.blend",
        root,
        (-343, 850),
        front,
        (216, 390),
        rear,
        fork_slope=fork_slope,
        stanchions_on_slider=True,
        prepare_scene=prepare_scene,
    )
