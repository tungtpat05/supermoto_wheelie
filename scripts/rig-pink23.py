"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-pink23.py
Requires Node and the project dependencies for the editable chain.
Split the fused Pink Thunder 23 (YZ250 2-stroke) scan in millimetres, preserve
quantized attributes and WebP maps, and rebuild V3 suspension, wheels and factory finishes.
"""

import subprocess
import sys
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(root / "scripts"))
import bike_wheels as wheels
from pink_fork import build_fork
from pink_hardware import finish
from pink_hardware import rim as rolled_rim
from pink_tyres import rubber, tyre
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
split(
    "WheelInteriorDiscard",
    (((rf < 224) | (rr < 196)) & (width < 56))
    | ((x > -565) & (x < -515) & (y > 575) & (y < 605) & (z > 18)),
)
split("Frame", free)

# Keep the actual painted beam (both sides), including the GOOD VIBES UVs.
# V2 replaced ~350 mm of it with flat stock. Only replace the fused axle boss.
arm_top = 405 - 0.326 * (x - 400) + np.where(z > 0, 9, 2)
arm_bottom = 328 - 0.18 * (x - 400) - np.where(z > 0, 11, 3)
beam = (
    (x > 245)
    & (x < 614)
    & (width > 82)
    & (width < 126)
    & (y > arm_bottom)
    & (y < np.minimum(arm_top, 434))
)
parts["Frame"] &= ~beam
parts["Swingarm"] = beam
# Clear old brake line/chain bridges at the rotating tyre boundary.
parts["Frame"] &= ~((rr < 288) & (width < 55) & (x > 390) & (y < 569))
parts["Frame"] &= ~((x > 315) & (x < 331) & (y > 330) & (y < 348) & (z > 31) & (z < 47))
# The wide clamp cheeks and trailing pink fender were clipped onto Frame.
# Limit the flood fill to the nose. Only transfer islands with no connection
# to the chassis; co-located UV splits count as one vertex.
upper = (
    parts["Frame"]
    & (x < -310)
    & (y > 770)
    & (width < np.where(y > 844, 135, 126))
    & (abs(fork) < np.where(y > 844, 75, 50))
)
parts["Steering"] |= upper
parts["Frame"] &= ~upper
shroud = parts["Steering"] & (fork > 80) & (y > 770) & (y < 860) & (width > 60)
parts["Frame"] |= shroud
parts["Steering"] &= ~shroud


def attach_fender():
    candidates = np.flatnonzero(parts["Frame"] & (x < -205) & (y > 495))
    faces = scan.faces[candidates]
    pos = scan.pos[faces].astype(np.uint64)
    key = pos[:, :, 0] + (pos[:, :, 1] << 16) + (pos[:, :, 2] << 32)
    unique, idx = np.unique(key, return_inverse=True)
    idx = idx.reshape(-1, 3)
    rooted = np.zeros(len(unique), bool)
    rooted[idx[(x[candidates] > -220) | (y[candidates] < 515)]] = True
    while True:
        touching = rooted[idx].any(1)
        if np.all(rooted[idx[touching]]):
            break
        rooted[idx[touching]] = True
    moving = candidates[~touching]
    assert np.all((x[moving] < -228) & (width[moving] < 68)), "Unexpected disconnected chassis part"
    parts["Frame"][moving] = False
    parts["Steering"][moving] = True


dx, dy = x - front[0], y - front[1]
parts["Slider"] &= (
    (fork < 0) & (t_guard < 0) & np.where(z > 0, dy + fork_slope * (dx - 35.8) > 58, dy > 28)
)


def axle_x(x):
    # Compress the stock billet's long front section into the joint under the decal.
    return x if x >= -56 else -56 + (x + 56) * 0.111


def pink_swingarm_section(pos_x, sign):
    x = axle_x(pos_x)
    top = 25 - 0.325 * x + (3 if sign > 0 else 0)
    bottom = -16 - 0.18 * x - (4 if sign > 0 else 0)
    if x > 20:
        top, bottom = {21: (20, -21), 26: (17, -18), 30: (14, -15), 32: (11, -11)}[pos_x]
    outer = 104 + min(1, max(0, (-x - 55) / 17)) * 1.9
    return top, bottom, outer, outer - 27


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
    rear_hose_pts=((-137, 69, -93), (-340, 133, -94)),
    swingarm_section=pink_swingarm_section,
)


def pack_detail_levels(packer, name):
    # Only the scanned chassis and steering group use reduced LODs. The
    # mechanical interfaces, tyre tread and hardware keep the same geometry.
    vs, idx = np.unique(scan.faces[parts[name]], return_inverse=True)
    raw = scan.points[vs].astype("<f4").tobytes()
    attributes = np.column_stack((scan.norm[vs] / 127, scan.uv[vs] / 4095))
    raw += attributes.astype("<f4").tobytes() + idx.astype("<u4").tobytes()
    data = subprocess.check_output(
        ["node", str(root / "scripts/pink_lod.mjs"), str(len(vs))], input=raw, cwd=root
    )
    stream = np.frombuffer(data, dtype="<u4")
    for suffix in ("", "Far"):
        count = int(stream[0])
        ids, faces = np.unique(stream[1 : 1 + count], return_inverse=True)
        stream = stream[count + 1 :]
        keep = vs[ids]
        pos = scan.pos[keep]
        print(name + suffix, count // 3, "triangles")
        attrs = {
            "POSITION": packer.attribute(
                pos, "VEC3", 5123, min=pos.min(0).tolist(), max=pos.max(0).tolist()
            ),
            "NORMAL": packer.attribute(scan.norm[keep], "VEC3", 5120, normalized=True),
            "TEXCOORD_0": packer.attribute(scan.uv[keep], "VEC2", 5123, normalized=True),
        }
        packer.add_mesh(
            name + suffix,
            attrs,
            [(0, faces)],
            len(pos),
            scale=scan.node["scale"],
            translation=scan.node["translation"],
        )


def prepare_scene(scene):
    import bpy

    # The editable file only needs one instance of the frame and bars.
    for name in ("FrameFar", "SteeringFar"):
        bpy.data.objects.remove(scene.objects[name], do_unlink=True)
    seals = scene.objects["ForkSeals"]
    seals.parent = scene.objects["Headstock"]
    seals.matrix_parent_inverse = seals.parent.matrix_world.inverted()


def build(out_path=assets / "rigged/pink_thunder_23.glb"):
    packer = RigPacker(scan)
    print("Fork fit", build_fork(scan, parts, packer, pink_wheels))
    attach_fender()
    for name in ["Frame", "Steering"]:
        pack_detail_levels(packer, name)
    packer.scan_piece("Swingarm", parts["Swingarm"])
    rubber_id = rubber(packer)
    for prefix, center in [("Front", front), ("Rear", rear)]:
        origin = [center[0] * 0.001, center[1] * 0.001 - 0.55, 0]
        tyre(packer, prefix, center, rubber_id)
        packer.hardware(*rolled_rim(prefix), origin)
        for part, materials in wheels.wheel_parts(prefix, pink_wheels):
            if part.name.startswith("FrontGuardCuff"):
                continue
            if part.name == "RearAxle":
                for vert in part.vertices:
                    vert.co.x = axle_x(vert.co.x * 1000) * 0.001
                part.update()
            packer.hardware(*finish(part, materials), origin)
        half_w = 98 if prefix == "Front" else 90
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
        root / "artifacts/pink-v3/PINK23-V3.blend",
        root,
        (-342, 860),
        front,
        (215, 415),
        rear,
        fork_slope=fork_slope,
        stanchions_on_slider=True,
        prepare_scene=prepare_scene,
    )
