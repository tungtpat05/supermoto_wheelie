"""Shared GLB splitter/packer and Blender assembly pipeline for rigged dirt bikes."""

import json
import struct
import subprocess
import zlib
from pathlib import Path
import numpy as np


class GlbScan:
    """Read quantized single-mesh scan attributes and metadata from a source GLB."""

    def __init__(self, path):
        raw = Path(path).read_bytes()
        length = struct.unpack_from("<I", raw, 12)[0]
        self.gltf = json.loads(raw[20 : 20 + length])
        self.binary = memoryview(raw)[28 + length :]
        self.node = self.gltf["nodes"][0]
        self.prim = self.gltf["meshes"][0]["primitives"][0]
        self.scale = np.array(self.node["scale"]) * 1000
        self.origin = np.array(self.node["translation"]) * 1000 + [0, 550, 0]

        attrs = self.prim["attributes"]
        self.pos = self.read(attrs["POSITION"], "<u2", 3)
        self.norm = self.read(attrs["NORMAL"], "i1", 3)
        self.uv = self.read(attrs["TEXCOORD_0"], "<u2", 2)
        self.tang = self.read(attrs["TANGENT"], "i1", 4) if "TANGENT" in attrs else None
        self.faces = self.read(self.prim["indices"], "<u4", 1).reshape(-1, 3)
        self.points = self.pos * self.scale + self.origin

    def read(self, i, dtype, dim):
        a = self.gltf["accessors"][i]
        v = self.gltf["bufferViews"][a["bufferView"]]
        size = np.dtype(dtype).itemsize
        return np.ndarray(
            (a["count"], dim),
            dtype,
            self.binary,
            v.get("byteOffset", 0) + a.get("byteOffset", 0),
            (v.get("byteStride", size * dim), size),
        )


class RigPacker:
    """Repack split scan pieces and Blender-generated hardware into a rigged GLB."""

    def __init__(self, scan):
        self.scan = scan
        self.g = scan.gltf
        self.data = bytearray()
        self.finishes = []

        views = self.g["bufferViews"]
        self.g.update(accessors=[], nodes=[], meshes=[], scenes=[dict(nodes=[])], scene=0, bufferViews=[])
        for image in self.g["images"]:
            v = views[image["bufferView"]]
            start = v.get("byteOffset", 0)
            image["bufferView"] = self.view(scan.binary[start : start + v["byteLength"]])

    def view(self, raw, **kwargs):
        i = len(self.g["bufferViews"])
        self.g["bufferViews"].append(dict(buffer=0, byteOffset=len(self.data), byteLength=len(raw), **kwargs))
        self.data.extend(raw)
        self.data.extend(bytes(-len(self.data) % 4))
        return i

    def attribute(self, a, kind, component, **kw):
        attrs = self.g["accessors"]
        indices = kind == "SCALAR"
        if not indices and a.shape[1] * a.itemsize % 4:
            a = np.pad(a, ((0, 0), (0, 1)))
            v = self.view(a.tobytes(), target=34962, byteStride=a.strides[0])
        else:
            v = self.view(a.tobytes(), target=34963 if indices else 34962)
        attrs.append(dict(bufferView=v, componentType=component, type=kind, count=len(a), **kw))
        return len(attrs) - 1

    def add_mesh(self, name, attrs, groups, size, **transform):
        primitives = []
        for material, indices in groups:
            short = size < 65535
            index = self.attribute(
                indices.flatten().astype("<u2" if short else "<u4"), "SCALAR", 5123 if short else 5125
            )
            primitives.append(dict(attributes=attrs, indices=index, material=material))
        i = len(self.g["meshes"])
        self.g["nodes"].append(dict(name=name, mesh=i, **transform))
        self.g["meshes"].append(dict(name=name, primitives=primitives))
        self.g["scenes"][0]["nodes"].append(i)

    def material_id(self, name, rgb, metal, rough):
        for i, material in enumerate(self.g["materials"]):
            if material.get("name") == name:
                return i
        self.g["materials"].append(
            dict(
                name=name,
                pbrMetallicRoughness=dict(
                    baseColorFactor=[*rgb, 1], metallicFactor=metal, roughnessFactor=rough
                ),
            )
        )
        return len(self.g["materials"]) - 1

    def scan_piece(self, name, mask, material_override=None, deform=None):
        s = self.scan
        vs, idx = np.unique(s.faces[mask], return_inverse=True)
        vertices = s.pos[vs]
        if deform is not None:
            vertices = deform(vs, vertices)
        attributes = dict(
            POSITION=self.attribute(
                vertices, "VEC3", 5123, min=vertices.min(0).tolist(), max=vertices.max(0).tolist()
            ),
            NORMAL=self.attribute(s.norm[vs], "VEC3", 5120, normalized=True),
            TEXCOORD_0=self.attribute(s.uv[vs], "VEC2", 5123, normalized=True),
        )
        if s.tang is not None:
            attributes["TANGENT"] = self.attribute(s.tang[vs], "VEC4", 5120, normalized=True)
        finish = self.material_id(*material_override) if material_override is not None else 0
        self.add_mesh(
            name,
            attributes,
            [(finish, idx)],
            len(vertices),
            scale=s.node["scale"],
            translation=s.node["translation"],
        )

    def finish_texture(self):
        def chunk(tag, payload):
            return (
                struct.pack(">I", len(payload))
                + tag
                + payload
                + struct.pack(">I", zlib.crc32(tag + payload))
            )

        width = 32
        assert len(self.finishes) <= width
        pixels = np.zeros((width, 3), dtype="u1")
        pixels[: len(self.finishes), 1:] = np.rint(np.array(self.finishes) * 255)
        png = (
            bytes.fromhex("89504e470d0a1a0a")
            + chunk(b"IHDR", struct.pack(">2I5B", width, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes([0]) + pixels.tobytes()))
            + chunk(b"IEND", b"")
        )
        self.g["images"].append(dict(name="Bike finishes", bufferView=self.view(png), mimeType="image/png"))
        self.g.setdefault("samplers", []).append(dict(magFilter=9728, minFilter=9728))
        self.g["textures"].append(dict(source=len(self.g["images"]) - 1, sampler=len(self.g["samplers"]) - 1))
        index = self.material_id("Machined hardware", (1, 1, 1), 1, 1)
        self.g["materials"][index]["pbrMetallicRoughness"]["metallicRoughnessTexture"] = dict(
            index=len(self.g["textures"]) - 1
        )

    def hardware(self, part, materials, center):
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
            POSITION=self.attribute(
                coords, "VEC3", 5126, min=coords.min(0).tolist(), max=coords.max(0).tolist()
            ),
            NORMAL=self.attribute(unique[:, 1:4].astype("i1"), "VEC3", 5120, normalized=True),
        )
        if mixed:
            colors = np.array([(*rgb, 1) for _, rgb, _, _ in materials])[unique[:, 4]]
            attrs["COLOR_0"] = self.attribute(np.rint(colors * 255).astype("u1"), "VEC4", 5121, normalized=True)
            texels = []
            for _, _, metal, rough in materials:
                if (rough, metal) not in self.finishes:
                    self.finishes.append((rough, metal))
                texels.append(((self.finishes.index((rough, metal)) + 0.5) / 32, 0.5))
            uv = np.array(texels)[unique[:, 4]]
            attrs["TEXCOORD_0"] = self.attribute(np.rint(uv * 65535).astype("<u2"), "VEC2", 5123, normalized=True)
            finish = self.material_id("Machined hardware", (1, 1, 1), 1, 1)
        else:
            finish = self.material_id(*materials[0])
        self.add_mesh(part.name, attrs, [(finish, indices)], len(coords), translation=center)

    def lathe(self, name, center, sections, material, steps=64, slope=None):
        phi = np.arange(steps) * 2 * np.pi / steps
        rings = [np.column_stack([np.cos(phi) * r, np.sin(phi) * r, np.full(steps, z)]) for r, z in sections]
        quads = np.concatenate(
            [
                np.stack([a, np.roll(a, -1, 0), np.roll(b, -1, 0), b], axis=1)
                for a, b in zip(rings, rings[1:] + rings[:1])
            ]
        )
        if slope is not None:
            c = 1 / np.hypot(1, slope)
            quads = quads @ np.array([[c, -slope * c, 0], [0, 0, -1], [slope * c, c, 0]])
        quads += center
        normals = np.cross(quads[:, 1] - quads[:, 0], quads[:, 3] - quads[:, 0])
        normals /= np.maximum(1e-9, np.linalg.norm(normals, axis=1, keepdims=True))
        vertices = (quads.reshape(-1, 3) - [0, 550, 0]) * 0.001
        idx = np.arange(len(quads))[:, None] * 4 + [0, 1, 2, 0, 2, 3]
        attrs = dict(
            POSITION=self.attribute(
                vertices.astype("<f4"),
                "VEC3",
                5126,
                min=vertices.min(0).tolist(),
                max=vertices.max(0).tolist(),
            ),
            NORMAL=self.attribute(
                np.repeat(np.rint(normals * 127).astype("i1"), 4, axis=0), "VEC3", 5120, normalized=True
            ),
        )
        self.add_mesh(name, attrs, [(self.material_id(*material), idx)], len(vertices))

    def write(self, target):
        self.finish_texture()
        self.g["buffers"] = [dict(byteLength=len(self.data))]
        header = json.dumps(self.g, separators=(",", ":")).encode()
        header += b" " * (-len(header) % 4)
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            struct.pack("<4sIII4s", b"glTF", 2, len(header) + len(self.data) + 28, len(header), b"JSON")
            + header
            + struct.pack("<I4s", len(self.data), b"BIN\0")
            + self.data
        )
        return target


def chain_assembly(scene, arm, root, rear_rel_m, chain_x_m=0.059):
    import bpy
    from mathutils import Matrix

    rx, ry, rz = rear_rel_m
    export = f"""
        import * as T from 'three';
        import {{ DriveChain }} from './src/game/DriveChain.ts';
        const arm = new T.Group();
        new DriveChain(arm, new T.Vector3({rx},{ry},{rz}), new T.Mesh(), {chain_x_m});
        console.log(JSON.stringify(Array.from(arm.getObjectByName('RearChain').instanceMatrix.array)));
    """
    transforms = json.loads(
        subprocess.check_output(["node", "--input-type=module", "-e", export], cwd=root)
    )
    template = scene.objects["ChainLink"]
    link = template.data
    link.transform(Matrix.Rotation(-np.pi / 2, 4, "X"))
    bpy.data.objects.remove(template, do_unlink=True)
    chain = bpy.data.collections.new("Drive chain")
    scene.collection.children.link(chain)
    # Swingarm-local game axes (left, up, forward) -> Blender scan axes.
    basis = Matrix(((0, 0, -1, 0), (-1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    for i, matrix in enumerate(np.array(transforms).reshape(-1, 4, 4)):
        item = bpy.data.objects.new(f"Link_{i:03}", link)
        chain.objects.link(item)
        item.parent = arm
        item.matrix_basis = basis @ Matrix(matrix.T.tolist())


def assembly(
    target,
    blend_out,
    root,
    headstock,
    front,
    arm_pivot,
    rear,
    fork_slope=0.505,
    chain_x_m=0.059,
    stanchions_on_slider=False,
    prepare_scene=None,
):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(target))
    scene = bpy.context.scene

    def joint(name, center, parts, parent=None):
        pivot = bpy.data.objects.new(name, None)
        scene.collection.objects.link(pivot)
        pivot.empty_display_size = 0.045
        if name in ("Headstock", "Fork"):
            pivot.rotation_euler.y = np.arctan(fork_slope)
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

    stanchions = ["LeftStanchion", "RightStanchion"]
    steer = joint("Headstock", headstock, ["Steering"] + ([] if stanchions_on_slider else stanchions))
    slider = joint(
        "Fork",
        front,
        ["Slider", "FrontCaliper", "FrontAxle", "FrontSpindle", "FrontBracket", "FrontGuardCuff"]
        + (stanchions if stanchions_on_slider else []),
        steer,
    )
    arm = joint(
        "Arm",
        arm_pivot,
        ["Swingarm", "RearCaliper", "RearAxle", "RearSpindle", "RearBracket", "RearAdjuster"],
    )
    for prefix, center, parent in [("Front", front, slider), ("Rear", rear, arm)]:
        children = [
            prefix + s for s in ["Tyre", "Rim", "Spokes", "Hub", "Disc", "Track", "Channel", "Nipples"]
        ]
        if prefix == "Rear":
            children += ["RearSprocket", "RearSprocketHardware"]
        joint(prefix + "Wheel", center, children, parent)
    rear_rel_m = (0.0, (rear[1] - arm_pivot[1]) / 1000, -(rear[0] - arm_pivot[0]) / 1000)
    chain_assembly(scene, arm, root, rear_rel_m, chain_x_m)
    if prepare_scene:
        prepare_scene(scene)
    bpy.ops.file.pack_all()
    out = Path(blend_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
