"""Run with Blender in background after rebuild.py."""
import bpy
import bmesh
import json
from pathlib import Path
from mathutils import Vector

root = Path(__file__).resolve().parents[2]
work = root / 'artifacts/rider-v2'
data = json.loads((work/'mesh.json').read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def point(p):
    x, y, z = p
    return Vector((x, -z, y)) * .001


arm = bpy.data.armatures.new('FOX V2')
rig = bpy.data.objects.new('RiderRig', arm)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
rig.show_in_front = True
arm.display_type = 'STICK'
bpy.ops.object.mode_set(mode='EDIT')
for name, (parent, head, tail) in data['bones'].items():
    bone = arm.edit_bones.new(name)
    bone.head, bone.tail = point(head), point(tail)
    if parent:
        bone.parent = arm.edit_bones[parent]
bpy.ops.object.mode_set(mode='OBJECT')

mesh = bpy.data.meshes.new('FOX race kit')
mesh.from_pydata([point(p) for p in data['verts']], [], data['faces'])
uv = mesh.uv_layers.new(name='FOX')
uv.data.foreach_set('uv', [f for pair in data['uv'] for f in pair])
bm = bmesh.new()
bm.from_mesh(mesh)
bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
assert all(e.is_manifold for e in bm.edges)
assert all(f.calc_area() > 1.e-11 for f in bm.faces)
bm.to_mesh(mesh)
bm.free()
mesh.polygons.foreach_set('use_smooth', [True]*len(mesh.polygons))
mesh.update()
body = bpy.data.objects.new('FoxRider', mesh)
scene.collection.objects.link(body)
body.parent = rig
body.modifiers.new('FOX skin', 'ARMATURE').object = rig
groups = {name: body.vertex_groups.new(name=name) for name in data['bones']}
for i, weights in enumerate(data['weights']):
    assert len(weights) <= 4 and abs(sum(weights.values())-1) < 1.e-6
    for key, value in weights.items():
        if value > 0:
            groups[key].add([i], value, 'REPLACE')

mat = bpy.data.materials.new('FOX monochrome')
mat.use_nodes = True
mesh.materials.append(mat)
nodes, links = mat.node_tree.nodes, mat.node_tree.links
shader = nodes.get('Principled BSDF')
shader.inputs['Roughness'].default_value = .76
for key in ['fox', 'normal']:
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(str(work/(key+'.png')))
    tex.location = (-800, 220 if key == 'fox' else -100)
    if key == 'normal':
        tex.image.colorspace_settings.name = 'Non-Color'
        nm = nodes.new('ShaderNodeNormalMap')
        nm.location = (-470, -120)
        links.new(tex.outputs['Color'], nm.inputs['Color'])
        links.new(nm.outputs['Normal'], shader.inputs['Normal'])
    else:
        links.new(tex.outputs['Color'], shader.inputs['Base Color'])
    tex.image.pack()

bpy.ops.wm.save_as_mainfile(filepath=str(work/'RiderV2.blend'))
bpy.ops.export_scene.gltf(filepath=str(root/'src/assets/glbmodel/rider/fox_rider_v2.glb'),
                          export_format='GLB', export_animations=False, export_tangents=True,
                          export_image_format='WEBP', export_image_quality=94)

