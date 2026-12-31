"""Run blender -b --factory-startup --python-exit-code 1 -P scripts/rig-fantic.py
Requires Node 24 and the project dependencies for the editable chain.
Split the fused Fantic scan in millimetres. Keep the original quantized attributes,
UV seams and embedded WebP maps. Also produce an editable Blender assembly.
"""

from pathlib import Path
import sys
import json
import struct
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(root / "scripts"))
import fantic_wheels as wheels

assets = root / "src/assets/glbmodel"
source = (assets / "bike/fantic_xxf_450.glb").read_bytes()
length = struct.unpack_from("<I", source, 12)[0]
g = json.loads(source[20 : 20 + length])
binary = memoryview(source)[28 + length :]
node = g["nodes"][0]
scale = np.array(node["scale"]) * 1000
origin = np.array(node["translation"]) * 1000 + [0, 550, 0]


def read(i, dtype, dim):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    size = np.dtype(dtype).itemsize
    return np.ndarray(
        (a["count"], dim),
        dtype,
        binary,
        v.get("byteOffset", 0) + a.get("byteOffset", 0),
        (v.get("byteStride", size * dim), size),
    )


pos, norm, uv = read(0, "<u2", 3), read(1, "i1", 3), read(2, "<u2", 2)
faces = read(3, "<u4", 1).reshape(-1, 3)
points = pos * scale + origin
x, y, z = points[faces].mean(1).T
width = abs(z + 2)
front = (-649.4, 302.9)
rear = (652.7, 294.9)
rf = np.hypot(x - front[0], y - front[1])
rr = np.hypot(x - rear[0], y - rear[1])
parts = {}
free = np.ones(len(faces), bool)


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

# Repack small independent accessors so each part has its own accurate bounds.
data = bytearray()


def view(raw, **kwargs):
    i = len(g["bufferViews"])
    g["bufferViews"].append(dict(buffer=0, byteOffset=len(data), byteLength=len(raw), **kwargs))
    data.extend(raw)
    data.extend(bytes(-len(data) % 4))
    return i


def attribute(a, kind, component, **kw):
    attrs = g["accessors"]
    indices = kind == "SCALAR"
    if not indices and a.shape[1] * a.itemsize % 4:
        a = np.pad(a, ((0, 0), (0, 1)))
        v = view(a.tobytes(), target=34962, byteStride=a.strides[0])
    else:
        v = view(a.tobytes(), target=34963 if indices else 34962)
    attrs.append(dict(bufferView=v, componentType=component, type=kind, count=len(a), **kw))
    return len(attrs) - 1


# Keep the OEM UVs, normals and scale for surfaces remaining in the scan.
def scan_piece(name, mask):
    vs, idx = np.unique(faces[mask], return_inverse=True)
    vertices = pos[vs]
    if name == "Slider":
        # Blend the trimmed fork protector into its new cuff and relieve the
        # inner face around the rotor. Work in the front axle coordinate frame.
        center = np.array([*front, 0])
        q = points[vs] - center
        dx, dy, dz = q.T
        u, t = (dx - 39 - 0.505 * dy) / 1.12, (dy + 0.505 * (dx - 39)) / 1.12
        wt = np.where((dz > 0) & (u < 51), np.clip((89 - t) / 21, 0, 1), 0)
        change = wt * np.clip(1 - 26 / np.maximum(0.01, np.hypot(u, dz - 79)), 0, 1)
        dx -= u * change / 1.12
        dy += 0.505 * u * change / 1.12
        dz += (79 - dz) * change
        dz += np.where(dz > 0, np.maximum(66 - dz, 0) * np.clip((156 - np.hypot(dx, dy)) / 26, 0, 1), 0)
        vertices = np.rint((q + center - origin) / scale).astype("<u2")
    attributes = dict(
        POSITION=attribute(
            vertices, "VEC3", 5123, min=vertices.min(0).tolist(), max=vertices.max(0).tolist()
        ),
        NORMAL=attribute(norm[vs], "VEC3", 5120, normalized=True),
        TEXCOORD_0=attribute(uv[vs], "VEC2", 5123, normalized=True),
    )
    finish = material_id(*wheels.armFinish) if name == "Swingarm" else 0
    add_mesh(
        name,
        attributes,
        [(finish, idx)],
        len(vertices),
        scale=node["scale"],
        translation=node["translation"],
    )


def add_mesh(name, attrs, groups, size, **transform):
    primitives = []
    for material, indices in groups:
        short = size < 65535
        index = attribute(
            indices.flatten().astype("<u2" if short else "<u4"), "SCALAR", 5123 if short else 5125
        )
        primitives.append(dict(attributes=attrs, indices=index, material=material))
    i = len(g["meshes"])
    g["nodes"].append(dict(name=name, mesh=i, **transform))
    g["meshes"].append(dict(name=name, primitives=primitives))
    g["scenes"][0]["nodes"].append(i)


def material_id(name, rgb, metal, rough):
    for i, material in enumerate(g["materials"]):
        if material.get("name") == name:
            return i
    g["materials"].append(
        dict(
            name=name,
            pbrMetallicRoughness=dict(
                baseColorFactor=[*rgb, 1], metallicFactor=metal, roughnessFactor=rough
            ),
        )
    )
    return len(g["materials"]) - 1


# Pack the metal/roughness pairs into one row of texels. Each machined
# component then needs one draw, even with differently polished faces.
finishes = []


def finish_texture():
    import zlib

    def chunk(tag, payload):
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload))
        )

    width = 32
    assert len(finishes) <= width
    pixels = np.zeros((width, 3), dtype="u1")
    pixels[: len(finishes), 1:] = np.rint(np.array(finishes) * 255)
    png = (
        bytes.fromhex("89504e470d0a1a0a")
        + chunk(b"IHDR", struct.pack(">2I5B", width, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes([0]) + pixels.tobytes()))
        + chunk(b"IEND", b"")
    )
    g["images"].append(dict(name="Fantic finishes", bufferView=view(png), mimeType="image/png"))
    g.setdefault("samplers", []).append(dict(magFilter=9728, minFilter=9728))
    g["textures"].append(dict(source=len(g["images"]) - 1, sampler=len(g["samplers"]) - 1))
    index = material_id("Machined hardware", (1, 1, 1), 1, 1)
    g["materials"][index]["pbrMetallicRoughness"]["metallicRoughnessTexture"] = dict(
        index=len(g["textures"]) - 1
    )


def hardware(part, materials, center):
    # Blender split normals keep the machined edges sharp. Share vertex
    # buffers across finishes, splitting vertices only on material seams.
    def read_array(collection, key, dim, dtype):
        values = np.empty(len(collection) * dim, dtype)
        collection.foreach_get(key, values)
        return values.reshape(-1, dim)

    corners = read_array(part.loop_triangles, "loops", 3, "i").ravel()
    vertex = read_array(part.loops, "vertex_index", 1, "i")[corners]
    normals = np.rint(read_array(part.corner_normals, "vector", 3, "f")[corners] * 127).astype("i1")
    ids = read_array(part.loop_triangles, "material_index", 1, "i").ravel()
    keys = np.column_stack((vertex, normals))
    mixed = len(materials) > 1
    if mixed:
        keys = np.column_stack((keys, ids.repeat(3)))
    unique, indices = np.unique(keys, axis=0, return_inverse=True)
    coords = read_array(part.vertices, "co", 3, "f")[unique[:, 0]]
    attrs = dict(
        POSITION=attribute(coords, "VEC3", 5126, min=coords.min(0).tolist(), max=coords.max(0).tolist()),
        NORMAL=attribute(unique[:, 1:4].astype("i1"), "VEC3", 5120, normalized=True),
    )
    if mixed:
        colors = np.array([(*rgb, 1) for _, rgb, _, _ in materials])[unique[:, 4]]
        attrs["COLOR_0"] = attribute(np.rint(colors * 255).astype("u1"), "VEC4", 5121, normalized=True)
        texels = []
        for _, _, metal, rough in materials:
            if (rough, metal) not in finishes:
                finishes.append((rough, metal))
            texels.append(((finishes.index((rough, metal)) + 0.5) / 32, 0.5))
        uv = np.array(texels)[unique[:, 4]]
        attrs["TEXCOORD_0"] = attribute(np.rint(uv * 65535).astype("<u2"), "VEC2", 5123, normalized=True)
        finish = material_id("Machined hardware", (1, 1, 1), 1, 1)
    else:
        finish = material_id(*materials[0])
    groups = [(finish, indices)]
    add_mesh(part.name, attrs, groups, len(coords), translation=center)


def lathe(name, center, sections, steps=64, tilt=False):
    # Closed profile around an axle or a fork tube.
    phi = np.arange(steps) * 2 * np.pi / steps
    rings = [np.column_stack([np.cos(phi) * r, np.sin(phi) * r, np.full(steps, z)]) for r, z in sections]
    quads = np.concatenate(
        [
            np.stack([a, np.roll(a, -1, 0), np.roll(b, -1, 0), b], axis=1)
            for a, b in zip(rings, rings[1:] + rings[:1])
        ]
    )
    if tilt:
        c = 1 / np.hypot(1, 0.505)
        quads = quads @ np.array([[c, -0.505 * c, 0], [0, 0, -1], [0.505 * c, c, 0]])
    quads += center
    normals = np.cross(quads[:, 1] - quads[:, 0], quads[:, 3] - quads[:, 0])
    normals /= np.maximum(1e-9, np.linalg.norm(normals, axis=1, keepdims=True))
    vertices = (quads.reshape(-1, 3) - [0, 550, 0]) * 0.001
    idx = np.arange(len(quads))[:, None] * 4 + [0, 1, 2, 0, 2, 3]
    attrs = dict(
        POSITION=attribute(
            vertices.astype("<f4"),
            "VEC3",
            5126,
            min=vertices.min(0).tolist(),
            max=vertices.max(0).tolist(),
        ),
        NORMAL=attribute(
            np.repeat(np.rint(normals * 127).astype("i1"), 4, axis=0), "VEC3", 5120, normalized=True
        ),
    )
    add_mesh(name, attrs, [(material_id(*wheels.steel), idx)], len(vertices))


def build():
    views = g["bufferViews"]
    g.update(accessors=[], nodes=[], meshes=[], scenes=[dict(nodes=[])], scene=0, bufferViews=[])
    for image in g["images"]:
        v = views[image["bufferView"]]
        start = v.get("byteOffset", 0)
        image["bufferView"] = view(binary[start : start + v["byteLength"]])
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
        scan_piece(name, parts[name])
    for prefix, center in [("Front", front), ("Rear", rear)]:
        for part, materials in wheels.wheel_parts(prefix):
            hardware(part, materials, [center[0] * 0.001, center[1] * 0.001 - 0.55, 0])
        lathe(prefix + "Spindle", [*center, 0], [(13, -89), (13, 89), (1, 89), (1, -89)])
    hardware(*wheels.chain_link(), [0, 0, 0])
    for side, z in [("Left", 74), ("Right", -78)]:
        lathe(side + "Stanchion", [-469, 555, z], [(19, -75), (19, 42), (15, 42), (15, -75)], 32, True)
    finish_texture()
    g["buffers"] = [dict(byteLength=len(data))]
    header = json.dumps(g, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    target = assets / "rigged/fantic_xxf_450.glb"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(
        struct.pack("<4sIII4s", b"glTF", 2, len(header) + len(data) + 28, len(header), b"JSON")
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )
    return target


def chain_assembly(scene, arm):
    # Share both the link geometry and pitch with the game. The GLB deliberately
    # omits this assembly: in Three it is a single GPU-instanced draw.
    import bpy
    import subprocess
    from mathutils import Matrix

    export = """
        import * as T from 'three';
        import { DriveChain } from './src/game/DriveChain.ts';
        const arm = new T.Group();
        new DriveChain(arm, new T.Vector3(0,-.1181,-.4577), new T.Mesh());
        console.log(JSON.stringify(Array.from(arm.getObjectByName('RearChain').instanceMatrix.array)));
    """
    transforms = json.loads(
        subprocess.check_output(["node", "--input-type=module", "-e", export], cwd=root)
    )
    template = scene.objects["ChainLink"]
    link = template.data
    link.transform(Matrix.Rotation(-np.pi / 2, 4, "X"))
    bpy.data.objects.remove(template, do_unlink=True)
    chain = bpy.data.collections.new("Fantic drive chain")
    scene.collection.children.link(chain)
    # Swingarm-local game axes (left, up, forward) -> Blender scan axes.
    basis = Matrix(((0, 0, -1, 0), (-1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    for i, matrix in enumerate(np.array(transforms).reshape(-1, 4, 4)):
        item = bpy.data.objects.new(f"Link_{i:03}", link)
        chain.objects.link(item)
        item.parent = arm
        item.matrix_basis = basis @ Matrix(matrix.T.tolist())


def assembly(target):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(target))
    scene = bpy.context.scene

    def joint(name, center, parts, parent=None):
        pivot = bpy.data.objects.new(name, None)
        scene.collection.objects.link(pivot)
        pivot.empty_display_size = 0.045
        if name in ("Headstock", "Fork"):
            pivot.rotation_euler.y = np.arctan(0.505)
        pivot.location = center[0] / 1000, 0, center[1] / 1000 - 0.55
        if parent:
            pivot.parent = parent
            pivot.matrix_parent_inverse = parent.matrix_world.inverted()
        bpy.context.view_layer.update()
        for part in parts:
            item = scene.objects[part]
            item.parent = pivot
            item.matrix_parent_inverse = pivot.matrix_world.inverted()
        return pivot

    steer = joint("Headstock", (-330, 860), ["Steering", "LeftStanchion", "RightStanchion"])
    slider = joint(
        "Fork",
        front,
        ["Slider", "FrontCaliper", "FrontAxle", "FrontSpindle", "FrontBracket", "FrontGuardCuff"],
        steer,
    )
    arm = joint(
        "Arm",
        (195, 413),
        ["Swingarm", "RearCaliper", "RearAxle", "RearSpindle", "RearBracket", "RearAdjuster"],
    )
    for prefix, center, parent in [("Front", front, slider), ("Rear", rear, arm)]:
        children = [
            prefix + s for s in ["Tyre", "Rim", "Spokes", "Hub", "Disc", "Track", "Channel", "Nipples"]
        ]
        if prefix == "Rear":
            children += ["RearSprocket", "RearSprocketHardware"]
        joint(prefix + "Wheel", center, children, parent)
    chain_assembly(scene, arm)
    bpy.ops.file.pack_all()
    out = root / "artifacts/fantic/game/Fantic-XXF450-V2.blend"
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)


if __name__ == "__main__":
    assembly(build())
