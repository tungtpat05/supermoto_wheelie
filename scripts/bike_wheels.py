"""Shared Blender mesh builder for V2 running gear. Dimensions in scan mm.
Run via rig-fantic.py or rig-ktm.py. Materials use linear RGB.
"""

from dataclasses import dataclass, field
import bpy
import bmesh
from math import sin, cos, pi, tau, radians
from mathutils import Vector, geometry


def mat(name, c, m, r):
    return (name, c, m, r)


steel = mat("Steel - cold machined", (0.55, 0.57, 0.58), 0.66, 0.32)
polish = mat("CNC bright edge", (0.77, 0.8, 0.83), 0.86, 0.21)
alloy = mat("Cast aluminium", (0.45, 0.47, 0.49), 0.55, 0.38)
black = mat("Satin black 7075", (0.023, 0.027, 0.032), 0.49, 0.34)
armFinish = mat("Satin aluminium beam", (0.76, 0.76, 0.74), 0.29, 0.47)
smoke = mat("Caliper - titanium", (0.15, 0.16, 0.17), 0.55, 0.36)
red = mat("Adjuster - anodised red", (0.48, 0.014, 0.008), 0.65, 0.31)
ktmOrange = mat("Adjuster - anodised orange", (0.64, 0.115, 0.008), 0.65, 0.31)
pink = mat("Adjuster - anodised pink", (0.78, 0.14, 0.42), 0.65, 0.31)
pad = mat("Friction pad", (0.055, 0.045, 0.036), 0.25, 0.61)
gold = mat("Bronze ferrule", (0.46, 0.29, 0.115), 0.73, 0.32)
rubber = mat("EPDM", (0.016, 0.014, 0.014), 0.05, 0.67)
chainMat = mat("Nickel chain", (0.265, 0.25, 0.225), 0.8, 0.34)
ivory = mat("Fork protector", (0.86, 0.86, 0.85), 0.03, 0.43)
ktmGuard = mat("Fork protector orange", (0.95, 0.30, 0.08), 0.03, 0.40)
pinkGuard = mat("Fork protector pink", (0.88, 0.28, 0.52), 0.03, 0.40)
navyGuard = mat("Fork protector navy", (0.035, 0.075, 0.16), 0.03, 0.40)
blackGuard = mat("Fork protector black", (0.025, 0.028, 0.032), 0.03, 0.40)


@dataclass(frozen=True)
class WheelSpec:
    """Per-bike geometry parameters (mm relative to each wheel axle)."""

    front_seat: float = 225
    rear_seat: float = 197
    front_channel: float = 220
    rear_channel: float = 191
    front_disc_r: float = 114.75
    front_disc_z: float = 59
    rear_disc_r: float = 102
    rear_disc_z: float = -64
    sprocket_z: float = 59
    chain_x: float = 59
    front_lug_z: float = 86
    front_axle_face_z: float = 106
    rear_end_z: float = 110.5
    adjuster_z: float = 113
    adjuster_mat: tuple = field(default_factory=lambda: red)
    guard_cuff_mat: tuple = field(default_factory=lambda: ivory)
    guard_cuff_p0: tuple = (54.15, 30, 79)
    guard_cuff_p1: tuple = (64.25, 50, 79)
    guard_cuff_z_min: float = 66.5
    front_hose_pts: tuple = ((107, 34, 77), (137, 44, 76), (157, 78, 72))
    front_hose_clip0: tuple = ((106, 34, 77), (118, 39, 77))
    front_hose_clip1: tuple = ((149, 66, 73), (158, 80, 72))
    rear_hose_pts: tuple = ((-147, 40, -81), (-239, 66, -80))
    swingarm_section: object = None
    swingarm_xs: tuple = None
    swingarm_mat: tuple = field(default_factory=lambda: armFinish)


def polar(r, a):
    return (r * cos(a), r * sin(a))


def rot(p, a):
    x, y = p
    return (x * cos(a) - y * sin(a), x * sin(a) + y * cos(a))


def circle(r, n=48, c=(0, 0)):
    return [(c[0] + r * cos(i * tau / n), c[1] + r * sin(i * tau / n)) for i in range(n)]


def roundpath(pts, w, n=5):
    loop = []
    for i, b in enumerate(pts):
        b = Vector(b)
        a = b + (Vector(pts[i - 1]) - b).normalized() * min(w, 0.46 * (Vector(pts[i - 1]) - b).length)
        c = b + (Vector(pts[(i + 1) % len(pts)]) - b).normalized() * min(
            w, 0.46 * (Vector(pts[(i + 1) % len(pts)]) - b).length
        )
        for j in range(n + 1):
            t = j / n
            loop.append(tuple(a * (1 - t) ** 2 + b * 2 * t * (1 - t) + c * t * t))
    return loop


class Batch:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.mats = []
        self.smooth = []
        self.ids = []

    def face(self, f, material, smooth=False):
        if material not in self.mats:
            self.mats.append(material)
        self.faces.append(f)
        self.smooth.append(smooth)
        self.ids.append(self.mats.index(material))

    def sweep(self, p, q, profile, material, n=32, offset=0):
        # profile columns are radius and distance along axis from p
        p = Vector(p)
        axis = (Vector(q) - p).normalized()
        u = axis.orthogonal().normalized()
        v = axis.cross(u)
        vectors = [u * cos(tau * j / n + offset) + v * sin(tau * j / n + offset) for j in range(n)]
        first = len(self.vertices)
        for r, d in profile:
            self.vertices.extend([p + axis * d + x * r for x in vectors])
        for i, (r, d) in enumerate(profile):
            b = first + n * i
            k = first + n * ((i + 1) % len(profile))
            for j in range(n):
                jj = (j + 1) % n
                self.face(
                    (b + j, b + jj, k + jj, k + j),
                    material,
                    n >= 10 and d != profile[(i + 1) % len(profile)][1],
                )

    def rod(self, p, q, r, m, n=12, edge=0, inner=0.05):
        d = (Vector(q) - Vector(p)).length
        profile = (
            [(r, 0), (r, d)] if not edge else [(r - edge, 0), (r, edge), (r, d - edge), (r - edge, d)]
        )
        self.sweep(p, q, profile + [(inner, d), (inner, 0)], m, n)

    def axial(self, xy, z, h, r, m, n=32, edge=0.3, inner=0.05):
        self.rod((*xy, z - h / 2), (*xy, z + h / 2), r, m, n, edge, inner)

    def plate(self, paths, z, h, m, bevel=0, edge=None):
        # Resolve outlines and through holes before giving the plate thickness.
        vs = []
        loops = []
        for path in paths:
            if sum(path[i - 1][0] * y - path[i - 1][1] * x for i, (x, y) in enumerate(path)) < 0:
                path = path[::-1]
            loops.append(list(range(len(vs), len(vs) + len(path))))
            vs.extend(Vector(p) for p in path)
        verts, _, faces, _, _, orig = geometry.delaunay_2d_cdt(vs, [], loops, 0, 1e-5)
        assert len(verts) == len(vs), ("crossing outlines", len(verts), len(vs))
        tris = [f for f, cover in zip(faces, orig) if cover == [0]]
        assert tris, "Empty 2D contour"
        bm = bmesh.new()
        lower = [bm.verts.new((*p, z - h / 2)) for p in verts]
        upper = [bm.verts.new((*p, z + h / 2)) for p in verts]
        for f in tris:
            bm.faces.new([lower[j] for j in reversed(f)])
            bm.faces.new([upper[j] for j in f])
        boundary = [e for e in bm.edges if e.is_boundary and e.verts[0].co.z > z]
        for e in boundary:
            a, b = e.verts
            bm.faces.new((a, b, lower[upper.index(b)], lower[upper.index(a)]))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        assert all(e.is_manifold for e in bm.edges)
        if bevel:
            rim = [
                e
                for e in bm.edges
                if e.calc_face_angle() > 1.50 and abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4
            ]
            bmesh.ops.bevel(bm, geom=rim, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        base = len(self.vertices)
        bm.verts.index_update()
        bm.normal_update()
        self.vertices.extend(v.co.copy() for v in bm.verts)
        for f in bm.faces:
            self.face(
                tuple(base + v.index for v in f.verts), edge if edge and abs(f.normal.z) < 0.99 else m
            )
        bm.free()

    def make(self, name):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(Vector(p) * 0.001) for p in self.vertices], [], self.faces)
        for _ in self.mats:
            mesh.materials.append(None)
        for i, f in enumerate(mesh.polygons):
            f.material_index = self.ids[i]
            f.use_smooth = self.smooth[i]
        mesh.update()
        mesh.calc_loop_triangles()
        return mesh, self.mats


def fastener(batch, xy, z, sign, r=5):
    batch.axial(xy, z + sign * 0.48, 1, r * 1.15, smoke, 24, 0.18)
    batch.axial(xy, z + sign * 1.75, 2.25, r, polish, 24, 0.43)
    batch.axial(xy, z + sign * 2.96, 0.3, r * 0.51, black, 6, 0.09)


def lace(prefix, seat):
    hub = Batch()
    hub.sweep(
        (0, 0, 0),
        (0, 0, 1),
        [
            (19, -61),
            (23, -59),
            (23, -39),
            (29, -34),
            (37, -33),
            (38, -32),
            (38, -26),
            (36, -25),
            (25, -23),
            (20, -16),
            (19, -14),
            (19, 14),
            (20, 16),
            (25, 23),
            (36, 25),
            (38, 26),
            (38, 32),
            (37, 33),
            (29, 34),
            (23, 39),
            (23, 59),
            (19, 61),
            (13, 61),
            (13, -61),
        ],
        alloy,
        72,
    )
    for sign in [-1, 1]:
        hub.axial((0, 0), sign * 63, 14, 17, black, 48, 0.6, 12.9)
        hub.axial((0, 0), sign * 71, 9, 15.5, polish, 48, 0.6, 12.7)
        hub.axial((0, 0), sign * 25, 1.6, 35, polish, 72, 0.35, 32)
    yield hub.make(prefix + "Hub")
    spokes = Batch()
    nipples = Batch()
    for j in range(36):
        side = 1 if j % 2 else -1
        direction = 1 if j % 4 < 2 else -1
        a = tau * j / 36
        # Opposing three-cross spokes leave opposite faces of each flange.
        b = a + direction * radians(60)
        start = Vector((*polar(33, b), side * (29 + direction * 4)))
        end = Vector((*polar(seat, a), -2 + side * 2))
        forward = (end - start).normalized()
        spokes.rod(start, end, 1.32, steel, 10)
        nipples.rod(end - forward * 13, end, 2.37, polish, 8, 0.45)
        nipples.rod(end - forward * 5, end, 3.36, smoke, 12, 0.4)
        nipples.axial(polar(33, b), side * 33, 3, 2.48, polish, 12, 0.42)
    yield spokes.make(prefix + "Spokes")
    yield nipples.make(prefix + "Nipples")


def mount(batch, bc, z, side, count):
    for i in range(count):
        a = tau * i / count
        # Tapered lugs behind attachment holes, leaving daylight between arms.
        shape = [(15, -10), (bc - 1, -8), (bc + 6, -5), (bc + 6, 5), (bc - 1, 8), (15, 10)]
        batch.plate(
            [[rot(p, a) for p in roundpath(shape, 2.5, 3)]],
            side * (abs(z) + 36) / 2,
            abs(z) - 39,
            alloy,
            0.65,
        )
        fastener(batch, polar(bc, a), z + side * 2.4, side, 4.65)


def sprocket(z=59):
    ring = Batch()
    # Offset the roller pockets by the actual phase of the runtime chain.
    outline = []
    for i in range(48):
        for t, r in [
            (-0.5, 102.9),
            (-0.37, 102.65),
            (-0.27, 98.5),
            (-0.18, 96.7),
            (-0.09, 96.1),
            (0, 95.95),
            (0.09, 96.1),
            (0.18, 96.7),
            (0.27, 98.5),
            (0.37, 102.65),
        ]:
            outline.append(polar(r, tau * (i + 0.61656 + t) / 48))
    inner = [polar(43 - 5 * cos(a * 6), a) for a in [tau * i / 144 for i in range(144)]]
    cut = [outline, inner]
    for i in range(12):
        a = tau * (i + 0.5) / 12
        # Radius the internal corners as on a milled web.
        slot = [
            polar(r, a + radians(t))
            for r, t in [(53, -5.4), (85, -12.5), (87, 0), (85, 12.5), (53, 5.4)]
        ]
        cut.append(roundpath(slot, 4.4, 6))
    for i in range(6):
        cut.append(circle(2.95, 16, polar(67, (i + 0.5) * tau / 6)))
    ring.plate(cut, z, 5.6, black, 0.68, polish)
    yield ring.make("RearSprocket")
    bolts = Batch()
    mount(bolts, 48.5, z, 1, 6)
    yield bolts.make("RearSprocketHardware")


def disc(prefix, R, z):
    # One steel plate, six radiused openings and three vents per wave.
    # The outside radius and pad centreline still match the V2 caliper.
    metal = mat("Tempered rotor", (0.49, 0.475, 0.45), 0.68, 0.32)
    count = 36
    angles = [tau * i / (count * 12) for i in range(count * 12)]
    outside = [polar(114.75 - 2.1 + 2.1 * cos(count * a), a) for a in angles]
    # Each arm lands between anchors, making the inner edge scallop toward the hub.
    inside = [polar(50 - 7 * cos(6 * a), a) for a in angles[::2]]
    paths = [outside, inside]
    for i in range(6):
        a = i * tau / 6
        slot = [
            polar(r, a + radians(d))
            for r, d in [
                (58.8, 0),
                (61, 7),
                (70, 16),
                (85, 24.6),
                (92, 26),
                (95.8, 21),
                (95.8, 14),
                (95.8, 7),
                (95.8, 0),
                (95.8, -7),
                (95.8, -14),
                (95.8, -21),
                (92, -26),
                (85, -24.6),
                (70, -16),
                (61, -7),
            ]
        ]
        paths.append(roundpath(slot, 5.8, 5))
        paths.append(circle(3.5, 18, polar(51, a)))
    for i in range(count):
        a = tau * i / count
        for distance, phase, radius in [(5.25, 0, 2.72), (13.45, 0, 2.47), (9.75, 0.5, 2.73)]:
            paths.append(circle(radius, 14, polar(114.75 - distance, a + phase * tau / count)))
    rotor = Batch()
    rotor.plate(paths, z, 3.9, metal, 0.33, polish)
    # Keep the swept track and the web as a single, closed piece.
    ratio = R / 114.75
    sign = 1 if z > 0 else -1
    for v in rotor.vertices:
        v.x *= ratio
        v.y *= ratio
    yield rotor.make(prefix + "Track")
    mounting = Batch()
    for i in range(6):
        a = i * tau / 6
        lug = [(16, -12), (39, -10), (51, -8.3), (57, -5), (57, 5), (51, 8.3), (39, 10), (16, 12)]
        mounting.plate(
            [[rot((x * ratio, y * ratio), a) for x, y in roundpath(lug, 3.2, 4)]],
            sign * (abs(z) + 35) / 2,
            abs(z) - 39,
            smoke,
            0.9,
            alloy,
        )
        center = polar(51 * ratio, a)
        for offset, depth, radius, material, n, b, inner in [
            (-1, 5.7, 3.24, steel, 18, 0.28, 0.05),
            (2.4, 1.05, 6, black, 32, 0.14, 3.25),
            (3.65, 2.18, 4.95, polish, 32, 0.37, 2.35),
            (3.63, 2.20, 2.35, alloy, 24, 0.13, 0.05),
            (4.76, 0.16, 2.22, black, 6, 0.05, 0.05),
        ]:
            mounting.axial(
                center, z + sign * offset, depth, radius * ratio, material, n, b, inner * ratio
            )
    yield mounting.make(prefix + "Disc")


def caliper(prefix, R, z, cfg=None):
    cfg = cfg or WheelSpec()
    m = Batch()
    front = prefix == "Front"
    sign = 1 if front else -1
    # Long axis follows the tangent of the track. Both pads straddle the disc.
    angle = radians(5 if front else 117)

    def pos(r, t):
        return rot((r, t), angle)

    def body(poly, depth, h, material, bevel=1.25, radius=3.5):
        m.plate(
            [roundpath([pos(r, t) for r, t in poly], radius, 4)], z + sign * depth, h, material, bevel
        )

    base = R - 17
    for side in [-1, 1]:
        body([(base - 4, -23), (R + 2, -21), (R + 2, 21), (base - 4, 23)], side * 5, 4, pad, 0.4)
    shape = [
        (base - 10, -21),
        (base - 5, -31),
        (R + 4, -31),
        (R + 12, -22),
        (R + 12, 23),
        (R + 4, 31),
        (base - 7, 31),
        (base - 12, 18),
    ]
    body(shape, 16.5, 19, smoke, 2.1, 5.5)
    body(shape, -11, 8, smoke, 1.3, 5.5)
    for t in [-18, 18]:
        body([(R + 1, t - 7), (R + 14, t - 7), (R + 14, t + 7), (R + 1, t + 7)], 3, 34, smoke, 1.4, 3)
        fastener(m, pos(R + 5, t), z + sign * 26, sign, 3.95)
    for t in [-12, 12] if front else [0]:
        r = 10.9 if front else 15.7
        m.axial(pos(base + 3, t), z + sign * 26, 9, r, alloy, 32, 1.6)
        m.axial(pos(base + 3, t), z + sign * 30.3, 3, r * 0.83, smoke, 32, 0.8)
    for i in range(-1, 2):
        body(
            [(base + 9, i * 4 - 1), (R + 7, i * 4 - 1), (R + 7, i * 4 + 1), (base + 9, i * 4 + 1)],
            26.6,
            2,
            steel,
            0.35,
            0.75,
        )
    for t in [-24, 24]:
        fastener(m, pos(base - 3, t), z + sign * 26, sign, 3.1)
    m.axial(pos(base - 10, 19), z + sign * 18, 11, 6.6, gold, 6, 0.6)
    m.axial(pos(base - 10, 19), z + sign * 24, 4, 4, steel, 6, 0.45)
    yield m.make(prefix + "Caliper")
    bracket = Batch()
    root = 34 if front else 12
    poly = [
        (root, -9),
        (base - 14, -19),
        (base - 8, -31),
        (base + 1, -31),
        (base, 29),
        (base - 6, 30),
        (base - 18, 12),
        (root, 10),
    ]
    bracket.plate([roundpath([pos(r, t) for r, t in poly], 2.3)], z + sign * 11, 8, alloy, 1)
    if not front:
        p = pos(base - 10, 15)
        h0, h1 = cfg.rear_hose_pts
        bracket.rod((*p, h0[2]), h0, 3, rubber, 12)
        bracket.rod(h0, h1, 3, rubber, 12)
    yield bracket.make(prefix + "Bracket")


def default_swingarm_section(x, sign):
    t = max(0, (-x - 140) / 210)
    outset = (28 if sign > 0 else 23) * t * t * (2 - t)
    outer = 110.5 - outset
    inner = max(69 if sign > 0 else 57, outer - 29)
    if x < -150:
        top, bottom = 79 - 0.26 * (x + 150), 12 - 0.26 * (x + 150)
    else:
        top, bottom = 29 - x / 3, -19 - 0.206 * x
    if x > 20:
        top, bottom = {21: (22, -23), 26: (19, -20), 30: (16, -17), 32: (12, -13)}[x]
    return top, bottom, outer, inner


def swingarm_end(batch, sign, cfg=None):
    cfg = cfg or WheelSpec()
    section_fn = cfg.swingarm_section or default_swingarm_section
    xs = cfg.swingarm_xs or (*range(-350, -149, 10), -140, -112, -80, -56, -22, 14, 21, 26, 30, 32)
    loops = []
    for x in xs:
        top, bottom, outer, inner = section_fn(x, sign)
        radius = min(4.6, 0.40 * (outer - inner))
        start = len(batch.vertices)
        for corner, (h, w) in enumerate(
            [
                (top - radius, outer - radius),
                (bottom + radius, outer - radius),
                (bottom + radius, inner + radius),
                (top - radius, inner + radius),
            ]
        ):
            for i in range(5):
                angle = (corner + i / 4) * pi / 2
                batch.vertices.append(
                    Vector((x, h + radius * cos(angle), sign * (w + radius * sin(angle))))
                )
        current = list(range(start, len(batch.vertices)))
        if sign < 0:
            current.reverse()
        if loops:
            prev = loops[-1]
            for j in range(len(current)):
                batch.face((prev[j - 1], prev[j], current[j], current[j - 1]), cfg.swingarm_mat, True)
        loops.append(current)
    batch.face(tuple(reversed(loops[0])), cfg.swingarm_mat)
    batch.face(tuple(loops[-1]), cfg.swingarm_mat)


def fittings(prefix, cfg=None):
    cfg = cfg or WheelSpec()
    rim = Batch()
    seat = cfg.rear_channel if prefix == "Rear" else cfg.front_channel
    # Retain the scan's outer lips and tyre fit. Machine a continuous inner
    # channel so that the old irregular spoke roots cannot be seen between nipples.
    rim.sweep(
        (0, 0, 0),
        (0, 0, 1),
        [
            (seat + 8, -21),
            (seat + 8, 17),
            (seat + 4, 17),
            (seat + 1, 12),
            (seat - 1, 6),
            (seat - 1, -10),
            (seat + 1, -16),
            (seat + 4, -21),
        ],
        black,
        144,
    )
    yield rim.make(prefix + "Channel")
    if prefix == "Rear":
        tip = Batch()
        end_z = cfg.rear_end_z
        for sign in (-1, 1):
            swingarm_end(tip, sign, cfg)
            slot = roundpath(
                [(-56, 20), (12, 18), (21, 11), (21, -10), (13, -17), (-43, -12), (-54, -6)], 4
            )
            tip.plate([slot], sign * (end_z - 0.2), 2.4, smoke, 0.6)
            tip.axial((-38, 3), sign * (end_z + 2.2), 3, 4, steel, 6, 0.4)
            # End bolt and lock nut
            tip.rod((28, 0, sign * (end_z - 14.5)), (37, 0, sign * (end_z - 14.5)), 5.6, polish, 6, 0.8)
            tip.rod((32, 0, sign * (end_z - 14.5)), (40, 0, sign * (end_z - 14.5)), 4, smoke, 6, 0.7)
        yield tip.make("RearAxle")
    else:
        foot = Batch()
        lug_z = cfg.front_lug_z
        face_z = cfg.front_axle_face_z
        for sign in (-1, 1):
            shape = [(-16, -16), (-19, 7), (-7, 21), (28, 24), (40, 47), (82, 27), (62, -16)]
            foot.plate([roundpath(shape, 6)], sign * lug_z, 40, smoke, 3.75)
            foot.axial((0, 0), sign * face_z, 6, 15, alloy, 36, 1)
            foot.axial((0, 0), sign * (face_z + 4), 5, 11, polish, 6, 0.8)
            foot.axial((0, 0), sign * (face_z + 6.6), 0.8, 6.3, black, 6, 0.22)
            for x in (20, 43):
                fastener(foot, (x, -7), sign * face_z, sign, 4)
            foot.rod((51, 17, sign * lug_z), (64, 43, sign * lug_z), 20, smoke, 36, 1)
        # Finish the lower edge of the protective shroud perpendicular to
        # the fork tube. The inner wall is relieved to clear the rotor.
        sleeve = Batch()
        sleeve.sweep(
            cfg.guard_cuff_p0,
            cfg.guard_cuff_p1,
            [(27.6, 0), (29, 1), (29.3, 4), (29.3, 40), (28.6, 42), (16, 42), (16, 0)],
            cfg.guard_cuff_mat,
            64,
        )
        for vert in sleeve.vertices:
            vert.z = max(vert.z, cfg.guard_cuff_z_min)
        yield sleeve.make("FrontGuardCuff")
        # Route the bottom of the hose to the caliper after removing the scan bridge.
        a, b, c = (Vector(p) for p in cfg.front_hose_pts)
        last = a
        for j in range(1, 13):
            t = j / 12
            p = a * (1 - t) ** 2 + b * 2 * t * (1 - t) + c * t * t
            foot.rod(last, p, 3.7, rubber, 14)
            last = p
        foot.rod(*cfg.front_hose_clip0, 5.4, steel, 8, 0.7)
        foot.rod(*cfg.front_hose_clip1, 4.25, rubber, 16, 0.45)
        yield foot.make("FrontAxle")


def wheel_parts(prefix, cfg=None):
    cfg = cfg or WheelSpec()
    if prefix == "Rear":
        seat, R, z = cfg.rear_seat, cfg.rear_disc_r, cfg.rear_disc_z
    else:
        seat, R, z = cfg.front_seat, cfg.front_disc_r, cfg.front_disc_z
    yield from fittings(prefix, cfg)
    yield from lace(prefix, seat)
    yield from disc(prefix, R, z)
    yield from caliper(prefix, R, z, cfg)
    if prefix == "Rear":
        yield from sprocket(cfg.sprocket_z)
        adjust = Batch()
        az = cfg.adjuster_z
        for side in [-1, 1]:
            adjust.plate(
                [roundpath([(-29, -14), (12, -14), (16, -9), (16, 10), (12, 14), (-29, 14)], 3.7)],
                side * az,
                7,
                cfg.adjuster_mat,
                1,
            )
            adjust.axial((0, 0), side * (az + 5), 4, 13, polish, 40, 0.55)
            adjust.axial((0, 0), side * (az + 8.6), 6, 10.9, steel, 6, 0.56)
            adjust.axial((0, 0), side * (az + 11.8), 1.5, 6.7, black, 32, 0.32)
            adjust.axial((0, 0), side * (az + 12.6), 0.55, 6, alloy, 32, 0.14, 5.2)
            for j in range(5):
                x = -24 + j * 2.5
                adjust.rod((x, 8, side * (az + 3.55)), (x, 12, side * (az + 3.55)), 0.35, polish, 6)
        yield adjust.make("RearAdjuster")


def chain_link():
    # In the instancer's local coordinates X is the axle, Z is chain travel.
    b = Batch()
    for side in [-1, 1]:
        path = [
            (-10.24, 0),
            (-9.3, -2.9),
            (-6.4, -3.96),
            (-1.7, -3.08),
            (1.7, -3.08),
            (6.4, -3.96),
            (9.3, -2.9),
            (10.24, 0),
            (9.3, 2.9),
            (6.4, 3.96),
            (1.7, 3.08),
            (-1.7, 3.08),
            (-6.4, 3.96),
            (-9.3, 2.9),
        ]
        b.plate([path], side * 5.65, 1.52, chainMat, 0, polish)
        b.axial((-6.48, 0), side * 6.69, 1.42, 2.65, steel, 8, 0.2)
        b.axial((-6.48, 0), side * 7.42, 0.29, 1.26, smoke, 6, 0)
    b.axial((-6.48, 0), 0, 10.4, 3.25, smoke, 8, 0)
    b.vertices = [Vector((-z, y, x)) for x, y, z in b.vertices]
    return b.make("ChainLink")
