"""Parameterized V3 PBR finish & rolled-rim builder for non-Pink fleet bikes.

Mirrors the face-level detailing quality of pink_hardware.py while strictly
preserving each bike's authentic livery colors (no pink/magenta on other bikes).
"""

from dataclasses import dataclass
from math import hypot

# Shared neutral metallic / hardware finishes (linear RGB)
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
BRONZE_FERRULE = ("Bronze brake ferrule", (0.49, 0.31, 0.13), 0.73, 0.32)

# Shared anodized black rim materials
RIM_BLACK = ("Rim satin black", (0.030, 0.032, 0.038), 0.78, 0.26)
RIM_BLACK_DEEP = ("Rim satin black deep", (0.016, 0.017, 0.021), 0.78, 0.28)
RIM_BLACK_EDGE = ("Rim machined edge", (0.16, 0.17, 0.19), 0.86, 0.22)

# Spokes & hubs
SPOKE_STEEL = ("Stainless spoke", (0.64, 0.66, 0.69), 0.90, 0.23)
HUB_ALU = ("Hub brushed silver", (0.44, 0.46, 0.48), 0.80, 0.28)
HUB_ALU_EDGE = ("Hub silver bevel", (0.68, 0.70, 0.73), 0.88, 0.20)
HUB_GRAPHITE = ("Hub dark graphite", (0.11, 0.115, 0.125), 0.80, 0.27)
HUB_GRAPHITE_EDGE = ("Hub graphite bevel", (0.25, 0.26, 0.28), 0.86, 0.21)
HUB_ORANGE = ("Hub anodised orange", (0.68, 0.155, 0.014), 0.82, 0.26)
HUB_ORANGE_EDGE = ("Hub orange bevel", (0.86, 0.28, 0.055), 0.88, 0.20)

# Bike accents (never pink/magenta)
RED_ACCENT = ("Anodised red detail", (0.52, 0.022, 0.014), 0.82, 0.26)
RED_EDGE = ("Anodised red bevel", (0.72, 0.075, 0.045), 0.86, 0.21)
RED_BLOCK = ("Adjuster anodised red", (0.54, 0.022, 0.014), 0.68, 0.30)

ORANGE_ACCENT = ("Anodised orange detail", (0.66, 0.145, 0.012), 0.82, 0.26)
ORANGE_EDGE = ("Anodised orange bevel", (0.85, 0.275, 0.055), 0.86, 0.21)
ORANGE_BLOCK = ("Adjuster anodised orange", (0.68, 0.145, 0.012), 0.68, 0.30)

# Rear swingarm axle block finishes
AXLE_SILVER = ("Brushed silver end block", (0.58, 0.59, 0.58), 0.55, 0.38)
AXLE_SILVER_EDGE = ("Brushed silver bevel edge", (0.82, 0.84, 0.86), 0.88, 0.20)
AXLE_METAL_SILVER = ("Metallic silver arm", (0.60, 0.62, 0.65), 0.80, 0.30)
AXLE_SILVER_RIDGE = ("Metallic silver ridge", (0.88, 0.90, 0.92), 0.92, 0.18)
AXLE_GRAPHITE_DARK = ("Dark graphite arm", (0.14, 0.145, 0.155), 0.58, 0.38)
AXLE_GRAPHITE_EDGE = ("Dark graphite light edge", (0.48, 0.50, 0.53), 0.80, 0.26)
AXLE_GUNMETAL = ("Dark gunmetal end block", (0.21, 0.215, 0.225), 0.58, 0.38)
AXLE_BLACK = ("Satin black end block", (0.042, 0.046, 0.054), 0.58, 0.34)
AXLE_BLACK_EDGE = ("Satin black bevel edge", (0.26, 0.28, 0.32), 0.78, 0.24)

# Chain & rim marking finishes
GOLD_CHAIN = ("Gold drive chain", (0.68, 0.44, 0.09), 0.88, 0.25)
GOLD_CHAIN_EDGE = ("Gold chain bright bevel", (0.86, 0.62, 0.18), 0.92, 0.20)
RIM_DECAL_GOLD = ("Rim marking gold", (0.86, 0.66, 0.10), 0.35, 0.38)
RIM_DECAL_ORANGE = ("Rim marking orange", (0.86, 0.27, 0.04), 0.35, 0.38)

# Fork upper stanchion / collar accents
COLLAR_GOLD = ("Fork collar gold", (0.58, 0.45, 0.24), 0.78, 0.28)
COLLAR_SILVER = ("Fork collar silver", (0.52, 0.54, 0.56), 0.75, 0.30)
COLLAR_BLUE = ("Fork collar steel blue", (0.09, 0.18, 0.30), 0.76, 0.28)


@dataclass(frozen=True)
class FleetPalette:
    name: str
    rim: tuple
    rim_deep: tuple
    rim_edge: tuple
    hub: tuple
    hub_edge: tuple
    spoke: tuple
    accent: tuple
    accent_edge: tuple
    adjuster: tuple
    sprocket_carrier: tuple
    sprocket_carrier_edge: tuple
    rear_axle_block: tuple
    cuff_band: tuple
    seal_collar: tuple
    guard_fallback_rgb: tuple  # 0..255 sRGB-ish uint8
    rear_axle_edge: tuple = None
    rim_decal: tuple = None


def _assert_not_pink(rgb, label):
    r, g, b = rgb
    # Reject magenta/pink hues where both R and B strongly dominate G.
    if r > 0.35 and b > 0.22 and g < min(r, b) * 0.75:
        raise AssertionError(f"Pink/magenta color forbidden on fleet bike: {label}={rgb}")


def _check_palette(p: FleetPalette):
    for field_name in (
        "rim",
        "rim_deep",
        "rim_edge",
        "hub",
        "hub_edge",
        "spoke",
        "accent",
        "accent_edge",
        "adjuster",
        "sprocket_carrier",
        "sprocket_carrier_edge",
        "rear_axle_block",
        "cuff_band",
        "seal_collar",
    ):
        _assert_not_pink(getattr(p, field_name)[1], f"{p.name}.{field_name}")


FANTIC_PALETTE = FleetPalette(
    name="Fantic XXF 450",
    rim=RIM_BLACK,
    rim_deep=RIM_BLACK_DEEP,
    rim_edge=RIM_BLACK_EDGE,
    hub=HUB_ALU,
    hub_edge=HUB_ALU_EDGE,
    spoke=SPOKE_STEEL,
    accent=RED_ACCENT,
    accent_edge=RED_EDGE,
    adjuster=RED_BLOCK,
    sprocket_carrier=HUB_GRAPHITE,
    sprocket_carrier_edge=HUB_GRAPHITE_EDGE,
    rear_axle_block=AXLE_SILVER,
    rear_axle_edge=AXLE_SILVER_EDGE,
    cuff_band=RED_BLOCK,
    seal_collar=COLLAR_GOLD,
    guard_fallback_rgb=(220, 220, 218),
)

KTM_PALETTE = FleetPalette(
    name="KTM EXC 450",
    rim=RIM_BLACK,
    rim_deep=RIM_BLACK_DEEP,
    rim_edge=RIM_BLACK_EDGE,
    hub=HUB_GRAPHITE,
    hub_edge=HUB_GRAPHITE_EDGE,
    spoke=SPOKE_STEEL,
    accent=ORANGE_ACCENT,
    accent_edge=ORANGE_EDGE,
    adjuster=ORANGE_BLOCK,
    sprocket_carrier=HUB_ORANGE,
    sprocket_carrier_edge=HUB_ORANGE_EDGE,
    rear_axle_block=AXLE_GRAPHITE_DARK,
    rear_axle_edge=AXLE_GRAPHITE_EDGE,
    rim_decal=RIM_DECAL_GOLD,
    cuff_band=ORANGE_BLOCK,
    seal_collar=COLLAR_SILVER,
    guard_fallback_rgb=(215, 88, 28),
)

KTM_F_PALETTE = FleetPalette(
    name="KTM EXC-F 450",
    rim=RIM_BLACK,
    rim_deep=RIM_BLACK_DEEP,
    rim_edge=RIM_BLACK_EDGE,
    hub=HUB_ALU,
    hub_edge=HUB_ALU_EDGE,
    spoke=SPOKE_STEEL,
    accent=ORANGE_ACCENT,
    accent_edge=ORANGE_EDGE,
    adjuster=ORANGE_BLOCK,
    sprocket_carrier=HUB_ALU,
    sprocket_carrier_edge=HUB_ALU_EDGE,
    rear_axle_block=AXLE_METAL_SILVER,
    rear_axle_edge=AXLE_SILVER_RIDGE,
    cuff_band=ORANGE_BLOCK,
    seal_collar=COLLAR_SILVER,
    guard_fallback_rgb=(215, 88, 28),
)

NONAME1_PALETTE = FleetPalette(
    name="Noname 1",
    rim=RIM_BLACK,
    rim_deep=RIM_BLACK_DEEP,
    rim_edge=RIM_BLACK_EDGE,
    hub=HUB_ORANGE,
    hub_edge=HUB_ORANGE_EDGE,
    spoke=SPOKE_STEEL,
    accent=ORANGE_ACCENT,
    accent_edge=ORANGE_EDGE,
    adjuster=ORANGE_BLOCK,
    sprocket_carrier=HUB_ORANGE,
    sprocket_carrier_edge=HUB_ORANGE_EDGE,
    rear_axle_block=AXLE_BLACK,
    rear_axle_edge=AXLE_BLACK_EDGE,
    rim_decal=RIM_DECAL_ORANGE,
    cuff_band=ORANGE_BLOCK,
    seal_collar=COLLAR_BLUE,
    guard_fallback_rgb=(28, 30, 35),
)

NONAME2_PALETTE = FleetPalette(
    name="Noname 2",
    rim=RIM_BLACK,
    rim_deep=RIM_BLACK_DEEP,
    rim_edge=RIM_BLACK_EDGE,
    hub=HUB_ORANGE,
    hub_edge=HUB_ORANGE_EDGE,
    spoke=SPOKE_STEEL,
    accent=ORANGE_ACCENT,
    accent_edge=ORANGE_EDGE,
    adjuster=ORANGE_BLOCK,
    sprocket_carrier=HUB_ORANGE,
    sprocket_carrier_edge=HUB_ORANGE_EDGE,
    rear_axle_block=AXLE_METAL_SILVER,
    rear_axle_edge=AXLE_SILVER_RIDGE,
    rim_decal=RIM_DECAL_ORANGE,
    cuff_band=ORANGE_BLOCK,
    seal_collar=COLLAR_SILVER,
    guard_fallback_rgb=(22, 34, 58),
)

for _pal in (FANTIC_PALETTE, KTM_PALETTE, KTM_F_PALETTE, NONAME1_PALETTE, NONAME2_PALETTE):
    _check_palette(_pal)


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


def finish(part, materials, palette: FleetPalette):
    """Apply V3 PBR face-level detailing using the bike's authentic FleetPalette."""
    name = part.name
    if name.endswith("Spokes"):
        return _remap(part, materials, lambda p, m: palette.spoke)
    if name.endswith("Nipples"):
        table = {"CNC bright edge": SILVER_CNC, "Caliper - titanium": NIPPLE_SEAT}
        return _remap(part, materials, lambda p, m: table.get(m[0], m))
    if name.endswith("Hub"):

        def pick(p, m):
            if m[0] == "Cast aluminium":
                r, nz = hypot(p.center.x, p.center.y), abs(p.normal.z)
                return (
                    palette.hub_edge
                    if (0.022 < r < 0.0375 and 0.28 < nz < 0.90) or (r > 0.0372 and nz < 0.25)
                    else palette.hub
                )
            return {"CNC bright edge": SILVER_CNC, "Satin black 7075": BLACK_SATIN}.get(m[0], m)

        return _remap(part, materials, pick)
    if name.endswith("Channel"):

        def pick(p, m):
            c, n = p.center, p.normal
            nz = abs(n.z)
            if 0.22 < nz < 0.88:
                return palette.rim_edge
            return palette.rim if (nz < 0.22 and c.x * n.x + c.y * n.y < 0) else palette.rim_deep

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
                return palette.hub
            if m[0] == "Cast aluminium":
                return palette.hub_edge if (0.18 < abs(p.normal.z) < 0.96 and p.area > 5e-7) else ALU_CAP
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
                    return palette.accent_edge if 0.22 < nz < 0.90 else palette.accent
                return TI_EDGE if (0.18 < nz < 0.94 and p.area > 6e-7) else TI_SATIN
            if m[0] == "Steel - cold machined":
                return palette.accent if r > pad_rmax - 0.015 else SILVER_WARM
            return {
                "Cast aluminium": ALU_CAP,
                "CNC bright edge": FASTENER_DARK,
                "Satin black 7075": BLACK_SATIN,
                "Bronze ferrule": BRONZE_FERRULE,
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
        edge_mat = palette.rear_axle_edge or palette.rear_axle_block
        table = {
            "Caliper - titanium": CAST_GRAPHITE,
            "CNC bright edge": SILVER_WARM,
            "Steel - cold machined": STEEL_WARM,
        }

        def pick(p, m):
            if m[0] in ("Satin aluminium beam", "Dark satin aluminium beam", "Fork protector black", "Metallic silver arm", "Dark graphite arm"):
                nz = abs(p.normal.z)
                return edge_mat if 0.20 <= nz <= 0.92 else palette.rear_axle_block
            return table.get(m[0], m)

        return _remap(part, materials, pick)
    if name == "RearAdjuster":

        def pick(p, m):
            if m[0].startswith("Adjuster -"):
                return palette.accent_edge if 0.20 < abs(p.normal.z) < 0.96 else palette.adjuster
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
                return (
                    palette.sprocket_carrier_edge
                    if 0.18 < abs(p.normal.z) < 0.96
                    else palette.sprocket_carrier
                )
            return {
                "Caliper - titanium": NIPPLE_SEAT,
                "CNC bright edge": SILVER_CNC,
                "Satin black 7075": BLACK_SATIN,
            }.get(m[0], m)

        return _remap(part, materials, pick)
    return part, materials


def finish_gold_chain(part, materials):
    """Recolor shared ChainLink plates/bevels to gold while keeping steel pins dark."""
    table = {
        "Nickel chain": GOLD_CHAIN,
        "CNC bright edge": GOLD_CHAIN_EDGE,
    }
    return _remap(part, materials, lambda p, m: table.get(m[0], m))


def rim(side, r, bore, half_w, palette: FleetPalette):
    """Rolled 192-segment rim profile matching each bike's stock bead radius and width."""
    from math import atan2, degrees
    from bike_wheels import Batch

    w = half_w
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
    b.sweep((0, 0, 0), (0, 0, 1), p + [(a, -z) for a, z in p[::-1]], palette.rim, 192)
    mesh, mats = b.make(side + "Rim")
    if palette.rim_decal is not None:
        r_min = (r - 8.5) * 0.001
        decal = palette.rim_decal

        def pick_decal(poly, mat):
            rad = hypot(poly.center.x, poly.center.y)
            ang = abs(degrees(atan2(poly.center.y, poly.center.x)))
            # Two small opposing rim decal ticks on the outer sidewall edge (~16 deg each).
            if rad >= r_min and abs(poly.center.z) >= (w - 3.5) * 0.001 and abs(ang - 90.0) < 8.0:
                return decal
            return mat

        mesh, mats = _remap(mesh, mats, pick_decal)
    return mesh, mats
