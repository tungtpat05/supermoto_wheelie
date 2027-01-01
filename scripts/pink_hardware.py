"""Pink Thunder 23 V3 PBR finish & face-level detailing pass for wheel_parts."""

from math import hypot

PINK_SPOKE = ("Pink anodised spoke", (0.72, 0.12, 0.36), 0.82, 0.26)
ROSE_ACCENT = ("Anodised rose detail", (0.68, 0.14, 0.36), 0.82, 0.26)
ROSE_EDGE = ("Anodised rose bevel", (0.80, 0.28, 0.49), 0.86, 0.21)
PINK_BLOCK = ("Adjuster anodised pink", (0.72, 0.12, 0.36), 0.65, 0.31)
VIOLET = ("Metallic violet anodised", (0.20, 0.055, 0.34), 0.80, 0.28)
VIOLET_DEEP = ("Metallic violet satin", (0.11, 0.030, 0.20), 0.80, 0.28)
VIOLET_EDGE = ("Violet machined ridge", (0.34, 0.12, 0.52), 0.86, 0.21)
CAST_GRAPHITE = ("Graphite cast metal", (0.145, 0.140, 0.136), 0.48, 0.46)
WARM_GRAPHITE = ("Graphite warm bevel", (0.28, 0.255, 0.232), 0.55, 0.36)
DISC_SILVER = ("Wave disc lathe silver", (0.69, 0.70, 0.72), 0.90, 0.25)
DISC_BORDER = ("Wave disc turned steel", (0.58, 0.59, 0.61), 0.84, 0.33)
DISC_SLOT = ("Wave disc cutout edge", (0.25, 0.255, 0.275), 0.66, 0.32)
TI_SATIN = ("Caliper satin titanium", (0.23, 0.24, 0.26), 0.55, 0.36)
TI_EDGE = ("Titanium machined bevel", (0.40, 0.41, 0.43), 0.66, 0.32)
ALU_CAP = ("Brushed aluminium cap", (0.76, 0.78, 0.80), 0.55, 0.38)
ALU_WARM = ("Cast aluminium warm", (0.55, 0.53, 0.50), 0.55, 0.38)
SILVER_CNC = ("Machined silver edge", (0.79, 0.81, 0.84), 0.86, 0.21)
SILVER_WARM = ("Warm stainless hardware", (0.74, 0.73, 0.70), 0.86, 0.21)
STEEL_WARM = ("Stainless warm steel", (0.56, 0.54, 0.51), 0.66, 0.32)
FASTENER_DARK = ("Dark titanium hardware", (0.10, 0.105, 0.115), 0.66, 0.32)
BLACK_SATIN = ("Satin graphite 7075", (0.028, 0.029, 0.034), 0.49, 0.34)
SPROCKET_TEETH = ("Sprocket tooth graphite", (0.056, 0.057, 0.063), 0.66, 0.32)
NIPPLE_SEAT = ("Nipple collar titanium", (0.20, 0.205, 0.225), 0.55, 0.36)
ROSE_BRONZE = ("Rose bronze ferrule", (0.49, 0.27, 0.21), 0.73, 0.32)


def _remap(part, materials, fn):
    if not part.polygons:
        return part, materials
    used, index, ids = [], {}, []
    for p in part.polygons:
        m = fn(p, materials[p.material_index])
        if m not in index:
            index[m] = len(used)
            used.append(m)
        ids.append(index[m])
    part.materials.clear()
    for _ in used:
        part.materials.append(None)
    part.polygons.foreach_set("material_index", ids)
    part.update()
    part.calc_loop_triangles()
    return part, used


def finish(part, materials):
    """Recolour and detail a (bpy.types.Mesh, materials) pair before RigPacker.hardware."""
    name = part.name
    if name.endswith("Spokes"):
        return _remap(part, materials, lambda p, m: PINK_SPOKE)
    if name.endswith("Nipples"):
        table = {"CNC bright edge": SILVER_CNC, "Caliper - titanium": NIPPLE_SEAT}
        return _remap(part, materials, lambda p, m: table.get(m[0], m))
    if name.endswith("Hub"):

        def pick(p, m):
            if m[0] == "Cast aluminium":
                r, nz = hypot(p.center.x, p.center.y), abs(p.normal.z)
                return (
                    VIOLET_EDGE
                    if (0.022 < r < 0.0375 and 0.28 < nz < 0.90) or (r > 0.0372 and nz < 0.25)
                    else VIOLET
                )
            return {"CNC bright edge": SILVER_CNC, "Satin black 7075": BLACK_SATIN}.get(m[0], m)

        return _remap(part, materials, pick)
    if name.endswith("Channel"):

        def pick(p, m):
            c, n = p.center, p.normal
            nz = abs(n.z)
            if 0.22 < nz < 0.88:
                return VIOLET_EDGE
            return VIOLET if (nz < 0.22 and c.x * n.x + c.y * n.y < 0) else VIOLET_DEEP

        return _remap(part, materials, pick)
    if name.endswith("Track"):
        rmax = max((hypot(v.co.x, v.co.y) for v in part.vertices), default=1.0)

        def pick(p, m):
            rn, nz = hypot(p.center.x, p.center.y) / rmax, abs(p.normal.z)
            if nz > 0.98:
                return DISC_BORDER
            if rn > 0.96 and 0.20 < nz < 0.98:
                return SILVER_CNC
            return DISC_SILVER if rn >= 0.84 else DISC_SLOT

        return _remap(part, materials, pick)
    if name.endswith("Disc"):

        def pick(p, m):
            if m[0] == "Caliper - titanium":
                return VIOLET
            if m[0] == "Cast aluminium":
                return VIOLET_EDGE if (0.18 < abs(p.normal.z) < 0.96 and p.area > 5e-7) else ALU_CAP
            return {
                "CNC bright edge": SILVER_CNC,
                "Steel - cold machined": FASTENER_DARK,
                "Satin black 7075": BLACK_SATIN,
            }.get(m[0], m)

        return _remap(part, materials, pick)
    if name.endswith("Caliper"):
        pads = [p.center for p in part.polygons if materials[p.material_index][0] == "Friction pad"]
        z_disc = sum(c.z for c in pads) / len(pads) if pads else 0.0
        sign = 1.0 if z_disc >= 0 else -1.0
        pad_rmax = max((hypot(c.x, c.y) for c in pads), default=0.0)

        def pick(p, m):
            z_rel, nz, r = sign * (p.center.z - z_disc), abs(p.normal.z), hypot(p.center.x, p.center.y)
            if m[0] == "Caliper - titanium":
                if z_rel > 0.0285:
                    return ROSE_EDGE if 0.22 < nz < 0.90 else ROSE_ACCENT
                return TI_EDGE if (0.18 < nz < 0.94 and p.area > 6e-7) else TI_SATIN
            if m[0] == "Steel - cold machined":
                return ROSE_ACCENT if r > pad_rmax - 0.015 else SILVER_WARM
            return {
                "Cast aluminium": ALU_CAP,
                "CNC bright edge": FASTENER_DARK,
                "Satin black 7075": BLACK_SATIN,
                "Bronze ferrule": ROSE_BRONZE,
            }.get(m[0], m)

        return _remap(part, materials, pick)
    if name.endswith("Bracket"):
        return _remap(
            part,
            materials,
            lambda p, m: (
                (TI_EDGE if 0.20 < abs(p.normal.z) < 0.96 else TI_SATIN)
                if m[0] == "Cast aluminium"
                else m
            ),
        )
    if name == "FrontAxle":

        def pick(p, m):
            if m[0] == "Caliper - titanium":
                return (
                    WARM_GRAPHITE if (0.20 < abs(p.normal.z) < 0.94 and p.area > 8e-7) else CAST_GRAPHITE
                )
            return {
                "Cast aluminium": ALU_WARM,
                "CNC bright edge": SILVER_WARM,
                "Satin black 7075": BLACK_SATIN,
                "Steel - cold machined": STEEL_WARM,
            }.get(m[0], m)

        return _remap(part, materials, pick)
    if name == "RearAxle":
        table = {
            "Satin aluminium beam": ("Brushed end block", (0.31, 0.305, 0.33), 0.61, 0.36),
            "Caliper - titanium": CAST_GRAPHITE,
            "CNC bright edge": SILVER_WARM,
            "Steel - cold machined": STEEL_WARM,
        }
        return _remap(part, materials, lambda p, m: table.get(m[0], m))
    if name == "RearAdjuster":

        def pick(p, m):
            if m[0].startswith("Adjuster -"):
                return ROSE_EDGE if 0.20 < abs(p.normal.z) < 0.96 else PINK_BLOCK
            return {
                "CNC bright edge": SILVER_CNC,
                "Steel - cold machined": FASTENER_DARK,
                "Satin black 7075": BLACK_SATIN,
                "Cast aluminium": ALU_CAP,
            }.get(m[0], m)

        return _remap(part, materials, pick)
    if name == "RearSprocket":
        return _remap(
            part,
            materials,
            lambda p, m: (
                SILVER_CNC
                if m[0] == "CNC bright edge"
                else (SPROCKET_TEETH if hypot(p.center.x, p.center.y) > 0.094 else BLACK_SATIN)
            ),
        )
    if name == "RearSprocketHardware":

        def pick(p, m):
            if m[0] == "Cast aluminium":
                return VIOLET_EDGE if 0.18 < abs(p.normal.z) < 0.96 else VIOLET
            return {
                "Caliper - titanium": NIPPLE_SEAT,
                "CNC bright edge": SILVER_CNC,
                "Satin black 7075": BLACK_SATIN,
            }.get(m[0], m)

        return _remap(part, materials, pick)
    return part, materials


def rim(side):
    """Rolled lips follow the stock bead width. No fragments from the fused hose."""
    from bike_wheels import Batch

    front = side == "Front"
    r, w = (238, 33.7) if front else (210, 32.7)
    bore = 221 if front else 195
    p = [
        (bore, -22),
        (bore + 2, -w + 3),
        (r - 8, -w),
        (r, -w),
        (r + 1, -w + 1),
        (r + 1, -w + 2.5),
        (r - 4, -w + 4),
        (r - 5, -17),
    ]
    b = Batch()
    b.sweep((0, 0, 0), (0, 0, 1), p + [(a, -z) for a, z in p[::-1]], VIOLET, 192)
    return b.make(side + "Rim")
