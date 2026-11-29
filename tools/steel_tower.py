"""Steel support tower of the preheater: loads, frame, member list.

Everything is derived from geometry/plant_geometry.py (tower_layout, layout,
cyclone); nothing is copied. SI units. Masses are Estimated (ESTIMATED_SPECIFIC).

    python3 -m tools.steel_check     # sizes the members, writes geometry/tower_steel.json
"""
import os

import math
import numpy as np

from geometry import plant_geometry as pg

JSON_PATH = os.path.join(os.path.dirname(pg.__file__), "tower_steel.json")

# Estimated, no plant source (29 Nov 2026): shell steel, lining, meal hold-up.
ESTIMATED_SPECIFIC = {
    "shell_t": 0.020,          # m, steel shell thickness
    "rho_steel": 7850.0,       # kg/m3
    "lining_t": 0.200,         # m, castable + insulation
    "rho_lining": 2400.0,      # kg/m3
    "meal_fill": 0.02,         # volume fraction of the cyclone, meal hold-up
    "rho_meal": 1100.0,        # kg/m3, loose bulk
}


def _mass(c):
    """Estimated filled mass of one cyclone [kg]: shell + lining on the wetted
    area, plus meal hold-up in the volume."""
    e = ESTIMATED_SPECIFIC
    wall = c["wet_area"] * (e["shell_t"] * e["rho_steel"] + e["lining_t"] * e["rho_lining"])
    return wall + c["volume"] * e["meal_fill"] * e["rho_meal"]


def equipment_loads(g):
    """The tower's equipment loads, both strings (string 2 = x-mirror of 1).

    A dict per load: name, string (1|2), xyz (support-flange centre at the
    barrel/cone junction [m]), mass [kg], D [m], H [m], estimated (bool).
    Calciner and gooseneck are not tower loads (the calciner stands on the
    kiln chamber, the gooseneck's legs rest on C5's inlet): not listed."""
    lay, tl = pg.layout(g), pg.tower_layout(g)
    cols = tl["cols"]
    loads = []
    for s in (2, 3, 4, 5):
        c = pg.cyclone(g, f"C{s}")
        x, y = cols[s]
        z = lay["z_dust"][s] + c["H_cone"]
        loads.append(("C%d" % s, (x, y, z), c))
    # the twin C1: the twin part's origin (a dust-outlet level), the two C1 axes
    # +-spacing/2 along the part's turned local axis (row 0 of its rotation)
    c1 = pg.cyclone(g, "C1")
    twin = next(q for q in pg.tower_placement(g)["parts"] if q["name"] == "C1_twin_1")
    half = 0.5 * pg.c1_twin(g)["spacing"]
    ux, uy = twin["R"][0][0], twin["R"][0][1]
    z1 = twin["o"][2] + c1["H_cone"]
    for n, sgn in (("C1a", -1.0), ("C1b", 1.0)):
        loads.append((n, (twin["o"][0] + sgn * half * ux, twin["o"][1] + sgn * half * uy, z1), c1))
    out = []
    for s, sign in ((1, 1.0), (2, -1.0)):
        for name, (x, y, z), c in loads:
            out.append({"name": name, "string": s, "xyz": (sign * x, y, z),
                        "mass": _mass(c), "D": c["D_barrel"], "H": c["height"],
                        "estimated": True})
    return out


# ------------------------------------------------------------------ clearance
class Flat(tuple):
    """A (a, b, r) segment that is a cylinder with flat ends (a volute's scroll: a disc, not a capsule):
    the default (a, b, r) is a capsule, whose round ends would reach r past a and b."""


def _clear(P, seg):
    """Distance [m] of the points P (n, 3) to the surface of the equipment piece `seg` (positive outside,
    negative inside): a capsule's from its axis segment less r, a Flat cylinder's from its axial extent and radius."""
    a, b, r = np.asarray(seg[0], float), np.asarray(seg[1], float), seg[2]
    if not isinstance(seg, Flat):
        return _pt_seg(P, a, b) - r
    ab = b - a
    L = float(np.linalg.norm(ab))
    u = ab / L
    s = (P - a) @ u
    rho = np.linalg.norm((P - a) - s[:, None] * u, axis=1)
    dr, dz = rho - r, np.maximum(-s, s - L)
    out = np.hypot(np.maximum(dr, 0.0), np.maximum(dz, 0.0))
    inside = (dr <= 0.0) & (dz <= 0.0)
    return np.where(inside, np.maximum(dr, dz), out)


def _pt_seg(P, a, b):
    ab = b - a
    t = np.clip(((P - a) @ ab) / (ab @ ab), 0.0, 1.0)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)


def equipment_axes(g, loads):
    """(a, b, r) segments [m]: cyclone barrel, cone, outlet pipe, and meal routes."""
    lay = pg.layout(g)
    segs = []
    for l in loads:
        s = int(l["name"][1]) if l["name"][1].isdigit() else 1
        c = pg.cyclone(g, f"C{s}")
        x, y, z = l["xyz"]
        segs.append((np.array([x, y, z]), np.array([x, y, z + c["H_barrel"]]), 0.5 * c["D_barrel"]))
        segs.append((np.array([x, y, z - c["H_cone"]]), np.array([x, y, z]), 0.5 * 0.5 * (c["D_barrel"] + c["D_dust"])))
        z_top = lay["z_top"][s]
        if z_top > z + c["H_barrel"]:                    # (C1's outlet pipe has no rise since 30 Nov 2026: the Y's bends start at the roof)
            segs.append((np.array([x, y, z + c["H_barrel"]]), np.array([x, y, z_top]), 0.5 * c["D_vortex"]))
    for r in pg.meal_routes(g):
        pts = [np.array(p) for p in r["pts"]]
        for a, b in zip(pts, pts[1:]):
            segs.append((a, b, 0.5 * r["D"]))
    segs += calciner_axes(g)
    segs += volute_axes(g)
    segs += c1_axes(g, loads)
    segs += c1_outlet_y_axes(g)
    return segs


def c1_outlet_y_axes(g):
    """(a, b, r) segments of the C1 outlet Y of string 1 (c1_outlet_y_bodies): the arms' bends, the arms, the neck,
    the neck's bend, the level run (if any), the second bend and the down pipe (tail and rest). Each bend as two
    chords (the arc's bulge past a chord, R (1 - cos (turn / 4)), in the chords' radius). Flat pieces
    (cylinders, no spherical caps), as the volutes."""
    out = []
    z = np.array([0.0, 0.0, 1.0])
    for b in pg.c1_outlet_y_bodies(g):
        if not b["name"].startswith("c1y_1_"):
            continue
        p = np.array(b["p"][:3])
        if b["kind"] == "mcyl":                              # a mitred piece: its axis between the two mitre planes
            a0, a1 = (np.array(q) for q in b["axis"])
            out.append(Flat((a0, a1, b["p"][6])))
        elif b["kind"] == "sweep":                           # a swept arm: chords of about a metre along its dense path
            dn = b["dense"]
            idx = sorted(set(list(range(0, len(dn), 25)) + [len(dn) - 1]))
            for i0, i1 in zip(idx[:-1], idx[1:]):
                out.append(Flat((np.array(dn[i0]), np.array(dn[i1]), b["p"][-1] + 0.03)))
        elif b["kind"] == "cone":                            # the diffuser: a flat piece of its mean radius
            out.append(Flat((p, p + np.array(b["p"][3:6]) * b["p"][8], 0.5 * (b["p"][6] + b["p"][7]) + 0.1)))
        elif b["kind"] == "tbend":                           # a swept bend as two chords, with the arc's bulge as padding
            s_, m_, Rb, phi, r = np.array(b["p"][3:6]), np.array(b["p"][6:9]), b["p"][9], b["p"][10], b["p"][11]
            pts = [p + Rb * (s_ * math.sin(a) + m_ * (1.0 - math.cos(a))) for a in (0.0, 0.5 * phi, phi)]
            pad = Rb * (1.0 - math.cos(0.25 * phi))
            out += [Flat((pts[0], pts[1], r + pad)), Flat((pts[1], pts[2], r + pad))]
        elif b["kind"] == "cyl":
            d, r, length = np.array(b["p"][3:6]), b["p"][6], b["p"][7]
            out.append(Flat((p, p + d * length, r)))
        else:
            h, Rb, phi, r = np.array(b["p"][3:6]), b["p"][6], b["p"][7], b["p"][8]
            pts = [p + Rb * (h * (1.0 - math.cos(a)) + z * math.sin(a)) for a in (0.0, 0.5 * phi, phi)]
            pad = Rb * (1.0 - math.cos(0.25 * phi))
            out += [Flat((pts[0], pts[1], r + pad)), Flat((pts[1], pts[2], r + pad))]
    return out


def c1_axes(g, loads):
    """(a, b, r) segments of R1 (straight up on C2's axis to its Y), the Y's two arms to the C1 branches,
    the branches' vertical pipes and the C1 volutes (a vertical capsule over each barrel's top), string 1.
    R1 stands c1_twin()['y_branch'] off the middle of the two C1 (on the perpendicular to the line joining
    them); each branch axis is c1_twin()['branch_half'] either side of R1's axis along that line (checked
    in the tests: a branch stands hypot(y_duct, |y_branch|) from its C1 in plan)."""
    L, br = pg.layout(g), pg.c1_branch(g)
    c2 = next(l for l in loads if l["name"] == "C2" and l["string"] == 1)
    r1 = np.array(c2["xyz"][:2])
    z_d1 = L["z_dust"][1]
    z_split = L["z_r1_split"]
    # the Y's arms and the branches' bends are arcs, the capsules straight chords: an arc of radius R
    # turned through 90 deg bulges R (1 - cos 45 deg) = 0.29 R past its chord (R = the branch's bend R),
    # so the arms carry that much allowance, the branches and inlet bends half of it
    r_r1 = 0.5 * pg.cyclone(g, "C2")["D_vortex"]
    bulge = br["bend_R"] * (1.0 - math.cos(math.radians(0.5 * br["bend_deg"])))
    r_b = 0.5 * br["D"] + 0.5 * bulge + 0.35
    out = [(np.array([*r1, L["z_top"][2]]), np.array([*r1, z_split]), r_r1)]
    c1, du, vol = pg.cyclone(g, "C1"), pg.cyclone_duct_inlet(g, "C1"), pg.cyclone_volute_extent(g, "C1")
    r_v = 0.5 * (du["y_outer"] - vol["y_min"]) + 0.35
    tw = pg.c1_twin(g)
    twin = sorted((l for l in loads if l["name"].startswith("C1") and l["string"] == 1), key=lambda l: l["xyz"][0])
    ca, cb = (np.array(l["xyz"][:2]) for l in twin)
    xd = (cb - ca) / np.linalg.norm(cb - ca)           # the twin's x: from one C1 to the other
    for l, sgn in zip(twin, (-1.0, 1.0)):
        c = np.array(l["xyz"][:2])
        # R1 stands the twin's y_branch off the middle of the two C1, on the perpendicular; each branch
        # axis is branch_half either side of it along the twin's x (plant_geometry.c1_twin)
        b = r1 + sgn * tw["branch_half"] * xd
        out += [(np.array([*r1, z_split]), np.array([*b, z_d1 + br["z_floor"]]), r_r1 + bulge + 0.35),
                (np.array([*b, z_d1 + br["z_floor"]]), np.array([*b, z_d1 + br["z_bend"]]), r_b),
                (np.array([*b, L["z_roof"][1] - 0.5 * c1["H_inlet"]]), np.array([*c, L["z_roof"][1] - 0.5 * c1["H_inlet"]]), r_b),   # the branch's inlet bend
                Flat((np.array([*c, L["z_roof"][1] - c1["H_inlet"]]), np.array([*c, L["z_roof"][1]]), r_v))]
    return out


def volute_axes(g):
    """(a, b, r) segments of C4, C3 and C2's inlet side, string 1: the riser's stub and its inclined duct
    into the level inlet duct, the duct, and the volute's scroll (a vertical capsule over the barrel's
    top, as wide as the scroll's extent). In each cyclone's own frame (origin on the axis at the dust
    outlet, x along the inlet duct towards the volute, z up), carried to the plant by tower_placement()'s
    rotation and origin; the riser's axis lands on the axis of the cyclone below (checked in the tests)."""
    L = pg.layout(g)
    parts = {p["name"]: p for p in pg.tower_placement(g)["parts"]}
    d = g["cyclone_domain"]
    slope = math.tan(math.radians(pg.v(d["riser_duct_slope_deg"])))
    out = []
    for s in (4, 3, 2):
        c, du, ri = pg.cyclone(g, f"C{s}"), pg.cyclone_duct_inlet(g, f"C{s}"), L["riser"][s]
        R, o = np.array(parts[f"C{s}_1"]["R"]), np.array(parts[f"C{s}_1"]["o"])
        loc = lambda x, y, z: o + np.array([x, y, z]) @ R
        z_roof = c["H_cone"] + c["H_barrel"]
        y_d = 0.5 * (du["y_inner"] + du["y_outer"])
        z_seam = z_roof - ri["drop"]
        z_fc = z_roof - 0.5 * c["H_inlet"]
        r_duct = 0.5 * max(c["H_inlet"], c["W_inlet"])
        vol = pg.cyclone_volute_extent(g, f"C{s}")
        y_c, r_v = 0.5 * (vol["y_min"] + du["y_outer"]), 0.5 * (du["y_outer"] - vol["y_min"])
        out += [(loc(ri["x"], ri["y"], z_seam - 1.0), loc(ri["x"], ri["y"], z_seam), 0.5 * ri["D"]),
                (loc(ri["x"], ri["y"], z_seam), loc(-du["length"], y_d, z_seam + (-ri["x"] - du["length"]) * slope), 0.5 * ri["D"]),
                (loc(-du["length"], y_d, z_fc), loc(0.0, y_d, z_fc), r_duct),
                Flat((loc(0.0, y_c, z_roof - c["H_inlet"]), loc(0.0, y_c, z_roof), r_v))]
    return out


def calciner_axes(g):
    """(a, b, r) segments of the calciner vessel (throat, cone, cylinders, roof cone), its neck and the
    +x arm of the gooseneck (arm, level piece, falling piece, leg, elbow to the mouth), plant frame
    (z up; the arch stands over the vessel's axis, y = 0, the elbow leans back, -y; user 29-30 Nov 2026).
    The -x arm is the mirror (string 2 is string 1's mirror)."""
    cal, gn = pg.calciner(g), pg.gooseneck(g)
    z0 = pg.layout(g)["z_calciner_throat"]
    R, rt, r_n, r_l = cal["R"], cal["r_throat"], 0.5 * gn["D_neck"], 0.5 * gn["D_leg"]
    P = lambda x, y, z: np.array([x, y, z0 + z])
    out = [(P(0, 0, 0.0), P(0, 0, cal["z_throat_top"]), rt),
           (P(0, 0, cal["z_throat_top"]), P(0, 0, cal["z_cone_top"]), 0.5 * (rt + R)),
           (P(0, 0, cal["z_cone_top"]), P(0, 0, cal["z_roof"]), R),
           (P(0, 0, cal["z_roof"]), P(0, 0, cal["z_neck_base"]), 0.5 * (R + r_n)),
           (P(0, 0, cal["z_neck_base"]), P(0, 0, gn["z_split"]), r_n)]
    g_, d_ = math.radians(gn["arm_angle"]), math.radians(gn["descent_angle"])
    z_n = gn["z_split"]
    x_a, z_a = (gn["arm_piece"] - gn["setback"]) * math.sin(g_), z_n + (gn["arm_piece"] - gn["setback"]) * math.cos(g_)
    path = [P(-gn["setback"] * math.sin(g_), 0, z_n - gn["setback"] * math.cos(g_)), P(x_a, 0, z_a),
            P(gn["x_level_end"], 0, z_a), P(gn["x_leg"], 0, gn["z_leg_top"]),
            P(gn["x_leg"], 0, gn["z_elbow_top"]), P(gn["x_leg"], gn["y_mouth"], gn["z_end"])]
    out += [(a, b, r_l) for a, b in zip(path, path[1:]) if np.linalg.norm(b - a) > 1e-9]   # (no elbow: the last piece has no length)
    return out


def _gap(a, b, r_m, segs, step=0.25):
    """Smallest clear distance [m] of the member axis a-b (envelope radius r_m)
    to the equipment segments; negative = clash."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = max(2, int(np.linalg.norm(b - a) / step) + 1)
    P = a + np.linspace(0, 1, n)[:, None] * (b - a)
    return min(float(_clear(P, seg).min()) - r_m for seg in segs)


def _free_pieces(a, b, r_m, segs, margin=0.4, step=0.1, shortest=0.6):
    """The parts of the member axis a-b (envelope radius r_m) clear of the equipment by `margin`, as
    (t0, t1) fractions of its length, none shorter than `shortest` [m]."""
    L = float(np.linalg.norm(b - a))
    n = max(2, int(L / step) + 1)
    t = np.linspace(0.0, 1.0, n)
    P = a + t[:, None] * (b - a)
    d = np.min([_clear(P, seg) - r_m for seg in segs], axis=0)
    free = d >= margin
    out, i = [], 0
    while i < n:
        if not free[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and free[j + 1]:
            j += 1
        if (t[j] - t[i]) * L >= shortest:
            out.append((0.0 if i == 0 else float(t[i]), 1.0 if j == n - 1 else float(t[j])))
        i = j + 1
    return out


def clashes(frame, segs, step=0.25):
    out = []
    nodes = frame["nodes"]
    for m in frame["members"]:
        d = _gap(nodes[m["n1"]], nodes[m["n2"]], frame["sections"][m["section"]]["r"], segs, step)
        if d < 0.0:
            out.append((m["id"], d))
    return sorted(out, key=lambda t: t[1])


# ------------------------------------------------------------------ frame
MAX_BAY = 30.0        # [m] largest post spacing on a perimeter face
MAX_STOREY = 15.0     # [m] largest storey height (intermediate perimeter levels are added)
OPEN_Y_FACES = True   # no bracing on the front (plant -y) and back faces (user 29 Nov): portal frames there; the x faces are braced
MARGIN = 2.0          # [m] perimeter clear of the outermost cyclone wall
RING_CLEAR = 0.6      # [m] support ring clear of the barrel wall

# EN 10365 / manufacturer tables (values entered by hand: verify against a
# table before issue). A [m2], Iy, Iz [m4], Wel_y [m3], fy [Pa].
def _sec(A_cm2, Iy_cm4, Iz_cm4, W_cm3, b_mm, r_m, h_mm):
    return {"b": b_mm * 1e-3, "h": h_mm * 1e-3, "r": r_m, "J": 0.1 * Iz_cm4 * 1e-8,   # J Estimated (torsion does not govern here)
            "A": A_cm2 * 1e-4, "Iy": Iy_cm4 * 1e-8, "Iz": Iz_cm4 * 1e-8,
            "Wel_y": W_cm3 * 1e-6, "fy": 355e6, "E": 210e9, "rho": 7850.0,
            "source": "EN 10365 section tables, entered 29 Nov 2026, Estimated until checked"}


SECTIONS = {
    "HEB600": _sec(270.0, 171000.0, 13530.0, 5701.0, 300, 0.30, 600),
    "HEB500": _sec(238.6, 107200.0, 12620.0, 4287.0, 300, 0.25, 500),
    "IPE600": _sec(156.0, 92080.0, 3387.0, 3069.0, 220, 0.30, 600),
    "IPE500": _sec(116.0, 48200.0, 2142.0, 1928.0, 200, 0.25, 500),
    "HEA200": _sec(53.83, 3692.0, 1336.0, 389.6, 200, 0.10, 190),
    "HEM600": _sec(363.7, 237400.0, 18980.0, 7660.0, 305, 0.31, 620),
    # welded box 800 x 500, t = 40 mm: A = 2(0.5 0.04) + 2(0.72 0.04), I = (b h^3 - b_i h_i^3)/12, W = Iy/0.4
    "BOX800": _sec(976.0, 827000.0, 388800.0, 20680.0, 500, 0.40, 800),
    # welded box girder 1500 x 600, t = 50 mm
    "BOX1500": _sec(2000.0, 5440000.0, 1242000.0, 72600.0, 600, 0.75, 1500),
    # circular hollow sections, D x t = 508 x 20 and 813 x 25: A = pi/4 (D^2 - d^2), I = pi/64 (D^4 - d^4)
    "CHS508": _sec(306.6, 91500.0, 91500.0, 3600.0, 508, 0.27, 508),
    "CHS813": _sec(619.0, 481000.0, 481000.0, 11830.0, 813, 0.42, 813),
    "UPN100": _sec(13.5, 206.0, 29.3, 41.2, 50, 0.05, 100),
}
SECTION_OF = {"column": "HEB600", "platform": "HEB500", "beam": "IPE500",
              "brace": "HEA200", "ladder": "UPN100"}


def _posts(lo, hi):
    n = max(1, -int(-(hi - lo) // MAX_BAY))
    return [lo + (hi - lo) * i / n for i in range(n + 1)]


def _levels(z_floors):
    """All perimeter levels: ground, each support floor, intermediate ones so no
    storey exceeds MAX_STOREY."""
    zs = sorted({0.0, *z_floors})
    out = [zs[0]]
    for a, b in zip(zs, zs[1:]):
        n = max(1, -int(-(b - a) // MAX_STOREY))
        out += [a + (b - a) * i / n for i in range(1, n + 1)]
    return out


def _perimeter_clashes(x_lo, x_hi, y_lo, y_hi, levels, segs):
    """How many perimeter elements (posts, and beams at every level) clash with the equipment."""
    r_c, r_b = SECTIONS[SECTION_OF["column"]]["r"], SECTIONS[SECTION_OF["beam"]]["r"]
    px, py = _posts(x_lo, x_hi), _posts(y_lo, y_hi)
    top = levels[-1]
    n = 0
    for x, y in {(x, y) for x in px for y in (y_lo, y_hi)} | {(x, y) for y in py for x in (x_lo, x_hi)}:
        n += _gap((x, y, 0.0), (x, y, top), r_c, segs) < 0.0
    for z in levels:
        for ya in (y_lo, y_hi):
            n += _gap((x_lo, ya, z), (x_hi, ya, z), r_b, segs) < 0.0
        for xa in (x_lo, x_hi):
            n += _gap((xa, y_lo, z), (xa, y_hi, z), r_b, segs) < 0.0
    return n


def _clear_perimeter(x_lo, x_hi, y_lo, y_hi, levels, segs, step=0.5, limit=8.0):
    """The perimeter pushed outward (x_lo down, x_hi up, y_lo down, y_hi up) by the least total distance
    that leaves no post or perimeter beam clashing with the equipment: the gooseneck's legs and arms
    stand at the tower's edge, and a perimeter member through a pipe is not a tower (user, 30 Nov
    2026: a beam through the calciner's arm). Unchanged when it already clears; raises when no push
    within `limit` per side does it."""
    if not segs or _perimeter_clashes(x_lo, x_hi, y_lo, y_hi, levels, segs) == 0:
        return x_lo, x_hi, y_lo, y_hi
    n_max = int(limit / step)
    for total in range(1, 4 * n_max + 1):
        for a in range(min(total, n_max) + 1):
            for b in range(min(total - a, n_max) + 1):
                for c in range(min(total - a - b, n_max) + 1):
                    d = total - a - b - c
                    if d > n_max:
                        continue
                    t = (x_lo - a * step, x_hi + b * step, y_lo - c * step, y_hi + d * step)
                    if _perimeter_clashes(*t, levels, segs) == 0:
                        return t
    raise ValueError(f"the tower's perimeter cannot clear the equipment within {limit} m per side")


# Edits by hand to the support floor of the C1 stage (user, 30 Nov 2026, by markings on a plan of z = 98.74):
# (floor z or "top_floor", [(a, b) beams to remove, plan (x, y) of their ends to 0.1 m], [(a, b, role) to add]),
# string 1; string 2 is its mirror. The left bay's top beam, the stub and the post between the two C1 rings
# and the front rail go; the line x = 9.47 runs on from the y = -9.55 line to the bay's corner, and the C1b
# ring's front-left corner is taken straight down to the front rail. An edit that matches nothing is an
# error (the geometry moved): redo the markings.
EDIT_WARNINGS = []      # manual edits that no longer found their member (reset by build_frame)

MANUAL_EDITS = [
    # (the top floor's markings, 30 Nov 2026, were for the twin C1 turned 40 deg with the column; the twin now stands
    # with its pair line along x (layout.c1_twin_turn_deg 0), so they do not apply: the floor is mark-up again)
    # C2's floor (user, 30 Nov 2026, markings on a plan of z = 80.07): the support ring is the barrel's
    # square with its north-east corner cut off (the riser R3's duct stands there): the north side runs on
    # straight to x = 14.9, a chamfer goes to (16.54, -13.4) (drawn from 15.4 to -12.9: 9 cm into the duct), the east side down from there; the jog round
    # the riser, the tie beams and the north line's east part are out.
    ("C2",
     [((12.14, -10.96), (12.14, -10.46)), ((12.14, -10.46), (13.44, -10.46)), ((13.44, -10.46), (13.44, -10.96)),
      ((13.44, -10.96), (15.04, -10.96)),
      ((16.54, -14.06), (16.54, -13.26)), ((16.54, -13.26), (17.04, -13.26)), ((17.04, -13.26), (17.04, -14.06)),
      ((17.04, -14.06), (16.54, -14.06)), ((17.04, -15.36), (17.04, -14.06)), ((16.54, -15.36), (17.04, -15.36)),
      ((19.47, -10.96), (19.47, -14.06)), ((19.47, -14.06), (17.04, -14.06)), ((19.47, -10.96), (24.53, -10.96))],
     [((12.14, -10.96), (14.9, -10.96), "platform"),
      ((14.9, -10.96), (16.54, -13.4), "platform"),
      ((16.54, -13.4), (16.54, -15.36), "platform")]),
    # C4's floor (user, 30 Nov 2026: "C2'deki kat planini C4'e uygula"): the same, C4 stands 2.33 m west and
    # 4.03 m north of C2 with the same riser offset (R4's duct at its north-east corner)
    ("C4",
     [((9.81, -6.93), (9.81, -6.43)), ((9.81, -6.43), (11.11, -6.43)), ((11.11, -6.43), (11.11, -6.93)),
      ((11.11, -6.93), (12.61, -6.93)),
      ((14.21, -9.97), (14.21, -9.36)), ((14.21, -9.36), (14.71, -9.36)), ((14.71, -9.36), (14.71, -9.97)),
      ((14.71, -9.97), (14.21, -9.97)), ((14.71, -11.39), (14.71, -9.97)), ((14.21, -11.39), (14.71, -11.39)),
      ((18.22, -6.93), (18.22, -9.97)), ((18.22, -9.97), (14.71, -9.97)), ((18.22, -6.93), (24.53, -6.93))],
     [((9.81, -6.93), (12.57, -6.93), "platform"),
      ((12.57, -6.93), (14.21, -9.37), "platform"),
      ((14.21, -9.37), (14.21, -11.39), "platform")]),
]


def ring_boxes(floor_loads, snap=0.1):
    """The support rings of the loads on one floor, (x0, x1, y0, y1): a square round each barrel, clear of its
    wall. Edges of two rings that lie within `snap` of each other (the twin C1's two rings, 5 cm apart in y)
    are one line, the mean: two beams 5 cm apart are not a design, and a beam from one ring would end
    beside the other ring's corner instead of on it."""
    rings = [[l["xyz"][0] - 0.5 * l["D"] - RING_CLEAR, l["xyz"][0] + 0.5 * l["D"] + RING_CLEAR,
              l["xyz"][1] - 0.5 * l["D"] - RING_CLEAR, l["xyz"][1] + 0.5 * l["D"] + RING_CLEAR] for l in floor_loads]
    for axis in (0, 2):                       # x edges, then y edges
        edges = sorted((r[i], k, i) for k, r in enumerate(rings) for i in (axis, axis + 1))
        group = [edges[0]] if edges else []
        for e in edges[1:] + [None]:
            if e is not None and e[0] - group[-1][0] < snap:
                group.append(e)
                continue
            if len(group) > 1:
                mean = sum(g[0] for g in group) / len(group)
                for _, k, i in group:
                    rings[k][i] = mean
            group = [e] if e is not None else []
    return [tuple(r) for r in rings]


def _string_frame(loads, tag, segs=()):
    """One string's frame: nodes {id: [x,y,z]}, members [...]. Floors have a
    square support ring round each load (clear of the barrel wall, none through
    its axis where the cone and the outlet pipe go), a perimeter, and the grid
    of ring-line extensions between; segments inside a ring are dropped."""
    x_lo = min(l["xyz"][0] - 0.5 * l["D"] for l in loads) - MARGIN
    x_hi = max(l["xyz"][0] + 0.5 * l["D"] for l in loads) + MARGIN
    y_lo = min(l["xyz"][1] - 0.5 * l["D"] for l in loads) - MARGIN
    y_hi = max(l["xyz"][1] + 0.5 * l["D"] for l in loads) + MARGIN
    floors = {}
    for l in loads:
        floors.setdefault(round(l["xyz"][2], 6), []).append(l)
    levels = _levels(list(floors))
    x_lo, x_hi, y_lo, y_hi = _clear_perimeter(x_lo, x_hi, y_lo, y_hi, levels, segs)
    px, py = _posts(x_lo, x_hi), _posts(y_lo, y_hi)
    # an intermediate level (no support floor) moves up until its perimeter beams
    # clear the pipes that cross the tower's faces (a pipe cannot pass through a beam)
    r_b = SECTIONS[SECTION_OF["beam"]]["r"]
    for i, z in enumerate(levels):
        if round(z, 6) in floors or i == 0:
            continue
        for k in range(13):
            zz = z + 0.25 * k
            ring = [((x_lo, y_lo), (x_hi, y_lo)), ((x_hi, y_lo), (x_hi, y_hi)),
                    ((x_hi, y_hi), (x_lo, y_hi)), ((x_lo, y_hi), (x_lo, y_lo))]
            if all(_gap((a[0], a[1], zz), (b[0], b[1], zz), r_b, segs) >= 0.0 for a, b in ring):
                levels[i] = zz
                break
    nodes, members = {}, []
    serial = [0]

    def new_id():           # (not len(members): an edit removes members, and an id must not repeat)
        serial[0] += 1
        return f"{tag}_m{serial[0] - 1:04d}"

    def _perimeter(p, q):
        return (p[0] == q[0] and p[0] in (round(x_lo, 6), round(x_hi, 6))) or \
               (p[1] == q[1] and p[1] in (round(y_lo, 6), round(y_hi, 6)))

    def nid(x, y, z):
        k = f"{tag}_{x:.3f}_{y:.3f}_{z:.3f}"
        nodes[k] = [round(x, 6), round(y, 6), round(z, 6)]
        return k

    def add(a, b, role):
        # a brace that a pipe crosses is left out (a bay opening); a beam or ring side is cut at the pipe:
        # the two pieces run up to it (clear by a margin) and the span across is open (user, 30 Nov 2026)
        if a != b and role in ("brace", "beam", "platform") and segs and \
                _gap(nodes[a], nodes[b], SECTIONS[SECTION_OF[role]]["r"], segs) < 0.0 and \
                not (role == "beam" and _perimeter(nodes[a], nodes[b])):
            if role == "brace":
                return
            pa, pb = np.array(nodes[a]), np.array(nodes[b])
            r_s = SECTIONS[SECTION_OF[role]]["r"]
            ends = []
            for t0, t1 in _free_pieces(pa, pb, r_s, segs):
                na = a if t0 == 0.0 else nid(*(pa + t0 * (pb - pa)))
                nb = b if t1 == 1.0 else nid(*(pa + t1 * (pb - pa)))
                members.append({"id": new_id(), "n1": na, "n2": nb,
                                "section": SECTION_OF[role], "role": role})
                ends.append((na, nb))
            # the opening is framed: the two cut ends are joined by a beam that goes round the pipe
            # (out and back, as far as it needs, on the side that is clear and inside the tower)
            for (_, e0), (s1, _) in zip(ends, ends[1:]):
                P, Q = np.array(nodes[e0]), np.array(nodes[s1])
                u = (Q - P) / np.linalg.norm(Q - P)
                for d in np.arange(0.5, 3.01, 0.25):
                    done = False
                    for sgn in (1.0, -1.0):
                        nrm = sgn * np.array([-u[1], u[0], 0.0])
                        pts = [P, P + d * nrm, Q + d * nrm, Q]
                        if not all(x_lo - 1e-6 <= q[0] <= x_hi + 1e-6 and y_lo - 1e-6 <= q[1] <= y_hi + 1e-6 for q in pts):
                            continue
                        if all(_gap(c0, c1, r_s, segs) >= 0.35 for c0, c1 in zip(pts, pts[1:])):
                            keys = [e0, nid(*pts[1]), nid(*pts[2]), s1]
                            for k0, k1 in zip(keys, keys[1:]):
                                members.append({"id": new_id(), "n1": k0, "n2": k1,
                                                "section": SECTION_OF[role], "role": role})
                            done = True
                            break
                    if done:
                        break
            return
        if a != b:
            members.append({"id": new_id(), "n1": a, "n2": b,
                            "section": SECTION_OF[role], "role": role})

    # posts at the perimeter, and the perimeter points of every level
    post_xy = sorted({(x, y) for x in px for y in (y_lo, y_hi)} | {(x, y) for y in py for x in (x_lo, x_hi)})
    levels_done = []
    for z0, z1 in zip(levels, levels[1:]):
        for x, y in post_xy:
            add(nid(x, y, z0), nid(x, y, z1), "column")
        # the x faces carry a full X per bay and storey; the y faces (front, back) none
        k = len(levels_done)
        levels_done.append(z0)
        for ya in (() if OPEN_Y_FACES else (y_lo, y_hi)):
            for j, (xa, xb) in enumerate(zip(px, px[1:])):
                a, b = (xa, xb) if (k + j) % 2 == 0 else (xb, xa)
                add(nid(a, ya, z0), nid(b, ya, z1), "brace")
        for xa in (x_lo, x_hi):
            for ya, yb in zip(py, py[1:]):      # a full X on the x faces (user 29 Nov)
                add(nid(xa, ya, z0), nid(xa, yb, z1), "brace")
                add(nid(xa, yb, z0), nid(xa, ya, z1), "brace")
    # a ladder up one face, outside the first post
    for z0, z1 in zip(levels, levels[1:]):
        add(nid(x_lo - 0.8, y_lo, z0), nid(x_lo - 0.8, y_lo, z1), "ladder")

    for z in levels:
        fl = floors.get(round(z, 6), [])
        rings = ring_boxes(fl)
        # long beams wall to wall along x at each ring's two y lines; the ring's two x sides
        # join them (an H under each cyclone, as the plant's floors); the perimeter
        xs = sorted({x_lo, x_hi, *[r[i] for r in rings for i in (0, 1)]})
        ys = sorted({y_lo, y_hi, *[r[i] for r in rings for i in (2, 3)]})
        hl = [(y, sorted(set(xs) | (set(px) if y in (y_lo, y_hi) else set()))) for y in ys]
        vl = [(x, sorted({y_lo, y_hi, *py, *ys} if x in (x_lo, x_hi) else {y for r in rings if abs(x - r[0]) < 1e-9 or abs(x - r[1]) < 1e-9 for y in (r[2], r[3])}))
              for x in xs]
        vl = [(x, line) for x, line in vl if len(line) > 1]

        def inside(xm, ym):
            return any(r[0] + 1e-9 < xm < r[1] - 1e-9 and r[2] + 1e-9 < ym < r[3] - 1e-9 for r in rings)

        def on_ring(xm, ym):
            return any(r[0] - 1e-9 <= xm <= r[1] + 1e-9 and r[2] - 1e-9 <= ym <= r[3] + 1e-9
                       and (abs(xm - r[0]) < 1e-9 or abs(xm - r[1]) < 1e-9 or abs(ym - r[2]) < 1e-9 or abs(ym - r[3]) < 1e-9)
                       for r in rings)
        corners = {(round(r[i], 6), round(r[j], 6)) for r in rings for i in (0, 1) for j in (2, 3)}

        def corner(xm, ym):
            return (round(xm, 6), round(ym, 6)) in corners
        # a run that joins two rings' corners along their common line (the twin C1's two rings) is the platform
        # too: the ring line goes on from one ring to the other, in one section family
        for y, line in hl:
            for xa, xb in zip(line, line[1:]):
                if not inside(0.5 * (xa + xb), y):
                    pl = on_ring(0.5 * (xa + xb), y) or (corner(xa, y) and corner(xb, y))
                    add(nid(xa, y, z), nid(xb, y, z), "platform" if pl else "beam")
        for x, line in vl:
            for ya, yb in zip(line, line[1:]):
                if not inside(x, 0.5 * (ya + yb)):
                    pl = on_ring(x, 0.5 * (ya + yb)) or (corner(x, ya) and corner(x, yb))
                    add(nid(x, ya, z), nid(x, yb, z), "platform" if pl else "beam")
    # a beam cut at a pipe can leave a free end (the pipe sits where the rest of the span was): that end is
    # tied to the nearest connected node of its level that it can reach clear of the equipment, square to the grid (straight, or an L of two legs; no diagonal)
    if segs:
        r_s = SECTIONS[SECTION_OF["beam"]]["r"]
        for _ in range(3):
            deg = {}
            for m in members:
                deg[m["n1"]] = deg.get(m["n1"], 0) + 1
                deg[m["n2"]] = deg.get(m["n2"], 0) + 1
            linked = {frozenset((m["n1"], m["n2"])) for m in members}
            tied = 0
            for k, d in sorted(deg.items()):
                z = nodes[k][2]
                if d != 1 or z < 0.5 or any(m["role"] == "column" and k in (m["n1"], m["n2"]) for m in members):
                    continue
                cand = sorted((np.hypot(nodes[j][0] - nodes[k][0], nodes[j][1] - nodes[k][1]), j) for j, dj in deg.items()
                              if j != k and dj >= 2 and abs(nodes[j][2] - z) < 1e-6 and frozenset((k, j)) not in linked)
                for dist, j in cand:
                    if dist > 12.0:
                        break
                    P, Q = np.array(nodes[k]), np.array(nodes[j])
                    # square to the grid: straight when the two share x or y, else an L (one corner, two legs)
                    if abs(P[0] - Q[0]) < 1e-6 or abs(P[1] - Q[1]) < 1e-6:
                        routes = [[P, Q]]
                    else:
                        routes = [[P, np.array([Q[0], P[1], z]), Q], [P, np.array([P[0], Q[1], z]), Q]]
                    ok = next((r for r in routes if all(_gap(c0, c1, r_s, segs) >= 0.3 for c0, c1 in zip(r, r[1:]))
                               and all(x_lo - 1e-6 <= c[0] <= x_hi + 1e-6 and y_lo - 1e-6 <= c[1] <= y_hi + 1e-6 for c in r)), None)
                    if ok is None:
                        continue
                    keys = [k] + [nid(*c) for c in ok[1:-1]] + [j]
                    for k0, k1 in zip(keys, keys[1:]):
                        members.append({"id": new_id(), "n1": k0, "n2": k1,
                                        "section": SECTION_OF["beam"], "role": "beam"})
                    tied += 1
                    break
            if not tied:
                break
    # a node that lies in the middle of another beam (a cut piece's end, a tie, a bypass corner landing on a
    # grid line) joins it: the through beam is split there, so the joint is one node, not two beams
    # that touch
    def split_at_nodes():
        split = True
        while split:
            split = False
            for m in list(members):
                if m["role"] not in ("beam", "platform"):
                    continue
                a, b = np.array(nodes[m["n1"]]), np.array(nodes[m["n2"]])
                v = b - a
                L2 = float(v @ v)
                for k, p in nodes.items():
                    if k in (m["n1"], m["n2"]) or abs(p[2] - a[2]) > 1e-6:
                        continue
                    t = float((np.array(p) - a) @ v) / L2
                    if 1e-6 < t < 1.0 - 1e-6 and np.linalg.norm(a + t * v - np.array(p)) < 1e-3:
                        members.remove(m)
                        members.append({"id": m["id"], "n1": m["n1"], "n2": k, "section": m["section"], "role": m["role"]})
                        members.append({"id": new_id(), "n1": k, "n2": m["n2"],
                                        "section": m["section"], "role": m["role"]})
                        split = True
                        break
                if split:
                    break

    split_at_nodes()
    for z_key, remove, add_ in MANUAL_EDITS:
        z_ed = max(floors) if z_key == "top_floor" else next(l["xyz"][2] for l in loads if l["name"] == z_key)
        for a, b in remove:
            def near(k, q):
                return abs(nodes[k][0] - q[0]) < 0.06 and abs(nodes[k][1] - q[1]) < 0.06
            hit = [m for m in members if abs(nodes[m["n1"]][2] - z_ed) < 1e-3 and abs(nodes[m["n2"]][2] - z_ed) < 1e-3 and
                   ((near(m["n1"], a) and near(m["n2"], b)) or (near(m["n1"], b) and near(m["n2"], a)))]
            if not hit:
                # (the equipment moved under the markings: skipped, reported, the floor wants a new mark-up)
                EDIT_WARNINGS.append(f"manual edit skipped: no member {a} - {b} at z = {z_ed:.2f}")
                continue
            for m in hit:                              # (two members on one line, a ring side and a tie, go together)
                members.remove(m)
        for a, b, role in add_:
            def node_at(q):            # the node already there (the ring lines are not on round numbers), else a new one
                near_ = [k for k, p in nodes.items() if abs(p[2] - z_ed) < 1e-3 and abs(p[0] - q[0]) < 0.06 and abs(p[1] - q[1]) < 0.06]
                return near_[0] if near_ else nid(q[0], q[1], z_ed)
            ka, kb = node_at(a), node_at(b)
            # a new run starts on the line it meets, not 3 mm beside it
            for k in (ka, kb):
                for m in members:
                    if m["role"] in ("beam", "platform") and abs(nodes[m["n1"]][2] - z_ed) < 1e-3 and abs(nodes[m["n2"]][2] - z_ed) < 1e-3:
                        p0, p1, q = np.array(nodes[m["n1"]]), np.array(nodes[m["n2"]]), np.array(nodes[k])
                        v = p1 - p0
                        t = float((q - p0) @ v) / float(v @ v)
                        dist = float(np.linalg.norm(p0 + t * v - q))
                        if 0.0 < t < 1.0 and 1e-6 < dist < 0.06 and k not in (m["n1"], m["n2"]):
                            nodes[k] = [round(c, 6) for c in (p0 + t * v)]     # onto the line
            members.append({"id": new_id(), "n1": ka, "n2": kb,
                            "section": SECTION_OF[role], "role": role})
    split_at_nodes()

    # fewest members: two beams of one role that meet end to end on one straight line, with nothing else at
    # their joint, are one beam (an edit leaves nodes behind that split a run in two); a duplicate goes
    def merge_runs():
        changed = True
        while changed:
            changed = False
            seen = set()
            for m in list(members):
                key = frozenset((m["n1"], m["n2"]))
                if key in seen and m in members:
                    members.remove(m)
                    changed = True
                seen.add(key)
            at = {}
            for m in members:
                at.setdefault(m["n1"], []).append(m)
                at.setdefault(m["n2"], []).append(m)
            for k, ms in at.items():
                if len(ms) != 2 or ms[0] is ms[1] or any(m["role"] not in ("beam", "platform") for m in ms) or \
                        ms[0]["role"] != ms[1]["role"]:
                    continue
                m1, m2 = ms
                far1 = m1["n1"] if m1["n2"] == k else m1["n2"]
                far2 = m2["n1"] if m2["n2"] == k else m2["n2"]
                u, v = np.array(nodes[k]) - np.array(nodes[far1]), np.array(nodes[far2]) - np.array(nodes[k])
                if np.linalg.norm(np.cross(u, v)) < 1e-6 * np.linalg.norm(u) * np.linalg.norm(v) and u @ v > 0.0:
                    m1["n1"], m1["n2"] = far1, far2
                    members.remove(m2)
                    changed = True
                    break
    merge_runs()
    used = {k for m in members for k in (m["n1"], m["n2"])}
    for k in [k for k in nodes if k not in used]:
        del nodes[k]
    return nodes, members, levels


def build_frame(g):
    """The tower: {nodes, members, levels, sections}. Deterministic.
    String 1 is built from its loads, string 2 is its x-mirror (ids S2_...)."""
    loads = equipment_loads(g)
    del EDIT_WARNINGS[:]
    s1 = [l for l in loads if l["string"] == 1]
    segs = equipment_axes(g, loads)
    nodes, members, levels = _string_frame(s1, "S1", [s for s in segs if s[0][0] >= -1e-9 or s[1][0] >= -1e-9])
    nodes2 = {}
    for k, p in nodes.items():
        x, y, z = p
        a, b, c = k[3:].split("_")
        nodes2[f"S2_{-float(a):.3f}_{b}_{c}"] = [-x, y, z]
    for m in list(members):
        def mk(n):
            a, b, c = n[3:].split("_")
            return f"S2_{-float(a):.3f}_{b}_{c}"
        members.append({"id": "S2" + m["id"][2:], "n1": mk(m["n1"]), "n2": mk(m["n2"]),
                        "section": m["section"], "role": m["role"]})
    nodes.update(nodes2)
    return {"nodes": dict(sorted(nodes.items())),
            "members": sorted(members, key=lambda m: m["id"]),
            "levels": levels, "sections": SECTIONS}


def write_frame(path, g=None):
    import json
    g = g or pg.load()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(build_frame(g), f, indent=1, sort_keys=True)
        f.write("\n")


ROLE_RGB = {"column": (0.30, 0.34, 0.42), "beam": (0.55, 0.58, 0.62), "brace": (0.85, 0.50, 0.15),
            "platform": (0.75, 0.20, 0.20), "ladder": (0.25, 0.60, 0.30)}


def load_frame():
    import json
    with open(JSON_PATH, encoding="utf-8") as f:
        return json.load(f)


def members_text(frame):
    """One line per member for geometry/macros/steel_tower.bas, an envelope box
    (section width w across, depth h along the web) from the start node to the end:
    name|px|py|pz|R (9, rows = local x, y, z in the world; z along the member, y the
    depth: up, or plant y for a vertical member)|w|h|L|V|aabb (6)|r|g|b, all in
    SolidWorks' frame (plant (x, y, z) -> (x, z, -y), y up, as plant_assembly.bas).
    Fixed point, no exponent (VBA's Val reads it in any locale)."""
    nodes, out = frame["nodes"], []
    f = lambda x: f"{x:.6f}"
    sw = lambda v: np.array([v[0], v[2], -v[1]])   # plant (x, y, z) -> SolidWorks (x, z, -y), y up (plant_assembly.bas)
    for m in frame["members"]:
        p, q = np.array(nodes[m["n1"]]), np.array(nodes[m["n2"]])
        L = float(np.linalg.norm(q - p))
        z = (q - p) / L
        up = np.array([0.0, 1.0, 0.0]) if abs(z[2]) > 0.99 else np.array([0.0, 0.0, 1.0])
        y = up - (up @ z) * z
        y /= np.linalg.norm(y)
        x = np.cross(y, z)
        s = frame["sections"][m["section"]]
        w, h = s["b"], s["h"]
        corners = [p + (sx * 0.5 * w) * x + (sy * 0.5 * h) * y + t * (q - p)
                   for sx in (-1, 1) for sy in (-1, 1) for t in (0, 1)]
        pts = np.array([sw(c) for c in corners])
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        R = np.array([sw(x), sw(y), sw(z)])
        rgb = ROLE_RGB[m["role"]]
        out.append("|".join([m["id"], *map(f, sw(p)), *map(f, R.ravel()), f(w), f(h), f(L), f(w * h * L),
                             *map(f, lo), *map(f, hi), *map(f, rgb)]))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    raise SystemExit("run python3 -m tools.steel_check: it sizes the members and writes geometry/tower_steel.json")
