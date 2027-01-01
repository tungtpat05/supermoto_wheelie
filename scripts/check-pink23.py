"""Blender regression checks for the Pink Thunder 23 V3 assembly."""

from pathlib import Path
import sys

import bpy
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_rig import verify_scene


def check_fork():
    objects = bpy.context.scene.objects
    assert objects["ForkSeals"].parent == objects["Headstock"]
    for name in ["Slider", "FrontGuardCuff", "LeftStanchion", "RightStanchion"]:
        assert objects[name].parent == objects["Fork"]

    def tree(name, transform):
        obj = objects[name]
        m = transform @ obj.matrix_world
        return BVHTree.FromPolygons(
            [m @ v.co for v in obj.data.vertices],
            [p.vertices[:] for p in obj.data.polygons],
            all_triangles=True,
        )

    # Work relative to the headstock: steering rotates both assemblies together.
    fixed = {name: tree(name, Matrix.Identity(4)) for name in ["ForkSeals", "Steering"]}
    axis = Vector((0.49, 0, 1)).normalized()
    for travel_mm in [-25, -15, -5, 0, 10, 20, 30, 40, 50, 60, 64]:
        translation = Matrix.Translation(axis * (travel_mm / 1000))
        moving = ["Slider", "FrontGuardCuff", "LeftStanchion", "RightStanchion"]
        if travel_mm in (-25, 0, 64):
            moving.append("FrontTyre")
        for name in moving:
            component = tree(name, translation)
            for carrier, other in fixed.items():
                assert not component.overlap(other), (name, carrier, travel_mm)

    # A piece of the guard used to sit still inside the frame when steering.
    frame = objects["Frame"]
    across = Vector((1, 0, -0.49)).normalized()
    for vertex in frame.data.vertices:
        world = frame.matrix_world @ vertex.co
        assert not (0.392 < world.x < 0.401 and abs(world.y) < 0.028 and -0.255 < world.z < -0.233), (
            "chain guide fragment",
            world,
        )
        p = world - Vector((-0.483, 0, 0.025))
        if -0.10 < p.dot(axis) < 0.065 and -0.084 < p.dot(across) < 0.045:
            assert not 0.033 < abs(p.y) < 0.14, ("fixed fork fragment", p)
    print("PASS Pink V3 fork travel, seals, brake guide and guard separation")


verify_scene("Pink Thunder 23 V3")
check_fork()
