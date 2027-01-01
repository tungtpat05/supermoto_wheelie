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
import fleet_hardware as fh
from fleet_fork import ForkSpec, build_fork
from fleet_tyres import resample_tyre, rubber
from ktm_f_cockpit import build_cockpit, build_steering_neck, clean_stock_cockpit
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
# Exact fork-frame coordinates matching ktmf_fork (u < 0 forward of fork tubes, s > 0 up along fork)
_fnorm = float(np.hypot(1.0, fork_slope))
_fax = np.array([fork_slope, 1.0]) / _fnorm
_fnx = np.array([1.0, -fork_slope]) / _fnorm
_pseal = np.array(front, dtype=float) + 30.0 * _fnx + 299.6 * _fax
_df = np.column_stack((x, y)) - _pseal
u_f = _df @ _fnx
s_f = _df @ _fax
mask_s_top = 531.8 + 11.5 * np.clip(width / 96.0, 0.0, 1.0)
slider = ((t_seal < 0) | ((t_seal < 30) & (fork < -32.5))) & (y > 240) & (x < -405) & (width > 34)
split("Slider", slider & (abs(fork) < 76))
split(
    "Steering",
    # 1. Front fender & lower nose strictly forward of fork tubes / frame
    ((x < -435) & (y > 670) & (width < 105))
    | ((x < -380) & (y > 765) & (u_f < 10.0) & (width < 92))
    # 2. Complete OEM headlight mask (orange surround, white lens, black crown, wraparound sides)
    | ((u_f < -42.0) & (s_f >= 315.0) & (s_f <= mask_s_top) & (width < 128.0))
    | ((u_f < -26.0) & (s_f >= 355.0) & (s_f <= np.minimum(mask_s_top, 495.0)) & (width >= 58.0) & (width < 128.0))
    # 3. Left & right upper fork outer tubes ONLY (keep center head tube & gussets rigidly on Frame!)
    | ((np.abs(u_f) < 34.0) & (t_seal >= 0) & (s_f < 450.0) & (width > 54.0) & (width < 118.0))
    # 4. Lower front fender rear mounting bridge under lower clamp (strictly forward/below head tube)
    | ((u_f < -4.0) & (s_f >= 235.0) & (s_f <= 345.0) & (width < 58.0))
    # 5. Old stock outer handlebars/handguards (stripped by clean_stock_cockpit)
    | ((y > 955.0) & (width > 110.0)),
)
split("WheelInteriorDiscard", ((rf < 228) | (rr < 208)) & (width < 58))
split("Frame", free)

parts["Swingarm"] &= (x < 312) & (y > 342)
# Remove floating black sliver left in Frame between the forks under fender near seal height.
parts["Frame"] &= ~((x < -360) & (y > 460) & (y < 640) & (width < 52))
dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (fork < 0) & np.where(z > 0, dy + fork_slope * (dx - 41) > 62, dy > 28)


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
    swingarm_mat=fh.AXLE_METAL_SILVER,
)

ktmf_fork = ForkSpec(
    front=front,
    fork_slope=fork_slope,
    u_seal=30.0,
    s_seal=299.6,
    s_guard=-52.0,
    z_left=84.3,
    z_right=-84.5,
    r_out=24.8,
    r_in=19.0,
    s_bot=-262.0,
    s_top=36.0,
    guard_s_lo=-225.0,
    guard_s_hi=-65.0,
    cuff_s0=-256.0,
    cuff_z_min=68.0,
)


def prepare_scene(scene):
    headstock = scene.objects["Headstock"]
    for name in ("ForkSeals", "Cockpit", "TftScreen"):
        obj = scene.objects[name]
        obj.parent = headstock
        obj.matrix_parent_inverse = headstock.matrix_world.inverted()


def build(out_path=assets / "rigged/ktm_exc_f_450.glb"):
    packer = RigPacker(scan)
    print("Cockpit cut", clean_stock_cockpit(scan, parts, ktmf_fork))
    print("Fork fit", build_fork(scan, parts, packer, ktmf_wheels, ktmf_fork, fh.KTM_F_PALETTE))
    print("Cockpit", build_cockpit(packer, ktmf_fork, scan=scan, parts=parts))
    print("SteeringNeck", build_steering_neck(packer, ktmf_fork))
    for name in ["Frame", "Steering", "Swingarm"]:
        packer.scan_piece(
            name,
            parts[name],
            material_override=fh.AXLE_METAL_SILVER if name == "Swingarm" else None,
        )
    rubber_id = rubber(packer)
    for prefix, center, bead, target, half, bore in [
        ("Front", front, 248, 305.2, 38.3, 225),
        ("Rear", rear, 230, 290.9, 48.8, 205),
    ]:
        origin = [center[0] * 0.001, center[1] * 0.001 - 0.55, 0]
        resample_tyre(packer, prefix, center, rubber_id, bead, target, half, z_clip=68.0)
        packer.hardware(*fh.rim(prefix, bead, bore, half, fh.KTM_F_PALETTE), origin)
        for part, materials in wheels.wheel_parts(prefix, ktmf_wheels):
            if part.name.startswith("FrontGuardCuff"):
                continue
            packer.hardware(*fh.finish(part, materials, fh.KTM_F_PALETTE), origin)
        half_w = 96 if prefix == "Front" else 100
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
        root / "artifacts/fleet/KTM-EXCF450-V3.blend",
        root,
        (-275, 860),
        front,
        (210, 412),
        rear,
        fork_slope=fork_slope,
        stanchions_on_slider=True,
        prepare_scene=prepare_scene,
    )
