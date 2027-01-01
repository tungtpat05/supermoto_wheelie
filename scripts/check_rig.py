"""Shared Blender geometry & rotating-clearance verification for rigged bikes."""

import bpy
import math
from math import sin, cos, tau
from mathutils.bvhtree import BVHTree
from mathutils import Matrix


def verify_scene(label="Bike", rear_track_r=109.5 * 8 / 9):
    s = bpy.context.scene

    def hit(name, theta, r):
        item = s.objects[name]
        loc = (cos(theta) * r * 0.001, -0.2, sin(theta) * r * 0.001)
        return item.ray_cast(loc, (0, 1, 0))[0]

    def holes(name, r):
        samples = 1440
        values = [hit(name, i * tau / samples, r) for i in range(samples)]
        return sum(1 for i in range(len(values)) if values[i] and not values[i - 1])

    for name, r, expected in [
        ("RearSprocket", 75, 12),
        ("RearSprocket", 100, 48),
        ("FrontTrack", 109.50, 36),
        ("FrontTrack", 107.15, 72),
        ("RearTrack", rear_track_r, 36),
        ("RearTrack", 64, 6),
        ("FrontTrack", 70, 6),
        ("FrontTrack", 113, 36),
        ("FrontTrack", 105, 36),
        ("FrontTrack", 101.3, 36),
        ("FrontSpokes", 171, 36),
        ("RearSpokes", 154, 36),
    ]:
        n = holes(name, r)
        print(name, r, n, "target", expected)
        assert n == expected, (name, r, n, expected)

    for side in ["Front", "Rear"]:
        wheel = s.objects[side + "Wheel"]
        assert s.objects[side + "Caliper"].parent == wheel.parent
        assert s.objects[side + "Disc"].parent == wheel
        assert s.objects[side + "Spokes"].parent == wheel

    def tree(name, transform=Matrix.Identity(4)):
        ob = s.objects[name]
        m = transform @ ob.matrix_world
        return BVHTree.FromPolygons(
            [m @ v.co for v in ob.data.vertices], [p.vertices[:] for p in ob.data.polygons]
        )

    for side, extra in [("Rear", ["RearAdjuster", "Swingarm"]), ("Front", ["FrontGuardCuff", "Slider"])]:
        axle = s.objects[side + "Wheel"].matrix_world
        fixed = [side + x for x in ["Caliper", "Bracket", "Axle"]] + extra
        trees = {key: tree(key) for key in fixed}
        for suffix in ["Track", "Disc"] + (["Sprocket", "SprocketHardware"] if side == "Rear" else []):
            moving = side + suffix
            overlaps = {}
            for angle in range(0, 60, 2):
                x = axle @ Matrix.Rotation(math.radians(angle), 4, "Y") @ axle.inverted()
                obj = tree(moving, x)
                for key, b in trees.items():
                    if obj.overlap(b):
                        overlaps[key] = overlaps.get(key, 0) + 1
            assert not overlaps, (moving, overlaps)
    print(f"PASS {label}: Wave discs, sprocket, spokes and rotating clearances")


def verify_fork_travel(label="Bike", fork_slope=0.505, travels=(-25, -15, -5, 0, 10, 20, 30, 40, 50, 60, 64)):
    """Verify ForkSeals parenting and zero overlap across full fork travel."""
    from mathutils import Vector

    objects = bpy.context.scene.objects
    assert objects["ForkSeals"].parent == objects["Headstock"], (label, "ForkSeals parent")
    for name in ["Slider", "FrontGuardCuff", "LeftStanchion", "RightStanchion"]:
        assert objects[name].parent == objects["Fork"], (label, name, "parent")

    def tree(name, transform):
        obj = objects[name]
        m = transform @ obj.matrix_world
        return BVHTree.FromPolygons(
            [m @ v.co for v in obj.data.vertices],
            [p.vertices[:] for p in obj.data.polygons],
            all_triangles=True,
        )

    fixed = {name: tree(name, Matrix.Identity(4)) for name in ["ForkSeals", "Steering"]}
    axis = Vector((fork_slope, 0, 1)).normalized()
    for travel_mm in travels:
        translation = Matrix.Translation(axis * (travel_mm / 1000))
        moving = ["Slider", "FrontGuardCuff", "LeftStanchion", "RightStanchion"]
        if travel_mm in (-25, 0, 64):
            moving.append("FrontTyre")
        for name in moving:
            component = tree(name, translation)
            for carrier, other in fixed.items():
                hits = component.overlap(other)
                assert not hits, (label, name, carrier, travel_mm, len(hits))
    print(f"PASS {label}: Fork travel, seals, stanchions, guard cuff and steering clearance")
