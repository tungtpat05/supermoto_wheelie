"""Create an editable Blender inspection scene from the exact in-game GLB."""
from pathlib import Path
import sys
import bpy
from mathutils import Vector, Quaternion

model, dest = [str(Path(p).resolve()) for p in sys.argv[sys.argv.index('--')+1:]]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=model)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.render.fps = 30
scene.frame_start, scene.frame_end = 1, 120
objects = bpy.data.objects

def parent(child, control):
    world = child.matrix_world.copy()
    child.parent = control
    child.matrix_world = world

def joint(name, x, z, ancestor=None):
    obj = bpy.data.objects.new(name,None)
    scene.collection.objects.link(obj)
    obj.location = (-x,0,z-.55)
    obj.empty_display_type = 'ARROWS'
    obj.empty_display_size = .08
    bpy.context.view_layer.update()
    if ancestor:
        parent(obj,ancestor)
    return obj

stem = joint('Steering pivot',.369,.86)
slider = joint('Lower fork',.651,.292,stem)
arm = joint('Swingarm pivot',-.164,.406)
for part,ctrl in [('Steering',stem),('Slider',slider),('Swingarm',arm)]:
    parent(objects[part],ctrl)
for side,x,z,carrier,radius in [('Front',.651,.292,slider,.301),('Rear',-.604,.288,arm,.289)]:
    axle = joint(side+' wheel spin',x,z,carrier)
    for child in list(objects):
        if child.type=='MESH' and child.name.startswith(side):
            part = child.name[len(side):]
            parent(child,axle if part in ['Disc','Tyre','Spokes','Rim','Sprocket'] else carrier)
    # Spin at 1 m/s. The hub and rotor share the same local Y axis.
    axle.driver_add('rotation_euler',1).driver.expression = f'-(frame-1)/(30*{radius})'
    bpy.context.view_layer.update()
    disc,brake = objects[side+'Disc'],objects[side+'Caliper']
    assert disc.parent == axle and brake.parent == carrier
    disc_pose, brake_pose = disc.matrix_world.copy(),brake.matrix_world.copy()
    scene.frame_set(30)
    assert brake.matrix_world == brake_pose and disc.matrix_world != disc_pose
    scene.frame_set(1)
bpy.ops.object.select_all(action='DESELECT')
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            view=area.spaces.active
            view.overlay.show_extras=False
            view.overlay.show_relationship_lines=False
            view.overlay.show_floor=False
            view.shading.color_type='TEXTURE'
            view.region_3d.view_distance=3.1
            view.region_3d.view_location=Vector((0,0,.01))
            view.region_3d.view_rotation=Quaternion((.70710678,.70710678,0,0))
            view.region_3d.view_perspective='ORTHO'
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=dest,compress=True)
print('Verified both rotors and fixed calipers, packed images:',len([i for i in bpy.data.images if i.packed_file]))
