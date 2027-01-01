"""Procedural motocross cockpit V2 for KTM EXC-F 450 (scan mm, linear RGB PBR).

Cleans the fused stock handlebar, bulky handguards, controls, cables, and ragged
top-clamp scan edges, then builds a slim CNC triple clamp, tapered Fatbar aligned
exactly to RiderConfig grip anchors, textured rubber grips, perches, reservoirs,
levers, light KTM orange accent handguards, curved cables, and a steering-mounted
landscape TFT display facing the rider.
"""

from math import cos, hypot, pi, sin, tau
import bike_wheels as wheels
import fleet_hardware as fh
import numpy as np
from mathutils import Vector

# Shared cockpit materials (linear RGB, metallic, roughness)
# Reuse existing (rough, metal) finish slots from fleet_hardware/bike_wheels so RigPacker's 32-slot LUT stays untouched.
FATBAR_BLACK = ("Cockpit Fatbar satin black", (0.058, 0.062, 0.070), 0.49, 0.34)
CLAMP_SILVER = ("Cockpit brushed silver CNC", (0.62, 0.64, 0.68), 0.86, 0.21)
LEVER_SILVER = ("Cockpit lever machined silver", (0.68, 0.70, 0.74), 0.88, 0.20)
HOUSING_DARK = ("Cockpit control housing dark", (0.070, 0.074, 0.083), 0.29, 0.47)
GRIP_RUBBER = ("Cockpit grip rubber", (0.038, 0.039, 0.044), 0.05, 0.67)
CABLE_RUBBER = ("Cockpit cable EPDM", (0.028, 0.029, 0.033), 0.05, 0.67)
BOLT_STEEL = ("Cockpit socket bolt steel", (0.72, 0.74, 0.78), 0.86, 0.21)
BOLT_DARK = ("Cockpit dark fastener", (0.19, 0.20, 0.22), 0.66, 0.32)
FORK_CAP_TI = ("Cockpit fork cap titanium", (0.28, 0.29, 0.32), 0.80, 0.28)
KTM_ORANGE = ("Cockpit KTM anodized orange", (0.78, 0.19, 0.016), 0.82, 0.26)
KTM_ORANGE_PLASTIC = ("Cockpit KTM orange guard", (0.86, 0.22, 0.020), 0.03, 0.40)
GUARD_BLACK = ("Cockpit guard satin black", (0.056, 0.060, 0.070), 0.03, 0.40)
SWITCH_RED = ("Cockpit kill switch red", (0.68, 0.032, 0.020), 0.03, 0.40)
SIGHT_GLASS = ("Cockpit reservoir sight glass", (0.58, 0.46, 0.22), 0.73, 0.32)
TFT_BEZEL = ("Cockpit TFT satin black", (0.016, 0.017, 0.020), 0.49, 0.34)
TFT_INNER = ("Cockpit TFT matte recess", (0.008, 0.009, 0.011), 0.25, 0.61)

# Exact RiderConfig.ktm_exc_f_450 grip centers in scan mm:
# game [+-0.305, 1.036, 0.173] -> scan (-173.0, 1036.0, +-305.0)
GRIP_CENTER_X = -173.0
GRIP_CENTER_Y = 1036.0
GRIP_CENTER_Z = 305.0

# Cockpit target camera eye in scan mm (matches GameCanvas KTM-F POV V2: game [0, 1.24, -0.06])
RIDER_EYE_MM = Vector((60.0, 1240.0, 0.0))

# Bar center clamp line in scan mm (28.6mm Fatbar centered above top triple clamp)
BAR_CENTER_X = -214.0
BAR_CENTER_Y = 1002.0

# TFT display placement (landscape, mounted cleanly ABOVE & IN FRONT of bar clamps, facing rider eye)
TFT_CENTER_MM = Vector((-248.0, 1058.0, 0.0))
TFT_OUTER_W = 180.0
TFT_OUTER_H = 84.0
TFT_THICK = 9.5
TFT_SCREEN_W = 166.0
TFT_SCREEN_H = 72.0


def _fork_frame(spec):
    norm = float(hypot(1.0, spec.fork_slope))
    ax = np.array([spec.fork_slope, 1.0], dtype=float) / norm
    nx = np.array([1.0, -spec.fork_slope], dtype=float) / norm
    p_seal = np.array(spec.front, dtype=float) + spec.u_seal * nx + spec.s_seal * ax
    return ax, nx, p_seal


def _to_mm(u, s, z, p_seal, ax, nx):
    xy = p_seal + u * nx + s * ax
    return Vector((float(xy[0]), float(xy[1]), float(z)))


# Exact game steering pivot in scan mm (matches src/game/BikeRig.ts STEM = [0, 0.86, 0.275])
STEM_PIVOT_MM = (-275.0, 860.0)
FRAME_ORANGE = ("Cockpit KTM frame orange", (0.76, 0.17, 0.018), 0.12, 0.36)
NECK_STEEL = ("Cockpit bearing cup dark steel", (0.14, 0.15, 0.17), 0.80, 0.28)


def _mask_keep_predicate(u, s, width):
    """Exact OEM KTM EXC-F 450 headlight mask contour (preserves lens, black crown & orange wraparound)."""
    mask_s_top = 531.8 + 11.5 * np.clip(width / 96.0, 0.0, 1.0)
    front_shell = (u < -42.0) & (s >= 315.0) & (s <= mask_s_top) & (width < 128.0)
    side_wrap = (u < -26.0) & (s >= 355.0) & (s <= np.minimum(mask_s_top, 495.0)) & (width >= 58.0) & (width < 128.0)
    return front_shell | side_wrap


def clean_stock_cockpit(scan, parts, fork_spec):
    """Preserve complete OEM headlight mask while stripping old bars, cables, and shredded neck debris."""
    ax, nx, p_seal = _fork_frame(fork_spec)
    x, y, z = scan.points[scan.faces].mean(1).T
    width = np.abs(z)
    d = np.column_stack((x, y)) - p_seal
    u = d @ nx
    s = d @ ax

    # Steering-axis coordinates centered at exact game pivot (-275, 860)
    p_stem = np.array(STEM_PIVOT_MM, dtype=float)
    d_stem = np.column_stack((x, y)) - p_stem
    u_stem = d_stem @ nx
    s_stem = d_stem @ ax

    mask_zone = _mask_keep_predicate(u, s, width)

    # Remove old stock handlebars, handguards, and controls outside the clamp width.
    outer_bars = (width > 117.0) & (y > 900.0) & ~mask_zone
    # Remove ragged fork-tube caps, old risers, bar pad & cable arches above the top triple clamp.
    above_clamp = (y > 944.0) & ~mask_zone
    # Remove old cable loops/arches peeking right behind the mask crown.
    mask_back_debris = (u >= -42.0) & (u < -22.0) & (y > 938.0) & (width < 118.0) & ~mask_zone
    # Remove any old scan clamp/cable fragments occupying our CNC top triple clamp volume.
    in_top_clamp = (s >= 445.0) & (s <= 482.0) & (u >= -36.0) & (u <= 48.0) & (width < 118.0) & ~mask_zone
    # Remove severed cable loops directly above the mask brow.
    mask_s_top = 531.8 + 11.5 * np.clip(width / 96.0, 0.0, 1.0)
    mask_top_cut = (u < -36.0) & (s > mask_s_top) & (y > 960.0)
    # Remove floating old handlebar/cable clumps strictly RIGHT behind upper mask crown (Steering only!).
    behind_mask_clumps = (
        ((u > -60.0) & (u < -22.0) & (x < -250.0) & (y > 940.0) & (s > 476.0) & (s < 556.0) & (width < 118.0))
        | ((u > -68.0) & (u < -26.0) & (x < -250.0) & (s > 490.0) & (s < 562.0) & (width >= 54.0) & (width < 126.0))
    ) & ~mask_zone
    # Remove thin trailing cable loops behind the top clamp down to the fuel cap.
    fuel_cap_keep = (x > -188.0) & (x < -102.0) & (y <= 926.0) & (width < 48.0)
    rear_cables = (x > -245.0) & (x < -176.0) & (y > 916.0) & (width < 85.0) & ~mask_zone & ~fuel_cap_keep
    # Remove floating shredded orange/grey slivers & V-shaped severed cable stubs between clamp and fuel cap.
    neck_cable = (
        ((x > -242.0) & (x < -176.0) & (y > 884.0) & (y <= 948.0) & (width < 44.0) & ~fuel_cap_keep)
        | ((x > -246.0) & (x < -176.0) & (y > 860.0) & (y <= 948.0) & (width >= 34.0) & (width < 58.0) & ~fuel_cap_keep)
        | ((s_stem > 54.0) & (s_stem < 124.0) & (u_stem > -36.0) & (u_stem < 52.0) & (width < 52.0) & ~mask_zone)
    )
    # Remove old orange-smeared fused scan outer fork tubes & brown seal collar bump (rebuilt cleanly as straight silver USD tubes in Cockpit).
    # Strictly spares mask_zone and central fender.
    r_left_leg = np.hypot(u, z - float(fork_spec.z_left))
    r_right_leg = np.hypot(u, z - float(fork_spec.z_right))
    scan_upper_tubes = (
        (s >= 20.0)
        & (s <= 456.0)
        & ((r_left_leg < 35.5) | (r_right_leg < 35.5))
        & (width > 48.0)
        & ~mask_zone
    )
    # Remove torn orange/white Frame stubs inside the fork-tube steering sweep pocket (neutral & +-0.27 rad)
    # and right behind the fork tubes above the silver radiator caps (caps end at y=856, shrouds start at |z|>=100).
    neck_sweep_debris = (
        ((s_stem >= 28.0) & (s_stem <= 98.0) & (u_stem > -36.0) & (u_stem < 58.0) & (width >= 30.0) & (width < 102.0) & (y > 856.0))
        | ((y > 856.0) & (y < 948.0) & (u > 6.0) & (u < 72.0) & (width >= 38.0) & (width < 102.0) & (x < -188.0))
    ) & ~mask_zone & ~fuel_cap_keep
    # Raycast-targeted removal of residual lower-clamp orange stubs (Frame, y=773..804, x=-304..-280, |z|=58..107),
    # floating lower-clamp flecks (Steering, y=779..796, x=-309..-295, |z|=96..108, u=27..34),
    # fork-seam back wall strip (Frame, y=800..864, x<-248, u=30..46, |z|=66..88),
    # and inboard vertical orange wire stub strictly ahead of radiator caps (Frame, x<-218, y=798..858, u=58..90, |z|=52..80).
    old_lower_clamp_stubs = (
        ((x < -265.0) & (y >= 768.0) & (y <= 812.0) & (u >= 22.0) & (u <= 58.0) & (s >= 284.0) & (s <= 328.0) & (width >= 50.0) & (width <= 114.0))
        | ((x < -248.0) & (y >= 800.0) & (y <= 864.0) & (u >= 30.0) & (u <= 46.0) & (s >= 320.0) & (s <= 405.0) & (width >= 66.0) & (width <= 88.0))
        | ((x < -218.0) & (y >= 798.0) & (y <= 858.0) & (u >= 58.0) & (u <= 90.0) & (s >= 338.0) & (s <= 405.0) & (width >= 52.0) & (width <= 80.0))
    ) & ~mask_zone & ~fuel_cap_keep
    # Strip tiny leftover slivers of orange head-tube debris attached inside upper fork tubes on Steering.
    st_inner_slivers = (u > -34.0) & (s >= 345.0) & (width < 52.0) & ~mask_zone

    st_cut = (
        outer_bars
        | above_clamp
        | mask_back_debris
        | in_top_clamp
        | mask_top_cut
        | behind_mask_clumps
        | rear_cables
        | neck_cable
        | scan_upper_tubes
        | neck_sweep_debris
        | old_lower_clamp_stubs
        | st_inner_slivers
    )
    removed_steering = int(np.count_nonzero(parts["Steering"] & st_cut))
    parts["Steering"] &= ~st_cut

    # Clean old stock handlebars, cables, vent stubs & ragged neck shards left in Frame after removing y>930 from Steering.
    # NEVER run behind_mask_clumps on Frame, and explicitly clamp all Frame cuts to the front cockpit/neck zone (x < -176)
    # except high bar cleanup (y > 944) and tiny fuel-cap vent stubs (y > 917).
    frame_bars = (y > 944.0) & ~fuel_cap_keep
    frame_outer_bars = (width > 117.0) & (y > 916.0)
    frame_stubs = (
        ((x > -136.0) & (x < -104.0) & (y > 917.0) & (width < 44.0))
        | ((x > -196.0) & (x < -170.0) & (y > 917.0) & (width < 44.0))
    )
    front_frame_zone = (x < -176.0) | frame_bars | frame_stubs
    frame_cut = (
        frame_bars
        | frame_outer_bars
        | rear_cables
        | neck_cable
        | in_top_clamp
        | scan_upper_tubes
        | neck_sweep_debris
        | old_lower_clamp_stubs
        | frame_stubs
    ) & front_frame_zone
    # Never touch radiator caps (x>=-218, y<=856) or outer shrouds (|z|>=102 or y<=856) or fuel cap/tank.
    shroud_protect = (
        ((width >= 102.0) & (y <= 916.0))
        | ((width >= 48.0) & (y <= 856.0))
    ) & ~in_top_clamp & ~scan_upper_tubes & ~old_lower_clamp_stubs
    frame_cut &= ~(shroud_protect | fuel_cap_keep)
    removed_frame = int(np.count_nonzero(parts["Frame"] & frame_cut))
    parts["Frame"] &= ~frame_cut

    return {
        "removed_steering": removed_steering,
        "removed_frame": removed_frame,
        "kept_mask_faces": int(np.count_nonzero(parts["Steering"] & mask_zone)),
    }


def _catmull_rom(pts, segs=12):
    out = []
    n = len(pts)
    vecs = [Vector(p) for p in pts]
    for i in range(n - 1):
        p0 = vecs[max(0, i - 1)]
        p1 = vecs[i]
        p2 = vecs[i + 1]
        p3 = vecs[min(n - 1, i + 2)]
        for j in range(segs):
            t = j / segs
            t2 = t * t
            t3 = t2 * t
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(pt)
    out.append(vecs[-1])
    return out


def _tube(batch, pts, radii, material, sides=20, cap_start=False, cap_end=False):
    """Sweep a circular cross-section along 3D polyline pts with per-point radius (parallel transport)."""
    n = len(pts)
    if isinstance(radii, (int, float)):
        radii = [float(radii)] * n
    tangents = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized())

    up = Vector((0.0, 1.0, 0.0))
    if abs(tangents[0].dot(up)) > 0.9:
        up = Vector((1.0, 0.0, 0.0))
    norm = (up - tangents[0] * tangents[0].dot(up)).normalized()
    rings = []
    for i in range(n):
        t = tangents[i]
        if i > 0:
            norm = norm - t * norm.dot(t)
            if norm.length < 1e-6:
                alt = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.8 else Vector((1.0, 0.0, 0.0))
                norm = alt - t * alt.dot(t)
            norm.normalize()
        binorm = t.cross(norm).normalized()
        r = radii[i]
        base = len(batch.vertices)
        for j in range(sides):
            ang = j * tau / sides
            batch.vertices.append(pts[i] + (norm * cos(ang) + binorm * sin(ang)) * r)
        rings.append(base)

    for i in range(n - 1):
        a, b = rings[i], rings[i + 1]
        for j in range(sides):
            jn = (j + 1) % sides
            batch.face((a + j, a + jn, b + jn, b + j), material, True)

    if cap_start:
        c = len(batch.vertices)
        batch.vertices.append(pts[0])
        a = rings[0]
        for j in range(sides):
            batch.face((c, a + (j + 1) % sides, a + j), material, False)
    if cap_end:
        c = len(batch.vertices)
        batch.vertices.append(pts[-1])
        b = rings[-1]
        for j in range(sides):
            batch.face((c, b + j, b + (j + 1) % sides), material, False)


def _box_oriented(batch, center, rx, ry, rz, hx, hy, hz, material, bevel=0.0):
    """Add an oriented box (optionally chamfered with a slight inset cap)."""
    c = Vector(center)
    rx, ry, rz = Vector(rx).normalized(), Vector(ry).normalized(), Vector(rz).normalized()
    if bevel <= 0.0:
        corners = [
            c + rx * sx * hx + ry * sy * hy + rz * sz * hz
            for sz in (-1, 1)
            for sy in (-1, 1)
            for sx in (-1, 1)
        ]
        # 0:--- 1:+-- 2:-+- 3:++- 4:--+ 5:+-+ 6:-++ 7:+++
        base = len(batch.vertices)
        batch.vertices.extend(corners)
        for f in (
            (0, 2, 3, 1),
            (4, 5, 7, 6),
            (0, 1, 5, 4),
            (2, 6, 7, 3),
            (0, 4, 6, 2),
            (1, 3, 7, 5),
        ):
            batch.face(tuple(base + i for i in f), material, False)
        return

    # Chamfered prism along rz axis (rounded rectangle extruded across [-hz, hz])
    b = min(bevel, hx * 0.45, hy * 0.45)
    pts2d = [
        (hx - b, -hy), (hx, -hy + b),
        (hx, hy - b), (hx - b, hy),
        (-hx + b, hy), (-hx, hy - b),
        (-hx, -hy + b), (-hx + b, -hy),
    ]
    z_layers = [(-hz, 0.92), (-hz + min(b, hz * 0.35), 1.0), (hz - min(b, hz * 0.35), 1.0), (hz, 0.92)]
    rings = []
    for zv, sc in z_layers:
        base = len(batch.vertices)
        for px, py in pts2d:
            batch.vertices.append(c + rx * (px * sc) + ry * (py * sc) + rz * zv)
        rings.append(base)
    m = len(pts2d)
    for k in range(len(rings) - 1):
        a, b_ring = rings[k], rings[k + 1]
        for j in range(m):
            jn = (j + 1) % m
            batch.face((a + j, a + jn, b_ring + jn, b_ring + j), material, False)
    # Caps
    c0 = len(batch.vertices)
    batch.vertices.append(c - rz * hz)
    c1 = len(batch.vertices)
    batch.vertices.append(c + rz * hz)
    for j in range(m):
        jn = (j + 1) % m
        batch.face((c0, rings[0] + jn, rings[0] + j), material, False)
        batch.face((c1, rings[-1] + j, rings[-1] + jn), material, False)


def _extrude_profile_z(batch, profile_xy, z0, z1, origin, ax_x, ax_y, ax_z, material):
    """Extrude a 2D convex/simple polygon in (ax_x, ax_y) along ax_z from z0 to z1."""
    n = len(profile_xy)
    b0 = len(batch.vertices)
    for px, py in profile_xy:
        batch.vertices.append(origin + ax_x * px + ax_y * py + ax_z * z0)
    b1 = len(batch.vertices)
    for px, py in profile_xy:
        batch.vertices.append(origin + ax_x * px + ax_y * py + ax_z * z1)
    for i in range(n):
        j = (i + 1) % n
        batch.face((b0 + i, b0 + j, b1 + j, b1 + i), material, False)
    c0 = len(batch.vertices)
    batch.vertices.append(origin + ax_z * z0 + sum((ax_x * px + ax_y * py for px, py in profile_xy), Vector()) / n)
    c1 = len(batch.vertices)
    batch.vertices.append(origin + ax_z * z1 + sum((ax_x * px + ax_y * py for px, py in profile_xy), Vector()) / n)
    for i in range(n):
        j = (i + 1) % n
        batch.face((c0, b0 + j, b0 + i), material, False)
        batch.face((c1, b1 + i, b1 + j), material, False)


def _bezier(p0, p1, p2, p3, steps=24):
    p0, p1, p2, p3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    out = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        out.append(p0 * mt**3 + p1 * (3 * mt**2 * t) + p2 * (3 * mt * t**2) + p3 * t**3)
    return out


def _bar_centerline_half(steps_per_seg=10):
    """Right-half (+Z = left side) centerline of tapered motocross Fatbar passing EXACTLY through grip center."""
    # Exact grip tangent direction: ~10.3 deg rearward sweep as |z| grows
    # From bar bend (z=225) through exact grip center (-173.0, 1036.0, 305.0) to bar end (z=368)
    sweep_dx_dz = (GRIP_CENTER_X - BAR_CENTER_X) / 230.0  # ~0.1783 (~10.1 deg)
    bend_z = 240.0
    grip_end_z = 368.0
    ctrl = [
        (BAR_CENTER_X, BAR_CENTER_Y, 0.0),
        (BAR_CENTER_X, BAR_CENTER_Y, 74.0),
        (BAR_CENTER_X + 6.0, BAR_CENTER_Y + 9.0, 128.0),
        (BAR_CENTER_X + 21.0, BAR_CENTER_Y + 28.0, 190.0),
        (GRIP_CENTER_X - sweep_dx_dz * (GRIP_CENTER_Z - bend_z), GRIP_CENTER_Y, bend_z),
        (GRIP_CENTER_X, GRIP_CENTER_Y, GRIP_CENTER_Z),
        (GRIP_CENTER_X + sweep_dx_dz * (grip_end_z - GRIP_CENTER_Z), GRIP_CENTER_Y, grip_end_z),
    ]
    pts = _catmull_rom(ctrl, steps_per_seg)
    # Keep straight flat center clamping section perfectly straight & grip section perfectly linear!
    out = []
    for p in pts:
        az = p.z
        if az <= 72.0:
            out.append(Vector((BAR_CENTER_X, BAR_CENTER_Y, az)))
        elif az >= 242.0:
            gx = GRIP_CENTER_X + sweep_dx_dz * (az - GRIP_CENTER_Z)
            out.append(Vector((gx, GRIP_CENTER_Y, az)))
        else:
            out.append(p)
    return out, sweep_dx_dz


def _sample_bar(half_pts, z_abs, sign=1.0):
    """Interpolate exact position, outward tangent, forward normal, up normal, and radius on the curved Fatbar."""
    n = len(half_pts)
    z_clamped = max(0.0, min(half_pts[-1].z, float(z_abs)))
    idx = n - 2
    t = 1.0
    for i in range(n - 1):
        if half_pts[i].z <= z_clamped <= half_pts[i + 1].z:
            idx = i
            dz = half_pts[i + 1].z - half_pts[i].z
            t = 0.0 if dz < 1e-6 else (z_clamped - half_pts[i].z) / dz
            break
    p = half_pts[idx].lerp(half_pts[idx + 1], t)
    d_out = half_pts[idx + 1] - half_pts[idx]
    if sign < 0:
        p = Vector((p.x, p.y, -p.z))
        d_out = Vector((d_out.x, d_out.y, -d_out.z))
    d_out.normalize()
    # Forward direction orthogonal to curved bar axis (bike forward is -X)
    world_fwd = Vector((-1.0, 0.0, 0.0))
    fwd = world_fwd - d_out * world_fwd.dot(d_out)
    fwd.normalize()
    up = fwd.cross(d_out).normalized()
    if up.y < 0:
        up = -up
    return p, d_out, fwd, up, _bar_radius(z_clamped)


def _bar_radius(az):
    """Tapered Fatbar profile: 28.6mm OD center tapering smoothly to 22.2mm OD ends."""
    if az <= 75.0:
        return 14.3
    if az >= 158.0:
        return 11.1
    t = (az - 75.0) / (158.0 - 75.0)
    s = t * t * (3.0 - 2.0 * t)
    return 14.3 * (1.0 - s) + 11.1 * s


def _add_bolt(batch, pos, axis, r_head=4.6, h_head=4.2, mat=BOLT_STEEL):
    p = Vector(pos)
    a = Vector(axis).normalized()
    batch.sweep(p, p + a * h_head, [(r_head * 0.85, 0.0), (r_head, 0.6), (r_head, h_head - 0.7), (r_head * 0.78, h_head), (r_head * 0.42, h_head), (r_head * 0.42, h_head * 0.45), (0.01, h_head * 0.45)], mat, 12)


def _add_triple_clamp(batch, spec):
    ax, nx, p_seal = _fork_frame(spec)
    ax3 = Vector((float(ax[0]), float(ax[1]), 0.0)).normalized()
    nx3 = Vector((float(nx[0]), float(nx[1]), 0.0)).normalized()
    z3 = Vector((0.0, 0.0, 1.0))

    # Top triple clamp plate sits cleanly right over cut fork tubes around s = 456..478 (y ~ 940..960)
    s_bot = 453.0
    s_top = 474.0
    u_c = -4.0
    p_bot = _to_mm(u_c, s_bot, 0.0, p_seal, ax, nx)
    p_top = _to_mm(u_c, s_top, 0.0, p_seal, ax, nx)

    # Exact steering stem axis offset in fork frame coordinates
    u_stem_axis = float((np.array(STEM_PIVOT_MM, dtype=float) - p_seal) @ nx)

    # Central bridge plate (billet silver machined aluminium)
    bridge_c = (p_bot + p_top) * 0.5
    _box_oriented(batch, bridge_c + nx3 * 2.0, nx3, z3, ax3, 28.0, 86.0, (s_top - s_bot) * 0.5, CLAMP_SILVER, bevel=4.5)
    # Extended rear steering-stem tongue reaching squarely onto the real steering pivot axis (recessed 0.8mm to avoid coplanar z-fighting)
    stem_mid = _to_mm(u_stem_axis, (s_bot + s_top - 0.8) * 0.5, 0.0, p_seal, ax, nx)
    _box_oriented(batch, stem_mid - nx3 * 4.0, nx3, z3, ax3, 26.0, 30.0, (s_top - 0.8 - s_bot) * 0.5, CLAMP_SILVER, bevel=4.5)
    # Recessed dark lightening pocket accent on top forward edge of clamp
    _box_oriented(batch, p_top + nx3 * 4.0 - ax3 * 0.5, nx3, z3, ax3, 6.5, 19.0, 1.4, HOUSING_DARK, bevel=2.0)

    # Fork tube clamp bosses + straight brushed-silver USD outer fork tubes + coaxial anodized fork caps + pinch bolts
    for z_leg in (spec.z_left, spec.z_right):
        sign = 1.0 if z_leg > 0 else -1.0
        # Straight coaxial USD outer fork tube (replaces fused orange-smeared scan tube & brown seal collar)
        # Seated cleanly onto ForkSeals collar (s=24..26) right up inside the CNC top triple clamp boss (s=452)
        t0 = _to_mm(0.0, 24.0, z_leg, p_seal, ax, nx)
        t1 = _to_mm(0.0, s_bot + 1.0, z_leg, p_seal, ax, nx)
        t_len = (t1 - t0).length
        batch.sweep(
            t0,
            t1,
            [
                (24.0, 0.0), (25.5, 2.0), (25.5, t_len * 0.62),
                (26.4, t_len * 0.66), (26.4, t_len),
                (20.5, t_len), (20.5, 0.0),
            ],
            CLAMP_SILVER,
            40,
        )
        # Subtle dark anodized retaining ring groove seated directly above ForkSeals collar
        batch.sweep(
            t0,
            t1,
            [(25.0, 0.0), (26.1, 0.3), (26.1, 3.0), (25.0, 3.4)],
            NECK_STEEL,
            40,
        )
        leg_bot = _to_mm(u_c, s_bot - 12.0, z_leg, p_seal, ax, nx)
        leg_top = _to_mm(u_c, s_top + 2.0, z_leg, p_seal, ax, nx)
        # Machined billet clamp collar wrapping outer scan fork tube tightly
        batch.sweep(
            leg_bot,
            leg_top,
            [
                (26.5, 0.0), (28.5, 1.5), (28.5, 11.0),
                (33.5, 12.5), (34.2, 14.0), (34.2, 33.5), (32.5, 35.0),
                (26.5, 35.0),
            ],
            CLAMP_SILVER,
            32,
        )
        # Fork top cap (closes cut scan fork tube cleanly!)
        cap_bot = _to_mm(u_c, s_top + 0.0, z_leg, p_seal, ax, nx)
        cap_top = _to_mm(u_c, s_top + 11.5, z_leg, p_seal, ax, nx)
        batch.sweep(
            cap_bot,
            cap_top,
            [
                (27.5, 0.0), (27.5, 5.2), (24.5, 6.8), (22.5, 6.8),
                (21.5, 9.8), (15.5, 10.6), (11.5, 11.5), (0.01, 11.5),
            ],
            FORK_CAP_TI,
            24,
        )
        # Subtle KTM anodized orange compression clicker ring + dial on fork cap
        ring_p0 = _to_mm(u_c, s_top + 6.5, z_leg, p_seal, ax, nx)
        ring_p1 = _to_mm(u_c, s_top + 11.8, z_leg, p_seal, ax, nx)
        batch.sweep(
            ring_p0,
            ring_p1,
            [(14.2, 0.0), (14.2, 2.2), (9.5, 2.6), (9.5, 5.0), (6.0, 5.3), (0.01, 5.3)],
            KTM_ORANGE,
            18,
        )
        # Tiny silver air-bleeder screw off-center on fork cap
        _add_bolt(batch, cap_top - nx3 * 13.0 - ax3 * 1.5, ax3, r_head=2.4, h_head=4.5, mat=BOLT_STEEL)
        # Two outer pinch bolts on clamp boss
        for ds in (17.0, 29.0):
            bp = _to_mm(u_c, s_bot - 12.0 + ds, z_leg + sign * 33.0, p_seal, ax, nx) + nx3 * 14.0
            _add_bolt(batch, bp, z3 * sign, r_head=3.8, h_head=4.0, mat=BOLT_STEEL)

    # Center steering stem nut seated squarely on the exact game steering pivot axis
    stem_c = _to_mm(u_stem_axis, s_top, 0.0, p_seal, ax, nx)
    batch.sweep(
        stem_c,
        stem_c + ax3 * 9.0,
        [(16.0, 0.0), (16.0, 3.0), (12.2, 4.0), (11.6, 8.2), (9.6, 9.0), (5.0, 9.0), (5.0, 4.0), (0.01, 4.0)],
        CLAMP_SILVER,
        6,
    )
    # Upper bearing dust-seal collar beneath top clamp mating cleanly with Frame head tube
    stem_under = _to_mm(u_stem_axis, s_bot - 7.0, 0.0, p_seal, ax, nx)
    batch.sweep(
        stem_under,
        stem_under + ax3 * 7.5,
        [(23.5, 0.0), (25.2, 1.5), (25.2, 5.5), (23.0, 7.5), (14.0, 7.5), (14.0, 0.0)],
        NECK_STEEL,
        28,
    )

    # Slim CNC lower triple clamp wrapping both fork legs and bridging cleanly to steering stem base
    s_lo0, s_lo1 = 282.0, 304.0
    lo_mid = _to_mm(u_c + 4.0, (s_lo0 + s_lo1) * 0.5, 0.0, p_seal, ax, nx)
    _box_oriented(batch, lo_mid, nx3, z3, ax3, 24.0, 84.0, (s_lo1 - s_lo0) * 0.5, CLAMP_SILVER, bevel=4.0)
    lo_stem = _to_mm(u_stem_axis, (s_lo0 + s_lo1) * 0.5, 0.0, p_seal, ax, nx)
    _box_oriented(batch, lo_stem - nx3 * 4.0, nx3, z3, ax3, 24.0, 28.0, (s_lo1 - s_lo0) * 0.5, CLAMP_SILVER, bevel=3.5)
    for z_leg in (spec.z_left, spec.z_right):
        lp0 = _to_mm(u_c, s_lo0, z_leg, p_seal, ax, nx)
        lp1 = _to_mm(u_c, s_lo1, z_leg, p_seal, ax, nx)
        batch.sweep(
            lp0, lp1,
            [(26.5, 0.0), (32.5, 1.5), (32.5, 20.5), (26.5, 22.0)],
            CLAMP_SILVER, 28,
        )
    return bridge_c, p_top, ax3, nx3, z3


def _add_bar_risers(batch, p_top, ax3, nx3, z3):
    """Twin brushed silver CNC bar risers, subtle orange spacers, split caps, and 8 socket bolts."""
    for sign in (-1.0, 1.0):
        zc = sign * 44.0
        base_p = Vector((p_top.x + 12.0, p_top.y - 2.0, zc))
        bar_p = Vector((BAR_CENTER_X, BAR_CENTER_Y, zc))
        mid = (base_p + bar_p) * 0.5
        d_vec = bar_p - base_p
        up_r = d_vec.normalized()
        side_r = z3
        fwd_r = up_r.cross(side_r).normalized()

        # Subtle orange anodized riser spacer collar seated on clamp
        _box_oriented(batch, base_p + up_r * 4.5, fwd_r, side_r, up_r, 15.0, 12.5, 4.0, KTM_ORANGE, bevel=2.0)
        # Main lower CNC riser pedestal
        _box_oriented(batch, mid - up_r * 2.0, fwd_r, side_r, up_r, 16.5, 13.0, d_vec.length * 0.45, CLAMP_SILVER, bevel=2.8)
        # Lower saddle cradle directly around 28.6mm Fatbar
        _box_oriented(batch, bar_p - Vector((0.0, 9.5, 0.0)), Vector((1, 0, 0)), side_r, Vector((0, 1, 0)), 19.5, 14.0, 9.0, CLAMP_SILVER, bevel=2.6)
        # Top split clamp strap
        _box_oriented(batch, bar_p + Vector((0.0, 10.5, 0.0)), Vector((1, 0, 0)), side_r, Vector((0, 1, 0)), 19.5, 14.0, 8.2, CLAMP_SILVER, bevel=2.8)
        # 4 socket-head cap bolts per riser (2 front, 2 rear)
        for bx in (-13.0, 13.0):
            for bz in (-7.2, 7.2):
                _add_bolt(batch, bar_p + Vector((bx, 18.2, bz)), (0, 1, 0), r_head=3.5, h_head=3.2, mat=BOLT_DARK)


def _add_handlebars_and_grips(batch):
    half_pts, sweep = _bar_centerline_half(steps_per_seg=10)
    # Build full left->right centerline without duplicating center vertex
    right_pts = [Vector((p.x, p.y, -p.z)) for p in reversed(half_pts[1:])]
    full_pts = right_pts + half_pts
    radii = [_bar_radius(abs(p.z)) for p in full_pts]
    _tube(batch, full_pts, radii, FATBAR_BLACK, sides=24, cap_start=True, cap_end=True)

    # Subtle brushed laser-mark center bands just inboard of clamps
    for z0, z1 in ((-74.0, -70.0), (70.0, 74.0)):
        _tube(batch, [Vector((BAR_CENTER_X, BAR_CENTER_Y, z0)), Vector((BAR_CENTER_X, BAR_CENTER_Y, z1))], 14.55, CLAMP_SILVER, sides=24)

    # Slim textured black rubber grips (120mm long, centered right over RiderConfig +-305mm)
    for sign in (-1.0, 1.0):
        d = Vector((sweep, 0.0, sign)).normalized()
        # Grip goes from |z|=248 to |z|=368 along bar axis
        p_in = Vector((GRIP_CENTER_X + sweep * (248.0 - GRIP_CENTER_Z), GRIP_CENTER_Y, sign * 248.0))
        p_out = Vector((GRIP_CENTER_X + sweep * (368.0 - GRIP_CENTER_Z), GRIP_CENTER_Y, sign * 368.0))
        # Molded inner flange + ribbed waffle bands + safety wire grooves + closed end cap
        prof = [
            (11.1, 0.0), (24.5, 0.8), (25.5, 2.8), (25.2, 5.2), (17.2, 7.0),
        ]
        # Tactile ring ribs across grip body (every 9mm)
        cur = 9.0
        while cur < 109.0:
            prof.extend([
                (15.3, cur),
                (16.05, cur + 1.2),
                (16.05, cur + 5.6),
                (15.3, cur + 6.8),
            ])
            cur += 8.6
        prof.extend([(15.9, 114.0), (16.4, 117.0), (15.4, 120.2), (11.5, 121.0), (0.01, 121.0)])
        batch.sweep(p_in, p_out, prof, GRIP_RUBBER, 28)

        # Two subtle KTM orange wire-tie rings nested in grip grooves
        for d_off in (16.8, 102.8):
            batch.sweep(p_in + d * d_off, p_in + d * (d_off + 1.4), [(15.2, 0.0), (15.85, 0.3), (15.85, 1.1), (15.2, 1.4)], KTM_ORANGE, 24)

        # Slim anodized bar-end plug cap
        batch.sweep(p_out + d * 0.2, p_out + d * 4.5, [(11.8, 0.0), (12.2, 1.2), (11.2, 3.6), (8.0, 4.3), (0.01, 4.3)], BOLT_DARK, 18)
    return half_pts, sweep


def _add_controls_and_levers(batch, half_pts, sweep):
    """Add throttle cam housing, switch cube, Brembo-style master cylinders/reservoirs, and ergonomic levers."""
    up_world = Vector((0.0, 1.0, 0.0))

    # --- RIGHT SIDE (sign = -1): Throttle housing + start/kill pod + Front Brake Master Cylinder ---
    th_p0, th_d0, _, _, th_r0 = _sample_bar(half_pts, 223.0, -1.0)
    th_p1, _, _, _, th_r1 = _sample_bar(half_pts, 247.5, -1.0)
    th_c, th_d, th_fwd, th_up, _ = _sample_bar(half_pts, 235.2, -1.0)
    th_len = (th_p1 - th_p0).length
    batch.sweep(th_p0, th_p1, [(th_r0 + 0.1, 0.0), (16.8, 2.0), (18.2, 6.0), (18.2, th_len - 5.5), (16.8, th_len - 1.5), (th_r1 + 0.1, th_len)], HOUSING_DARK, 24)
    _box_oriented(batch, th_c + th_fwd * 15.0 + th_up * 2.0, th_fwd, th_d, th_up, 11.5, 9.5, 13.0, HOUSING_DARK, bevel=2.5)
    for dz in (-4.5, 4.5):
        fp = th_c + th_fwd * 26.0 + th_d * dz + th_up * 1.5
        batch.sweep(fp, fp + th_fwd * 10.0, [(4.2, 0.0), (4.2, 8.0), (3.4, 10.0)], BOLT_STEEL, 12)

    # Front brake master cylinder perch + fluid reservoir seated EXACTLY on curved bar
    br_p0, _, _, _, br_r0 = _sample_bar(half_pts, 191.0, -1.0)
    br_p1, _, _, _, br_r1 = _sample_bar(half_pts, 216.0, -1.0)
    br_c, br_d, br_fwd, br_up, _ = _sample_bar(half_pts, 203.5, -1.0)
    br_len = (br_p1 - br_p0).length
    batch.sweep(br_p0, br_p1, [(br_r0 + 0.1, 0.0), (16.6, 2.5), (16.6, br_len - 2.5), (br_r1 + 0.1, br_len)], HOUSING_DARK, 20)
    res_c = br_c + br_fwd * 20.0 + up_world * 12.5
    _box_oriented(batch, res_c, br_fwd, br_d, up_world, 12.0, 21.0, 12.5, HOUSING_DARK, bevel=2.4)
    _box_oriented(batch, res_c + up_world * 13.0, br_fwd, br_d, up_world, 12.4, 21.4, 2.0, BOLT_DARK, bevel=0.8)
    for dy in (-14.5, 14.5):
        _add_bolt(batch, res_c + up_world * 14.8 + br_d * dy, up_world, r_head=2.1, h_head=1.4, mat=BOLT_STEEL)
    _box_oriented(batch, res_c - br_fwd * 12.0, br_fwd, br_d, up_world, 0.8, 4.2, 4.2, SIGHT_GLASS)
    banjo_p = br_c + br_fwd * 32.0 - up_world * 2.0
    _add_bolt(batch, banjo_p, br_fwd, r_head=5.2, h_head=7.0, mat=BOLT_STEEL)

    # Compact red/orange starter/kill button pod seated on exact curved bar at z=-178
    sw_r, sw_rd, sw_rf, sw_ru, _ = _sample_bar(half_pts, 178.0, -1.0)
    _box_oriented(batch, sw_r + sw_ru * 1.5 - sw_rf * 2.0, sw_rf, sw_rd, sw_ru, 16.0, 9.5, 15.0, HOUSING_DARK, bevel=2.2)
    _box_oriented(batch, sw_r + sw_ru * 10.0 - sw_rf * 10.0, sw_rf, sw_rd, sw_ru, 4.2, 4.2, 3.8, SWITCH_RED, bevel=1.0)

    # --- LEFT SIDE (sign = +1): Map/Kill Switch Cube + Hydraulic Clutch Master Cylinder ---
    sw_l, sw_ld, sw_lf, sw_lu, _ = _sample_bar(half_pts, 231.0, 1.0)
    _box_oriented(batch, sw_l + sw_lu * 1.0 - sw_lf * 2.0, sw_lf, sw_ld, sw_lu, 17.5, 11.5, 17.0, HOUSING_DARK, bevel=2.6)
    _box_oriented(batch, sw_l - sw_lf * 15.0 + sw_lu * 7.5 + sw_ld * 3.0, sw_lf, sw_ld, sw_lu, 3.5, 3.5, 2.8, KTM_ORANGE, bevel=0.8)
    _box_oriented(batch, sw_l - sw_lf * 15.0 - sw_lu * 1.5 - sw_ld * 3.0, sw_lf, sw_ld, sw_lu, 3.2, 3.2, 2.6, CLAMP_SILVER, bevel=0.8)

    cl_p0, _, _, _, cl_r0 = _sample_bar(half_pts, 190.0, 1.0)
    cl_p1, _, _, _, cl_r1 = _sample_bar(half_pts, 214.0, 1.0)
    cl_c, cl_d, cl_fwd, _, _ = _sample_bar(half_pts, 202.0, 1.0)
    cl_len = (cl_p1 - cl_p0).length
    batch.sweep(cl_p0, cl_p1, [(cl_r0 + 0.1, 0.0), (16.6, 2.5), (16.6, cl_len - 2.5), (cl_r1 + 0.1, cl_len)], HOUSING_DARK, 20)
    cl_res = cl_c + cl_fwd * 19.0 + up_world * 12.0
    _box_oriented(batch, cl_res, cl_fwd, cl_d, up_world, 11.5, 19.0, 11.5, HOUSING_DARK, bevel=2.2)
    _box_oriented(batch, cl_res + up_world * 12.0, cl_fwd, cl_d, up_world, 11.9, 19.4, 1.9, BOLT_DARK, bevel=0.7)
    for dy in (-13.0, 13.0):
        _add_bolt(batch, cl_res + up_world * 13.8 + cl_d * dy, up_world, r_head=2.0, h_head=1.4, mat=BOLT_STEEL)
    _add_bolt(batch, cl_c + cl_fwd * 30.0 - up_world * 2.0, cl_fwd, r_head=4.8, h_head=6.0, mat=BOLT_STEEL)

    # --- ERGONOMIC MACHINED SILVER BRAKE & CLUTCH LEVERS (both sides symmetric!) ---
    for sign, perch_c in ((-1.0, br_c), (1.0, cl_c)):
        d_out = Vector((sweep, 0.0, sign)).normalized()
        fp = Vector((-1.0, 0.0, sweep * sign)).normalized()
        piv = perch_c + fp * 22.0 + d_out * 13.0 - up_world * 3.0
        _add_bolt(batch, piv + up_world * 5.0, up_world, r_head=4.2, h_head=2.8, mat=BOLT_STEEL)
        _add_bolt(batch, piv + d_out * 10.0 - fp * 4.0, fp, r_head=3.2, h_head=5.5, mat=KTM_ORANGE)
        lever_pts = _bezier(
            piv,
            piv + fp * 20.0 + d_out * 20.0 - up_world * 1.5,
            piv + fp * 28.0 + d_out * 82.0 - up_world * 5.0,
            piv + fp * 16.0 + d_out * 116.0 - up_world * 6.0,
            steps=14,
        )
        l_radii = [5.4 - 1.2 * (i / (len(lever_pts) - 1)) for i in range(len(lever_pts))]
        _tube(batch, lever_pts, l_radii, LEVER_SILVER, sides=12, cap_start=True, cap_end=True)
        tip = lever_pts[-1]
        batch.sweep(
            tip - d_out * 5.0,
            tip + d_out * 6.0,
            [(0.01, 0.0), (5.5, 1.4), (7.0, 3.8), (7.0, 7.2), (5.5, 9.6), (0.01, 11.0)],
            LEVER_SILVER,
            14,
        )

    return {
        "throttle_exit": th_c + th_fwd * 35.0 + th_up * 1.5,
        "brake_exit": banjo_p + br_fwd * 6.0,
        "clutch_exit": cl_c + cl_fwd * 34.0 - up_world * 2.0,
    }


def _add_handguards(batch, half_pts, sweep):
    """Slim open-end motocross flag handguards with seamless beveled orange/black closed shells."""
    up = Vector((0.0, 1.0, 0.0))
    for sign in (-1.0, 1.0):
        # Sample EXACT curved bar position, tangent, forward axis, and tube radius at clamp station |z| = 160
        clamp_p, d_bar, fp_bar, _up_bar, r_bar = _sample_bar(half_pts, 160.0, sign)
        # Split billet clamp seated concentrically & flush around the real tapered Fatbar (zero floating loop!)
        batch.sweep(
            clamp_p - d_bar * 6.0,
            clamp_p + d_bar * 6.0,
            [
                (r_bar + 0.15, 0.0), (r_bar + 3.8, 1.2), (r_bar + 4.4, 2.2),
                (r_bar + 4.4, 9.8), (r_bar + 3.8, 10.8), (r_bar + 0.15, 12.0),
            ],
            GUARD_BLACK,
            20,
        )
        # Clamp boss tab projecting cleanly forward from the collar
        boss_c = clamp_p + fp_bar * (r_bar + 7.5)
        _box_oriented(batch, boss_c, fp_bar, d_bar, up, 8.0, 5.8, 6.2, GUARD_BLACK, bevel=1.8)

        # Build ONE continuous closed beveled wing shell (black lower spine + KTM orange upper band)
        # Sweeps cleanly from inner edge |z|=236 to outer tip |z|=380, with zero gap between colors!
        n_u = 20
        rings = []
        # Cross-section loop indices: 0=bot_back, 1=mid_back, 2=top_back, 3=top_front, 4=mid_front, 5=bot_front
        # Orange band covers top half (1-2-3-4), black spine covers lower half (0-1-4-5), sharing exact seam vertices!
        inner_anchor = None
        for i in range(n_u + 1):
            t = i / n_u
            z_pos = 236.0 + 144.0 * t
            x_base = GRIP_CENTER_X + sweep * (z_pos - GRIP_CENTER_Z)
            x_off = -88.0 + 10.0 * t + 22.0 * (t**2.6)
            taper = sin(t * pi) ** 0.55
            y_mid = GRIP_CENTER_Y + 4.0 + 6.0 * sin(t * pi)
            h_top = 8.5 + 22.0 * taper
            h_bot = 6.5 + 18.0 * taper
            half_th = 2.4 + 0.9 * taper  # crisp beveled 4.8-6.6mm thickness (never razor thin)
            p_c = Vector((x_base + x_off, y_mid, sign * z_pos))
            # Slightly cupped concave profile toward rider for authentic MX flag curvature
            p_top = p_c + up * h_top + Vector((9.5 * (1.0 - 0.3 * t), 0.0, 0.0))
            p_mid = p_c + Vector((-3.0, 0.0, 0.0))
            p_bot = p_c - up * h_bot + Vector((7.5, 0.0, 0.0))
            f_off = Vector((-half_th, 0.0, 0.0))
            b_off = Vector((half_th, 0.0, 0.0))
            # 6-point closed cross-section (beveled front & back around continuous seam)
            pts_sec = [
                p_bot + b_off * 0.65,   # 0: bot back
                p_mid + b_off,          # 1: mid back (shared seam)
                p_top + b_off * 0.65,   # 2: top back
                p_top + f_off * 0.65,   # 3: top front
                p_mid + f_off,          # 4: mid front (shared seam)
                p_bot + f_off * 0.65,   # 5: bot front
            ]
            base = len(batch.vertices)
            batch.vertices.extend(pts_sec)
            rings.append(base)
            if i == 1:
                inner_anchor = p_mid + b_off * 0.4 - up * 3.0

        # Stitch continuous outer surface between adjacent cross-sections (zero internal duplicate faces!)
        # Segment (a, b, material) around loop 0->1->2->3->4->5->0
        seg_mats = [
            (0, 1, GUARD_BLACK),
            (1, 2, KTM_ORANGE_PLASTIC),
            (2, 3, KTM_ORANGE_PLASTIC),
            (3, 4, KTM_ORANGE_PLASTIC),
            (4, 5, GUARD_BLACK),
            (5, 0, GUARD_BLACK),
        ]
        for i in range(n_u):
            r0, r1 = rings[i], rings[i + 1]
            for a, b, mat in seg_mats:
                quad = (r0 + a, r1 + a, r1 + b, r0 + b) if sign > 0 else (r0 + b, r1 + b, r1 + a, r0 + a)
                batch.face(quad, mat, a in (0, 1, 3, 4))

        # Watertight end caps at inner (i=0) and outer (i=n_u) ends matching split material cleanly
        for ring, flip in ((rings[0], sign > 0), (rings[-1], sign < 0)):
            q_orange = (ring + 1, ring + 2, ring + 3, ring + 4)
            q_black = (ring + 0, ring + 1, ring + 4, ring + 5)
            batch.face(q_orange[::-1] if flip else q_orange, KTM_ORANGE_PLASTIC, False)
            batch.face(q_black[::-1] if flip else q_black, GUARD_BLACK, False)

        # Slim curved black mounting arm connecting clamp boss DIRECTLY INTO inner shell spine (zero gap!)
        d_out = Vector((sweep, 0.0, sign)).normalized()
        arm_pts = _bezier(
            boss_c + fp_bar * 5.0,
            boss_c + fp_bar * 56.0 + d_out * 18.0 - up * 1.0,
            inner_anchor - d_out * 24.0 + Vector((-16.0, 0.0, 0.0)),
            inner_anchor + d_out * 4.0,
            steps=14,
        )
        _tube(batch, arm_pts, 4.4, GUARD_BLACK, sides=12, cap_start=True, cap_end=True)


def _add_cables(batch, exits, spec):
    """Neat curved black EPDM cables tucked cleanly behind the TFT down behind the headlight mask."""
    # Throttle twin cables (right side -> curves behind TFT -> down into steering neck opening)
    th0 = exits["throttle_exit"]
    for off_z in (-4.5, 4.5):
        pts = _bezier(
            th0 + Vector((0.0, 0.0, off_z)),
            th0 + Vector((-48.0, -2.0, 26.0 + off_z * 0.5)),
            Vector((-274.0, 995.0, -34.0 + off_z)),
            Vector((-252.0, 912.0, -26.0 + off_z * 0.6)),
            steps=22,
        )
        _tube(batch, pts, 2.35, CABLE_RUBBER, sides=10, cap_start=True, cap_end=True)

    # Front brake hydraulic hose (right master cylinder -> sweeps behind TFT -> left fork side)
    br0 = exits["brake_exit"]
    br_pts = _bezier(
        br0,
        br0 + Vector((-58.0, -6.0, 42.0)),
        Vector((-292.0, 982.0, 18.0)),
        Vector((-286.0, 882.0, 46.0)),
        steps=24,
    )
    _tube(batch, br_pts, 3.0, CABLE_RUBBER, sides=12, cap_start=True, cap_end=True)

    # Hydraulic clutch line (left master cylinder -> curves neatly behind TFT -> down right side of neck)
    cl0 = exits["clutch_exit"]
    cl_pts = _bezier(
        cl0,
        cl0 + Vector((-52.0, -8.0, -36.0)),
        Vector((-278.0, 990.0, 32.0)),
        Vector((-250.0, 908.0, 26.0)),
        steps=22,
    )
    _tube(batch, cl_pts, 2.75, CABLE_RUBBER, sides=12, cap_start=True, cap_end=True)


def _tft_basis():
    """Orthonormal basis of the landscape TFT facing directly toward RIDER_EYE_MM."""
    normal = (RIDER_EYE_MM - TFT_CENTER_MM).normalized()  # points toward rider (+X, +Y)
    world_up = Vector((0.0, 1.0, 0.0))
    # Looking forward (-X) toward the bike from the rider's seat, screen RIGHT is -Z in scan mm!
    right = world_up.cross(normal).normalized()
    # Confirm right points toward -Z (rider's right)
    if right.z > 0:
        right = -right
    up = normal.cross(right).normalized()
    if up.y < 0:
        up = -up
    return right, up, normal


def _add_tft_housing(batch):
    """Thin beveled landscape TFT casing mounted cleanly on twin bracket arms attached to bar clamps."""
    right, up, normal = _tft_basis()
    hx = TFT_OUTER_W * 0.5
    hy = TFT_OUTER_H * 0.5
    hz = TFT_THICK * 0.5

    # Thin chamfered black aluminum outer shell
    _box_oriented(batch, TFT_CENTER_MM - normal * hz, right, up, normal, hx, hy, hz, TFT_BEZEL, bevel=3.5)
    # Recessed matte dark inner bezel border around active screen area
    _box_oriented(batch, TFT_CENTER_MM - normal * 0.5, right, up, normal, hx - 4.0, hy - 4.0, 0.7, TFT_INNER)

    # Twin slim machined mounting bracket arms tying TFT back cleanly to the front of bar clamp risers
    for sign in (-1.0, 1.0):
        zc = sign * 44.0
        mount_bar = Vector((BAR_CENTER_X - 18.0, BAR_CENTER_Y + 4.0, zc))
        mount_tft = TFT_CENTER_MM - normal * (TFT_THICK + 1.0) + right * (-sign * 42.0) - up * 14.0
        _tube(batch, [mount_bar, (mount_bar + mount_tft) * 0.5 - normal * 2.0 - up * 2.0, mount_tft], 3.8, GUARD_BLACK, sides=10, cap_start=True, cap_end=True)
        # Tiny silver bolt tab at bar-clamp front
        _add_bolt(batch, mount_bar - Vector((2.5, 0.0, 0.0)), (-1, 0, 0), r_head=3.0, h_head=2.4, mat=BOLT_STEEL)

    return right, up, normal


def _add_tft_screen_mesh(packer, right, up, normal):
    """Add standalone UV-mapped landscape quad `TftScreen` for live CanvasTexture telemetry."""
    # Place 0.6mm in front of matte bezel plane so zero z-fighting
    c = TFT_CENTER_MM + normal * 0.6
    hw = TFT_SCREEN_W * 0.5
    hh = TFT_SCREEN_H * 0.5
    # Corners: bottom-left, bottom-right, top-right, top-left (facing rider!)
    # UV with flipY=false in Three.js: (0,1)=bottom-left, (1,1)=bottom-right, (1,0)=top-right, (0,0)=top-left
    corners_mm = [
        c - right * hw - up * hh,
        c + right * hw - up * hh,
        c + right * hw + up * hh,
        c - right * hw + up * hh,
    ]
    verts_m = np.array(
        [[p.x * 0.001, p.y * 0.001 - 0.55, p.z * 0.001] for p in corners_mm],
        dtype="<f4",
    )
    n_vec = np.rint(np.tile(np.array([normal.x, normal.y, normal.z]), (4, 1)) * 127).astype("i1")
    uvs = np.array([[0.0, 1.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]], dtype="<f4")
    # Convert UVs to normalized u16 for compact glTF consistency
    uv_u16 = np.rint(uvs * 65535.0).astype("<u2")
    idx = np.array([[0, 1, 2], [0, 2, 3]], dtype="<u2")
    mat_id = packer.material_id("CockpitTFTMaterial", (0.02, 0.025, 0.03), 0.05, 0.16)
    attrs = {
        "POSITION": packer.attribute(
            verts_m, "VEC3", 5126, min=verts_m.min(0).tolist(), max=verts_m.max(0).tolist()
        ),
        "NORMAL": packer.attribute(n_vec, "VEC3", 5120, normalized=True),
        "TEXCOORD_0": packer.attribute(uv_u16, "VEC2", 5123, normalized=True),
    }
    packer.add_mesh("TftScreen", attrs, [(mat_id, idx)], len(verts_m))


def _add_mask_backing(batch, scan, parts, spec):
    """Build a smooth, inset, contour-following matte-black backing shell behind the OEM headlight mask."""
    ax, nx, p_seal = _fork_frame(spec)
    pts = scan.points
    faces = scan.faces[parts["Steering"]]
    fc = pts[faces].mean(1)
    d = fc[:, :2] - p_seal
    u = d @ nx
    s = d @ ax
    z = fc[:, 2]
    w = np.abs(z)
    mask_f = _mask_keep_predicate(u, s, w) & (s >= 342.0) & (s <= 530.0) & (u > -115.0)
    if np.count_nonzero(mask_f) < 120:
        return 0
    used_u = u[mask_f]
    used_s = s[mask_f]
    used_z = z[mask_f]
    used_w = w[mask_f]

    # Measure smooth symmetric half-width envelope z_lim(s) strictly INSIDE the real orange mask edge
    # Inset by 8.0mm so ZERO dark backing can EVER poke outside the orange silhouette (front or diagonal).
    ns = 22
    nz = 24
    s_rows = np.linspace(354.0, 520.0, ns)
    raw_w = np.zeros(ns, dtype=float)
    for i, sv in enumerate(s_rows):
        band = np.abs(used_s - sv) <= 7.5
        if np.count_nonzero(band) >= 12:
            raw_w[i] = float(np.percentile(used_w[band], 94))
        elif i > 0:
            raw_w[i] = raw_w[i - 1]
    # 3-tap Gaussian smoothing on half-width envelope so sides are silky continuous (zero sawtooth!)
    smooth_w = np.copy(raw_w)
    for _ in range(2):
        tmp = smooth_w.copy()
        for i in range(ns):
            lo = max(0, i - 1)
            hi = min(ns, i + 2)
            weights = np.array([1.0 if k != i else 2.0 for k in range(lo, hi)])
            smooth_w[i] = float(np.sum(tmp[lo:hi] * weights) / np.sum(weights))
    # Taper top/bottom ends softly inward & enforce clean inset margin
    z_lim = np.maximum(14.0, smooth_w - 8.5)
    z_lim[0] *= 0.88
    z_lim[-1] *= 0.90

    # Sample smooth inner surface u_inner(s, z) via distance-weighted Gaussian kernel over real mask faces
    u_front = np.zeros((ns, nz), dtype=float)
    u_back = np.zeros((ns, nz), dtype=float)
    fracs = np.linspace(-1.0, 1.0, nz)
    inv_2sig_s2 = 1.0 / (2.0 * 14.0**2)
    inv_2sig_z2 = 1.0 / (2.0 * 14.0**2)
    for i, sv in enumerate(s_rows):
        zw = z_lim[i]
        # Pre-filter mask faces near this s row for speed
        near_s = np.abs(used_s - sv) <= 28.0
        if not np.any(near_s):
            continue
        su = used_u[near_s]
        ss = used_s[near_s]
        sz = used_z[near_s]
        ws = np.exp(-((ss - sv) ** 2) * inv_2sig_s2)
        for j, fr in enumerate(fracs):
            zv = fr * zw
            near_z = np.abs(sz - zv) <= 28.0
            if np.count_nonzero(near_z) >= 5:
                wt = ws[near_z] * np.exp(-((sz[near_z] - zv) ** 2) * inv_2sig_z2)
                u_avg = float(np.sum(wt * su[near_z]) / np.maximum(1e-9, np.sum(wt)))
            else:
                u_avg = float(np.median(su))
            # Push cleanly rearward behind original white lens & orange shell (never pokes through front!)
            u_front[i, j] = u_avg + 5.0
            u_back[i, j] = u_avg + 8.0

    # One gentle smoothing pass over the u grid for completely crease-free satin backing
    for arr in (u_front, u_back):
        src = arr.copy()
        for i in range(1, ns - 1):
            for j in range(1, nz - 1):
                arr[i, j] = (
                    0.4 * src[i, j]
                    + 0.15 * (src[i - 1, j] + src[i + 1, j] + src[i, j - 1] + src[i, j + 1])
                )

    # Create smooth vertices (front inner wall & rear visible matte-black wall)
    vf = np.zeros((ns, nz), dtype=int)
    vb = np.zeros((ns, nz), dtype=int)
    for i, sv in enumerate(s_rows):
        zw = z_lim[i]
        for j, fr in enumerate(fracs):
            zv = fr * zw
            vf[i, j] = len(batch.vertices)
            batch.vertices.append(_to_mm(u_front[i, j], sv, zv, p_seal, ax, nx))
            vb[i, j] = len(batch.vertices)
            batch.vertices.append(_to_mm(u_back[i, j], sv, zv, p_seal, ax, nx))

    # Emit continuous smooth quads (normals verified: ax x z3 = +nx rear)
    for i in range(ns - 1):
        for j in range(nz - 1):
            f00, f10, f11, f01 = vf[i, j], vf[i + 1, j], vf[i + 1, j + 1], vf[i, j + 1]
            b00, b10, b11, b01 = vb[i, j], vb[i + 1, j], vb[i + 1, j + 1], vb[i, j + 1]
            batch.face((f00, f01, f11, f10), GUARD_BLACK, True)
            batch.face((b00, b10, b11, b01), GUARD_BLACK, True)

    # Smooth closed perimeter rim walls around all 4 smooth edges
    for j in range(nz - 1):
        # Bottom rim (i=0, normal -ax)
        batch.face((vf[0, j], vb[0, j], vb[0, j + 1], vf[0, j + 1]), GUARD_BLACK, True)
        # Top rim (i=ns-1, normal +ax)
        batch.face((vf[ns - 1, j], vf[ns - 1, j + 1], vb[ns - 1, j + 1], vb[ns - 1, j]), GUARD_BLACK, True)
    for i in range(ns - 1):
        # Right rim (j=0, normal -z3)
        batch.face((vf[i, 0], vf[i + 1, 0], vb[i + 1, 0], vb[i, 0]), GUARD_BLACK, True)
        # Left rim (j=nz-1, normal +z3)
        batch.face((vf[i, nz - 1], vb[i, nz - 1], vb[i + 1, nz - 1], vf[i + 1, nz - 1]), GUARD_BLACK, True)
    return (ns - 1) * (nz - 1)


def build_steering_neck(packer, fork_spec):
    """Build frame-fixed steering head tube, bearing cups, seals, neck gussets & fuel-cap collar."""
    ax, nx, p_seal = _fork_frame(fork_spec)
    ax3 = Vector((float(ax[0]), float(ax[1]), 0.0)).normalized()
    nx3 = Vector((float(nx[0]), float(nx[1]), 0.0)).normalized()
    z3 = Vector((0.0, 0.0, 1.0))

    p_stem = np.array(STEM_PIVOT_MM, dtype=float)
    u_stem = float((p_stem - p_seal) @ nx)
    s_stem0 = float((p_stem - p_seal) @ ax)

    b = wheels.Batch()
    # Steering head-tube barrel + upper/lower bearing cups & rubber dust seals (strictly centered on game pivot axis!)
    s_lo = s_stem0 - 73.0   # ~304.1 (meets CNC lower triple clamp top face)
    s_hi = s_stem0 + 70.0   # ~447.1 (meets CNC upper clamp dust-seal washer)
    p0 = _to_mm(u_stem, s_lo, 0.0, p_seal, ax, nx)
    p1 = _to_mm(u_stem, s_hi, 0.0, p_seal, ax, nx)
    length = (p1 - p0).length

    # Main KTM orange steel steering head tube
    b.sweep(
        p0, p1,
        [
            (22.0, 13.0), (24.5, 16.0), (24.5, length - 18.0), (22.0, length - 15.0),
            (17.0, length - 15.0), (17.0, 13.0),
        ],
        FRAME_ORANGE, 32,
    )
    # Lower machined bearing cup + black dust seal
    b.sweep(
        p0, p1,
        [
            (24.0, 0.0), (26.5, 1.8), (26.5, 9.5), (24.8, 12.0), (25.2, 16.5),
            (21.5, 16.5), (21.5, 0.0),
        ],
        NECK_STEEL, 32,
    )
    b.sweep(p0, p1, [(26.2, 0.8), (27.4, 2.0), (27.4, 5.2), (25.8, 6.2)], CABLE_RUBBER, 32)
    # Upper machined bearing cup + black rubber dust seal + thin orange anodized collar
    b.sweep(
        p0, p1,
        [
            (21.5, length - 16.5), (25.2, length - 16.5), (24.8, length - 11.0),
            (26.8, length - 8.5), (26.8, length - 1.2), (23.5, length), (21.5, length),
        ],
        NECK_STEEL, 32,
    )
    b.sweep(p0, p1, [(25.8, length - 5.5), (27.4, length - 4.2), (27.4, length - 1.0), (26.0, length - 0.2)], CABLE_RUBBER, 32)
    b.sweep(p0, p1, [(24.0, length - 12.5), (25.8, length - 11.2), (25.8, length - 8.8), (24.0, length - 7.8)], KTM_ORANGE, 32)

    # Twin compact orange frame-neck gussets tying head tube cleanly back into the twin frame spars
    for sign in (-1.0, 1.0):
        g_front = _to_mm(u_stem + 16.0, s_stem0 + 18.0, sign * 18.0, p_seal, ax, nx)
        g_rear = Vector((-182.0, 876.0, sign * 30.0))
        g_dir = (g_rear - g_front).normalized()
        g_up = g_dir.cross(z3 * sign).normalized()
        if g_up.y < 0:
            g_up = -g_up
        g_mid = (g_front + g_rear) * 0.5
        _box_oriented(b, g_mid, g_dir, z3, g_up, (g_rear - g_front).length * 0.5, 6.5, 14.0, FRAME_ORANGE, bevel=2.5)

    # Compact dark satin inner neck splash cover tucked tightly between head tube rear and fuel tank nose
    # Closes the open V gap below y=892 without rising above the frame spars or fuel cap
    _box_oriented(
        b,
        Vector((-204.0, 877.0, 0.0)),
        Vector((-1.0, 0.28, 0.0)).normalized(),
        z3,
        Vector((0.28, 1.0, 0.0)).normalized(),
        30.0,
        21.0,
        7.0,
        GUARD_BLACK,
        bevel=3.0,
    )

    # Tight matte-black fuel-cap inner neck collar tucked cleanly underneath the black fuel cap lid
    b.sweep(
        Vector((-145.0, 886.0, 0.0)),
        Vector((-145.0, 907.5, 0.0)),
        [
            (33.5, 0.0), (36.5, 2.0), (36.5, 19.5), (34.5, 21.5),
            (30.0, 21.5), (30.0, 0.0),
        ],
        GUARD_BLACK, 36,
    )

    neck_mesh, neck_mats = b.make("SteeringNeck")
    packer.hardware(neck_mesh, neck_mats, [0.0, -0.55, 0.0])
    return {"head_tube_len_mm": round(length, 1), "s_lo": round(s_lo, 1), "s_hi": round(s_hi, 1)}


def build_cockpit(packer, fork_spec, scan=None, parts=None):
    """Build procedural motocross cockpit (`Cockpit`) and live screen quad (`TftScreen`)."""
    b = wheels.Batch()
    _bridge_c, p_top, ax3, nx3, z3 = _add_triple_clamp(b, fork_spec)
    _add_bar_risers(b, p_top, ax3, nx3, z3)
    half_pts, sweep = _add_handlebars_and_grips(b)
    exits = _add_controls_and_levers(b, half_pts, sweep)
    _add_handguards(b, half_pts, sweep)
    _add_cables(b, exits, fork_spec)
    right, up, normal = _add_tft_housing(b)
    backing_cells = 0
    if scan is not None and parts is not None:
        backing_cells = _add_mask_backing(b, scan, parts, fork_spec)

    cockpit_mesh, cockpit_mats = b.make("Cockpit")
    packer.hardware(cockpit_mesh, cockpit_mats, [0.0, -0.55, 0.0])
    _add_tft_screen_mesh(packer, right, up, normal)

    return {
        "grip_center_mm": (GRIP_CENTER_X, GRIP_CENTER_Y, GRIP_CENTER_Z),
        "tft_center_mm": tuple(round(v, 2) for v in TFT_CENTER_MM),
        "tft_size_mm": (TFT_OUTER_W, TFT_OUTER_H, TFT_THICK),
        "tft_screen_mm": (TFT_SCREEN_W, TFT_SCREEN_H),
        "rider_eye_mm": tuple(round(v, 2) for v in RIDER_EYE_MM),
        "mask_backing_cells": backing_cells,
    }
