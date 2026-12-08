"""The plant's geometry, derived from its one source.

geometry/plant_geometry.yaml holds every primary dimension once; this
module derives everything else from it -- volumes, wall areas, heights,
the throat, the gooseneck -- and nowhere else is any of it computed or
typed (single-source rule, user decision 13-14 Oct 2026). Pure
functions of the loaded file; SI units throughout.

    g = load()
    cyclone(g, "C4")["volume"]      # 283.24 m3, body + cone
    calciner(g)["vessel_volume"]    # 1009.71 m3, cone + cylinder
"""

import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml

SOURCE = Path(__file__).resolve().parent / "plant_geometry.yaml"

SOURCES = (
    "published",
    "derived_from_reference",
    "literature",
    "cfd_decision",
    "model",
    "schematic",
)

P_ATM = 101325.0           # Pa
R_GAS = 8.314462618        # J/(mol K)
MOLAR_MASS = {             # kg/mol
    "N2": 0.0280134,
    "O2": 0.0319988,
    "H2O": 0.01801528,
    "CO2": 0.0440095,
}

# Grid points per axis for the volume the gooseneck's two bends share
# (calciner.bas GnBendOverlap uses the same).
OVERLAP_N = 300


# ======================================================================
# Loading
# ======================================================================
@lru_cache(maxsize=None)
def _load(path):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load(path=SOURCE):
    """The source file, parsed (cached; do not mutate it)."""
    return _load(str(path))


def entries(node, prefix=""):
    """Every (dotted key, entry) in the source; an entry is a dict
    with 'value'."""
    if isinstance(node, dict) and "value" in node:
        yield prefix, node
        return
    if isinstance(node, dict):
        for key, child in node.items():
            yield from entries(child, f"{prefix}.{key}" if prefix else key)


def v(node):
    """An entry's value."""
    return node["value"]


# ======================================================================
# Cyclones
# ======================================================================
CYCLONE_DIMS = (
    "D_barrel", "H_barrel", "H_cone", "L_vortex", "D_dust",
    "W_inlet", "H_inlet",
)
CYCLONE_FLAGS = (
    "inlet_slope", "volute", "outlet_turn", "outlet_rise_over_Dx",
    "D_vortex_over_D_barrel",
)
# only where they apply: a bend's R and leg (outlet_turn 90 / 180), a
# riser under the inlet (C2-C5, user decision 17 Nov 2026)
CYCLONE_OPTIONAL = {"outlet_bend_R_over_Dx": 0.0, "outlet_run_over_Dx": 0.0, "inlet_riser": False,
                    "outlet_side": 1.0}


def cyclone_scale(g, name):
    """The factor C(name) is of its CFD domain: C5 = C4 x 6.50 / 6.30,
    the rest 1."""
    node = g["cyclones"][name]
    if "scaled_from" not in node:
        return 1.0
    base = g["cyclones"][node["scaled_from"]]
    return v(node["D_barrel_published"]) / v(base["D_barrel"])


def _cyclone_base(g, name):
    node = g["cyclones"][name]
    return node.get("same_as") or node.get("scaled_from") or name


def cyclone(g, name):
    """C(name)'s dimensions, resolved (C2, C3 = C4; C5 = C4 x scale),
    and what follows from them: the body + cone volume, the wetted
    area (barrel + roof ring outside the vortex finder + cone), the
    height (body + cone) and the CFD outlet pipe (rise, bend, run)."""

    node = g["cyclones"][name]
    base = g["cyclones"][_cyclone_base(g, name)]
    k = cyclone_scale(g, name)

    c = {key: k * v(base[key]) for key in CYCLONE_DIMS}
    c.update({key: v(base[key]) for key in CYCLONE_FLAGS})
    c.update({key: v(base[key]) if key in base else dflt for key, dflt in CYCLONE_OPTIONAL.items()})
    if c["outlet_side"] not in (1.0, -1.0) or (c["outlet_side"] < 0.0 and c["outlet_turn"] != 180.0):
        raise ValueError(f"{name}: outlet_side is +1 or -1, and -1 only on a 180 deg bend")
    if c["outlet_turn"] != 0.0 and "outlet_bend_R_over_Dx" not in base:
        raise ValueError(f"{name}: outlet_turn {c['outlet_turn']} needs outlet_bend_R_over_Dx and outlet_run_over_Dx")
    # the level inlet duct: per cyclone where given (C4's, scaled for C5), else the domain's
    c["inlet_duct_length"] = (k * v(base["inlet_duct_length"]) if "inlet_duct_length" in base
                              else v(g["cyclone_domain"]["inlet_duct_length"]))
    c["per_string"] = v(node["per_string"])
    c["boi_radius"] = v(node.get("boi_radius", base["boi_radius"]))
    c["scale"] = k
    # the vortex finder's bore, = the riser rising out of it (user
    # decision, 21 Nov 2026: D / D_x = D / D_riser = 2.0)
    c["D_vortex"] = c["D_vortex_over_D_barrel"] * c["D_barrel"]

    R, r, Dx = 0.5 * c["D_barrel"], 0.5 * c["D_dust"], c["D_vortex"]
    hb, hc = c["H_barrel"], c["H_cone"]
    slant = math.hypot(hc, R - r)

    c["height"] = hb + hc
    c["volume"] = math.pi * R * R * hb + math.pi * hc / 3.0 * (R * R + R * r + r * r)
    c["wet_area"] = (
        2.0 * math.pi * R * hb
        + math.pi * (R * R - 0.25 * Dx * Dx)
        + math.pi * (R + r) * slant
    )
    c["outlet_rise"] = c["outlet_rise_over_Dx"] * Dx
    c["outlet_bend_R"] = c["outlet_bend_R_over_Dx"] * Dx
    c["outlet_run"] = c["outlet_run_over_Dx"] * Dx
    c["lining"] = _cyclone_lining(node, name, R)
    return c


def _cyclone_lining(node, name, R):
    """C(name)'s wall (yaml cyclones.<name>.lining_castable_t, lining_board_t,
    shell_t; read from the cyclone's OWN node: C2, C3 share C4's shape, not
    its lining): radii outward from the bore R (the castable's hot face)."""
    try:
        t_ca, t_bd, t_sh = (v(node[k]) for k in ("lining_castable_t", "lining_board_t", "shell_t"))
    except KeyError as e:
        raise KeyError(f"cyclones.{name}: no {e.args[0]} (each cyclone carries its own lining)") from None
    for key, t in (("lining_castable_t", t_ca), ("lining_board_t", t_bd), ("shell_t", t_sh)):
        if t <= 0.0:
            raise ValueError(f"cyclones.{name}.{key} = {t} m: a wall layer must be thicker than zero")
    return {"r_hot": R, "r_board": R + t_ca, "r_shell_in": R + t_ca + t_bd, "r_shell": R + t_ca + t_bd + t_sh,
            "castable_t": t_ca, "board_t": t_bd, "shell_t": t_sh, "thickness": t_ca + t_bd + t_sh,
            "D_outer": 2.0 * (R + t_ca + t_bd + t_sh)}


def riser_lining(g, k, D=None):
    """R(k)'s wall (yaml risers.R<k>.lining_of: the cyclone it feeds, C(k); user, 30 Nov 2026):
    that cyclone's castable, board and steel casing, radii outward from the riser's bore D (its
    hot face; default R2-R4 C(k+1)'s D_x, R1 C2's D_x; R1's twin branches pass their own D)."""
    name = v(g["risers"][f"R{k}"]["lining_of"])
    if D is None:
        D = cyclone(g, f"C{k + 1}")["D_vortex"]
    out = _cyclone_lining(g["cyclones"][name], name, 0.5 * D)
    out["of"] = name
    return out


# ======================================================================
# Calciner and gooseneck
# ======================================================================
def throat_radius(g):
    """The throat, sized from a literature kiln-gas flow at a
    literature velocity (ideal gas at one atmosphere), as calciner.bas
    sizes it."""
    c = g["calciner"]
    x = {s: v(c[f"throat_gas_x_{s}"]) for s in MOLAR_MASS}
    m_mol = sum(x[s] * MOLAR_MASS[s] for s in MOLAR_MASS)
    rho = P_ATM * m_mol / (R_GAS * v(c["throat_gas_T"]))
    q = v(c["throat_gas_flow"]) / rho
    return math.sqrt(q / (math.pi * v(c["throat_velocity"])))


def calciner(g):
    """The vessel (cone + cylinder; the throat below it is the kiln
    inlet's side): its radii, heights, elevations (z from the throat's
    foot, as calciner.bas), volume and wall area. The wall is the
    cylinder, the cone frustum, the ring and the roof cone."""

    c = g["calciner"]
    D, H = v(c["D"]), v(c["H"])
    R = 0.5 * D
    r = throat_radius(g)
    h_cone = (R - r) * math.tan(math.radians(v(c["cone_angle"])))
    z_throat_top = v(c["throat_length_over_D"]) * 2.0 * r
    r_neck = gooseneck_neck_radius(g)

    # the constriction ring: a V in the wall, R -> r_c -> R over 2 a_ring.
    # Its deficit against the straight cylinder is made up by a longer
    # cylinder (the vessel's volume and D are kept), so the roof is
    # `roof_extra` above z_throat_top + H.
    r_c = R * v(c["constriction_D_over_D"])
    a_ring = (R - r_c) * math.tan(math.radians(v(c["constriction_wall_angle"])))
    v_deficit = 2.0 * math.pi * a_ring / 3.0 * (2.0 * R * R - R * r_c - r_c * r_c)
    # the roof is a truncated cone narrowing to the neck's bore (the ILC reference images)
    h_roof = (R - r_neck) * math.tan(math.radians(v(g["gooseneck"]["roof_angle"])))
    v_roof = math.pi * h_roof / 3.0 * (R * R + R * r_neck + r_neck * r_neck)
    roof_extra = (v_deficit - v_roof) / (math.pi * R * R)
    h_cyl = H - h_cone + roof_extra                  # cone top to roof, the ring included
    z_cone_top = z_throat_top + h_cone
    z_ring = z_cone_top + v(c["constriction_at"]) * h_cyl   # the ring's narrowest, z

    v_cone = math.pi * h_cone / 3.0 * (R * R + R * r + r * r)
    v_cyl = math.pi * R * R * (h_cyl - 2.0 * a_ring)  # the two straight cylinders
    v_ring = 2.0 * math.pi * a_ring / 3.0 * (R * R + R * r_c + r_c * r_c)
    a_cyl = 2.0 * math.pi * R * (h_cyl - 2.0 * a_ring)
    a_cone = math.pi * (R + r) * math.hypot(h_cone, R - r)
    a_ring_wall = 2.0 * math.pi * (R + r_c) * math.hypot(a_ring, R - r_c)
    a_roof = math.pi * (R + r_neck) * math.hypot(h_roof, R - r_neck)

    # the wall (yaml lining_castable_t, shell_t): radii outward from the bore; D_shell is the
    # refractory's cold face (Svensen et al. 2024), so the board is what is left between them
    D_shell = v(c["D_shell"])
    t_ca, t_sh = v(c["lining_castable_t"]), v(c["shell_t"])
    t_bd = 0.5 * (D_shell - D) - t_ca
    if t_bd <= 0.0:
        raise ValueError(f"calciner: the castable ({t_ca} m) fills the whole refractory (D_shell - D) / 2 = {0.5 * (D_shell - D):.4f} m")
    lining = {"r_hot": R, "r_board": R + t_ca, "r_shell_in": 0.5 * D_shell, "r_shell": 0.5 * D_shell + t_sh,
              "castable_t": t_ca, "board_t": t_bd, "shell_t": t_sh}

    return {
        "D_shell": D_shell,
        "lining": lining,
        "h_roof": h_roof,
        "v_roof": v_roof,
        "z_neck_base": z_throat_top + H + roof_extra + h_roof,
        "r_constriction": r_c,
        "h_ring": a_ring,                            # each of the ring's two cones
        "z_ring": z_ring,
        "roof_extra": roof_extra,
        "v_ring": v_ring,
        "v_cone": v_cone,
        "v_cylinders": v_cyl,
        "wall_ring": a_ring_wall,
        "D": D,
        "R": R,
        "H": H,
        "r_throat": r,
        "D_throat": 2.0 * r,
        "h_cone": h_cone,
        "h_cylinder": h_cyl,
        "z_throat_top": z_throat_top,
        "z_cone_top": z_cone_top,
        "z_roof": z_throat_top + H + roof_extra,
        "v_throat": math.pi * r * r * z_throat_top,
        "vessel_volume": v_cone + v_cyl + v_ring + v_roof,
        "wall_cylinder": a_cyl,
        "wall_cone": a_cone,
        "wall_roof_ring": a_roof,
        "vessel_wall_area": a_cyl + a_cone + a_ring_wall + a_roof,
        "D_tertiary_air": v(c["D_tertiary_air"]),
        "D_feed": v(c["D_feed"]),
    }


def _offset_polyline(pts, t):
    """A polyline in (r, z), z rising along it, offset t along its outward normal
    (+r side: for a direction (dr, dz) the normal (dz, -dr)); each corner the two
    offset lines' intersection (a mitre), the ends offset square."""
    seg = []
    for (r0, z0), (r1, z1) in zip(pts[:-1], pts[1:]):
        L = math.hypot(r1 - r0, z1 - z0)
        dr, dz = (r1 - r0) / L, (z1 - z0) / L
        seg.append(((r0 + t * dz, z0 - t * dr), (dr, dz)))
    out = [seg[0][0]]
    for (p, d), (q, e) in zip(seg[:-1], seg[1:]):
        den = d[0] * e[1] - d[1] * e[0]
        s = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
        out.append((p[0] + s * d[0], p[1] + s * d[1]))
    (r0, z0), (r1, z1) = pts[-2], pts[-1]
    L = math.hypot(r1 - r0, z1 - z0)
    out.append((r1 + t * (z1 - z0) / L, z1 - t * (r1 - r0) / L))
    return out


def _clip_polyline(pts, z_lo, z_hi):
    """The part of a z-rising polyline between z_lo and z_hi (the ends interpolated)."""
    for (_, za), (_, zb) in zip(pts[:-1], pts[1:]):
        if zb <= za:
            raise ValueError("wall: an offset profile does not rise monotonically in z")
    if not pts[0][1] <= z_lo < z_hi <= pts[-1][1]:
        raise ValueError(f"wall: clip {z_lo}..{z_hi} outside the profile {pts[0][1]}..{pts[-1][1]}")

    def r_at(z):
        for (ra, za), (rb, zb) in zip(pts[:-1], pts[1:]):
            if za <= z <= zb:
                return ra + (rb - ra) * (z - za) / (zb - za)

    return [(r_at(z_lo), z_lo)] + [p for p in pts if z_lo < p[1] < z_hi] + [(r_at(z_hi), z_hi)]


def _revolved_volume(pts):
    """The volume between the axis and a z-rising polyline (r, z) turned about it: its frusta."""
    return sum(math.pi * (zb - za) / 3.0 * (ra * ra + ra * rb + rb * rb)
               for (ra, za), (rb, zb) in zip(pts[:-1], pts[1:]))


def calciner_wall(g):
    """The vessel's wall as calciner_wall.bas builds it (yaml calciner.lining_castable_t,
    shell_t; calciner()["lining"]): three layers of revolution, castable, board and
    steel shell, each the region between the fluid profile (calciner.bas's revolve:
    throat, cone, lower cylinder, ring, upper cylinder, roof cone, neck) offset
    outward by its inner and its outer radius (mitred at the corners), from the
    throat's foot (z = 0) to the neck's base, where the gooseneck (its own wall not
    modelled) starts. Each layer: its closed (r, z) section (the outer
    profile up, the inner down), which the macro revolves, and its volume
    before the inlets' holes; the macro cuts those with the calciner's
    fluid solid."""
    cal = calciner(g)
    ln = cal["lining"]
    r_neck = gooseneck_neck_radius(g)
    z_top = cal["z_neck_base"]
    profile = [(cal["r_throat"], 0.0), (cal["r_throat"], cal["z_throat_top"]), (cal["R"], cal["z_cone_top"]),
               (cal["R"], cal["z_ring"] - cal["h_ring"]), (cal["r_constriction"], cal["z_ring"]),
               (cal["R"], cal["z_ring"] + cal["h_ring"]), (cal["R"], cal["z_roof"]), (r_neck, z_top),
               (r_neck, z_top + 1.0)]
    bounds = [0.0, ln["castable_t"], ln["castable_t"] + ln["board_t"],
              ln["castable_t"] + ln["board_t"] + ln["shell_t"]]
    layers = []
    for name, t_in, t_out in zip(("castable", "board", "steel_shell"), bounds[:-1], bounds[1:]):
        outer = _clip_polyline(_offset_polyline(profile, t_out), 0.0, z_top)
        inner = _clip_polyline(_offset_polyline(profile, t_in), 0.0, z_top)
        layers.append({"name": name, "t_in": t_in, "t_out": t_out, "outer": outer, "inner": inner,
                       "section": outer + inner[::-1],
                       "r_max": max(r for r, _ in outer),
                       "volume": _revolved_volume(outer) - _revolved_volume(inner)})
    return {"lining": ln, "profile": profile, "z_top": z_top, "layers": layers}


def _pappus_volume(section):
    """The volume a closed (r, z) polygon sweeps turned once about the z axis
    (Pappus: 2 pi x its area x its centroid's r)."""
    a = m = 0.0
    for (r0, z0), (r1, z1) in zip(section, section[1:] + section[:1]):
        cr = r0 * z1 - r1 * z0
        a += cr
        m += cr * (r0 + r1)
    return abs(2.0 * math.pi * m / 6.0)


def _cut_level(pts, z0):
    """A polyline that starts below z0 and crosses it once on the way up: its
    part from that crossing on (the crossing interpolated)."""
    for i, ((ra, za), (rb, zb)) in enumerate(zip(pts[:-1], pts[1:])):
        if za < z0 <= zb:
            return [(ra + (rb - ra) * (z0 - za) / (zb - za), z0)] + [p for p in pts[i + 1:] if p != (ra, za)][
                (1 if zb == z0 else 0):]
    raise ValueError(f"wall: the profile never crosses z = {z0}")


def cyclone_wall(g, name):
    """C(name)'s wall of revolution (yaml cyclones.<name>.lining_*; cyclone()
    ["lining"]): castable, board and steel shell, each the region between the
    fluid profile offset outward by its inner and its outer radius (mitred at
    the corners). The profile: the dust outlet's bore (a stub below z = 0),
    the cone, the barrel, the flat roof in to the vortex finder's outer wall
    (D_x / 2 + cyclone_domain.vortex_wall), where the roof's layers end
    square; the stub is cut level at z = 0, the dust outlet. The volute,
    the inlet duct and their wall are not in this revolved part (their
    envelopes are cyclone_wall_envelope); the macro cuts the inlet's opening
    with the fluid solid. Each layer: its closed (r, z) section (outer
    profile, then inner reversed), its outer radius and its volume."""
    c = cyclone(g, name)
    ln = c["lining"]
    R, r_d = 0.5 * c["D_barrel"], 0.5 * c["D_dust"]
    r_vf = 0.5 * c["D_vortex"] + v(g["cyclone_domain"]["vortex_wall"])
    z_cone, z_roof = c["H_cone"], c["height"]
    profile = [(r_d, -1.0), (r_d, 0.0), (R, z_cone), (R, z_roof), (r_vf, z_roof)]
    bounds = [0.0, ln["castable_t"], ln["castable_t"] + ln["board_t"], ln["thickness"]]
    layers = []
    for lname, t_in, t_out in zip(("castable", "board", "steel_shell"), bounds[:-1], bounds[1:]):
        outer, inner = (_cut_level(_offset_polyline(profile, t), 0.0) for t in (t_out, t_in))
        section = outer + inner[::-1]
        layers.append({"name": lname, "t_in": t_in, "t_out": t_out, "outer": outer, "inner": inner,
                       "section": section, "r_max": max(r for r, _ in outer),
                       "volume": _pappus_volume(section)})
    return {"lining": ln, "profile": profile, "r_vortex_outer": r_vf, "z_roof": z_roof, "layers": layers}


def _poly_area(pts):
    """Signed area of a closed (x, y) polygon (positive counter-clockwise)."""
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))


def _clip_convex(subject, clip):
    """subject (any simple polygon) clipped by a convex counter-clockwise polygon
    (Sutherland-Hodgman); the part of the subject inside."""
    out = subject
    for (ax, ay), (bx, by) in zip(clip, clip[1:] + clip[:1]):
        inp, out = out, []
        if not inp:
            break
        side = lambda p: (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)
        for i, p in enumerate(inp):
            q = inp[i - 1]
            sp, sq = side(p), side(q)
            if sp >= 0.0:
                if sq < 0.0:
                    k = sq / (sq - sp)
                    out.append((q[0] + k * (p[0] - q[0]), q[1] + k * (p[1] - q[1])))
                out.append(p)
            elif sq >= 0.0:
                k = sq / (sq - sp)
                out.append((q[0] + k * (p[0] - q[0]), q[1] + k * (p[1] - q[1])))
    return out


def cyclone_volute_footprint(g, name, n_spiral=400, n_arc=60):
    """The volute scroll + level inlet duct's outline in the roof plane (the macro's
    x, y: cyclone.bas ExtrudeVolute), as a closed polygon, with its edge groups:
    H -> A -> B along the duct (the inner wall y = R + tongue, the open inlet face
    at x = -L, the outer wall y = R + tongue + W), the Archimedean half turn and its
    easing onto the barrel (cyclone_volute_extent), E -> F in, the overlap arc
    inside the barrel, G -> H out. "end" is the index of the inlet face's edge."""
    c = cyclone(g, name)
    if not c["volute"]:
        raise ValueError(f"{name} has no volute")
    d = g["cyclone_domain"]
    R, W = 0.5 * c["D_barrel"], c["W_inlet"]
    tong, ovl = v(d["volute_tongue"]), v(d["volute_overlap"])
    r_t, r_s, r_i, L = R + tong, R + tong + W, R - ovl, c["inlet_duct_length"]
    ph_e = math.pi + 2.0 * math.pi * tong / W

    def spiral(ph):
        if ph <= math.pi:
            return r_s - W * ph / math.pi
        u = min(1.0, (ph - math.pi) / (ph_e - math.pi))
        return R + tong * (1.0 - u) ** 2

    pts = [(0.0, r_t), (-L, r_t), (-L, r_s)]
    # the spiral: the half turn at a fine step, then the easing over its own 40 steps
    pts += [(spiral(ph) * math.sin(ph), spiral(ph) * math.cos(ph))
            for ph in [math.pi * k / n_spiral for k in range(n_spiral + 1)]
            + [math.pi + (ph_e - math.pi) * k / 40.0 for k in range(1, 41)]]
    pts += [(r_i * math.sin(ph), r_i * math.cos(ph)) for ph in [ph_e * (1.0 - k / n_arc) for k in range(n_arc + 1)]]
    return {"points": pts, "end": 1, "r_tongue": r_t, "r_scroll0": r_s, "r_overlap": r_i, "L": L, "phi_end": ph_e,
            "R": R, "W": W}


def _offset_polygon(pts, t, fixed=()):
    """A closed simple polygon offset outward by t (mitred corners). The edges
    whose index (edge i runs pts[i] -> pts[i+1]) is in `fixed` stay where they are
    (the open end of a pipe): their neighbours are cut on them. The polygon's
    orientation is made counter-clockwise first and restored."""
    cw = _poly_area(pts) < 0.0
    P = pts[::-1] if cw else list(pts)
    n = len(P)
    fixed = {n - 2 - i for i in fixed} if cw else set(fixed)
    # edge i of the (possibly reversed) polygon: P[i] -> P[i+1], outward = right-hand side of CCW = (dy, -dx)
    lines = []
    for i in range(n):
        (x0, y0), (x1, y1) = P[i], P[(i + 1) % n]
        L = math.hypot(x1 - x0, y1 - y0)
        dx, dy = (x1 - x0) / L, (y1 - y0) / L
        o = 0.0 if i in fixed else t
        lines.append(((x0 + o * dy, y0 - o * dx), (dx, dy)))
    out = []
    for i in range(n):
        (p, d), (q, e) = lines[i - 1], lines[i]          # the lines meeting at vertex i
        den = d[0] * e[1] - d[1] * e[0]
        if abs(den) < 1e-9:                               # collinear: the new line's start
            out.append(q)
            continue
        k = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
        out.append((p[0] + k * d[0], p[1] + k * d[1]))
    return out[::-1] if cw else out


def cyclone_wall_solids(g, name):
    """C(name)'s wall as nested solids S_0 (the flow volume: barrel, cone, volute and
    its inlet duct), S_1, S_2, S_3 (offset outward by the castable, + board, + steel),
    and the three layers L_k = S_k - S_(k-1) minus the vortex finder's tube and
    bore (the roof's layers end square on its outer wall) that cyclone.bas's
    volute build goes with. S_k is a revolved part (closed on the axis, from the
    dust outlet's plane z = 0 to the roof offset) united with the volute's prism
    (the footprint offset, extruded from the floor offset to the roof offset; the
    inlet face at x = -L is left open: its edge is not offset). The layer
    volumes are integrated over z of the union of the two (the prism's area
    clipped by the revolved part's disc), panel by panel between the breakpoints."""
    c = cyclone(g, name)
    ln = c["lining"]
    R, r_d = 0.5 * c["D_barrel"], 0.5 * c["D_dust"]
    r_vf = 0.5 * c["D_vortex"] + v(g["cyclone_domain"]["vortex_wall"])
    z_cone, z_roof, H = c["H_cone"], c["height"], c["H_inlet"]
    fp = cyclone_volute_footprint(g, name)
    ts = [0.0, ln["castable_t"], ln["castable_t"] + ln["board_t"], ln["thickness"]]
    profile = [(r_d, -1.0), (r_d, 0.0), (R, z_cone), (R, z_roof), (0.0, z_roof)]
    solids = []
    for t in ts:
        off = _cut_level(_offset_polyline(profile, t), 0.0)
        rev = [(0.0, 0.0)] + off                          # closed on the axis: the dust plane back to the start
        solids.append({"t": t, "rev": rev, "prism": _offset_polygon(fp["points"], t, fixed=(fp["end"],)),
                       "z_lo": z_roof - H - t, "z_hi": z_roof + t})

    def disc(r, m=720):
        return [(r * math.cos(2.0 * math.pi * k / m), r * math.sin(2.0 * math.pi * k / m)) for k in range(m)]

    def rev_r(S, z):
        """the revolved part's outer radius at height z"""
        pts = S["rev"]
        for (ra, za), (rb, zb) in zip(pts[:-1], pts[1:]):
            if za != zb and min(za, zb) <= z <= max(za, zb) and rb != 0.0 and ra != 0.0:
                return ra + (rb - ra) * (z - za) / (zb - za)
        return pts[-2][0]

    cache = {}

    def area(S, z):
        r = rev_r(S, z)
        a = math.pi * r * r
        if S["z_lo"] <= z <= S["z_hi"]:
            poly = S["prism"]
            key = (id(S), round(r, 9))                  # the prism's slab sees the same disc over the barrel
            if key not in cache:
                ccw = poly if _poly_area(poly) > 0.0 else poly[::-1]
                cache[key] = abs(_poly_area(_clip_convex(ccw, disc(r)))) if len(ccw) > 2 else 0.0
            a += abs(_poly_area(poly)) - cache[key]
        return a

    def volume(S):
        # the section's area is smooth between the breakpoints (the revolved part's corners, the
        # prism's floor and roof): 3-point Gauss-Legendre on each interval, exact for the cone's
        # quadratic and the constant slabs, with no node on a step
        zb = sorted({z for _, z in S["rev"]} | {S["z_lo"], S["z_hi"]})
        nodes = ((-math.sqrt(0.6), 5.0 / 9.0), (0.0, 8.0 / 9.0), (math.sqrt(0.6), 5.0 / 9.0))
        total = 0.0
        for a, b in zip(zb[:-1], zb[1:]):
            m = max(1, int(math.ceil((b - a) / 1.0)))                 # at most 1 m per panel
            for j in range(m):
                lo, hi = a + (b - a) * j / m, a + (b - a) * (j + 1) / m
                total += 0.5 * (hi - lo) * sum(w * area(S, 0.5 * (lo + hi) + 0.5 * (hi - lo) * x) for x, w in nodes)
        return total

    vols = [volume(S) for S in solids]
    # the riser R<k> feeding this cyclone owns the wall under the level floor in front of the inlet face (its
    # inclined floor's wedge; riser_wall_solids cyc_cut, user 30 Nov 2026): that box is cut out of the layers
    rk = int(name[1:])
    riser_cut = riser_wall_solids(g, rk)["cyc_cut"] if (c["inlet_riser"] and f"R{rk}" in g.get("risers", {})) else None
    layers = []
    for k, name_k in enumerate(("castable", "board", "steel_shell"), start=1):
        v_cut = math.pi * r_vf * r_vf * (ts[k] - ts[k - 1])          # the roof slab over the finder's bore and tube
        if riser_cut is not None:
            v_cut += riser_cut["volumes"][k - 1]
        layers.append({"name": name_k, "volume": vols[k] - vols[k - 1] - v_cut, "t_in": ts[k - 1], "t_out": ts[k]})
    return {"lining": ln, "solids": solids, "layers": layers, "footprint": fp, "r_vortex_outer": r_vf,
            "z_roof": z_roof, "H_inlet": H, "volume_flow": vols[0], "riser_cut": riser_cut}


def riser_wall_solids(g, k):
    """R(k)'s wall (k = 2, 3, 4; riser_wall.bas) in C(k)'s own frame (cyclone.bas's: z up from the dust
    outlet, the level duct's face at x = -L, its middle at y = y_mid), the stack of the cyclone it feeds
    (riser_lining, yaml risers.R<k>.lining_of), as nested solids S_0 (the flow volume) .. S_3 (offset
    outward, mitred, by the castable, + board, + steel) and the layers L_k = S_k - S_(k-1).

    S_t is the riser's cylinder (radius r + t, from z_bot up to the inclined roof offset by t) united with
    the inclined duct: its side outline in the plane y = y_mid (the riser's axis, up to the roof, the
    roofs' mitre, the level roof, down the duct's face x = -L, the inclined floor back), every line moved
    t outward, intersected with its plan outline (the riser's width, the taper, the duct's W; the side
    lines moved t outward). Two joints are cut square:
      top     x = -L, the face C(k)'s cyclone_wall leaves open (its level duct is that wall's): the
              inclined floor's mitre wedge in front of the face (flow under the level floor) is NOT
              lined here, and cyclone_wall's floor layers stand in it (overlap_front, reported);
      bottom  z_bot = C(k+1)'s roof outer face (its roof z + its stack), so the riser's layers stand on
              that cyclone's roof layers; through the roof the vortex finder (cast steel) carries on.
    Volumes are exact (piecewise-linear width x height, Simpson per piece; the cylinder's part under the
    roof plane is its axis height times the disc by symmetry)."""
    c, cb = cyclone(g, f"C{k}"), cyclone(g, f"C{k + 1}")
    D = cb["D_vortex"]
    L = layout(g)
    ri = riser_inlet(g, f"C{k}", D, L["column_offset"])
    ln = riser_lining(g, k, D)
    if abs(ln["thickness"] - c["lining"]["thickness"]) > 1e-12:
        raise ValueError(f"R{k} is lined as {ln['of']}, its cyclone is C{k}: riser_wall_solids builds the fed cyclone's stack")
    a = math.radians(v(g["cyclone_domain"]["riser_duct_slope_deg"]))
    ta, ca = math.tan(a), math.cos(a)
    z_roof, H, W, Lf = c["height"], c["H_inlet"], c["W_inlet"], ri["level"]
    xr, ym, r = ri["x"], ri["y"], 0.5 * D
    w0 = max(D, W)
    z_seam = z_roof - ri["drop"]                                  # the inclined floor on the riser's axis
    z_bot = z_seam - L["riser_vertical"][k] + cb["lining"]["thickness"]
    ts = [0.0, ln["castable_t"], ln["castable_t"] + ln["board_t"], ln["thickness"]]
    x_face = -Lf

    def floor(x, t):
        return z_roof - 0.5 * H + (x + Lf) * ta - 0.5 * H / ca - t / ca

    def roof(x, t):
        return z_roof - 0.5 * H + (x + Lf) * ta + 0.5 * H / ca + t / ca

    # the flow's plan: half-width w0/2 to the riser's front, the taper to W/2 at the roofs' mitre
    x_rm0 = -Lf - 0.5 * H * math.tan(0.5 * a)
    x1, y1, x2, y2 = xr + r, 0.5 * w0, x_rm0, 0.5 * W
    z_lf = z_roof - H                                         # the level duct's floor (its hot face)

    def x_fm(t):                                              # floor_t meets the level floor's offset z_lf - t
        return x_face + (0.5 * H + t) * (1.0 / ca - 1.0) / ta

    # in front of the face (user, 30 Nov 2026: the wedge is lined): the inclined floor runs under the level
    # floor to the floors' corner; the riser owns all below z_lf from the face to the outermost corner x_end
    # (S_3's), cyclone_wall's floor there is cut (cyc_cut)
    x_end = x_fm(ts[3])
    solids = []
    for t in ts:
        rho = r + t
        x_rm = -Lf + (0.5 * H + t) * (1.0 - 1.0 / ca) / ta       # roof_t meets the level roof z_roof + t
        xf = x_fm(t)
        side = [(xr, floor(xr, t)), (xr, roof(xr, t)), (x_rm, z_roof + t), (x_face, z_roof + t), (x_face, z_lf)]
        if t == 0.0:
            side += [(xf, z_lf)]                              # the flow: the wedge ends at its floors' corner
        elif xf < x_end - 1e-9:
            side += [(x_end, z_lf), (x_end, z_lf - t), (xf, z_lf - t)]
        else:
            side += [(x_end, z_lf), (x_end, z_lf - t)]
        h0, h1 = y1 + t, y2 + t
        if w0 > W + 1e-12:
            dx, dy = x2 - x1, y2 - y1
            n = (-dy / math.hypot(dx, dy), dx / math.hypot(dx, dy))   # outward (+y side)
            px, py = x1 + t * n[0], y1 + t * n[1]                     # a point of the moved taper line
            xa = px + (h0 - py) * dx / dy                             # where it meets y = h0
            xb = px + (h1 - py) * dx / dy                             # and y = h1
        else:
            xa = xb = xr
        if not (xr <= xa <= xb <= x_face):
            raise ValueError(f"R{k}, t = {t}: the plan's corners {xa:.3f}, {xb:.3f} are out of order")
        if xr + rho > x_rm or roof(xr + rho, t) > z_roof + t + 1e-9:
            raise ValueError(f"R{k}, t = {t}: the riser's front reaches past the roofs' mitre")
        plan = [(xr, h0), (xa, h0), (xb, h1), (x_end, h1), (x_end, -h1), (xb, -h1), (xa, -h0), (xr, -h0)]

        def hw(x):
            if x <= xa:
                return h0
            if x >= xb:
                return h1
            return h0 + (h1 - h0) * (x - xa) / (xb - xa)

        def depth(x):
            if x <= x_face:
                return min(roof(x, t), z_roof + t) - floor(x, t)
            return z_lf - min(floor(x, t), z_lf - t)          # the inclined floor, then the level floor's offset

        br = sorted({xr, xa, xb, x_rm, x_face, xf, x_end})
        duct = 0.0
        for lo, hi in zip(br[:-1], br[1:]):
            if hi > lo:
                f = [2.0 * hw(x) * depth(x) for x in (lo + 1e-12, 0.5 * (lo + hi), hi - 1e-12)]
                duct += (hi - lo) / 6.0 * (f[0] + 4.0 * f[1] + f[2])
        vol = (math.pi * rho * rho * (roof(xr, t) - z_bot) + duct
               - 0.5 * math.pi * rho * rho * (H + 2.0 * t) / ca)
        solids.append({
            "t": t, "rho": rho, "side": side, "plan": [(x, ym + y) for x, y in plan],
            # the roof plane (offset t): three points of it, on the riser's axis and D/2 aside / back
            "roof_pts": [(xr + rho, ym, roof(xr + rho, t)), (xr - rho, ym, roof(xr - rho, t)), (xr, ym + rho, roof(xr, t))],
            "z_top": z_roof + t,
            "box": (xr - rho, ym - max(rho, h0), z_bot, x_end, ym + max(rho, h0), z_roof + t),
            "volume": vol,
        })
    layers = [{"name": nm, "volume": solids[i]["volume"] - solids[i - 1]["volume"], "t_in": ts[i - 1], "t_out": ts[i]}
              for i, nm in enumerate(("castable", "board", "steel_shell"), start=1)]
    # the meal's dispersion box on this riser (meal_routes: C(k-1)'s pipe), cut out of the layers: brought into
    # C(k)'s frame (tower_placement part C<k>_1: local = R (plant - o)); it stands on the riser's side, +-y here
    part = next(q for q in tower_placement(g)["parts"] if q["name"] == f"C{k}_1")
    Rm, o = part["R"], part["o"]
    ent = next(q["entry"] for q in meal_routes(g) if q["name"] == f"C{k - 1}" and q.get("entry"))
    def loc(vx, vy):
        return tuple(sum(Rm[i][j] * (vx, vy, 0.0)[j] for j in range(3)) for i in range(2))
    ax_l = loc(ent["A"][0] - o[0], ent["A"][1] - o[1])
    aw_l = loc(*ent["away"])
    if math.hypot(ax_l[0] - xr, ax_l[1] - ym) > 1e-6 or abs(aw_l[0]) > 1e-9 or abs(abs(aw_l[1]) - 1.0) > 1e-9:
        raise ValueError(f"R{k}: the meal box is not on this riser's side (+-y) in C{k}'s frame")
    bx, sgn = ent["box"], math.copysign(1.0, aw_l[1])
    if abs(bx["wall_t"] - ln["thickness"]) > 1e-12:
        raise ValueError(f"R{k}: the meal box's wall_t {bx['wall_t']} is not this riser's stack {ln['thickness']}")
    z0b = bx["z_bottom"] - o[2]
    if z0b < z_bot - 1e-9:
        raise ValueError(f"R{k}: the meal box's bottom z {z0b:.3f} is under the riser's foot {z_bot:.3f} (C{k + 1}'s roof casing)")
    z1b = bx["z_top"] - o[2]
    side = [(ym, z0b), (ym + sgn * r, z0b), (ym + sgn * bx["rho_out"], z1b - bx["back_h"])]
    if bx["back_h"] > 1e-4:
        side.append((ym + sgn * bx["rho_out"], z1b))
    side.append((ym, z1b))
    feed_box = {"x": xr, "side": side, "width": bx["width"],
                "pipe_clear": bx["rho_pipe"] - 0.5 * bx["D"] - (r + ln["thickness"])}
    # cyclone_wall's floor (and the side layers' feet) in the riser's zone in front of the face, cut out of C(k)'s
    # cyclone_wall: x from the face to x_end, z under the level floor, the duct's width + its stack each side;
    # removed from cyclone_wall's layer k: (W + 2 t_k) t_k - (W + 2 t_(k-1)) t_(k-1), times the zone's length
    T3 = ts[3]
    cyc_cut = {"box": (x_face, ym - 0.5 * W - T3, z_lf - T3, x_end, ym + 0.5 * W + T3, z_lf),
               "volumes": [((W + 2.0 * ts[i]) * ts[i] - (W + 2.0 * ts[i - 1]) * ts[i - 1]) * (x_end - x_face) for i in (1, 2, 3)]}
    return {"k": k, "of": ln["of"], "lining": ln, "D": D, "x_r": xr, "y_mid": ym, "x_face": x_face,
            "z_bot": z_bot, "z_seam": z_seam, "slope_deg": math.degrees(a), "solids": solids, "layers": layers,
            "x_end": x_end, "cyc_cut": cyc_cut, "volume_flow": solids[0]["volume"], "feed_box": feed_box}


def c1_feed_box(g, z_bottom=0.0):
    """C1's riser branch's dispersion box (cyclone.bas RISER_ON): on the branch's bore, for the c1_feed_width
    pipe, its depth counted from the casing's outer face (wall_t = R1's stack, C1's: user, 30 Nov 2026, so the
    meal pipe stands outside the steel, as the calciner's since d11a302)."""
    br = c1_branch(g)
    return dispersion_box(g, 0.5 * br["D"], v(g["cyclone_domain"]["c1_feed_width"]), z_bottom,
                          wall_t=riser_lining(g, 1, br["D"])["thickness"])


def riser_wall_r1_solids(g):
    """R1's wall (riser_wall.bas r1; user, 30 Nov 2026) in the twin's frame (c1_twin.bas: z from the C1 dust
    outlets, x across the pair, mirror plane x = 0, y the inlet ducts' direction), C1's stack (riser_lining 1).
    R1's flow S_0 as pieces whose union it is: the trunk (C2's outlet pipe and R1's stub, from C2's roof up to
    the Y), the Y's two legs (ruled lofts, R1's top to each branch's floor), and per C1 (A at +x, B its mirror)
    the straight branch, its 90 deg bend, the transition loft (round -> the duct's rectangle) and a stub past
    the inlet face. S_k = the union of the pieces each offset outward by T_k (the offset of a union is the union of
    the offsets, so the Y's crotch is never offset as a concave edge), cut by two planes: z_cut, C2's roof outer
    face (its roof + its stack), and y_face, C1's inlet face, where C1's cyclone_wall starts. In SolidWorks
    (30 Nov 2026) Body2.MakeOffset gives nothing on a solid and the outward shell of the whole union is refused,
    so each piece is offset as itself + its outward shell, kept in its own slab (between its joint planes; the
    stubs are not offset), and a torus of tube 0.99 T_k round each kinked joint (R1's top, the branches' floors,
    the transitions' round ends) fills the offset's round there. The shell is mitred where the true offset is
    round: kept in the slabs, the mitre stands at most T (1 / cos(theta) - 1) past it on a ring at those joints
    (theta the kink: 29 deg at the legs' tops, 0.155 T measured), and the rectangle's corners stay mitred, as
    cyclone_wall's are. The dispersion boxes and their meal pipes are cut out of the layers
    (box): the box's wedge from the branch's axis out, the pipe from the box's top up.

    S_0's volume: closed form but for the transitions (a loft between a circle and a rectangle: between the two
    end prisms); the legs' union by z, the two circles' union area (lens) at each level."""
    tw, br, L = c1_twin(g), c1_branch(g), layout(g)
    c1, c2 = cyclone(g, "C1"), cyclone(g, "C2")
    duct = cyclone_duct_inlet(g, "C1")
    if abs(duct["slope_deg"]) > 1e-9:
        raise ValueError("riser_wall_r1_solids: C1's inlet duct is not level; the bend is built at 90 deg")
    ln = riser_lining(g, 1)
    r1, rb, Rb = 0.5 * r1_D(g), 0.5 * br["D"], br["bend_R"]
    b, yb = tw["branch_half"], tw["y_branch"]
    z_split, z_branch, z_bend = tw["z_split"], tw["z_branch"], br["z_bend"]
    z_roof2 = L["z_dust"][2] + c2["height"] - L["z_dust"][1]
    z_cut = z_roof2 + c2["lining"]["thickness"]
    S2 = tw["spacing"] / 2.0
    ce_x, ce_y, ce_z = duct["face_centre"]                  # C1 frame; C1 A -> twin: (S/2 - y, x)
    y_face = ce_x
    x_c = S2 - ce_y                                          # the duct's middle, twin x (= b)
    W, H = c1["W_inlet"], c1["H_inlet"]
    y_trans = y_face - br["transition"]                      # the bend's end / the transition's round end
    y_axis = y_trans                                         # the bend's axis: along x through (y_axis, z_bend)
    if abs(x_c - b) > 1e-9 or abs(yb + Rb - y_axis) > 1e-9 or abs(z_bend + Rb - ce_z) > 1e-9:
        raise ValueError("riser_wall_r1_solids: the branch, bend and duct do not line up")
    ts = [0.0, ln["castable_t"], ln["castable_t"] + ln["board_t"], ln["thickness"]]
    ext = 0.5                                                # pieces run past the cut planes by more than T_3

    # the dispersion box (cyclone.bas, wall_t 0) on each branch's -y side (C1 frame -x), mid height at z_feed
    bx = c1_feed_box(g)
    z0 = br["z_feed"] - 0.5 * bx["height"]
    z1 = br["z_feed"] + 0.5 * bx["height"]
    box_side = [(yb, z0), (yb - rb, z0), (yb - bx["rho_out"], z1 - bx["back_h"])]
    if bx["back_h"] > 1e-4:
        box_side.append((yb - bx["rho_out"], z1))
    box_side.append((yb, z1))
    pipe_y = yb - bx["rho_pipe"]
    pipe_in = bx["rho_pipe"] - 0.5 * bx["D"] - (rb + ln["thickness"])   # < 0: the pipe stands in the wall

    # S_0's volume, the cut flow (z >= z_cut, y <= y_face)
    v_trunk = math.pi * r1 * r1 * (z_split - z_cut)
    zs = np.linspace(0.0, 1.0, 4001)
    def union2(s):
        r = r1 + (rb - r1) * s
        dc = 2.0 * b * s                                     # the two centres apart
        if dc >= 2.0 * r:
            return 2.0 * math.pi * r * r
        a = 2.0 * r * r * math.acos(dc / (2.0 * r)) - 0.5 * dc * math.sqrt(4.0 * r * r - dc * dc)
        return 2.0 * math.pi * r * r - a
    v_legs = (z_branch - z_split) * float(np.trapz([union2(q) for q in zs], zs))
    v_branch = 2.0 * math.pi * rb * rb * (z_bend - z_branch)
    v_bend = 2.0 * math.pi * rb * rb * 0.5 * math.pi * Rb
    v_tr = (2.0 * br["transition"] * min(math.pi * rb * rb, W * H), 2.0 * br["transition"] * max(math.pi * rb * rb, W * H))
    v0 = v_trunk + v_legs + v_branch + v_bend
    # the layers, a thin-shell estimate: the tubes exact (annuli, Pappus), the lofts their mean perimeter x length
    def ann(r, t0, t1):
        return math.pi * ((r + t1) ** 2 - (r + t0) ** 2)
    per_tr = 0.5 * (2.0 * math.pi * rb + 2.0 * (W + H))
    est = []
    for k in (1, 2, 3):
        t0, t1 = ts[k - 1], ts[k]
        legs = 2.0 * math.hypot(z_branch - z_split, b) * math.pi * (r1 + rb) * (t1 - t0)
        e = (ann(r1, t0, t1) * (z_split - z_cut) + legs + 2.0 * ann(rb, t0, t1) * (z_bend - z_branch + 0.5 * math.pi * Rb)
             + 2.0 * per_tr * br["transition"] * (t1 - t0))
        est.append(e)
    T3 = ts[3]
    box = (-(b + rb + T3), yb - r1 - T3, z_cut, b + rb + T3, y_face, ce_z + 0.5 * H + T3)
    return {
        "lining": ln, "ts": ts, "r1": r1, "rb": rb, "Rb": Rb, "b": b, "yb": yb,
        "z_split": z_split, "z_branch": z_branch, "z_bend": z_bend, "z_roof2": z_roof2, "z_cut": z_cut,
        "z_lo": z_cut - ext, "y_face": y_face, "y_hi": y_face + ext, "y_trans": y_trans,
        "duct": {"x0": x_c - 0.5 * W, "x1": x_c + 0.5 * W, "z0": ce_z - 0.5 * H, "z1": ce_z + 0.5 * H, "zc": ce_z},
        "feed_box": {"side": box_side, "width": bx["width"], "z_top": z1, "pipe_y": pipe_y, "pipe_r": 0.5 * bx["D"],
                     "pipe_rise": bx["pipe_rise"], "pipe_in_wall": pipe_in},
        "volume_flow": v0 + 0.5 * (v_tr[0] + v_tr[1]), "volume_flow_lo": v0 + v_tr[0], "volume_flow_hi": v0 + v_tr[1],
        "layer_estimate": est, "box": box,
    }


def chord_integral(r, R, centre=0.0, n=400):
    """2 int sqrt(r^2 - (y - c)^2) sqrt(R^2 - y^2) dy over the disc of
    radius r centred at y = c: a pipe's section times the vessel's
    half chord, integrated across it. Elliptic; with y = c + r sin(phi)
    the integrand is smooth and Simpson's rule on n panels is exact to
    rounding (calciner.bas ChordIntegral, the same)."""
    h = math.pi / n
    total = 0.0
    for k in range(n + 1):
        phi = -0.5 * math.pi + k * h
        y = centre + r * math.sin(phi)
        f = 2.0 * r * r * math.cos(phi) ** 2 * math.sqrt(R * R - y * y)
        w = 1.0 if k in (0, n) else (4.0 if k % 2 else 2.0)
        total += w * f
    return total * h / 3.0


def calciner_pipe(R, r, slope_deg, z_wall, depth):
    """A round pipe through the vessel wall, rising away from it at
    slope_deg: its axis meets the wall at z_wall and runs depth on past
    it; it starts one pipe diameter inside the wall, so its start disc
    lies in the vessel and dissolves in the merge. The volume it adds
    outside the vessel (the part across the section that is odd in the
    section's "up" cancels, as for C1's chute), the hole's lowest
    point, the start's and the end face's centres (radial, z)."""
    c, s = math.cos(math.radians(slope_deg)), math.sin(math.radians(slope_deg))
    rho0 = R - 2.0 * r
    length = (R - rho0) / c + depth
    return {
        "D": 2.0 * r,
        "slope": slope_deg,
        "z_wall": z_wall,
        "start": (rho0, z_wall - (R - rho0) * s / c),
        "end": (R + depth * c, z_wall + depth * s),
        "length": length,
        "hole_bottom": z_wall - r / c - (R - math.sqrt(R * R - r * r)) * s / c,
        "volume": math.pi * r * r * length - (chord_integral(r, R) - rho0 * math.pi * r * r) / c,
        "end_area": math.pi * r * r,
    }


def calciner_inlets(g):
    """The calciner's side inlets, z from the throat's foot as
    calciner(): the tertiary air duct, tangential at the bottom of the
    cylinder, its axis along y on the -x side, coming in from -y (from
    the hood, parallel to the kiln, which runs to -y; user 24 Nov 2026 --
    it was along x on the -y side), a stub of it to its face past the
    vessel's tangent plane y = -R; the swirl as before (clockwise from
    above); the two meal pipes (+-x, from the strings) and the two fuel
    pipes (+-y) just above it, unchanged."""
    c, cal = g["calciner"], calciner(g)
    R = cal["R"]
    r = 0.5 * v(c["D_tertiary_air"])
    x_c = -(R - v(c["tertiary_air_wall_relief"]) - r)    # the axis, x (tangential)
    z_c = cal["z_cone_top"] + v(c["tertiary_air_cone_clearance"]) + r
    y_end = -(R + v(c["tertiary_air_stub_length"]))     # the face, y
    v_ta = math.pi * r * r * (-y_end) - chord_integral(r, R, x_c)

    # the meal: a vertical pipe into a dispersion box on the wall (user 28 Nov
    # 2026), its bottom feed_above_tertiary_air over the duct's top; the fuel
    # pipes' axes meet the wall at the box's mid height (coal and meal at one height)
    box = dispersion_box(g, R, v(c["D_feed"]), z_c + r + v(c["feed_above_tertiary_air"]),
                         wall_t=cal["lining"]["r_shell"] - R)
    z_wall = box["z_centre"]
    depth = v(c["feed_depth"])
    meal = dict(box, slope=90.0, z_wall=z_wall, hole_bottom=box["z_bottom"],
                start=(box["rho_pipe"], box["z_top"]), length=box["pipe_rise"])
    return {
        "tertiary_air": {
            "D": 2.0 * r, "x": x_c, "z": z_c, "y_end": y_end, "offset": -x_c,
            "centre": (x_c, y_end, z_c), "direction": (0.0, 1.0, 0.0),
            "top": z_c + r, "volume": v_ta, "end_area": math.pi * r * r,
        },
        "meal": meal,
        "fuel": calciner_pipe(R, 0.5 * v(c["D_fuel"]), v(c["fuel_slope"]), z_wall, depth),
    }


def dispersion_box(g, wall_R, D, z_bottom, wall_t=0.0):
    """The dispersion box on a vessel wall of radius wall_R (yaml
    dispersion_box), for a meal pipe of bore D: a wedge cut flat. Its section
    in the inlet's plane (rho radial out from the vessel axis, z): the open
    face is a flat window in the tangent plane rho = R, H high; the floor
    is level from the chord plane rho_in = sqrt(R^2 - (w/2)^2) (inside the
    wall's thickness, where the cylinder's curve is hidden) to the tangent
    plane, then a ramp at floor_slope_deg up to the back face at rho_out =
    R + depth, back_h under the top, which is level at z_top. Across the wall it
    is w wide, its sides planes: seen from outside, the box ends on the tangent
    plane in straight edges; the flat lead-in meets the cylinder in the sliver
    between the tangent plane and the wall, which the vessel's thickness hides.
    A vertical pipe of bore D stands on the top face at rho_pipe = rho_out -
    depth/2 (D clear of the wall), pipe_rise high; the meal enters at its top
    face (normal +z).

    wall_t: the wall outside the bore, to the casing's outer face (calciner:
    r_shell - R, user 30 Nov 2026: the pipe must stand outside the steel). The
    depth is measured from that face: the back face is at rho_out = wall_R +
    wall_t + depth, the ramp runs `run` = wall_t + depth from the tangent plane
    (the box is a channel through the wall), the pipe over the part outside
    the casing. wall_t = 0 is the bare wall (every other caller).

    Volumes outside the vessel, closed form: with S1 = the integral of
    sqrt(R^2 - y^2) over the width, the lead-in's H (w R - S1) plus the ramp
    part (back_h run + tan run^2 / 2) w, and the pipe's pi r^2 L."""
    b = g["dispersion_box"]
    w = v(b["width_over_D_feed"]) * D
    depth = v(b["depth_over_D_feed"]) * D
    back_h = v(b["back_height_over_D_feed"]) * D
    tan = math.tan(math.radians(v(b["floor_slope_deg"])))
    rise = v(b["pipe_rise"])
    h = 0.5 * w
    if h >= wall_R:
        raise ValueError(f"dispersion box width {w:.3f} m does not fit a vessel of radius {wall_R:.3f} m")
    rho_in = math.sqrt(wall_R * wall_R - h * h)
    run = wall_t + depth                                       # the ramp's run, tangent plane to the back face
    rho_out = wall_R + run
    H = back_h + run * tan
    rho_p = rho_out - 0.5 * depth                              # the pipe's axis, over the box's outer half (outside the casing)
    r = 0.5 * D
    if rho_p - r <= wall_R + wall_t:
        raise ValueError("the dispersion box's pipe reaches into the wall" if wall_t else "the dispersion box's pipe reaches into the vessel")
    s1 = h * rho_in + wall_R * wall_R * math.asin(h / wall_R)  # integral of sqrt(R^2 - y^2) over -h..h
    v_box = H * (w * wall_R - s1) + w * (back_h * run + 0.5 * tan * run * run)
    v_pipe = math.pi * r * r * rise
    z_top = z_bottom + H
    return {
        "D": D, "width": w, "depth": depth, "run": run, "wall_t": wall_t, "back_h": back_h, "slope_deg": v(b["floor_slope_deg"]),
        "height": H, "rho_in": rho_in, "rho_flat": wall_R, "rho_out": rho_out, "rho_pipe": rho_p,
        "z_bottom": z_bottom, "z_top": z_top, "z_centre": z_bottom + 0.5 * H,
        "z_back_foot": z_top - back_h,
        "pipe_rise": rise, "z_pipe_top": z_top + rise,
        "box_volume": v_box, "pipe_volume": v_pipe, "volume": v_box + v_pipe,
        "end": (rho_p, z_top + rise), "end_area": math.pi * r * r,
    }


def calciner_above_feed(g):
    """The vessel the twin's calciner zone starts in: from the meal's
    entry (the meal pipe's axis at the wall) to the roof. Below it the
    kiln gas and the tertiary air only mix; neither meal nor fuel is
    there (the fuel pipes are at the meal's height), and the CFD
    (calciner.md, twin-flow run) carries the meal from that height.
    The wall is the whole vessel's: the gas below the feed loses through
    its wall too, and the zone has nowhere else to put it."""
    cal = calciner(g)
    z = calciner_inlets(g)["meal"]["z_wall"]
    if not cal["z_cone_top"] <= z < cal["z_ring"] - cal["h_ring"]:
        raise ValueError(f"meal feed at z {z} m is not in the lower cylinder")
    return {
        "z_feed": z,
        "volume": cal["vessel_volume"] - cal["v_cone"] - math.pi * cal["R"] ** 2 * (z - cal["z_cone_top"]),
        "wall_area": cal["vessel_wall_area"],
    }


def _gas_stream(c, prefix):
    """A literature gas stream: mass flow, temperature, mole and mass
    fractions, molar mass and density (ideal gas at one atmosphere)."""
    x = {s: v(c[f"{prefix}_x_{s}"]) for s in MOLAR_MASS if f"{prefix}_x_{s}" in c}
    m_mol = sum(x[s] * MOLAR_MASS[s] for s in x)
    T = v(c[f"{prefix}_T"])
    return {
        "flow": v(c[f"{prefix}_flow"]),
        "T": T,
        "x": x,
        "y": {s: x[s] * MOLAR_MASS[s] / m_mol for s in x},
        "M": m_mol,
        "rho": P_ATM * m_mol / (R_GAS * T),
    }


def calciner_boundaries(g):
    """The calciner CFD's two gas inlets, each at its literature flow:
    the kiln gas through the throat, the tertiary air through its duct;
    the hydraulic diameter is the inlet face's own."""
    c, cal = g["calciner"], calciner(g)
    kiln = _gas_stream(c, "throat_gas")
    kiln["D_h"] = cal["D_throat"]
    ta = _gas_stream(c, "tertiary_air")
    ta["D_h"] = v(c["D_tertiary_air"])
    # the duct the flow sizes at its velocity (the yaml's within 0.2 mm)
    ta["D_sized"] = math.sqrt(4.0 * ta["flow"] / (ta["rho"] * math.pi * v(c["tertiary_air_velocity"])))
    return {"kiln_gas_inlet": kiln, "tertiary_air_inlet": ta}


def gooseneck_neck_radius(g):
    """One neck of both legs' area: leg D x sqrt 2, velocity kept."""
    return 0.5 * v(g["gooseneck"]["D_leg"]) * math.sqrt(2.0)


def _cyl(x, y, z, p0, d, length, r):
    """Membership of the points (x, y, z) in the straight cylinder of
    radius r from p0 along the unit vector d, `length` long."""
    dx, dy, dz = x - p0[0], y - p0[1], z - p0[2]
    ax = dx * d[0] + dy * d[1] + dz * d[2]
    perp2 = dx * dx + dy * dy + dz * dz - ax * ax
    return (ax >= 0.0) & (ax <= length) & (perp2 <= r * r)


@lru_cache(maxsize=None)
def _gn_shared(r_n, r_l, z_n0, z_n, s, gamma, nn=OVERLAP_N):
    """What the neck and the two arms share, midpoint grids (calciner.bas is
    given these numbers, not the grids): the part of an arm inside the neck
    (the vertical cylinder of radius r_n from z_n0 to z_n), the arms' common
    part (arm x arm), and all three. Each arm is a cylinder of radius r_l
    starting `s` behind the neck's top centre (0, z_n) along its axis, which
    leaves it up and outward at `gamma` from the vertical (+-x); only the
    first part of it, where it can still meet the other pieces, is gridded.
    The regions' bounding surfaces are oblique, so a Richardson
    extrapolation of two grids is no better than the finest one: a plain
    midpoint grid, its error about 0.5 % of each volume (tested)."""
    sg, cg = math.sin(gamma), math.cos(gamma)
    length = 8.0
    p_p = (-s * sg, 0.0, z_n - s * cg)
    p_m = (s * sg, 0.0, z_n - s * cg)
    d_p, d_m = (sg, 0.0, cg), (-sg, 0.0, cg)
    hx, hy, hz = 5.0, 1.0 * r_l + 0.2, 4.0

    def grid_overlaps(n):
        nx, ny, nz = n, max(8, int(n * hy / hx)), max(8, int(n * hz / hx))
        dx, dy, dz = 2.0 * hx / nx, 2.0 * hy / ny, 2.0 * hz / nz
        y = ((np.arange(ny) + 0.5) * dy - hy + 0.00227)[None, :, None]
        z = (z_n - 3.0 + (np.arange(nz) + 0.5) * dz + 0.00173)[None, None, :]
        count = [0.0, 0.0, 0.0]
        for i0 in range(0, nx, 25):
            x = ((np.arange(i0, min(i0 + 25, nx)) + 0.5) * dx - hx + 0.00311)[:, None, None]
            neck = (x * x + y * y <= r_n * r_n) & (z >= z_n0) & (z <= z_n)
            a_p = _cyl(x, y, z, p_p, d_p, length, r_l)
            a_m = _cyl(x, y, z, p_m, d_m, length, r_l)
            count[0] += float(np.count_nonzero(neck & a_p))
            count[1] += float(np.count_nonzero(a_p & a_m))
            count[2] += float(np.count_nonzero(neck & a_p & a_m))
        return [c * dx * dy * dz for c in count]

    return tuple(grid_overlaps(nn))


def gooseneck(g):
    """The outlet as the ILC reference images show it (user, 28 Nov 2026;
    calciner.bas builds it): over the vessel's conical roof a short
    straight neck (the bore of both legs' area), from whose top two arms
    rise outward at `arm_angle` from the vertical (the plane of the Y is
    x-z), turn over by a mitre into two vertical legs that come down
    over C5's axis (`tower_x5`) to their oblique ends (`leg_cut_angle`,
    facing the calciner), centred at C5's inlet axis z_end. A mitre joint
    between equal pipes adds the pipes' axis lengths exactly; the shared
    parts (arm inside the neck, arm x arm) are grids. Wall area by the
    axis lengths. z from the throat's foot."""

    gn = g["gooseneck"]
    cal = calciner(g)
    r_l = 0.5 * v(gn["D_leg"])
    r_n = gooseneck_neck_radius(g)
    D_n = 2.0 * r_n
    gamma = math.radians(v(gn["arm_angle"]))
    eps = math.radians(v(gn["elbow_angle"]))
    L_e = v(gn["elbow_length"])
    x_run = L_e * math.sin(eps)                      # the elbow's run away from the calciner
    l_n = v(gn["neck_over_D_neck"]) * D_n
    s = v(gn["arm_setback_over_D_leg"]) * 2.0 * r_l
    sg, cg = math.sin(gamma), math.cos(gamma)

    z_n0 = cal["z_neck_base"]                        # the neck's foot, on the roof cone's top
    z_n = z_n0 + l_n                                 # its top, where the arms' axes cross
    x_leg = tower_x_leg(g)                           # the legs' axes (y = 0); the elbow leans x_run back (-y) over C5's housing
    # arm (rising at gamma from the vertical) -> level piece -> piece falling at delta below the horizontal
    # -> vertical leg; nodes A (arm/level), B (level/descent), C (descent/leg)
    delta = math.radians(v(gn["descent_angle"]))
    La, Lh = v(gn["arm_axis_length"]), v(gn["level_length"])
    t_arm = s + La                                   # an arm's axis, start to node A
    x_a, z_a = La * sg, z_n + La * cg
    x_b = x_a + Lh
    if x_leg - x_b <= 0.0:
        raise ValueError(f"the gooseneck's arm and level piece ({x_b:.2f} m) reach past the legs' x ({x_leg:.2f} m)")
    l_desc = (x_leg - x_b) / math.cos(delta)
    z_c = z_a - (x_leg - x_b) * math.tan(delta)      # node C, the leg's top
    z_j = z_a                                        # (the highest node)
    ta, c5h = calciner_inlets(g)["tertiary_air"], cyclone(g, "C5")["height"]
    z_roof5 = ta["z"] + 0.5 * ta["D"] + v(g["layout"]["c5_over_tertiary_air"]) + c5h     # C5's roof plane
    # the leg's bottom face (the mouth's centre; no elbow, user 30 Nov 2026): the standard riser elbow of C5's
    # inlet turned upside down -- its stub's top, `c5_riser_stub` over the seam's foot
    z_end = z_roof5 + c5_leg_end_over_roof(g)
    z_e = z_end + L_e * math.cos(eps)                # the leg's foot, the mitre into the elbow
    l_leg = z_c - z_e                                # a leg's axis, node C to the elbow's mitre
    e_c = r_l * math.tan(0.5 * (0.5 * math.pi - delta))
    e_e = r_l * math.tan(0.5 * eps)
    if l_leg <= e_c + e_e:
        raise ValueError(f"the gooseneck's legs ({l_leg:.2f} m) are too short for their mitres ({e_c + e_e:.2f} m)")

    # the arch's top: the outer corner of the mitre at A, r (n_a + n_b) / (1 + d_a . d_b) off the node
    if Lh > 0.0:
        e_a = r_l * math.tan(0.5 * (0.5 * math.pi - gamma))
        e_b = r_l * math.tan(0.5 * delta)
        if t_arm - s <= e_a or Lh <= e_a + e_b or l_desc <= e_b + e_c:
            raise ValueError(f"the gooseneck's arm ({t_arm - s:.2f} m), level piece ({Lh:.2f} m) or falling piece "
                             f"({l_desc:.2f} m) is shorter than its mitres need")
        n_a, n_b, dd = (-cg, sg), (0.0, 1.0), sg
    else:                                            # no level piece: the apex's one mitre, arm into the falling piece
        n_a, n_b, dd = (-cg, sg), (math.sin(delta), math.cos(delta)), math.sin(gamma - delta)
        e_a = r_l * math.tan(0.5 * ((0.5 * math.pi - gamma) + delta))
        if l_desc <= e_a + e_c or t_arm - s <= e_a:
            raise ValueError("the gooseneck's apex mitre does not fit the arm and the falling piece")
    crown = z_a + r_l * (n_a[1] + n_b[1]) / (1.0 + dd)

    o_na, o_aa, o_all = _gn_shared(
        round(r_n, 12), round(r_l, 12), round(z_n0, 12), round(z_n, 12), round(s, 12), gamma)
    a_n, a_l = math.pi * r_n * r_n, math.pi * r_l * r_l
    arm_len = t_arm + Lh + l_desc + l_leg + L_e
    volume = a_n * l_n + 2.0 * a_l * arm_len - 2.0 * o_na - o_aa + o_all

    return {
        "D_leg": 2.0 * r_l,
        "D_neck": D_n,
        "neck": l_n,
        "setback": s,
        "arm_angle": math.degrees(gamma),
        "arm_piece": t_arm,
        "level": Lh,
        "descent": l_desc,
        "descent_angle": math.degrees(delta),
        "x_level_end": x_b,
        "z_leg_top": z_c,
        "leg": l_leg,
        "elbow": L_e,
        "elbow_angle": math.degrees(eps),
        "x_mouth": x_leg,
        "y_mouth": -x_run,
        "z_elbow_top": z_e,
        "outlet_area": a_l / math.cos(eps),
        "x_leg": x_leg,
        "z_neck_base": z_n0,
        "z_split": z_n,                             # the neck's top
        "z_node": z_j,                              # node A (arm / level piece), the highest
        "crown": crown,
        "z_end": z_end,
        "end_over_H": (z_end - cal["z_throat_top"]) / cal["H"],
        "y_off": 0.0,                               # the Y stands over the vessel's axis
        "arm_length": arm_len,
        "overlap_neck_arm": o_na,
        "overlap_arms": o_aa,
        "overlap_all": o_all,
        "volume": volume,
        "wall_area": 2.0 * math.pi * r_n * l_n + 2.0 * 2.0 * math.pi * r_l * arm_len,
    }


# ======================================================================
# Kiln and cooler
# ======================================================================
def kiln(g):
    k = g["kiln"]
    D, L = v(k["D"]), v(k["L"])
    # the kiln inlet chamber's CFD solid carries the tube's first stub
    # (mouth_stub_over_D D along the axis, user decision 22 Nov 2026), so
    # the kiln's own CFD solid starts there; it ends at the transition
    # zone's end, where the flame volume takes over: stub + solid + flame
    # volume's bore = L, no extra length (the twin and the layout keep L)
    z_cfd0 = v(g["kiln_inlet_chamber"]["mouth_stub_over_D"]) * D
    t_sh, t_br = v(k["shell_t"]), v(k["lining_t"])
    L_tr = v(k["transition_L"])
    A_c, L_br = v(k["brick_cold_face"]), v(k["brick_length"])
    # The wall as the twin builds it (burning.py / transition.py:
    # physics.shell geometry(r_inner = D / 2)): D is the brick's hot face
    # (user, 22 Nov 2026), brick and steel outward of it, per zone
    # (transition z in [0, L_tr], burning z in [L_tr, L]): one shell
    # diameter, the zones differing in the brick grade. The clinker
    # coating grows inward from the brick as a freeze front the twin
    # solves (physics/coating.py; user, 30 Nov 2026), so it is not a
    # dimension here; "r_flow" is the solid's bore, the brick's hot face.
    r_f = 0.5 * D

    def ring(r0, r1, length):
        return math.pi * (r1 * r1 - r0 * r0) * length

    wall = {"r_flow": r_f}
    for zone, length in (("transition", L_tr), ("burning", L - L_tr)):
        r_b = r_f
        r_si = r_b + t_br
        r_so = r_si + t_sh
        wall[f"r_brick_{zone}"] = r_b
        wall[f"r_shell_in_{zone}"] = r_si
        wall[f"r_shell_{zone}"] = r_so
        wall[f"D_brick_{zone}"] = 2.0 * r_b
        wall[f"D_shell_{zone}"] = 2.0 * r_so
        wall[f"V_brick_{zone}"] = ring(r_b, r_si, length)
        wall[f"V_shell_{zone}"] = ring(r_si, r_so, length)
        # the brick ring's bricks (ISO 5417): as many as the cold face A
        # fits round the shell's inside, each a wedge of 2 pi / n; its hot
        # face is the chord there (the ring's two-shape mix, averaged)
        n = round(2.0 * math.pi * r_si / A_c)
        wall[f"brick_n_{zone}"] = n
        wall[f"brick_cold_chord_{zone}"] = 2.0 * r_si * math.sin(math.pi / n)
        wall[f"brick_hot_chord_{zone}"] = 2.0 * r_b * math.sin(math.pi / n)
        wall[f"brick_rings_{zone}"] = math.ceil(length / L_br - 1e-9)
        wall[f"V_brick_ring_{zone}"] = ring(r_b, r_si, L_br)
    return {
        "D": D,
        "L": L,
        # the CFD solid ends where the flame volume (kiln_flame(), the burning
        # zone and the hood) begins: the two meet at the transition zone's end
        # (user, 23 Nov 2026: one gas path, no overlap)
        "z_cfd0": z_cfd0,
        "z_cfd1": L_tr,
        "L_cfd": L_tr - z_cfd0,
        "volume_cfd": 0.25 * math.pi * D * D * (L_tr - z_cfd0),
        "wall_area_cfd": math.pi * D * (L_tr - z_cfd0),
        "slope": v(k["slope"]),
        "transition_L": v(k["transition_L"]),
        # the wall stack's thicknesses, hot face outward (physics.shell)
        "lining": {
            "steel_shell": v(k["shell_t"]),
            "brick": v(k["lining_t"]),
        },
        # the thickest clinker coating that stands (physics/coating.py)
        "coating_max_t": v(k["coating_max_t"]),
        "wall": wall,
        "burning_L": L - v(k["transition_L"]),
        "volume": 0.25 * math.pi * D * D * L,
        "wall_area": math.pi * D * L,
    }


def kiln_rotax(g):
    """The kiln's mechanical parts after FLS ROTAX-2 (user, 22 Nov 2026:
    these parts are added as simple envelopes; kiln_rotax.bas builds them;
    23 Nov 2026: the kiln is 60 m, L/D 12.5, a two-base kiln's). The kiln's frame as
    kiln_wall.bas: axis z (back end 0, hood end L), y up, x across; the
    slope is not built in, the piers reach the sloped ground.

    Returns the scalars and "bodies": [{name, kind, p, V, box, rgb}], kind
      ring  p = (r0, r1, z0, z1)                     annulus about z
      box   p = (x0, x1, y0, y1, z0, z1)             axis-aligned
      rbox  p = (r0, r1, w, z0, z1, theta)           a box on the +y axis
                                                     (x +-w/2, y r0..r1), turned
                                                     theta about +z (+y towards -x)
      cyl   p = (bx, by, bz, ax, ay, az, r, length)  base centre, unit axis
    V the volume, box the exact extent (x0, y0, z0, x1, y1, z1).
    """
    k, x = g["kiln"], g["kiln_rotax"]
    kk = kiln(g)
    L = kk["L"]
    r_sh = kk["wall"]["r_shell_burning"]
    t_sh = v(k["shell_t"])
    alpha = math.atan(v(k["slope"]) / 100.0)
    axis_z0 = v(g["layout"]["kiln_axis_z"])        # axis over the ground at the back end

    w_t, t_t, gap = v(x["tyre_width"]), v(x["tyre_thickness"]), v(x["tyre_gap"])
    r_tb = r_sh + gap                                # tyre bore
    r_to = r_tb + t_t                                # tyre OD / 2
    r_band = r_sh + v(x["tyre_section_t"]) - t_sh    # the tyre section's extra plate
    L_band = v(x["tyre_section_L"])
    n_br, w_br, oh = int(v(x["bracket_n"])), v(x["bracket_w"]), v(x["bracket_overhang"])
    r_r = 0.5 * v(x["roller_over_tyre"]) * 2.0 * r_to
    w_r = w_t + v(x["roller_extra_width"])
    ang = math.radians(v(x["roller_angle"]))
    d_r = r_to + r_r                                 # tyre centre to roller centre
    x_r, y_r = d_r * math.sin(ang), -d_r * math.cos(ang)
    r_sd = 0.5 * v(x["roller_shaft_D"])
    b_s, b_L = v(x["bearing_size"]), v(x["bearing_length"])
    f_t = v(x["frame_t"])
    y_top = y_r - 0.5 * b_s                          # frame top: under the bearings
    y_pier = y_top - f_t                             # pier top
    p_hw, p_hl = v(x["pier_half_width"]), v(x["pier_half_length"])
    gb_r, gb_L = 0.5 * v(x["gearbox_D"]), v(x["gearbox_L"])
    m_s, m_L, gap_d = v(x["motor_size"]), v(x["motor_L"]), v(x["drive_gap"])
    h_r, h_t = 0.5 * v(x["htd_D"]), v(x["htd_t"])
    z_in, z_out = v(x["tyre_inlet_at"]) * L, v(x["tyre_outlet_at"]) * L

    def ground(z):                                   # the ground's y under z
        return -(axis_z0 - z * math.sin(alpha))

    bodies = []

    def ring(name, r0, r1, z0, z1, rgb):
        bodies.append({"name": name, "kind": "ring", "p": (r0, r1, z0, z1),
                       "V": math.pi * (r1 * r1 - r0 * r0) * (z1 - z0),
                       "box": (-r1, -r1, z0, r1, r1, z1), "rgb": rgb})

    def box(name, x0, x1, y0, y1, z0, z1, rgb):
        bodies.append({"name": name, "kind": "box", "p": (x0, x1, y0, y1, z0, z1),
                       "V": (x1 - x0) * (y1 - y0) * (z1 - z0),
                       "box": (x0, y0, z0, x1, y1, z1), "rgb": rgb})

    def rbox(name, r0, r1, w, z0, z1, th, rgb):
        c, s = math.cos(th), math.sin(th)
        pts = [(-s * yy + c * xx, c * yy + s * xx) for xx in (-0.5 * w, 0.5 * w) for yy in (r0, r1)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        bodies.append({"name": name, "kind": "rbox", "p": (r0, r1, w, z0, z1, th),
                       "V": w * (r1 - r0) * (z1 - z0),
                       "box": (min(xs), min(ys), z0, max(xs), max(ys), z1), "rgb": rgb})

    def cyl(name, base, axis, r, length, rgb):
        n = math.sqrt(sum(a * a for a in axis))
        a = tuple(ai / n for ai in axis)
        end = tuple(b + length * ai for b, ai in zip(base, a))
        half = tuple(r * math.sqrt(max(0.0, 1.0 - ai * ai)) for ai in a)
        lo = tuple(min(b, e) - h for b, e, h in zip(base, end, half))
        hi = tuple(max(b, e) + h for b, e, h in zip(base, end, half))
        bodies.append({"name": name, "kind": "cyl", "p": base + a + (r, length),
                       "V": math.pi * r * r * length, "box": lo + hi, "rgb": rgb})

    BLUE, STEEL, GREY, CONCRETE = (0.1, 0.16, 0.72), (0.62, 0.64, 0.66), (0.45, 0.46, 0.48), (0.78, 0.77, 0.74)
    drive_z0 = None
    for st, z in (("inlet", z_in), ("outlet", z_out)):
        ring(f"tyre_{st}", r_tb, r_to, z - 0.5 * w_t, z + 0.5 * w_t, BLUE)
        ring(f"tyre_section_{st}", r_sh, r_band, z - 0.5 * L_band, z + 0.5 * L_band, STEEL)
        for i in range(n_br):
            rbox(f"bracket_{st}_{i:02d}", r_band, r_tb, w_br, z - 0.5 * w_t - oh, z + 0.5 * w_t + oh,
                 (i + 0.5) * 2.0 * math.pi / n_br, STEEL)
        for side, sx in (("L", -1.0), ("R", 1.0)):
            xr = sx * x_r
            cyl(f"roller_{st}_{side}", (xr, y_r, z - 0.5 * w_r), (0.0, 0.0, 1.0), r_r, w_r, BLUE)
            cyl(f"shaft_{st}_{side}", (xr, y_r, z - 0.5 * w_r - b_L), (0.0, 0.0, 1.0), r_sd, w_r + 2.0 * b_L, GREY)
            for end, sz in (("back", -1.0), ("hood", 1.0)):
                za, zb = sorted((z + sz * 0.5 * w_r, z + sz * (0.5 * w_r + b_L)))
                box(f"bearing_{st}_{side}_{end}", xr - 0.5 * b_s, xr + 0.5 * b_s, y_r - 0.5 * b_s, y_r + 0.5 * b_s,
                    za, zb, GREY)
            if st == "inlet":
                # the friction drive: gearbox, then the main motor, back-end side
                zg1 = z - 0.5 * w_r - b_L - gap_d
                cyl(f"gearbox_{side}", (xr, y_r, zg1 - gb_L), (0.0, 0.0, 1.0), gb_r, gb_L, BLUE)
                zm1 = zg1 - gb_L - gap_d
                box(f"motor_{side}", xr - 0.5 * m_s, xr + 0.5 * m_s, y_r - 0.5 * m_s, y_r + 0.5 * m_s,
                    zm1 - m_L, zm1, GREY)
                drive_z0 = zm1 - m_L
        zf = 0.5 * w_r + b_L
        box(f"frame_{st}", -(x_r + 0.5 * b_s), x_r + 0.5 * b_s, y_pier, y_top, z - zf, z + zf, GREY)
        # the inlet pier also carries the drive; the outlet pier reaches
        # the hood end, under the outlet seal and the nose ring fan (images)
        za = min(z - p_hl, drive_z0 - gap_d) if st == "inlet" else z - p_hl
        zb = z + p_hl if st == "inlet" else max(z + p_hl, L)
        box(f"pier_{st}", -p_hw, p_hw, ground(z), y_pier, za, zb, CONCRETE)
    # the hydraulic thrust device: a level roller on the inlet tyre's hood-side face
    zc = z_in + 0.5 * w_t + h_r
    yh = -0.5 * (r_tb + r_to)
    cyl("htd", (0.0, yh - 0.5 * h_t, zc), (0.0, 1.0, 0.0), h_r, h_t, BLUE)
    box("htd_stand", -0.5 * h_r, 0.5 * h_r, y_top, yh - 0.5 * h_t, zc - 0.5 * h_r, zc + 0.5 * h_r, GREY)
    # seals: graphite blocks in ring housings over the shell's ends
    r_is = r_sh + v(x["inlet_seal_depth"])
    L_is = v(x["inlet_seal_L"])
    ring("inlet_seal", r_sh, r_is, -0.5 * L_is, 0.5 * L_is, BLUE)
    r_os = r_sh + v(x["outlet_seal_depth"])
    L_os = v(x["outlet_seal_L"])
    ring("outlet_seal", r_sh, r_os, L - L_os, L, BLUE)
    # the dust chutes: from the seal housing's underside down to the outlet
    # pier (the images' legs to the platform)
    c_r = 0.5 * v(x["chute_D"])
    for i, sx in ((1, -1.0), (2, 1.0)):
        xc = sx * 0.5 * r_sh
        y_c = -math.sqrt(r_os * r_os - xc * xc)
        cyl(f"outlet_chute_{i}", (xc, y_pier, L - 0.5 * L_os), (0.0, 1.0, 0.0), c_r, y_c - y_pier, BLUE)
    # cooling: the nose ring fan aimed at the outlet seal, three shell fans
    f_r, f_L = 0.5 * v(x["fan_D"]), v(x["fan_L"])
    f_c = v(x["fan_clearance"])
    w_w, d_w = v(x["walkway_width"]), v(x["walkway_depth"])
    x_w0, x_w1 = -p_hw, -p_hw + w_w
    xf = 0.5 * (x_w0 + x_w1)
    y_f = y_pier + f_r                               # a fan's base centre, its rim on the deck
    # the nose ring fan: on the outlet pier, square to the kiln (its axis in
    # the plane z = the seal housing's middle, aimed at the kiln's axis; user,
    # 22 Nov 2026), its outlet f_c off the housing, its base on the deck
    r_n = r_os + f_c + f_L                           # base centre's distance from the axis
    base_n = (-math.sqrt(r_n * r_n - y_f * y_f), y_f, L - 0.5 * L_os)
    if base_n[0] < -p_hw:
        raise ValueError(f"kiln_rotax: the nose ring fan at x {base_n[0]:.2f}, off the pier")
    d = (-base_n[0], -base_n[1], 0.0)
    def fan(name, base, axis):
        """A fan and its stand: a post under the fan's base centre, from the
        deck (the pier / walkway top) up to the tilted base face. The face is
        y = y_b - (ax (x - x_b) + az (z - z_b)) / ay; the post's top reaches
        its highest point over the post, so the post meets the face all
        over (and runs a little into the fan where the face is lower)."""
        n_ = math.sqrt(sum(q * q for q in axis))
        a_ = tuple(q / n_ for q in axis)
        if a_[1] <= 0.0:
            raise ValueError(f"kiln_rotax: {name} does not point up; no post under it")
        cyl(name, base, axis, f_r, f_L, STEEL)
        h = 0.35 * f_r                               # the post's half width: its top stays inside the fan
        y_top = base[1] + h * (abs(a_[0]) + abs(a_[2])) / a_[1]
        y_low = base[1] - f_r * math.sqrt(1.0 - a_[1] ** 2)
        if y_low <= y_pier:
            raise ValueError(f"kiln_rotax: {name} reaches below the deck")
        box(f"{name}_stand", base[0] - h, base[0] + h, y_pier, y_top, base[2] - h, base[2] + h, GREY)

    fan("nose_ring_fan", base_n, d)
    box("walkway", x_w0, x_w1, y_pier - d_w, y_pier, z_in + p_hl, z_out - p_hl, GREY)
    # shell fans: on the walkway, aimed at the axis, their outlet f_c off the
    # shell (images: tilted at the shell's side, close to it)
    r_f = r_sh + f_c + f_L                           # base centre's distance from the axis
    xb = -math.sqrt(r_f * r_f - y_f * y_f)
    if not x_w0 <= xb <= x_w1:
        raise ValueError(f"kiln_rotax: shell fans at x {xb:.2f}, off the walkway {x_w0:.2f} .. {x_w1:.2f}")
    for i in range(int(v(x["fan_n"]))):
        zf_i = z_out - v(x["fan_first_before_tyre"]) + i * v(x["fan_pitch"])
        fan(f"shell_fan_{i + 1}", (xb, y_f, zf_i), (-xb, -y_f, 0.0))
    names = [b["name"] for b in bodies]
    assert len(set(names)) == len(names), "kiln_rotax: a body name twice"
    return {
        "z_tyre_inlet": z_in, "z_tyre_outlet": z_out, "tyre_span": z_out - z_in,
        "r_tyre_bore": r_tb, "r_tyre": r_to, "D_tyre": 2.0 * r_to,
        "r_roller": r_r, "D_roller": 2.0 * r_r, "w_roller": w_r, "x_roller": x_r, "y_roller": y_r,
        "y_pier_top": y_pier, "ground_inlet": ground(z_in), "ground_outlet": ground(z_out),
        "bodies": bodies,
    }


def cooler(g):
    c = g["cooler"]
    w, h = v(c["width"]), v(c["casing_height"])
    L = v(c["grate_area"]) / w
    n, nh = int(v(c["segments"])), int(v(c["hood_segments"]))
    hood_L = nh * L / n
    seg = L / n
    # the inlet: a fixed grate falling at cis_angle from the hot end over its
    # segments, the floor flat (z = 0) after it; the roof stays at h
    cis_L = int(v(c["cis_segments"])) * seg
    cis_a = math.radians(v(c["cis_angle"]))
    cis_rise = cis_L * math.tan(cis_a)
    # the clinker bed: the FLS cooler's design depth (a model of the bed
    # the grate speed carries), parallel to the floor
    rho_b = v(c["solid_density"]) * (1.0 - v(c["bed_porosity"]))
    bed_h = v(c["fls_clinker_flow"]) / (rho_b * w * v(c["fls_grate_speed"]))
    if not 0.0 < cis_rise + bed_h < h:
        raise ValueError("cooler: the inlet grate and the bed leave no room under the roof")
    return {
        "width": w,
        "casing_height": h,
        "length": L,
        "grate_area": v(c["grate_area"]),
        "box_volume": w * L * h,
        "segments": n,
        "segment_L": seg,
        "segment_area": w * seg,
        "hood_segments": nh,
        "hood_L": hood_L,
        "hood_area": w * hood_L,
        "cis_L": cis_L, "cis_angle": cis_a, "cis_rise": cis_rise,
        "cis_area": w * cis_L / math.cos(cis_a),      # grate_air_1..: the inclined face
        "bed_h": bed_h, "bed_rho": rho_b,
        "bed_volume": w * L * bed_h,
        # the casing's gas volume (bed + freeboard) without the vent duct
        "casing_volume": w * (L * h - 0.5 * cis_L * cis_rise),
        # the walls of the old box: two sides, two ends, and the roof but for the hood's opening
        "wall_area": 2.0 * L * h + 2.0 * w * h + w * (L - hood_L),
    }


def cooler_air(g):
    """The undergrate air per segment [kg/s], hot end first: the total
    (air_rate x the clinker) in the FLS reference cooler's proportions
    (segment 1, segment 2, the rest alike; user decision, 23 Nov 2026)."""
    c, co = g["cooler"], cooler(g)
    n = co["segments"]
    w = [v(c["fls_air_seg1"]), v(c["fls_air_seg2"])] + [v(c["fls_air_seg_rest"])] * (n - 2)
    total = v(c["air_rate"]) * v(g["kiln"]["clinker_flow"])
    return {"m": [total * wi / sum(w) for wi in w], "total": total,
            "fls_rate": sum(w) / v(c["fls_clinker_flow"])}


AIR_M = 0.028965      # dry air [kg/mol]
VENT_WALL_GAP = 0.10  # [m] the vent duct's edge off the cooler's end wall: a clean roof face between (model)


def cooler_cfd(g):
    """The cooler's CFD volume (user decisions, 23 Nov 2026; cooler.bas):
    the casing on the grate, x along it from the hot end, y across, z up
    from the flat grate. Two bodies: the clinker bed (a porous cell zone,
    bed_h deep over the floor) and the freeboard over it. The floor:
    grate_air_1 the inclined inlet (cis_angle over cis_L), grate_air_2..n
    flat strips. The roof: hood_1 and hood_2 (the hood's opening, one
    segment each: the flame volume's secondary_air_in and
    tertiary_supply_in), and the vent: a round duct off the roof at the
    middle + vent_offset_segments segments (user, 23 Nov 2026), VENT_WALL_GAP
    from the side walls at the least; D from the vent air's flow at vent_T and vent_velocity,
    run vent_L_over_D x D up to its end face vent_out."""
    c, co = g["cooler"], cooler(g)
    if co["hood_segments"] != 2:
        raise ValueError("cooler_cfd: the hood's opening is hood_1 + hood_2, one segment each")
    bal = cooler_boundaries(g, _geometry=False)["balance"]
    rho = 101325.0 * AIR_M / (R_GAS * v(c["vent_T"]))
    q = bal["vent"] / rho
    A = q / v(c["vent_velocity"])
    D = math.sqrt(4.0 * A / math.pi)
    seg, w, L, H = co["segment_L"], co["width"], co["length"], co["casing_height"]
    gap = VENT_WALL_GAP
    x_v = 0.5 * L + v(c["vent_offset_segments"]) * seg
    if D > w - 2.0 * gap or x_v - 0.5 * D < co["hood_L"] + gap or x_v + 0.5 * D > L - gap:
        raise ValueError(f"cooler_cfd: the vent duct (D {D:.2f} m at x {x_v:.2f} m) does not fit on the roof")
    L_v = v(c["vent_L_over_D"]) * D
    V_duct = A * L_v
    # the roof flat at H: hood_1 / hood_2 are its first two segments, split
    # off as faces of their own, and lie on the flame volume's flat hood
    # floor (its secondary_air_in / tertiary_supply_in), so the two volumes
    # meet face to face (user, 23 Nov 2026: one gas path, no gap or overlap;
    # the earlier stubs and the roof's steps under them taken out)
    # the clinker outlet: past the grate's end the HRB deck (cooler: hrb_*,
    # in line with the grate, z = 0) under the freeboard carried on over it;
    # the bed ends at x = L in clinker_out (user, 23 Nov 2026)
    L_h = v(c["hrb_rollers"]) * v(c["hrb_pitch"])
    Lt = L + L_h
    fb = co["casing_volume"] - co["bed_volume"] + V_duct + w * L_h * H
    hb, zc, nh = co["bed_h"], co["cis_rise"], co["hood_segments"]
    side = Lt * H - 0.5 * co["cis_L"] * zc                   # one side wall of the freeboard + bed
    walls = {
        "bed": 2.0 * L * hb + w * hb,                      # its sides and its back end
        "freeboard": (2.0 * (side - L * hb) + w * (H - zc - hb) + w * H
                      + w * (Lt - nh * seg) - A + math.pi * D * L_v),
    }
    return {
        "vent_D": D, "vent_A": A, "vent_q": q, "vent_rho": rho, "vent_x": x_v, "vent_L": L_v,
        "vent_z_out": H + L_v, "hood_z": (H, H), "hrb_L": L_h, "length_total": Lt,
        "bed_volume": co["bed_volume"], "freeboard_volume": fb,
        "volume": co["bed_volume"] + fb,
        "walls": walls,
        "faces": {
            **{f"grate_air_{i + 1}": (co["cis_area"] if i < int(v(c["cis_segments"])) else w * seg)
               for i in range(co["segments"])},
            "hood_1": w * seg, "hood_2": w * seg,
            "vent_out": A,
            # the bed top: the shared face of the two bodies (an interior in the CFD)
            "bed_top": co["cis_area"] + w * (L - co["cis_L"]),
            # the bed's end at the grate's end: the clinker leaves the porous zone
            "clinker_out": w * hb,
            # the HRB deck's top past the grate's end (the rollers, the clinker on them)
            "hrb_deck": w * L_h,
        },
    }


def ergun(eps, d):
    """Fluent's porous-zone coefficients for a packed bed of spheres d
    across at porosity eps (Ergun): viscous 1/alpha [1/m2], inertial C2 [1/m]."""
    return 150.0 * (1.0 - eps) ** 2 / (eps ** 3 * d ** 2), 3.5 * (1.0 - eps) / (eps ** 3 * d)


def cooler_boundaries(g, _geometry=True):
    """The cooler volume's boundary values, one per cooler_cfd() face (CFD
    set-up input). The undergrate air from cooler_air(); the two hood
    outlets take what the flame volume's cooler inlets take from the
    cooler (kiln_flame_boundaries(); one-way through the hood plane, user
    decision 23 Nov 2026): hood_1 the secondary air (the seal's leak joins
    it in the hood, not here), hood_2 the tertiary air; the vent carries
    the rest (a pressure outlet). The bed: a porous zone, Ergun from the
    nodule size, the clinker moving through it at the grate speed.

    Same form as kiln_flame_boundaries()."""
    c, co = g["cooler"], cooler(g)
    air = cooler_air(g)
    split = kiln_air_split(g)
    ta = calciner_boundaries(g)["tertiary_air_inlet"]
    T0 = v(g["kiln_burner"]["primary_air_T"])
    m_h1, m_h2 = split["secondary"], ta["flow"]
    m_vent = air["total"] - m_h1 - m_h2
    if m_vent <= 0.0:
        raise ValueError("cooler_boundaries: the hood takes all the cooling air; no vent air left")
    eps, d = v(c["bed_porosity"]), v(c["particle_d"])
    visc, inert = ergun(eps, d)
    m_cl = v(g["kiln"]["clinker_flow"])
    bc = {f"grate_air_{i + 1}": {"kind": "mass_flow_inlet", "m": m, "T": T0, "gas": "air", "particles": None,
                                 "note": "undergrate air, FLS segment share" + (" (the inclined inlet)" if i == 0 else "")}
          for i, m in enumerate(air["m"])}
    bc.update({
        "hood_1": {"kind": "mass_flow_outlet", "m": m_h1, "T": None, "gas": None, "particles": None,
                   "note": "to the kiln: the secondary air (kiln_flame secondary_air_in less the seal's leak)"},
        "hood_2": {"kind": "mass_flow_outlet", "m": m_h2, "T": None, "gas": None, "particles": None,
                   "note": "to the tertiary air duct (kiln_flame tertiary_supply_in)"},
        "vent_out": {"kind": "pressure_outlet", "m": None, "T": None, "gas": None, "particles": None,
                     "note": "0 Pa gauge (reference); the vent air, the rest"},
        "bed_top": {"kind": "interior", "m": None, "T": None, "gas": None, "particles": None,
                    "note": "the bed's top: shared face of the bed and the freeboard"},
        "clinker_out": {"kind": "interior", "m": None, "T": None, "gas": None, "particles": None,
                        "note": "the bed's end at the grate's end (shared with the freeboard): the clinker "
                                "leaves the porous zone here (its enthalpy out, model); target 65 K over "
                                "ambient (CII manual, IKN)"},
        "hrb_deck": {"kind": "wall", "m": None, "T": None, "gas": None, "particles": None,
                     "note": "the roller breaker's deck past the grate's end; the chute under it is "
                             "closed by the clinker column (no false air, model)"},
    })
    bed = {"porosity": eps, "particle_d": d, "viscous_resistance": visc, "inertial_resistance": inert,
           "solid_density": v(c["solid_density"]), "clinker_flow": m_cl,
           "clinker_velocity": m_cl / (co["bed_rho"] * co["width"] * co["bed_h"]), "depth": co["bed_h"]}
    out = {"bc": bc, "bed": bed,
           "balance": {"in": air["total"], "hood_1": m_h1, "hood_2": m_h2, "vent": m_vent},
           "air": air}
    if _geometry:
        names = set(cooler_cfd(g)["faces"])
        if set(bc) != names:
            raise ValueError(f"cooler_boundaries: faces {sorted(names ^ set(bc))} without a value")
    return out


# ======================================================================
# The preheater ID fan: the duty point and the size that follows
# ======================================================================
R_GAS = 8.314462618


def id_fan(g):
    """One string's ID fan from its duty (the twin's exhaust, a model
    value): gas density and volume flow at the fan's inlet, the shaft
    and motor power, and the size by the fan laws: the tip speed from
    the pressure coefficient psi = 2 dp / (rho u^2), the impeller from
    the tip speed and the speed, the inlet from the inlet velocity."""

    f = g["id_fan"]
    m, T = v(f["exhaust_flow_per_string"]), v(f["exhaust_T"])
    M = v(f["exhaust_molar_mass"]) * 1e-3
    p_in = 101325.0 - v(f["inlet_underpressure"])
    dp, eta = v(f["total_pressure"]), v(f["efficiency"])
    n = v(f["speed"]) / 60.0
    rho = p_in * M / (R_GAS * T)
    q = m / rho
    u = math.sqrt(2.0 * dp / (rho * v(f["pressure_coefficient"])))
    p_shaft = q * dp / eta
    d2 = u / (math.pi * n)
    d1 = v(f["eye_ratio"]) * d2
    out = {
        "per_string": int(v(f["per_string"])),
        "rho": rho,
        "q": q,
        "q_h": q * 3600.0,
        "q_total_h": q * 3600.0 * v(g["plant"]["strings"]),
        "dp": dp,
        "p_shaft": p_shaft,
        "p_motor": p_shaft * v(f["motor_margin"]),
        "u_tip": u,
        "D_impeller": d2,
        "D_inlet": d1,
    }
    out.update(_id_fan_flow_path(f, q, dp, rho, n, d1, d2, u))
    return out


def _id_fan_flow_path(f, q, dp, rho, n, d1, d2, u2):
    """The fan's flow path from its duty and the impeller's diameters.

    Impeller (single-arc plate blades, a flat back plate, a straight
    conical shroud): the eye's axial velocity c0 = 4Q / (pi D1^2) is kept
    into the blade row (c_m1 = c0, so b1 = Q / (pi D1 c0)); the blade
    inlet angle is the flow angle under the blades' blockage plus the
    incidence; z = k sin(beta2) / (1 - D1/D2). The outlet: Euler with
    Wiesner's slip, dp = eta_h rho u2 cu2, cu2 = u2 (sigma - cm2 / (u2
    tan beta2)), gives cm2, and continuity b2 = Q / (pi D2 cm2 tau2).
    Leakage and the disc cavities are not in the flow path.

    Volute: constant width B round the impeller, a free vortex from the
    impeller's rim (c_u r = cu2 r2 = K, angular momentum kept). The
    flow through the section at angle theta from the tongue is
    Q theta / (2 pi) = B K ln(r / r3), so the outer wall is the log
    spiral r = r3 exp(k theta), k = Q / (2 pi B K); the discharge is the
    section at theta = 2 pi, height r_end - r3. Angles are from the
    tangent; lengths in m."""

    z_coef, t = v(f["blade_number_coeff"]), v(f["blade_thickness"])
    b2_ang = math.radians(v(f["blade_outlet_angle"]))
    r1, r2 = 0.5 * d1, 0.5 * d2
    # --- blade count (from the blade angle and the diameter ratio)
    z = round(z_coef * math.sin(b2_ang) / (1.0 - d1 / d2))
    # --- inlet: the eye's velocity carried into the row
    c0 = q / (math.pi * r1 ** 2)
    b1 = q / (math.pi * d1 * c0)
    u1 = math.pi * d1 * n
    # blockage at the inlet depends on beta1 itself: fixed point
    beta1_flow = math.atan(c0 / u1)
    for _ in range(50):
        beta1 = beta1_flow + math.radians(v(f["incidence"]))
        tau1 = 1.0 - z * t / (math.pi * d1 * math.sin(beta1))
        beta1_flow = math.atan(c0 / (tau1 * u1))
    beta1 = beta1_flow + math.radians(v(f["incidence"]))
    tau1 = 1.0 - z * t / (math.pi * d1 * math.sin(beta1))
    # --- outlet: Euler with Wiesner's slip, then continuity
    slip = 1.0 - math.sqrt(math.sin(b2_ang)) / z ** 0.7
    slip_limit = math.exp(-8.16 * math.sin(b2_ang) / z)          # Wiesner's D1/D2 limit
    cu2 = dp / (v(f["hydraulic_efficiency"]) * rho * u2)
    cm2 = (slip * u2 - cu2) * math.tan(b2_ang)
    tau2 = 1.0 - z * t / (math.pi * d2 * math.sin(b2_ang))
    b2 = q / (math.pi * d2 * cm2 * tau2)
    # --- single circular arc from (r1, beta1) to (r2, beta2), angles from the tangent
    rb = (r2 ** 2 - r1 ** 2) / (2.0 * (r2 * math.cos(b2_ang) - r1 * math.cos(beta1)))
    rc = math.sqrt(rb ** 2 + r2 ** 2 - 2.0 * rb * r2 * math.cos(b2_ang))
    # blade centreline: the point at radius r sits phi(r) from the arc
    # centre's ray, on the side where theta falls as r grows (backward
    # against the rotation, which runs +theta: from +x towards +z)
    def phi(r):
        return math.acos((rc ** 2 + r ** 2 - rb ** 2) / (2.0 * rc * r))
    sense = -1.0 if phi(r2) > phi(r1) else 1.0
    # --- volute: a log spiral (constant angle alpha) from the tongue's
    # circle, constant width B round the impeller. Its growth is set by
    # the outlet: the discharge's area B h_stub carries Q at the outlet
    # velocity, h_stub = (r_end - r3) cos(alpha) - 2 rho_t, r_end = r3
    # exp(2 pi k), alpha = atan(k). The casing decelerates the gas from
    # the impeller's cu2 (a free vortex would keep cu r and, at this B,
    # leave far faster).
    big_b = v(f["volute_width_ratio"]) * b2
    gap = v(f["tongue_gap_ratio"]) * d2
    rho_t = v(f["tongue_radius_ratio"]) * d2
    r3 = r2 + gap
    k_vortex = cu2 * r2
    c_out = v(f["volute_outlet_velocity"])
    h_want = q / (big_b * c_out)

    def h_of(k):
        return r3 * (math.exp(2.0 * math.pi * k) - 1.0) * math.cos(math.atan(k)) - 2.0 * rho_t
    lo, hi = 1e-4, 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if h_of(mid) < h_want:
            lo = mid
        else:
            hi = mid
    k_spiral = 0.5 * (lo + hi)
    alpha = math.atan(k_spiral)
    r_end = r3 * math.exp(2.0 * math.pi * k_spiral)
    h_out = r_end - r3
    r_mrf = r2 + v(f["mrf_gap_fraction"]) * gap
    # Placed in the x-z plane (axis y), the impeller turning +theta (from +x
    # towards +z): the discharge leaves at gamma above the horizontal on
    # the -x side, d = (-cos gamma, sin gamma), the spiral's tangent at its
    # start ray psi0 = 90 deg + alpha - gamma. The tongue's nose is a
    # circle of radius rho_t tangent to the spiral's start P0 from outside
    # (centre rho_t along the outward normal n = (sin gamma, cos gamma));
    # the discharge's lower wall leaves the nose's far side T, its outer
    # wall the spiral's end, both along d, to the outlet face normal to d.
    gamma = math.radians(v(f["discharge_angle"]))
    dx, dz = -math.cos(gamma), math.sin(gamma)
    nx, nz = math.sin(gamma), math.cos(gamma)
    psi0 = 0.5 * math.pi + alpha - gamma

    def spiral(th):
        r = r3 * math.exp(k_spiral * th)
        return (r * math.cos(psi0 + th), r * math.sin(psi0 + th))
    p0, pend = spiral(0.0), spiral(2.0 * math.pi)
    tpt = (p0[0] + 2.0 * rho_t * nx, p0[1] + 2.0 * rho_t * nz)
    h_stub = (pend[0] - tpt[0]) * nx + (pend[1] - tpt[1]) * nz      # = h_out cos(alpha) - 2 rho_t
    l_stub = v(f["outlet_stub_ratio"]) * h_stub
    s_exit = pend[0] * dx + pend[1] * dz + l_stub
    e_top = (pend[0] + l_stub * dx, pend[1] + l_stub * dz)
    s_t = s_exit - (tpt[0] * dx + tpt[1] * dz)
    e_low = (tpt[0] + s_t * dx, tpt[1] + s_t * dz)
    a_out = big_b * h_stub
    # the outline's area by the shoelace sum, the spiral finely sampled
    pts = [spiral(2.0 * math.pi * i / 20000) for i in range(20001)]
    pts += [e_top, e_low, tpt]
    cx, cz = p0[0] + rho_t * nx, p0[1] + rho_t * nz
    a0 = 0.5 * math.pi - gamma
    pts += [(cx + rho_t * math.cos(a), cz + rho_t * math.sin(a))
            for a in (a0 - math.pi * i / 2000 for i in range(1, 2000))]
    area = 0.5 * abs(sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts))))
    x_min = min(p[0] for p in pts)
    x_max = max(p[0] for p in pts)
    z_min = min(p[1] for p in pts)
    z_max = max(p[1] for p in pts)
    nose_clear = math.hypot(cx, cz) - rho_t - r_mrf
    # --- inlet cone (from the eye through the volute's front plate) and box
    # on the plate's outside (axis y; the box's inlet face looks along +x)
    d_cone = v(f["cone_inlet_ratio"]) * d1
    y_box = big_b + v(f["side_plate_gap"])
    l_cone = y_box - b1
    a_eye = math.pi * r1 ** 2
    a_box = v(f["inlet_box_area_ratio"]) * a_eye
    h_box = v(f["inlet_box_height_ratio"]) * d_cone
    depth_box = a_box / h_box
    reach_box = 0.5 * d_cone + v(f["inlet_box_reach_ratio"]) * d_cone
    # --- volumes (the macro checks its solids against these)
    # rotor zone: eye cylinder, the shroud's cone r1..r2 (b1 -> b2), the rim ring
    v_frustum = math.pi * (r2 - r1) * (r1 * (2 * b1 + b2) + r2 * (b1 + 2 * b2)) / 3.0
    v_rotor = math.pi * r1 ** 2 * b1 + v_frustum + math.pi * (r_mrf ** 2 - r2 ** 2) * b2
    # the blades, cut hub to shroud: z t times the height along the centreline
    # (from r1 + e to r2 - e: the straight caps then stay off the eye's and
    # the tip's circles, which keep whole edges)
    e = v(f["blade_edge_clearance"])
    ra0, rb0 = r1 + e, r2 - e
    nb = 4000
    v_blade = 0.0
    for i in range(nb):
        ra, rb_ = ra0 + (rb0 - ra0) * i / nb, ra0 + (rb0 - ra0) * (i + 1) / nb
        ds = math.hypot(rb_ - ra, 0.5 * (ra + rb_) * sense * (phi(rb_) - phi(ra)))
        rm = 0.5 * (ra + rb_)
        v_blade += t * (b1 + (b2 - b1) * (rm - r1) / (r2 - r1)) * ds
    v_blades = z * v_blade
    v_volute = big_b * (area - math.pi * r_mrf ** 2)
    v_cone = math.pi * l_cone * (r1 ** 2 + r1 * 0.5 * d_cone + (0.5 * d_cone) ** 2) / 3.0
    v_box = h_box * depth_box * (0.5 * h_box + reach_box)
    return {
        "z": z,
        "c0": c0,
        "b1": b1,
        "u1": u1,
        "beta1": math.degrees(beta1),
        "beta1_flow": math.degrees(beta1_flow),
        "tau1": tau1,
        "beta2": math.degrees(b2_ang),
        "slip": slip,
        "slip_limit": slip_limit,
        "cu2": cu2,
        "cm2": cm2,
        "tau2": tau2,
        "b2": b2,
        "blade_t": t,
        "blade_r_in": ra0,
        "blade_r_out": rb0,
        "blade_arc_R": rb,
        "blade_arc_centre_r": rc,
        "blade_sense": sense,
        "blade_theta_span": math.degrees(abs(phi(r2) - phi(r1))),
        "phi": 4.0 * q / (math.pi ** 2 * d2 ** 3 * n),
        "psi": 2.0 * dp / (rho * u2 ** 2),
        "B": big_b,
        "tongue_gap": gap,
        "tongue_radius": rho_t,
        "r3": r3,
        "K": k_vortex,
        "c_out": c_out,
        "k_spiral": k_spiral,
        "spiral_angle": math.degrees(alpha),
        "psi0": math.degrees(psi0),
        "r_end": r_end,
        "h_out": h_out,
        "u_section": q / (big_b * h_out),
        "h_stub": h_stub,
        "a_out": a_out,
        "u_out": q / a_out,
        "l_stub": l_stub,
        "discharge_dir": (dx, dz),
        "s_exit": s_exit,
        "e_top": e_top,
        "e_low": e_low,
        "p0": p0,
        "pend": pend,
        "nose_top": tpt,
        "nose_clearance": nose_clear,
        "volute_box": (x_min, z_min, x_max, z_max),
        "r_mrf": r_mrf,
        "D_cone": d_cone,
        "L_cone": l_cone,
        "y_box": y_box,
        "a_eye": a_eye,
        "a_box": a_box,
        "u_box": q / a_box,
        "H_box": h_box,
        "depth_box": depth_box,
        "reach_box": reach_box,
        "volute_area": area,
        "V_rotor": v_rotor,
        "V_blades": v_blades,
        "V_rotor_bladed": v_rotor - v_blades,
        "V_volute": v_volute,
        "V_cone": v_cone,
        "V_box": v_box,
    }


# ======================================================================
# The kiln burner (JETFLEX 2.0): duty, primary air, its channels' flow
# volume (kiln_burner.bas builds it)
# ======================================================================
P_ATM = 101325.0           # Pa, the kiln hood (the jets leave into it)
M_AIR = 0.028965           # kg/mol
GAMMA_AIR = 1.4


def nozzle(dp, T0):
    """Isentropic air jet from p_atm + dp, T0 down to p_atm: (u, rho, T)
    at the exit (subsonic: dp under the critical 0.89 bar)."""
    p0 = P_ATM + dp
    if p0 / P_ATM >= ((GAMMA_AIR + 1.0) / 2.0) ** (GAMMA_AIR / (GAMMA_AIR - 1.0)):
        raise ValueError(f"nozzle: {dp} Pa over ambient is choked; the formula is subsonic")
    cp = GAMMA_AIR / (GAMMA_AIR - 1.0) * R_GAS / M_AIR
    T = T0 * (P_ATM / p0) ** ((GAMMA_AIR - 1.0) / GAMMA_AIR)
    u = math.sqrt(2.0 * cp * (T0 - T))
    return u, P_ATM * M_AIR / (R_GAS * T), T


def kiln_burner(g):
    """The JETFLEX 2.0 burner (kiln/kiln_burner.md; user, 22 Nov 2026: a
    flow geometry a CFD can take).

    Duty: the twin's kiln fuel times its LHV. Primary air: the twin's share
    of the kiln air is the axial + swirl air (user); the coal's conveying
    air comes on top, the fuel over a literature solids loading.

    The tip's layout is the brochure's (Fuller JETFLEX 2.0, p. 5, fixed
    nozzles): a straight solid fuel pipe a little above the centre, a ring
    of swirl air holes round it, a ring of rectangular axial air slots
    outside -- their counts, sizes and radii as ratios of the tip's outer
    D (image ratios). The jets leave at the JETFLEX manual's channel
    pressures (isentropic, ambient exit). The open areas' ratio, at those
    velocities, splits the air between axial and swirl; the slots' area
    then gives the scale (the tip's D), and with it the coal pipe -- whose
    velocity is a check against the literature, not an input. The
    momentum (sum of m u) follows and must sit in FLSmidth's 7-11 N/MW.

    The flow volume, frame: the burner's axis z, the tip plane z = 0, the
    flow towards +z (into the kiln), y up, x as seen from the kiln to the
    right. Three bodies, each a channel: coal (the pipe), axial (an annular
    plenum behind the front plate + the slots through it), swirl (a
    plenum + holes inclined swirl_angle towards +theta: the swirl turns
    anticlockwise seen from the kiln; sense not published, model).
    "bodies": [{name, group, kind, p, V, box, rgb}] as kiln_rotax(), kinds
      cyl   p = (bx, by, bz, ax, ay, az, r, length)
      ring  p = (r0, r1, z0, z1)
      slot  p = (cx, cy, z0, z1, l, w, alpha)  a box l x w x (z1 - z0), its
                long side alpha from +x about +z, centred on (cx, cy)
      hole  p = (px, py, pz, e1(3), e2(3), d(3), a, H, z0, z1)  a square
                prism a x a along d through P, H long, cut to z0 .. z1
    "groups": {name: {V, box, n_out, a_out, a_in}} the bodies once joined.
    """
    b = g["kiln_burner"]
    q_th = v(b["fuel_flow"]) * v(b["fuel_LHV"])                 # MW
    m_pa = v(b["kiln_air_flow"]) * v(b["primary_air_fraction"])
    T0 = v(b["primary_air_T"])
    u_ax, rho_ax, T_ax = nozzle(v(b["axial_pressure"]), T0)
    u_sw, rho_sw, T_sw = nozzle(v(b["swirl_pressure"]), T0)
    th = math.radians(v(b["swirl_angle"]))

    # open areas over D_tip^2 (image), the swirl holes' flow area normal to them
    n_ax, n_sw = int(v(b["n_axial"])), int(v(b["n_swirl"]))
    a_ax_img = n_ax * v(b["axial_slot_area_over_D2"])
    a_sw_face_img = n_sw * v(b["swirl_hole_area_over_D2"])
    a_sw_img = a_sw_face_img * math.cos(th)
    # split: m_ax / m_sw = (rho u A)_ax / (rho u A)_sw
    ratio = (rho_ax * u_ax * a_ax_img) / (rho_sw * u_sw * a_sw_img)
    m_ax = m_pa * ratio / (1.0 + ratio)
    m_sw = m_pa - m_ax
    A_ax = m_ax / (rho_ax * u_ax)
    A_sw = m_sw / (rho_sw * u_sw)                                # normal to the holes
    D_tip = math.sqrt(A_ax / a_ax_img)
    force = m_ax * u_ax + m_sw * u_sw
    force_axial = m_ax * u_ax + m_sw * u_sw * math.cos(th)

    # coal pipe: from the scale; its conveying air from the loading
    m_tr = v(b["fuel_flow"]) / v(b["transport_loading"])
    rho_tr = P_ATM * M_AIR / (R_GAS * T0)
    D_c = v(b["coal_pipe_D_over_D"]) * D_tip
    A_c = 0.25 * math.pi * D_c * D_c
    u_c = m_tr / (rho_tr * A_c)
    y_c = v(b["coal_pipe_offset_over_D"]) * D_tip

    # the openings
    A_slot = A_ax / n_ax
    asp = v(b["axial_slot_aspect"])
    w_s = math.sqrt(A_slot / asp)
    l_s = asp * w_s
    r_s = v(b["axial_ring_r_over_D"]) * D_tip
    tilt = math.radians(v(b["axial_slot_tilt"]))
    a_h = math.sqrt(A_sw / n_sw)                                 # hole side, normal to its axis
    r_h = v(b["swirl_ring_r_over_D"]) * D_tip

    t_pl = v(b["plate_t"])
    L_pl = v(b["plenum_L"])
    L_c = v(b["coal_pipe_L_over_D"]) * D_c
    clr = v(b["plenum_clearance"])
    dz = 0.01                                    # the openings reach this far into their plenum
    z_pl0, z_pl1 = -t_pl - L_pl, -t_pl

    bodies = []

    def add(name, group, kind, p, V, pts, rgb):
        xs, ys, zs = zip(*pts)
        bodies.append({"name": name, "group": group, "kind": kind, "p": tuple(p), "V": V,
                       "box": (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)), "rgb": rgb})

    def ring_pts(r0, r1, z0, z1):
        return [(-r1, -r1, z0), (r1, r1, z1)]

    C_COAL, C_AX, C_SW = (0.35, 0.25, 0.15), (0.1, 0.3, 0.8), (0.1, 0.6, 0.3)
    add("coal", "coal", "cyl", (0.0, y_c, -L_c, 0.0, 0.0, 1.0, 0.5 * D_c, L_c), A_c * L_c,
        [(-0.5 * D_c, y_c - 0.5 * D_c, -L_c), (0.5 * D_c, y_c + 0.5 * D_c, 0.0)], C_COAL)

    # axial slots: centres on the ring, the long side tilt off the tangent
    # (brochure: about 13 deg, turned the same way round the ring)
    slot_r = []
    for k in range(n_ax):
        psi = 2.0 * math.pi * k / n_ax + math.pi / 2.0          # one slot on top
        cx, cy = r_s * math.cos(psi), r_s * math.sin(psi)
        alpha = psi + math.pi / 2.0 - tilt
        ca, sa = math.cos(alpha), math.sin(alpha)
        corners = [(cx + ca * u - sa * w, cy + sa * u + ca * w)
                   for u in (-0.5 * l_s, 0.5 * l_s) for w in (-0.5 * w_s, 0.5 * w_s)]
        slot_r += [math.hypot(x, y) for x, y in corners]
        add(f"axial_slot_{k:02d}", "axial", "slot", (cx, cy, z_pl1 - dz, 0.0, l_s, w_s, alpha),
            l_s * w_s * (dz + t_pl), [(x, y, z) for x, y in corners for z in (z_pl1 - dz, 0.0)], C_AX)
    ax_r0, ax_r1 = min(slot_r) - clr, max(slot_r) + clr

    # swirl holes: square, inclined th towards +theta; cut by the planes
    hole_r = []
    for k in range(n_sw):
        psi = 2.0 * math.pi * (k + 0.5) / n_sw + math.pi / 2.0
        er = (math.cos(psi), math.sin(psi), 0.0)
        et = (-math.sin(psi), math.cos(psi), 0.0)
        d = (math.sin(th) * et[0], math.sin(th) * et[1], math.cos(th))
        e2 = (math.cos(th) * et[0], math.cos(th) * et[1], -math.sin(th))
        P = (r_h * er[0], r_h * er[1], 0.0)
        def corners(zc):
            # P + s1 a er + s2 a e2 + s d on the plane z = zc
            out = []
            for s1 in (-0.5, 0.5):
                for s2 in (-0.5, 0.5):
                    s = (zc - s2 * a_h * e2[2]) / d[2]
                    out.append(tuple(P[i] + s1 * a_h * er[i] + s2 * a_h * e2[i] + s * d[i] for i in range(3)))
            return out
        pts = corners(z_pl1 - dz) + corners(0.0)
        # the edges are chords: they dip inwards between their ends
        for j in range(11):
            hole_r += [math.hypot(p[0], p[1]) for p in corners(z_pl1 - dz + (dz + t_pl) * j / 10.0)]
        H = 2.0 * (t_pl + dz + a_h) / math.cos(th)
        add(f"swirl_hole_{k:02d}", "swirl", "hole", P + er + e2 + d + (a_h, H, z_pl1 - dz, 0.0),
            a_h * a_h / math.cos(th) * (dz + t_pl), pts, C_SW)
    sw_r0, sw_r1 = min(hole_r) - clr, max(hole_r) + clr

    for name, r0, r1, rgb in (("axial", ax_r0, ax_r1, C_AX), ("swirl", sw_r0, sw_r1, C_SW)):
        add(f"{name}_plenum", name, "ring", (r0, r1, z_pl0, z_pl1),
            math.pi * (r1 * r1 - r0 * r0) * L_pl, ring_pts(r0, r1, z_pl0, z_pl1), rgb)

    # the channels must not meet: coal pipe | swirl plenum | axial plenum
    r_coal_max = abs(y_c) + 0.5 * D_c
    walls = {"coal pipe to swirl plenum": sw_r0 - r_coal_max, "swirl to axial plenum": ax_r0 - sw_r1}
    for what, gap in walls.items():
        if gap < v(b["wall_min"]):
            raise ValueError(f"kiln_burner: {what} wall {gap * 1e3:.1f} mm, under {v(b['wall_min']) * 1e3:.0f} mm")
    if ax_r1 > 0.5 * D_tip:
        raise ValueError("kiln_burner: the axial plenum runs past the tip's outer D")

    groups = {}
    for grp, a_out, a_in, n_out in (
            ("coal", A_c, A_c, 1),
            ("axial", n_ax * l_s * w_s, math.pi * (ax_r1 ** 2 - ax_r0 ** 2), n_ax),
            ("swirl", n_sw * a_h * a_h / math.cos(th), math.pi * (sw_r1 ** 2 - sw_r0 ** 2), n_sw)):
        mine = [q for q in bodies if q["group"] == grp]
        bx = [q["box"] for q in mine]
        if grp == "coal":
            V = A_c * L_c
        else:   # plenum + each opening above it (the dz inside it counted once)
            V = sum(q["V"] for q in mine if q["kind"] == "ring") + a_out * t_pl
        groups[grp] = {"V": V, "n_out": n_out, "a_out": a_out, "a_in": a_in,
                       "box": tuple(min(q[i] for q in bx) for i in range(3)) + tuple(max(q[i] for q in bx) for i in range(3, 6))}

    return {
        "thermal_MW": q_th,
        "m_pa": m_pa,
        "m_axial": m_ax,
        "m_swirl": m_sw,
        "swirl_share": m_sw / m_pa,
        "m_transport": m_tr,
        "m_primary_total": m_pa + m_tr,
        "primary_total_share": (m_pa + m_tr) / v(b["kiln_air_flow"]),
        "u_axial": u_ax, "rho_axial": rho_ax, "T_axial": T_ax,
        "u_swirl": u_sw, "rho_swirl": rho_sw, "T_swirl": T_sw,
        "A_axial": A_ax, "A_swirl": A_sw, "A_swirl_face": n_sw * a_h * a_h / math.cos(th),
        "momentum_N": force,
        "momentum_per_MW": force / q_th,
        "momentum_axial_N": force_axial,
        "D_tip": D_tip,
        "D_coal": D_c, "y_coal": y_c, "A_coal": A_c, "u_coal": u_c, "rho_transport": rho_tr, "L_coal": L_c,
        "slot_l": l_s, "slot_w": w_s, "r_slots": r_s, "slot_tilt": tilt,
        "hole_a": a_h, "r_holes": r_h, "swirl_angle": th,
        "plate_t": t_pl, "plenum_L": L_pl,
        "axial_plenum": (ax_r0, ax_r1), "swirl_plenum": (sw_r0, sw_r1),
        "walls": walls,
        "bodies": bodies,
        "groups": groups,
    }



def kiln_burner_body(g):
    """The whole JETFLEX 2.0 burner as simple envelopes (user, 22 Nov 2026:
    a solid and a sheet of all of it; 23 Nov: the back end as the brochure
    cover's close-up; not a CFD input; kiln_burner_body.bas builds it).
    Frame as kiln_burner(): the tip plane z = 0, the burner back along -z,
    y up, x to the right seen from the kiln. Every length a ratio of the
    tip's outer D (brochure side view; the cover's details schematic)
    times kiln_burner()'s D_tip; the steel burner pipe's bore is the
    channels' axial plenum (the channel solid fits inside it).

    "bodies": [{name, group, kind, p, V, box, rgb}]; the macro joins a
    group's bodies into one body named after the group. Kinds:
      ring  p = (r0, r1, z0, z1)
      box   p = (x0, x1, y0, y1, z0, z1)
      cyl   p = (bx, by, bz, ax, ay, az, r, length)
      fbox  p = (cx, cy, cz, e1(3), e2(3), e3(3), a, b, c)  a box a x b x c
            along e1, e2, e3 centred on (cx, cy, cz)
      tube  p = cyl's + (r_in,)  a pipe, open at both ends
      tor   p = (C(3), u(3), w(3), R, r, r_in, angle)  a smooth pipe bend:
            the bore's centreline round C at R from C + R u, heading w
    A body named cut_* reaches past the rest of its group until the voids
    trim it (the group's extent leaves it out). A body named void_* is cut
    from its group once the group's other parts are joined: the bores through walls, so the pipes, the head and the
    expansion joint are open inside for the flow (user, 23 Nov 2026).
    "groups": {group: {box, V}} V the joined volume where the parts do not
    overlap and nothing is cut, None otherwise (the box: the parts' joint
    one, the cuts left out).
    """
    b = g["kiln_burner"]
    ch = kiln_burner(g)
    D = ch["D_tip"]

    def q(key):
        return v(b[f"body_{key}"]) * D

    r_in = ch["axial_plenum"][1]
    r_p = r_in + v(b["body_pipe_t"])
    R_tip, R_c = 0.5 * D, 0.5 * q("castable_D")
    if not r_p < R_c < R_tip:
        raise ValueError("kiln_burner_body: the steel pipe does not fit inside the castable")
    z_ring = -q("tip_ring_L")
    z_cast = -q("castable_L")
    z_pipe = z_cast - q("collar_L")
    z_fl = z_pipe - q("flange_L")
    z_head = z_fl - q("head_L")
    z_bel = z_head - q("bellows_L")
    z_coal = z_bel - q("coal_L")
    r_head = 0.5 * q("head_D")
    y_c = ch["y_coal"]
    t = q("plate_t")

    pt = v(b["body_pipe_t"])                  # the pipes' and the head's walls
    eps = 0.01                                # a cut's overshoot past the face it opens
    STEEL, CAST, PIPE = (0.45, 0.46, 0.48), (0.72, 0.66, 0.56), (0.55, 0.56, 0.58)
    bodies = []
    overlapping = set()
    hollow = set()

    def add(name, group, kind, p, V, pts, rgb):
        xs, ys, zs = zip(*pts)
        bodies.append({"name": name, "group": group or name, "kind": kind, "p": tuple(p), "V": V,
                       "box": (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)), "rgb": rgb})

    def ring(name, r0, r1, z0, z1, rgb, group=None):
        add(name, group, "ring", (r0, r1, z0, z1), math.pi * (r1 * r1 - r0 * r0) * (z1 - z0),
            [(-r1, -r1, z0), (r1, r1, z1)], rgb)

    def box(name, x0, x1, y0, y1, z0, z1, rgb, group=None):
        add(name, group, "box", (x0, x1, y0, y1, z0, z1), (x1 - x0) * (y1 - y0) * (z1 - z0),
            [(x0, y0, z0), (x1, y1, z1)], rgb)

    def cyl(name, base, axis, r, L, rgb, group=None):
        n = math.sqrt(sum(a * a for a in axis))
        ax = tuple(a / n for a in axis)
        # the extent of a cylinder: its ends' discs, r sqrt(1 - a_i^2) across each axis
        ext = [r * math.sqrt(max(0.0, 1.0 - a * a)) for a in ax]
        top = tuple(base[i] + L * ax[i] for i in range(3))
        pts = [tuple(c[i] + s * ext[i] for i in range(3)) for c in (base, top) for s in (-1, 1)]
        add(name, group, "cyl", tuple(base) + ax + (r, L), math.pi * r * r * L, pts, rgb)

    def fbox(name, c, e1, e2, e3, a, bb, cc, rgb, group=None):
        pts = [tuple(c[i] + s1 * 0.5 * a * e1[i] + s2 * 0.5 * bb * e2[i] + s3 * 0.5 * cc * e3[i] for i in range(3))
               for s1 in (-1, 1) for s2 in (-1, 1) for s3 in (-1, 1)]
        add(name, group, "fbox", tuple(c) + tuple(e1) + tuple(e2) + tuple(e3) + (a, bb, cc), a * bb * cc, pts, rgb)

    def tube(name, base, axis, r, L, r_in, rgb, group=None):
        """A pipe: cylinder r, bore r_in (open at both ends)."""
        n = math.sqrt(sum(a * a for a in axis))
        ax = tuple(a / n for a in axis)
        ext = [r * math.sqrt(max(0.0, 1.0 - a * a)) for a in ax]
        top = tuple(base[i] + L * ax[i] for i in range(3))
        pts = [tuple(c[i] + s * ext[i] for i in range(3)) for c in (base, top) for s in (-1, 1)]
        add(name, group, "tube", tuple(base) + ax + (r, L, r_in), math.pi * (r * r - r_in * r_in) * L, pts, rgb)

    def void(name, base, axis, r, L, group):
        """Cut out of its group once the group's parts are joined (the
        bores through walls: the inside open for the flow)."""
        cyl("void_" + name, base, axis, r, L, (0.0, 0.0, 0.0), group)
        hollow.add(group)

    def bend(name, group, P, d0, d1, R, r, r_in, rgb, th=0.5 * math.pi):
        """A smooth pipe bend (a torus' part, bore r_in) through th from P
        heading d0, turning towards d1 (unit, normal: at 90 deg it heads
        d1), centreline radius R; returns its end point. tor p = (C, u, w,
        R, r, r_in, angle): the bend's centre C, u from C to its start, w
        its heading there."""
        C = tuple(P[i] + R * d1[i] for i in range(3))
        u = tuple(-x for x in d1)
        w = d0
        y = (w[1] * u[2] - w[2] * u[1], w[2] * u[0] - w[0] * u[2], w[0] * u[1] - w[1] * u[0])   # w x u
        lo, hi = [1e30] * 3, [-1e30] * 3
        for k in range(2001):
            tt = th * k / 2000
            for i in range(3):
                gi = math.cos(tt) * u[i] + math.sin(tt) * d0[i]
                s = r * math.sqrt(gi * gi + y[i] * y[i])
                lo[i] = min(lo[i], C[i] + R * gi - s)
                hi[i] = max(hi[i], C[i] + R * gi + s)
        add(name, group, "tor", tuple(C) + u + tuple(d0) + (R, r, r_in, th),
            math.pi * (r * r - r_in * r_in) * R * th, [tuple(lo), tuple(hi)], rgb)
        return tuple(C[i] + R * (math.cos(th) * u[i] + math.sin(th) * d0[i]) for i in range(3))

    # the castable, the steel pipe, the castable's flange
    ring("tip_ring", r_p, R_tip, z_ring, 0.0, CAST)
    ring("castable", r_p, R_c, z_cast, z_ring, CAST)
    ring("burner_pipe", r_in, r_p, z_pipe, 0.0, STEEL)
    # (its bore the steel pipe's: the head opens into the pipe)
    tube("flange", (0.0, 0.0, z_fl), (0.0, 0.0, 1.0), 0.5 * q("flange_D"), z_pipe - z_fl, r_in, STEEL)

    # the tip's other tubes (brochure p. 5, fixed nozzles; seen from the
    # kiln): the fuel lance under the solid fuel channel, the flame scanner
    # (-x) and the igniter (+x) either side; from the tip plane back
    # through the steel pipe, the head and the expansion joint, out through
    # its back wall (p. 4: "the expansion joint for guiding fuel injection
    # pipes"), ending lance_tail behind it (p. 3 side view); on the front
    # plate's solid part (clear of the channels: no CFD effect, no flow in
    # the twin), clear of the coal inlet behind the joint; pipes, open
    tips = (("fuel_lance", 0.0, q("lance_y"), 0.5 * q("lance_D")),
            ("flame_scanner", -q("scanner_x"), q("scanner_y"), 0.5 * q("scanner_D")),
            ("igniter", q("scanner_x"), q("scanner_y"), 0.5 * q("scanner_D")))
    for name, x_t, y_t, r_t in tips:
        if math.hypot(x_t, y_t - y_c) < 0.5 * ch["D_coal"] + r_t or math.hypot(x_t, y_t) + r_t > ch["swirl_plenum"][0]:
            raise ValueError(f"kiln_burner_body: the {name} cuts a channel")
        if math.hypot(x_t, y_t - y_c) < 0.5 * q("coal_D") + r_t:
            raise ValueError(f"kiln_burner_body: the {name} runs into the coal inlet behind the expansion joint")
        z_t0 = z_bel - q("lance_tail")
        tube(name, (x_t, y_t, z_t0), (0.0, 0.0, 1.0), r_t, -z_t0, r_t - min(pt, 0.3 * r_t), PIPE)

    # front support plate: a ring round the bare pipe in front of the
    # flange, a neck up to the beam, down to a foot plate under the pipe
    y_b, h_b, w_b = q("beam_y"), q("beam_H"), 0.5 * q("beam_W")
    R_s, w_s = 0.5 * q("support_D"), 0.5 * q("support_W")
    zs0, zs1 = z_pipe, z_pipe + t
    ring("support_ring", r_p, R_s, zs0, zs1, STEEL, "support")
    box("support_neck", -w_s, w_s, 0.8 * R_s, y_b, zs0, zs1, STEEL, "support")
    y_f = -q("foot_y")
    box("support_leg", -w_s, w_s, y_f, -0.8 * R_s, zs0, zs1, STEEL, "support")
    w_f = 0.5 * q("foot_W")
    box("support_foot", -w_f, w_f, y_f - t, y_f, zs0, zs0 + q("foot_L"), STEEL, "support")

    # the air connection head and its bolting flanges
    r_hf = 0.5 * q("head_flange_D")
    ring("head_flange_front", r_head, r_hf, z_fl - t, z_fl, STEEL)
    ring("head_flange_rear", r_head, r_hf, z_head, z_head + t, STEEL)
    # the expansion joint: a shell open into the head, its back wall
    # through to the coal inlet
    t_cf = q("flange_L")
    r_ci = 0.5 * q("coal_D")
    r_bel = 0.5 * q("bellows_D")
    tube("bellows", (0.0, 0.0, z_bel), (0.0, 0.0, 1.0), r_bel, z_head - z_bel, r_bel - pt, STEEL)
    cyl("bellows_back", (0.0, 0.0, z_bel), (0.0, 0.0, 1.0), r_bel - 0.5 * pt, pt, STEEL, "bellows")
    for name, x_t, y_t, r_t in tips:       # the tip tubes' holes through its back wall (2 mm clear)
        void(f"bellows_{name}", (x_t, y_t, z_bel - eps), (0.0, 0.0, 1.0), r_t + 0.002, pt + 2 * eps, "bellows")
    void("bellows_back", (0.0, y_c, z_bel - eps), (0.0, 0.0, 1.0), r_ci - pt, pt + 2 * eps, "bellows")

    # the coal inlet (the brochure's side view and its alternative-fuel
    # close-up): straight back from the expansion joint, a smooth long
    # radius bend up through coal_tilt_deg coal_kink_at in front of its
    # flange, straight on to the flange, square to it; its cooling air
    # nozzle on the tilted piece; pipes, open. The burner's back end
    # (z_coal, L_total) is the flange's back face at its centre (its lower
    # edge reaches r_cf sin(tilt) further back).
    th_c = math.radians(v(b["body_coal_tilt_deg"]))
    R_k = v(b["body_bend_R_over_OD"]) * 2.0 * r_ci
    r_cf = 0.5 * q("coal_flange_D")
    dc = (0.0, math.sin(th_c), -math.cos(th_c))           # the tilted piece's heading (back, up)
    nc = (0.0, math.cos(th_c), math.sin(th_c))            # square to it, up
    z_E = z_coal                                          # the flange's back face, at its centre
    z_B = z_E + q("coal_kink_at")                         # where the bend starts
    if not z_B < z_bel:
        raise ValueError("kiln_burner_body: the coal pipe's bend lies in the expansion joint")
    tube("coal_inlet", (0.0, y_c, z_B), (0.0, 0.0, 1.0), r_ci, z_bel - z_B, r_ci - pt, PIPE, "coal")
    Pk = bend("coal_bend", "coal", (0.0, y_c, z_B), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), R_k, r_ci, r_ci - pt, PIPE,
              th_c)
    L2 = (Pk[2] - z_E) / math.cos(th_c)                   # the tilted piece, its flange included
    if L2 <= t_cf + q("nozzle_at") + q("nozzle_D"):
        raise ValueError("kiln_burner_body: the coal pipe's tilted piece is too short for its nozzle")
    E = tuple(Pk[i] + L2 * dc[i] for i in range(3))
    tube("coal_tail", Pk, dc, r_ci, L2 - t_cf, r_ci - pt, PIPE, "coal")
    F0 = tuple(E[i] - t_cf * dc[i] for i in range(3))
    tube("coal_inlet_flange", F0, dc, r_cf, t_cf, r_ci - pt, PIPE, "coal")
    # the nozzle: square to the tilted piece, out to -x like the air
    # elbow's neck, tilted up by nozzle_deg (user)
    r_n = 0.5 * q("nozzle_D")
    a_n = math.radians(v(b["body_nozzle_deg"]))
    A = tuple(F0[i] - q("nozzle_at") * dc[i] for i in range(3))   # its axis on the pipe's
    na = tuple(-math.cos(a_n) * (1.0 if i == 0 else 0.0) + math.sin(a_n) * nc[i] for i in range(3))
    nb = tuple(A[i] + 0.5 * r_ci * na[i] for i in range(3))
    tube("coal_nozzle", nb, na, r_n, q("nozzle_L") + 0.5 * r_ci, r_n - pt, PIPE, "coal")
    void("coal_nozzle", nb, na, r_n - pt, r_ci, "coal")      # out through the coal pipe's wall (0.5 r_ci)
    # the tilted piece's bore again (through the flange), clearing the
    # nozzle's stub inside it
    void("coal_bore", Pk, dc, r_ci - pt, L2 + eps, "coal")

    # air inlet 1, the elbow: a short neck straight out of the head's -x
    # side (at right angles to it), one smooth 90 deg bend up to a flange
    # (user, 23 Nov 2026: out of the main body at right angles, one bend).
    # On the -x side (the brochure's side view: tip right, the elbow in
    # front -- a view from -x). Welded to the head: one body with it.
    r_e = 0.5 * q("inlet1_D")
    R_b = v(b["body_bend_R_over_OD"]) * 2.0 * r_e     # a long radius elbow: the air passes easily
    r_ei = r_e - pt
    y_e = q("elbow_y")
    if abs(y_e) + r_e >= r_head:
        raise ValueError("kiln_burner_body: the elbow is wider than the head")
    z_up = z_fl - q("elbow_up_at")
    x0 = -0.5 * r_head                         # the neck's inner end, inside the head
    x_b = -(r_head + q("elbow_neck_L"))        # the bend's start: the neck's length off the head
    tube("elbow_leg", (x0, y_e, z_up), (-1.0, 0.0, 0.0), r_e, x0 - x_b, r_ei, PIPE, "head")
    P2 = bend("elbow_bend", "head", (x_b, y_e, z_up), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), R_b, r_e, r_ei, PIPE)
    x_leg = P2[0]
    y_fl = P2[1]                               # the flange straight on the bend's end
    y_top = y_fl + t
    tube("elbow_flange", (x_leg, y_fl, z_up), (0.0, 1.0, 0.0), 1.35 * r_e, t, r_ei, PIPE, "head")

    # the head after the elbow in its group (the elbow joined first, then
    # onto it); its shell open at both ends (the flange's bore in front,
    # the expansion joint behind)
    cyl("head", (0.0, 0.0, z_head), (0.0, 0.0, 1.0), r_head, z_fl - z_head, STEEL, "head")
    void("head", (0.0, 0.0, z_head - eps), (0.0, 0.0, 1.0), r_head - pt, z_fl - z_head + 2 * eps, "head")
    # the neck's bore through the head's wall
    void("elbow_leg", (x0, y_e, z_up), (-1.0, 0.0, 0.0), r_ei, x0 - x_b - 0.5 * t, "head")

    # air inlet 2: a flanged stub further back, open into the head
    r2, z2 = 0.5 * q("inlet2_D"), z_fl - q("inlet2_at")
    reach = q("inlet_reach")
    x0 = -0.5 * r_head                         # its inner end, inside the head
    tube("air_inlet_2", (x0, 0.0, z2), (-1.0, 0.0, 0.0), r2, r_head + reach + x0, r2 - pt, PIPE, "head")
    void("air_inlet_2", (x0, 0.0, z2), (-1.0, 0.0, 0.0), r2 - pt, r_head + reach + x0 - 0.5 * t, "head")
    tube("air_inlet_2_flange", (-r_head - reach, 0.0, z2), (-1.0, 0.0, 0.0), 1.3 * r2, t, r2 - pt, PIPE, "head")

    # inside the steel pipe (brochure p. 4: two air systems, axial and
    # swirl; the solid fuel through one straight, uninterrupted pipe): the
    # concentric tubes that carry the head's two compartments to the
    # channel solid's plenums, and the common fuel pipe to its coal pipe.
    #   axial air: air inlet 1 (the elbow) -> the front compartment (head
    #     front .. partition, outside the swirl tube) -> the flange's bore
    #     -> the annulus swirl tube .. steel pipe -> the axial plenum
    #   swirl air: air inlet 2 -> the back compartment (partition ..
    #     expansion joint's back wall, outside the core tube) -> the
    #     annulus core tube .. swirl tube (open at its back end) -> the
    #     swirl plenum
    #   the core (inside the core tube) shut to the air: the fuel pipe and
    #   the tip's tubes run through it
    # Which inlet feeds which: a model assumption (not shown; the outer
    # annulus from the front compartment, the larger inlet for the larger
    # axial share). The tubes' radii are the plenums', so they meet them.
    sw0, sw1 = ch["swirl_plenum"]
    ax0, ax1 = ch["axial_plenum"]
    if abs(ax1 - r_in) > 1e-9:
        raise ValueError("kiln_burner_body: the steel pipe's bore is not the axial plenum's outer wall")
    z_pl = -(ch["plate_t"] + ch["plenum_L"])               # the plenums' back face
    z_c0 = z_bel + pt                                      # the expansion joint's back wall, front face
    r_fo = 0.5 * ch["D_coal"] + pt                         # the fuel pipe's outer radius
    reach_in = max([abs(y_c) + r_fo] + [math.hypot(x_t, y_t) + r_t for _, x_t, y_t, r_t in tips])
    if reach_in >= sw0 - pt:
        raise ValueError("kiln_burner_body: the fuel pipe or the tip's tubes leave the core tube")
    tube("core_tube", (0.0, 0.0, z_c0), (0.0, 0.0, 1.0), sw0, z_pl - z_c0, sw0 - pt, STEEL)
    z_part = z_fl - q("partition_at")
    if not (z2 + 1.3 * r2 < z_part - 0.5 * t and z_part + 0.5 * t < z_up - r_e):
        raise ValueError("kiln_burner_body: the head's partition does not sit between its two inlets")
    tube("swirl_tube", (0.0, 0.0, z_part - 0.5 * t), (0.0, 0.0, 1.0), ax0, z_pl - z_part + 0.5 * t, sw1, STEEL)
    ring("head_partition", ax0, r_head - pt, z_part - 0.5 * t, z_part + 0.5 * t, STEEL)   # touching the shell, not in it
    tube("fuel_pipe", (0.0, y_c, z_c0), (0.0, 0.0, 1.0), r_fo, -ch["L_coal"] - z_c0, 0.5 * ch["D_coal"], PIPE)

    # the carriage beam: two channels back to back (webs inside, open
    # outward), a diagonal stiffener in each, an end plate and pins at the front
    zb0, zb1 = z_pipe - q("beam_L"), z_pipe
    g2 = 0.5 * q("web_gap")
    # (the end plate first: both channels touch it, so the group joins)
    box("beam_end", -w_b, w_b, y_b, y_b + h_b, zb1, zb1 + t, STEEL, "beam")
    for sgn, side in ((1, "R"), (-1, "L")):
        xw0, xw1 = sorted((sgn * g2, sgn * (g2 + t)))
        xf0, xf1 = sorted((sgn * g2, sgn * w_b))
        box(f"beam_web_{side}", xw0, xw1, y_b, y_b + h_b, zb0, zb1, STEEL, "beam")
        box(f"beam_top_{side}", xf0, xf1, y_b + h_b - t, y_b + h_b, zb0, zb1, STEEL, "beam")
        box(f"beam_bot_{side}", xf0, xf1, y_b, y_b + t, zb0, zb1, STEEL, "beam")
        # the diagonal plate joining the two flanges across the channel's
        # open side (welded to their edges), leaning at brace_deg, its ends
        # cut level with the flanges' outer faces: a plate long enough to
        # reach past them (cut_: its own extent is not the beam's), the
        # overshoot cut off by the two boxes over and under the beam
        al = math.radians(v(b["body_brace_deg"]))
        w_p = q("brace_W")
        L_br = (h_b + w_p * math.cos(al)) / math.sin(al) + 2 * t
        e1 = (0.0, math.sin(al), math.cos(al))
        e2 = (0.0, -math.cos(al), math.sin(al))
        xp0, xp1 = sorted((sgn * (w_b - t), sgn * w_b))
        zc = zb1 - q("brace_at")                   # its middle, back from the beam's front end
        fbox(f"cut_beam_brace_{side}", (0.5 * (xp0 + xp1), y_b + 0.5 * h_b, zc), e1, e2, (1.0, 0.0, 0.0),
             L_br, w_p, t, STEEL, "beam")
        zr = 0.5 * L_br
        for k, (y0, y1) in enumerate(((y_b + h_b, y_b + h_b + L_br), (y_b - L_br, y_b))):
            box(f"void_beam_brace_{side}{k}", xp0 - eps, xp1 + eps, y0, y1, zc - zr - eps, zc + zr + eps,
                (0.0, 0.0, 0.0), "beam")
    # at the beam's back end a rectangular plate over each channel's open
    # side, welded to its flanges' edges (user, 23 Nov 2026)
    for sgn, side in ((1, "R"), (-1, "L")):
        xp0, xp1 = sorted((sgn * (w_b - t), sgn * w_b))
        box(f"beam_tail_plate_{side}", xp0, xp1, y_b, y_b + h_b, zb0, zb0 + q("beam_tail_L"), STEEL, "beam")
    r_pin, L_pin = 0.5 * q("pin_D"), q("pin_L")
    for sgn, side in ((1, "R"), (-1, "L")):
        # from the web out through the channel's open side
        cyl(f"beam_pin_{side}", (sgn * (g2 + t), y_b + 0.5 * h_b, zb1 - 0.3 * h_b), (sgn, 0.0, 0.0), r_pin,
            w_b - g2 - t + L_pin, STEEL, "beam")
    overlapping.update(("support", "beam"))      # the neck over the ring; the webs under the flanges
    z1 = z_fl - q("hanger2_at")
    box("hanger", -w_b, w_b, r_head, y_b, z1 - q("hanger2_L"), z1, STEEL)

    groups = {}
    for x in bodies:
        groups.setdefault(x["group"], []).append(x)
    G = {}
    hollow.add("beam")

    def counts(x):       # the cuts lie inside or overshoot a face; a cut_ part is cut back inside the rest
        return not x["name"].startswith(("void_", "cut_"))
    solid = [x for x in bodies if counts(x)]
    for name, xs in groups.items():
        bx = [x["box"] for x in xs if counts(x)]
        G[name] = {"box": tuple(min(q_[i] for q_ in bx) for i in range(3)) + tuple(max(q_[i] for q_ in bx) for i in range(3, 6)),
                   "V": None if name in overlapping | hollow else sum(x["V"] for x in xs), "n": len(xs)}
    lo = [min(x["box"][i] for x in solid) for i in range(3)]
    hi = [max(x["box"][i] for x in solid) for i in range(3, 6)]
    return {
        "D_tip": D, "r_pipe_in": r_in, "r_pipe": r_p, "R_castable": R_c,
        "L_total": -z_coal, "z_ring": z_ring, "z_castable": z_cast, "z_pipe": z_pipe,
        "z_flange": z_fl, "z_head": z_head, "z_bellows": z_bel, "z_coal": z_coal,
        "r_head": r_head, "r_head_flange": r_hf, "x_elbow": x_leg, "z_elbow_up": z_up, "y_elbow_top": y_top,
        "z_inlet2": z2, "y_coal_flange": E[1], "z_partition": z_part, "z_plenums": z_pl, "x_inlet2": -(r_head + reach + t),
        "bodies": bodies, "groups": G, "box": tuple(lo + hi),
    }

# ======================================================================
# The kiln hood and the kiln inlet chamber: gas velocity checks
# ======================================================================
def kiln_air_split(g):
    """The kiln's air (kiln_burner.kiln_air_flow) split as the twin splits
    it (main._update_steady_state_mass_flow): primary (the burner's axial +
    swirl air), the outlet seal's cold leak, the cooler's secondary air
    (the rest). The coal's conveying air is on top (kiln_burner(); not in
    the twin: an open finding)."""
    b, h = g["kiln_burner"], g["kiln_hood"]
    m = v(b["kiln_air_flow"])
    f_pa, f_seal = v(b["primary_air_fraction"]), v(h["seal_air_fraction"])
    if not 0.0 <= f_seal < 1.0 - f_pa:
        raise ValueError("kiln_air_split: the seal leak leaves no secondary air")
    return {"kiln": m, "primary": f_pa * m, "seal": f_seal * m,
            "secondary": (1.0 - f_pa - f_seal) * m}


def kiln_hood(g):
    """The hood as a box on the cooler round the kiln's end (user decision,
    23 Nov 2026: sized from the kiln's outlet seal). Its back wall, the
    vertical plane through the kiln's end, closes round the ROTAX outlet
    seal (its outer radius plus seal_clearance either side and over it;
    under the kiln the cooler's back wall closes it); it stands on the
    cooler's roof (cooler_drop under the kiln's bore) and runs over the
    cooler's hood opening (its depth). Beside the cooler's width its floor
    is a hopper (hopper_angle up from the cooler's edges to its side walls;
    Fuller's ABC Inlet). The air through it is the
    secondary air and the tertiary air; at the tertiary air's temperature
    (and at the hotter secondary air's) the velocity over its section
    (width x height) is held to the literature's range. The secondary air
    is the kiln's air less the primary air and the seal's leak (as the
    twin splits it; kiln_air_split())."""

    h = g["kiln_hood"]
    kl, co = kiln(g), cooler(g)
    seal = next(b for b in kiln_rotax(g)["bodies"] if b["name"] == "outlet_seal")
    R_seal = seal["p"][1]
    half_w = R_seal + v(h["seal_clearance"])
    below = 0.5 * kl["D"] + v(g["layout"]["cooler_drop"])      # the kiln's axis over the cooler's roof
    W, H, depth = 2.0 * half_w, below + half_w, co["hood_L"]
    bnd = calciner_boundaries(g)["tertiary_air_inlet"]
    m = bnd["flow"] + kiln_air_split(g)["secondary"]
    # the hopper: the floor beside the cooler's width, each side a wall at
    # hopper_angle from the cooler's edge up to the hood's side wall
    th = math.radians(v(h["hopper_angle"]))
    dw = 0.5 * (W - co["width"])
    rise = dw * math.tan(th)
    if dw < 0.0 or rise >= H:
        raise ValueError("kiln_hood: the hopper does not fit (the hood narrower than the cooler, or too low)")
    R = 0.5 * kl["D"]
    gap = min(below - math.sqrt(max(0.0, R * R - x * x)) - (x - 0.5 * co["width"]) * math.tan(th)
              for x in [0.5 * co["width"] + i * (min(R, 0.5 * W) - 0.5 * co["width"]) / 50 for i in range(51)])
    if gap <= 0.0:
        raise ValueError("kiln_hood: the hopper's wall cuts into the kiln's bore")
    area = W * H - dw * rise                       # less the two triangles under the hopper's walls

    def vel(T):
        rho = 101325.0 * bnd["M"] / (R_GAS * T)
        return m / rho / area

    vmax = v(h["air_velocity_max"])
    rho = bnd["rho"]
    return {
        "m": m,
        "rho": rho,
        "q": m / rho,
        "R_seal": R_seal,
        "W": W, "H": H, "depth": depth,
        "above": half_w, "below": below,     # the roof over, the floor under the kiln's axis
        "area": area, "area_box": W * H,
        "hopper_angle": th, "hopper_dw": dw, "hopper_rise": rise, "hopper_gap": gap,
        "u": vel(bnd["T"]),
        "u_hot": vel(v(h["secondary_air_T"])),
        "area_min": m / rho / vmax,
        "u_min": v(h["air_velocity_min"]),
        "u_max": vmax,
    }


def kiln_bed(g):
    """The clinker bed over the burning zone, as the flame volume's floor
    (user decision, 23 Nov 2026). Fill by continuity: the clinker flow
    times its transit through the zone (Sullivan, as the twin:
    tau = 1.77 L sqrt(theta) / (D N beta_deg) min, the zone's share by
    length) over the bulk density, as a share of the bore. The bed is a
    circular segment; its flat surface lies at the dynamic angle of repose
    to the plant's horizontal, rising to the bed_rise_side (kiln frame, the
    slope not built in, as the kiln's solids).

    n: the surface's normal into the gas; t: along the surface across the
    kiln; d_c: the surface from the axis; c: its half chord; phi: the
    segment's angle; fill: its share of the bore's section."""
    k = g["kiln"]
    kl = kiln(g)
    L, D, R = kl["L"], kl["D"], 0.5 * kl["D"]
    th = math.radians(v(k["repose_angle"]))
    beta = math.degrees(math.atan(0.01 * kl["slope"]))
    tau = 1.77 * L * math.sqrt(math.degrees(th)) / (D * v(k["rpm"]) * beta) * 60.0      # s
    L_bz = kl["burning_L"]
    tau_bz = tau * L_bz / L
    A = math.pi * R * R
    fill = v(k["clinker_flow"]) * tau_bz / v(k["clinker_bulk_density"]) / (L_bz * A)
    if not 0.0 < fill < 0.5:
        raise ValueError(f"kiln_bed: fill {fill:.3f} outside (0, 0.5)")
    lo, hi = 0.0, math.pi                       # (phi - sin phi) / (2 pi) = fill
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if (mid - math.sin(mid)) / (2.0 * math.pi) < fill:
            lo = mid
        else:
            hi = mid
    phi = 0.5 * (lo + hi)
    sd = v(k["bed_rise_side"])
    n = (-sd * math.sin(th), math.cos(th), 0.0)
    t = (math.cos(th), sd * math.sin(th), 0.0)
    return {
        "tau": tau, "tau_bz": tau_bz, "fill": fill, "phi": phi,
        "d_c": R * math.cos(0.5 * phi), "c": R * math.sin(0.5 * phi),
        "A_bed": fill * A, "A_gas": (1.0 - fill) * A, "n": n, "t": t, "theta": th,
        "z0": L - L_bz, "z1": L,
    }


def kiln_burner_placement(g):
    """The burner in the kiln's mouth (literature, kiln_hood.burner_*): its
    tip burner_insertion inside the kiln's end, on (offset from) the
    kiln's axis, parallel to it (tilted down towards the load by
    burner_tilt_deg). Kiln frame (kiln()): axis z, the hood end at z = L,
    y up. The burner's own frame (kiln_burner()): tip at z = 0, the burner
    back along -z, firing towards +z, y up.

    "R" (rows: the burner's x, y, z axes in the kiln frame) and "t" (the
    tip): p_kiln = t + R^T p_burner. It fires up the kiln (-z): the
    burner's +z goes to -z, so its x to -x (a turn about y), then the tilt
    about x.

    Checked: the castable (refractory) covers the burner pipe all through
    the hood, so no bare steel stands in the hot gas (the castable's back
    end past the hood's front wall along the burner's axis)."""
    h = g["kiln_hood"]
    kl, hd, body = kiln(g), kiln_hood(g), kiln_burner_body(g)
    th = math.radians(v(h["burner_tilt_deg"]))
    c, s = math.cos(th), math.sin(th)
    R = ((-1.0, 0.0, 0.0), (0.0, c, -s), (0.0, -s, -c))
    tip = (v(h["burner_offset_x"]), v(h["burner_offset_y"]), kl["L"] - v(h["burner_insertion"]))

    def to_kiln(p):
        return tuple(tip[i] + sum(R[k][i] * p[k] for k in range(3)) for i in range(3))

    alpha = math.atan(0.01 * kl["slope"])
    # the hood's front wall (vertical, depth on from the kiln's end) on the burner's axis
    z_front = kl["L"] + hd["depth"] / math.cos(alpha)
    z_cast_end = to_kiln((0.0, 0.0, body["z_castable"]))[2]
    if z_cast_end <= z_front:
        raise ValueError(f"kiln_burner_placement: the castable ends at z {z_cast_end:.3f}, inside the hood "
                         f"(its front wall at {z_front:.3f}): bare steel in the hot gas")
    if math.hypot(tip[0], tip[1]) + 0.5 * body["D_tip"] >= 0.5 * kl["D"]:
        raise ValueError("kiln_burner_placement: the burner's tip touches the kiln's lining")
    return {"R": R, "tip": tip, "tilt": th, "to_kiln": to_kiln, "z_front": z_front,
            "z_castable_end": z_cast_end, "castable_past_front": z_cast_end - z_front}


def _ta_line(g, Bw):
    """The tertiary air duct's corner path (user, 30 Nov 2026: one smooth swept solid, lengthened and curved so that its trestles
    stand beside the kiln): the mouth's axis through the hood's back wall point Bw (the plant frame) runs parallel to the kiln in
    plan (along the stub's flow direction tE), rising, to the corner C0 (L_ta + mouth_run_L from Bw: the duct leaves the hood
    square to its back wall); then to C1 on the lateral track (x = +-lateral_x, on the side of the calciner inlet, clear of the
    kiln), jog_in_L along the kiln; the track runs parallel to the kiln to C2; the duct returns across to C3 on the inlet's own
    axis (x, z of E), jog_out_L along the kiln, then runs level into the stub. z rises evenly with the path's plan length from Bw
    up to the inlet's height at C3 (the mouth's slope is that rise). Every corner is turned by a tangent arc of bend_R_over_D x D.
    Returns the corners, the mouth axis' unit vector d0, E, tE and the bore radius r."""
    tai = calciner_inlets(g)["tertiary_air"]
    c = g["tertiary_air_duct"]
    fk = round(math.cos(math.radians(v(g["layout"]["kiln_turn_deg"]))))
    E = (fk * tai["centre"][0], fk * tai["centre"][1], layout(g)["z_calciner_throat"] + tai["centre"][2])
    tE = (0.0, float(fk), 0.0)
    D = tai["D"]
    R = v(c["bend_R_over_D"]) * D
    Lf = v(c["final_straight_over_D"]) * D
    L0 = v(g["kiln_hood"]["tertiary_outlet_L_over_D"]) * D + v(c["mouth_run_L"])   # Bw to C0, along the mouth's axis
    sx = 1.0 if E[0] >= 0.0 else -1.0
    xr = sx * v(c["lateral_x"])
    y3 = E[1] - tE[1] * (Lf + v(c["final_pad"]))
    gam = 0.0
    for _ in range(40):
        y0 = Bw[1] + tE[1] * L0 * math.cos(gam)
        y1 = y0 + tE[1] * v(c["jog_in_L"])
        y2 = y3 - tE[1] * v(c["jog_out_L"])
        if (y2 - y1) * tE[1] <= 0.0:
            raise ValueError("tertiary_air_duct: the lateral track has no length (jog_in_L + jog_out_L too long)")
        plan = [(Bw[0], Bw[1]), (Bw[0], y0), (xr, y1), (xr, y2), (E[0], y3)]
        sp = [0.0]
        for q in range(1, 5):
            sp.append(sp[-1] + math.dist(plan[q], plan[q - 1]))
        gam = math.atan((E[2] - Bw[2]) / sp[4])
    zc = [Bw[2] + (E[2] - Bw[2]) * sp[q] / sp[4] for q in range(5)]
    C = [(plan[q][0], plan[q][1], zc[q]) for q in (1, 2, 3, 4)]
    d0 = (0.0, tE[1] * math.cos(gam), math.sin(gam))
    return {"C": C, "d0": d0, "E": E, "tE": tE, "r": 0.5 * D, "R": R, "gamma": gam}


def kiln_flame(g):
    """The flame zone's CFD fluid volume (user decision, 23 Nov 2026): the
    hood's inside, the kiln's bore from its end back over the burning zone
    (kiln.burning_L: where the twin releases the fuel's heat, so the
    flame ends inside it; no literature flame length was found), and the
    burner's channels (kiln_burner.SLDPRT, placed by
    kiln_burner_placement; the macro copies them in), less the burner
    itself (its tip ring and castable) in the hood and the kiln.

    Kiln frame (kiln()). The hood is level and the kiln falls at its
    slope towards its end: in the kiln frame the plant's horizontal
    (towards the cooler) is (0, sin a, cos a) and its up (0, cos a, -sin a).
    The bore runs on R tan a past the kiln's end so it meets the hood's
    vertical back wall all round.

    Not modelled (CLAUDE.md rule 10, kiln_flame.md): the clinker bed's
    material (the bore is all gas, user decision 23 Nov 2026; the strip of
    wall under it is a region given the bed's temperature: "bed_strip"), doors,
    refractory detail, the seal's leak air (it enters with the secondary air).

    "bodies" as kiln_burner_body(): kinds cyl/fbox; void_* cut from the
    group once joined. "faces": the boundaries, each a point inside it,
    its outward normal and its area (the macro names and paints them;
    every other face is wall)."""
    kl, hd, co = kiln(g), kiln_hood(g), cooler(g)
    ch, body, pl = kiln_burner(g), kiln_burner_body(g), kiln_burner_placement(g)
    alpha = math.atan(0.01 * kl["slope"])
    sa, ca = math.sin(alpha), math.cos(alpha)
    Hd, U, X = (0.0, sa, ca), (0.0, ca, -sa), (1.0, 0.0, 0.0)
    L, R = kl["L"], 0.5 * kl["D"]
    K = (0.0, 0.0, L)

    def at(h, u, x=0.0):           # the plant's horizontal h, up u, across x from the kiln's end
        return tuple(K[i] + h * Hd[i] + u * U[i] + x * X[i] for i in range(3))

    bodies = []

    def add(name, kind, p, pts, V, rgb=(0.85, 0.35, 0.1)):
        xs, ys, zs = zip(*pts)
        bodies.append({"name": name, "group": "flame", "kind": kind, "p": tuple(p), "V": V,
                       "box": (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)), "rgb": rgb})

    def fbox(name, c, e1, e2, e3, a, b, cc):
        pts = [tuple(c[i] + s1 * 0.5 * a * e1[i] + s2 * 0.5 * b * e2[i] + s3 * 0.5 * cc * e3[i] for i in range(3))
               for s1 in (-1, 1) for s2 in (-1, 1) for s3 in (-1, 1)]
        add(name, "fbox", tuple(c) + tuple(e1) + tuple(e2) + tuple(e3) + (a, b, cc), pts, a * b * cc)

    def cyl(name, base, ax, r, Lc):
        ext = [r * math.sqrt(max(0.0, 1.0 - a * a)) for a in ax]
        top = tuple(base[i] + Lc * ax[i] for i in range(3))
        pts = [tuple(cc[i] + sg * ext[i] for i in range(3)) for cc in (base, top) for sg in (-1, 1)]
        add(name, "cyl", tuple(base) + tuple(ax) + (r, Lc), pts, math.pi * r * r * Lc)

    W, H, depth, above, below = hd["W"], hd["H"], hd["depth"], hd["above"], hd["below"]
    fbox("hood", at(0.5 * depth, 0.5 * (above - below)), Hd, U, X, depth, H, W)
    # the kiln's bore over the burning zone, on past its end to the back wall
    z_cut = L - kl["burning_L"]
    cyl("kiln_bore", (0.0, 0.0, z_cut), (0.0, 0.0, 1.0), R, kl["burning_L"] + R * math.tan(alpha) * 1.001)
    # the cooler's two hood segments: the hood's flat floor between the
    # hopper's feet (cooler width), split across at one segment into two
    # faces (the macro's split line "floor_split"); no stubs (user, 23 Nov 2026)
    seg, cw = co["segment_L"], co["width"]
    if abs(depth - 2.0 * seg) > 1e-6:
        raise ValueError("kiln_flame: the hood's floor is the cooler's two hood segments (depth = 2 segments)")
    faces = []
    for k in (1, 2):
        faces.append((("secondary_air_in", "tertiary_supply_in")[k - 1], at((k - 0.5) * seg, -below), tuple(-u for u in U),
                      seg * cw, ((1.0, 0.55, 0.0), (0.95, 0.8, 0.1))[k - 1]))
    floor_split = (at(seg, -below, -0.5 * cw - 0.5), at(seg, -below, 0.5 * cw + 0.5))
    # the hopper (kiln_hood()): either side a box cut out of the hood's
    # bottom corner, one face in the hopper's wall (from the cooler's edge
    # on the floor up at hopper_angle), the rest outside the hood
    th = hd["hopper_angle"]
    ct, sn = math.cos(th), math.sin(th)
    L_w, T_w = hd["hopper_dw"] / ct + 1.0, hd["hopper_dw"] * sn + 1.5
    for s_, nm in ((1.0, "void_hopper_p"), (-1.0, "void_hopper_m")):
        t = tuple(s_ * ct * X[i] + sn * U[i] for i in range(3))      # up the wall
        n = tuple(s_ * sn * X[i] - ct * U[i] for i in range(3))      # out of the fluid
        foot = at(0.5 * depth, -below, s_ * 0.5 * cw)
        c = tuple(foot[i] + 0.5 * L_w * t[i] + 0.5 * T_w * n[i] for i in range(3))
        fbox(nm, c, Hd, t, n, depth + 2.0, L_w, T_w)
        # the void's highest point over the kiln axis (its corners' u): the tertiary side bay keeps above it
        u_hop = max(sum((c[i] + a1 * 0.5 * L_w * t[i] + a2 * 0.5 * T_w * n[i] - K[i]) * U[i] for i in range(3))
                    for a1 in (-1, 1) for a2 in (-1, 1))
        u_hop_max = u_hop if s_ == 1.0 else max(u_hop_max, u_hop)
    # the tertiary air duct's mouth on the roof, over segment 2
    r_ta = 0.5 * calciner_inlets(g)["tertiary_air"]["D"]
    h_ta = co["hood_L"] - 0.5 * seg
    if h_ta + r_ta > depth or h_ta - r_ta < 0.0:
        raise ValueError("kiln_flame: the tertiary air mouth does not fit on the hood's roof")
    # the tertiary air duct is ONE smooth swept solid (user, 30 Nov 2026: no separate bends or pipes; the reference photo: an
    # inclined duct on lattice towers). Its axis
    # leaves the hood's back wall (h = 0) on the side of the inlet, against the side wall, tertiary_mouth_raise over the
    # roof-flush height, and runs along _ta_line()'s straight (the raise keeps it clear of the kiln's tyres); the hood
    # has an upper section (kind fbox "hood_riser") over the mouth's inner end where the mouth is over the roof. The mouth's
    # run (L_ta) goes on outside the hood and carries the outlet face.
    L_ta = v(g["kiln_hood"]["tertiary_outlet_L_over_D"]) * 2.0 * r_ta
    tai = calciner_inlets(g)["tertiary_air"]
    s_ta = 1.0 if tai["centre"][0] >= 0.0 else -1.0
    c_ta = v(g["kiln_hood"]["tertiary_mouth_roof_clearance"])
    x_extra = v(g["kiln_hood"]["tertiary_side_extra"])                       # user, 30 Nov 2026: the hood reaches this much further out on the duct's side
    # the duct's wall (tertiary_air_duct.lining_*) runs on inside the bay to its start disc (tertiary_air_duct()): the bay
    # clears the shell's outer radius r_w, not only the bore (user, 30 Nov 2026: the lining stuck out of the bay's side wall)
    tw = g["tertiary_air_duct"]
    r_w = r_ta + v(tw["lining_brick_t"]) + v(tw["lining_board_t"]) + v(tw["shell_t"])
    x_ta = s_ta * (0.5 * W + x_extra - r_ta - c_ta)                          # the mouth's axis (x_extra keeps its meaning for the bore)
    q_out = abs(x_ta) + r_w + c_ta                                           # the side bay's outer wall (+ outward, on the duct's side)
    kp = next(q for q in tower_placement(g)["parts"] if q["name"] == "kiln_outlet")
    fk_ = round(math.cos(math.radians(v(g["layout"]["kiln_turn_deg"]))))
    Ew = (fk_ * tai["centre"][0], fk_ * tai["centre"][1], layout(g)["z_calciner_throat"] + tai["centre"][2])

    def to_w(pk):
        return tuple(kp["o"][j] + sum(pk[i] * kp["R"][i][j] for i in range(3)) for j in range(3))

    u_ta = above - r_ta - c_ta + v(g["kiln_hood"]["tertiary_mouth_raise"])   # the axis' height over the kiln axis at the back wall
    Bk = at(0.0, u_ta, x_ta)                                                 # where the axis crosses the back wall
    Bw = to_w(Bk)
    dw = _ta_line(g, Bw)["d0"]
    dk = tuple(sum(dw[j] * kp["R"][i][j] for j in range(3)) for i in range(3))   # the axis in the kiln frame
    dh = sum(dk[i] * Hd[i] for i in range(3))
    if dh > -0.2:
        raise ValueError("kiln_flame: the tertiary duct's line does not leave the hood's back wall")
    # the mouth starts just inside the side bay's back wall (its tilted start disc wholly inside the bay) and runs L_ta out of it
    tilt = math.acos(max(-1.0, min(1.0, -dh)))                               # the axis against the back wall's normal
    e_in = r_ta * math.tan(tilt) + c_ta
    base = tuple(Bk[i] - e_in * dk[i] for i in range(3))
    # the side bay ("hood_riser", fbox; user, 30 Nov 2026: "increase the hood's escape to the left", "the rib wide"): out of the
    # hood's side wall to x_extra beyond it, from the back wall over the tertiary segment (to h_ta + r + 3c), from its floor's
    # foot up over the mouth. Its floor is a ramp (tertiary_bay_floor_deg, so clinker dust slides back into the hood) from the
    # hood's side wall at the foot out and up to the bay's outer wall, clear under the mouth: the box less a turned void
    # ("void_bay_ramp") under the ramp, wholly outside the hood (it touches it only along the foot's line)
    phi = math.radians(v(g["kiln_hood"]["tertiary_bay_floor_deg"]))
    q_ta = abs(x_ta)
    u_mb = u_ta + e_in * abs(sum(dk[i] * U[i] for i in range(3))) + 0.1      # the margin for the axis' rise across the bay
    u_lo = min(u_ta - c_ta - 0.1 - math.sqrt(max(0.0, 2.0 * r_w * sv - sv * sv)) - (q_ta + r_w - sv - 0.5 * W) * math.tan(phi)
               for sv in [2.0 * r_w * k / 200 for k in range(201)])
    u_top = u_ta + r_w + 3.0 * c_ta + (u_mb - u_ta)
    if u_lo < u_hop_max + 0.05:
        raise ValueError(f"kiln_flame: the tertiary side bay's floor foot (u {u_lo:.2f} m) is not over the hopper's cut "
                         f"(u {u_hop_max:.2f} m): raise kiln_hood.tertiary_mouth_raise")
    dr = depth                                                               # the bay over the hood's whole depth (a closed hood)
    q_in = 0.5 * W - 0.05
    fbox("hood_riser", at(0.5 * dr, 0.5 * (u_lo + u_top), s_ta * 0.5 * (q_in + q_out)), Hd, U, X, dr, u_top - u_lo, q_out - q_in)
    # the closed hood's roof (user, 30 Nov 2026: no step between the bay and the hood): a slope from the bay's top at its inner side
    # down across the hood to the far side wall's top, over the whole depth: the hood's box up to the bay's top less a turned void above the slope
    # ("void_hood_roof"; the slope rises towards the bay, so the bay and the hood under the roof stay below it)
    q_far = -0.5 * W
    psi = math.atan2(u_top - above, q_in - q_far)
    # the hood's box itself reaches up to the bay's top (no separate roof piece: no seam at the old roof's height on the walls)
    i_h = next(i for i, b in enumerate(bodies) if b["name"] == "hood")
    bodies.pop(i_h)
    fbox("hood", at(0.5 * depth, 0.5 * (u_top - below)), Hd, U, X, depth, u_top + below, W)
    bodies.insert(i_h, bodies.pop())
    tr_ = tuple(s_ta * math.cos(psi) * X[i] + math.sin(psi) * U[i] for i in range(3))     # up the slope, towards the bay
    nr_ = tuple(-s_ta * math.sin(psi) * X[i] + math.cos(psi) * U[i] for i in range(3))    # out of the fluid, over it
    L_s = (q_in - q_far) / math.cos(psi)
    mid = at(0.5 * depth, 0.5 * (above + u_top), s_ta * 0.5 * (q_far + q_in))
    T_s = 6.0
    fbox("void_hood_roof", tuple(mid[i] + 0.5 * T_s * nr_[i] for i in range(3)), Hd, tr_, nr_, depth + 2.0, L_s + 4.0, T_s)
    tq = tuple(s_ta * math.cos(phi) * X[i] + math.sin(phi) * U[i] for i in range(3))     # up the ramp, outward
    nq = tuple(s_ta * math.sin(phi) * X[i] - math.cos(phi) * U[i] for i in range(3))     # out of the fluid, under it
    foot = at(0.5 * dr, u_lo, s_ta * 0.5 * W)
    L_r = (q_out - 0.5 * W) / math.cos(phi) + 1.0
    T_r = 6.0
    fbox("void_bay_ramp", tuple(foot[i] + 0.5 * L_r * tq[i] + 0.5 * T_r * nq[i] for i in range(3)), Hd, tq, nq, dr + 2.0, L_r, T_r)
    cyl("tertiary_air_mouth", base, dk, r_ta, e_in + L_ta)
    out_c = tuple(Bk[i] + L_ta * dk[i] for i in range(3))
    faces.append(("tertiary_air_out", out_c, dk, math.pi * r_ta * r_ta, (0.6, 0.2, 0.8)))
    # the clinker bed: no material in the volume (user decision, 23 Nov 2026:
    # the bore whole, as CEMCAP/SINTEF's kiln CFD). The strip of the bore's
    # wall under the bed (its chord, kiln_bed()) is a region the CFD gives
    # the bed's temperature (a position expression on the wall, or the wall
    # separated by a cell mark): SolidWorks merges a split made by cutting
    # and filling back (tried 23 Nov 2026), so it is not a face of the solid.
    bd = kiln_bed(g)
    arc = 2.0 * R * math.asin(bd["c"] / R)
    bed_strip = {"n": bd["n"], "t": bd["t"], "d_c": bd["d_c"], "c": bd["c"], "arc": arc,
                 "z0": z_cut, "z1": L, "area": arc * (L - z_cut),
                 # a wall point is on the strip when its distance along -n from the axis is over d_c
                 "rule": "-(n . p) > d_c, z_cut <= z <= L"}
    faces.append(("kiln_gas_out", (0.0, 0.0, z_cut), (0.0, 0.0, -1.0), math.pi * R * R, (0.2, 0.2, 0.9)))

    # the burner out of it: its tip ring, then its castable on through the front wall
    to_k = pl["to_kiln"]
    tip = pl["tip"]
    back = tuple(-pl["R"][2][i] for i in range(3))     # back along the burner (its -z) in the kiln: toward the hood
    L_ring, L_cast = -body["z_ring"], pl["z_castable_end"] - pl["tip"][2] + 1.0
    # from the tip face itself: the channels' outlets then share it with the flame volume
    cyl("void_burner_tip_ring", tip, back, 0.5 * body["D_tip"], L_ring + 0.001)
    cyl("void_burner_castable", tuple(tip[i] + L_ring * back[i] for i in range(3)), back, body["R_castable"], L_cast)
    # the channels' inlets (kiln_burner.bas's inlet faces), placed
    T, LP = ch["plate_t"], ch["plenum_L"]
    sw0, sw1 = ch["swirl_plenum"]
    ax0, ax1 = ch["axial_plenum"]
    nb = tuple(-pl["R"][2][i] for i in range(3))        # the burner's -z (an inlet's outward normal) in the kiln
    faces.append(("coal_in", to_k((0.0, ch["y_coal"], -ch["L_coal"])), nb, ch["groups"]["coal"]["a_in"], (0.55, 0.0, 0.0)))
    faces.append(("axial_in", to_k((0.0, 0.5 * (ax0 + ax1), -T - LP)), nb, ch["groups"]["axial"]["a_in"], (0.9, 0.0, 0.0)))
    faces.append(("swirl_in", to_k((0.0, 0.5 * (sw0 + sw1), -T - LP)), nb, ch["groups"]["swirl"]["a_in"], (1.0, 0.45, 0.45)))

    # the flame must end well inside the volume (rule 8): the literature's
    # flame length scaled by the kiln's D, times a margin, from the tip
    hk = g["kiln_hood"]
    L_est = v(hk["flame_L_ref"]) * kl["D"] / v(hk["flame_L_ref_D"])
    L_tip = tip[2] - z_cut
    if L_tip < v(hk["flame_domain_margin"]) * L_est:
        raise ValueError(f"kiln_flame: the volume runs {L_tip:.1f} m from the tip, the flame's "
                         f"estimate {L_est:.1f} m needs {v(hk['flame_domain_margin']) * L_est:.1f} m")

    solid = [b for b in bodies if not b["name"].startswith("void_")]
    box = tuple(min(b["box"][i] for b in solid) for i in range(3)) + tuple(max(b["box"][i] for b in solid) for i in range(3, 6))
    return {
        "L_flame_est": L_est, "L_tip_to_cut": L_tip,
        "bodies": bodies, "faces": faces, "box": box, "z_cut": z_cut, "L_flame": kl["burning_L"],
        "alpha": alpha, "Hd": Hd, "U": U, "tip": tip, "h_ta": h_ta, "r_ta": r_ta, "L_ta": L_ta, "u_ta": u_ta, "s_ta": s_ta, "ta_dir": dk, "ta_out": out_c, "bed": bd,
        "bed_strip": bed_strip, "floor_split": floor_split,
        "groups": {"flame": {"box": box, "V": None, "n": len(bodies)}},
    }


def cooler_placement(g):
    """Where the cooler's CFD volume (cooler_cfd(), its own frame: x along
    the grate from the hot end, y across, z up from the grate) sits in the
    kiln frame (kiln_flame()): its x the plant's horizontal towards the
    cooler (Hd), its z the plant's up (U), its y = U x Hd = the kiln's x;
    its hot end under the hood's back wall, its roof (z = H) the hood's
    floor (user, 23 Nov 2026: the cooler, the hood and the kiln one gas
    path). Then hood_1 / hood_2 lie on the flame volume's secondary_air_in
    / tertiary_supply_in. "R": the cooler's axes (rows) in the kiln frame;
    "o": its origin; "box": its extent in the kiln frame."""
    kl, hd, co, f = kiln(g), kiln_hood(g), cooler(g), cooler_cfd(g)
    alpha = math.atan(0.01 * kl["slope"])
    sa, ca = math.sin(alpha), math.cos(alpha)
    Hd, U, X = (0.0, sa, ca), (0.0, ca, -sa), (1.0, 0.0, 0.0)
    u0 = -hd["below"] - co["casing_height"]
    o = tuple((0.0, 0.0, kl["L"])[i] + u0 * U[i] for i in range(3))

    def to_kiln(p):
        return tuple(o[i] + p[0] * Hd[i] + p[1] * X[i] + p[2] * U[i] for i in range(3))

    w2 = 0.5 * co["width"]
    pts = [to_kiln((x, y, z)) for x in (0.0, f["length_total"]) for y in (-w2, w2) for z in (0.0, f["vent_z_out"])]
    box = tuple(min(q[i] for q in pts) for i in range(3)) + tuple(max(q[i] for q in pts) for i in range(3))
    return {"R": (Hd, X, U), "o": o, "to_kiln": to_kiln, "box": box}


def tower_layout(g):
    """The tower in plan, string 1 (+x; string 2 its mirror in x = 0), in
    the plant frame (the calciner's, z up; the kiln and the gooseneck's
    arms towards -y). User, 24 Nov 2026: the C4 and C5 meal pipes have to
    fall at the meal slope, so the tower stands beside the calciner, not
    out past the gooseneck's arms (it had them 26 and 20 m off at ~27 and
    ~30 deg).

    C5 turned so its level inlet duct runs out of the arm along +x with
    the barrel on the calciner's side of it (the mirrored solid, its duct
    on its -y side): its axis yd behind the arm's axis. C4 one column
    offset behind C5 (+y), C3 over C5 and C2 over C4 as before; the C1
    twin turned half round, its two C1 either side of C3's riser. x is
    the furthest in of: C5 and C4 `tower_calciner_gap` clear of the
    calciner (bore to bore); C5's duct then runs from the arm's face
    (x_leg) to its barrel."""
    lay, gn, cal = layout(g), gooseneck(g), calciner(g)
    c5, c4 = cyclone(g, "C5"), cyclone(g, "C4")
    duct5 = cyclone_duct_inlet(g, "C5")
    yd = 0.5 * (duct5["y_inner"] + duct5["y_outer"])
    # user 28 Nov 2026 (the ILC reference images): the gooseneck's leg comes down vertically over
    # the start of C5's level inlet duct (the images' elbow), in the Y's plane (y = 0); C5's barrel
    # in front of it (-y) by the duct's offset, c5_inlet_duct_L out along +x; C4 one column offset behind C5 (+y)
    y_arm = 0.0
    y5 = y_arm + c5_offset_from_leg(g)[1]
    ph = math.radians(v(g["layout"]["tower_c4_dir_deg"]))
    y4 = y5 + lay["column_offset"] * math.sin(ph)
    gap = v(g["layout"]["tower_calciner_gap"])
    R = cal["R"]
    x5 = tower_x5(g)
    if 2.0 * x5 - c5["D_barrel"] < gap:
        raise ValueError("tower_layout: the two strings' C5 stand closer than the gap")
    # user 28 Nov 2026: C3 and C2, each with its riser, turned about its own axis so a dust outlet is not
    # over the elbow of the riser below it. A cyclone's riser stands on the axis of the cyclone below, so the
    # turn swings the cyclone round that axis: C3 about C4's axis by tower_swing_deg (R4's elbow is then not
    # under C3's outlet), C2 about C3's by tower_swing_c2_deg (R3's, which now leans with C3)
    off = lay["column_offset"]
    s3 = math.radians(v(g["layout"]["tower_swing_deg"]))
    s2 = math.radians(v(g["layout"]["tower_swing_c2_deg"]))
    # (the swings are measured from the column's direction u = C5 -> C4: C3 is off from C4, turned s3 from -u;
    # C2 off from C3, turned -s2 from u; with u = +y these are the formulas of 24-28 Nov)
    ux, uy = math.cos(ph), math.sin(ph)
    p4 = (x5 + off * ux, y4)
    c3 = (p4[0] + off * (-ux * math.cos(s3) + uy * math.sin(s3)), p4[1] + off * (-uy * math.cos(s3) - ux * math.sin(s3)))
    c2 = (c3[0] + off * (ux * math.cos(s2) - uy * math.sin(s2)), c3[1] + off * (uy * math.cos(s2) + ux * math.sin(s2)))
    cols = {5: (x5, y5), 4: p4, 3: c3, 2: c2}
    return {"cols": cols, "x": x5, "y_arm": y_arm, "yd": yd,
            "clear_c5": math.hypot(x5, y5) - R - 0.5 * c5["D_barrel"],
            "clear_c4": math.hypot(p4[0], y4) - R - 0.5 * c4["D_barrel"]}


def tower_plan_clearance(g):
    """The smallest plan clearance of string 1's cyclones (barrels) to the calciner's wall and to the other
    string (the mirror in x = 0), and of C5, C4 and C3, C2 to each other's neighbours' strings:
    what a column turned about C5 (layout.tower_c4_dir_deg) must keep positive."""
    tl, cal = tower_layout(g), calciner(g)
    m = 1e9
    for n in (5, 4, 3, 2):
        r = 0.5 * cyclone(g, f"C{n}")["D_barrel"]
        x, y = tl["cols"][n]
        m = min(m, math.hypot(x, y) - cal["R"] - r)          # to the calciner's wall
        m = min(m, 2.0 * x - 2.0 * r)                        # to the same cyclone of the other string
        for n2 in (5, 4, 3, 2):
            r2 = 0.5 * cyclone(g, f"C{n2}")["D_barrel"]
            x2, y2 = tl["cols"][n2]
            if n2 != n and abs(n2 - n) != 2:
                m = min(m, math.hypot(x + x2, y - y2) - r - r2)     # to the other string's n2
    return m


def volute_contains(g, name, x, y):
    """Whether the point (x, y) of a cyclone's own frame (barrel axis at the origin, gas
    entering along +x) is inside its roof-level footprint: the barrel, the inlet duct, or the
    volute's scroll (cyclone.bas: r = rS - W phi / pi, phi clockwise from +y over the +x side)."""
    c = cyclone(g, name)
    d = cyclone_duct_inlet(g, name)
    R = 0.5 * c["D_barrel"]
    if math.hypot(x, y) <= R:
        return True
    if -c["inlet_duct_length"] <= x <= 0.0 and d["y_inner"] <= y <= d["y_outer"]:
        return True
    if c["volute"] and x >= 0.0:
        phi = math.atan2(x, y)                      # clockwise from +y
        if 0.0 <= phi <= math.pi:
            r_s = d["y_outer"]
            return math.hypot(x, y) <= r_s - c["W_inlet"] * phi / math.pi
    return False


def gooseneck_hits(g, pad=0.3, meal=True):
    """What the gooseneck's arms and legs (string 1) run into in the tower, as a list of
    (what, point): the volute footprints (with their duct) of C4, C3 and C2 at the heights they
    share, `pad` outside the pipe's wall, and the meal pipes. Sampled on rings round the axis."""
    gn, lay, t = gooseneck(g), layout(g), tower_placement(g)
    z0, rl = lay["z_calciner_throat"], 0.5 * gn["D_leg"]
    zs, zn, ze, xl = z0 + gn["z_split"], z0 + gn["z_node"], z0 + gn["z_end"], gn["x_leg"]

    def seg(a, b, n):
        return [tuple(a[i] + (b[i] - a[i]) * k / n for i in range(3)) for k in range(n + 1)]

    # the arms' axis, then the leg's up to the arch's crown (the mitre's outer corner stands over it) and down to its end
    xa, xb = gn["x_level_end"] - gn["level"], gn["x_level_end"]
    zc = z0 + gn["z_leg_top"]
    axis = (seg((0.0, 0.0, zs), (xa, 0.0, zn), 60) + seg((xa, 0.0, zn), (xb, 0.0, zn), 30)
            + seg((xb, 0.0, zn), (xl, 0.0, zc), 60) + seg((xl, 0.0, zc), (xl, 0.0, z0 + gn["z_elbow_top"]), 120)
            + seg((xl, 0.0, z0 + gn["z_elbow_top"]), (gn["x_mouth"], gn["y_mouth"], ze), 60))
    hits = []
    parts = {q["name"]: q for q in t["parts"]}
    for n in (4, 3, 2):
        q = parts[f"C{n}_1"]
        R, o = q["R"], q["o"]
        c = cyclone(g, f"C{n}")
        z_hi = lay["z_roof"][n]
        z_lo = z_hi - c["H_inlet"]
        for a in axis:
            if not z_lo - pad <= a[2] <= z_hi + pad:
                continue
            for k in range(24):
                th = 2.0 * math.pi * k / 24
                px, py = a[0] + (rl + pad) * math.cos(th), a[1] + (rl + pad) * math.sin(th)
                dx, dy = px - o[0], py - o[1]
                lx = dx * R[0][0] + dy * R[0][1]
                ly = dx * R[1][0] + dy * R[1][1]
                if volute_contains(g, f"C{n}", lx, ly):
                    hits.append((f"C{n} volute", (round(px, 2), round(py, 2), round(a[2], 2))))
                    break
    for qm in (meal_routes(g) if meal else []):
        if qm["string"] != 1:
            continue
        r = 0.5 * qm["D"]
        for i in range(len(qm["pts"]) - 1):
            for p_ in seg(qm["pts"][i], qm["pts"][i + 1], 40):
                if any(math.dist(a, p_) - r - rl < pad for a in axis[::4]):
                    hits.append((f"meal {qm['name']}", tuple(round(x, 2) for x in p_)))
                    break
    return hits


def tower_placement(g):
    """The tower assembly (user, 23 Nov 2026: the whole pyroprocess in
    one assembly, step by step; option A: the CFD solids as they are):
    each part's axes (rows, in the plant frame) and origin. The plant
    frame is the calciner's (calciner.bas): z up from the ground, the
    two strings at +-x, the gooseneck and the kiln towards -y: the kiln
    inlet chamber turned so its kiln (its +x) runs to -y, across the
    strings' line. The columns where tower_layout() has them (24 Nov
    2026: beside the calciner); each cyclone turned about its axis so its
    CFD riser stands on the axis of the cyclone below; C5 (the mirrored
    solid, turned half round) so its level inlet duct is on the gooseneck
    arm's axis. String 2 is string 1's mirror in x = 0, built from the
    mirrored solids (a file and its mirror swap). C2 = C3 = C4 (one
    solid, C4.SLDPRT; C4's own slot C4_r4.SLDPRT, its riser R4 the C5's outlet pipe's bore).

    Returns {"parts": [{name, file, R, o}], "joints": [...], ...}; the
    joints are what meets and how (face to face, an overlap of two CFD
    domains along one riser)."""
    lay, gn, kl = layout(g), gooseneck(g), kiln(g)
    tl = tower_layout(g)
    c = {n: cyclone(g, f"C{n}") for n in (2, 3, 4, 5)}
    ri = {n: cfd_riser_inlet(g, f"C{n}") for n in (4, 5)}
    ri4 = cfd_riser_inlet_r4(g)                     # R4 is the C5's outlet pipe's bore, C4_r4.SLDPRT
    tw = c1_twin(g)
    z0 = lay["z_calciner_throat"]
    y_arm = tl["y_arm"]
    z_arm = z0 + gn["z_end"]
    duct5 = cyclone_duct_inlet(g, "C5")

    def rz(th):
        ct, st = math.cos(th), math.sin(th)
        return ((ct, st, 0.0), (-st, ct, 0.0), (0.0, 0.0, 1.0))

    # the kiln line (chamber, calciner's tertiary stub, kiln, cooler) turned about the calciner's axis
    # by layout.kiln_turn_deg (0: the kiln runs to -y; 180: to +y, user 29 Nov 2026)
    kiln_turn = math.radians(v(g["layout"]["kiln_turn_deg"]))
    fk = round(math.cos(kiln_turn))             # +1 / -1 (the turn is 0 or 180 deg)

    def apply(R, p):
        return tuple(sum(p[i] * R[i][k] for i in range(3)) for k in range(3))

    def mx(v):
        return (-v[0], v[1], v[2])

    def swap(f):        # a solid and its mirror
        return f.replace("_m.SLDPRT", ".SLDPRT") if f.endswith("_m.SLDPRT") else f.replace(".SLDPRT", "_m.SLDPRT")

    parts = [
        {"name": "kiln_inlet_chamber", "file": "kiln_inlet_chamber.SLDPRT",
         "R": ((0.0, -fk, 0.0), (fk, 0.0, 0.0), (0.0, 0.0, 1.0)), "o": (0.0, 0.0, lay["z_chamber_floor"])},
        {"name": "calciner", "file": "calciner.SLDPRT", "R": rz(kiln_turn), "o": (0.0, 0.0, z0)},
    ]
    joints = []
    k = 1
    axis = {n: tl["cols"][n] for n in (5, 4, 3, 2)}
    # C5: C5_plant as it is (28 Nov 2026), its duct along +x on its +y side, the leg (y = 0) over the
    # duct's start; its barrel at -yd
    out5 = v(g["gooseneck"]["c5_barrel_outboard"]) > 0   # the barrel outboard of the duct: the mirrored solid
    R5 = rz(0.5 * math.pi if out5 else -0.5 * math.pi)   # its duct runs back (-y), under the elbow's mouth
    parts.append({"name": f"C5_{k}", "file": "C5_plant_m.SLDPRT" if out5 else "C5_plant.SLDPRT", "R": R5,
                  "o": axis[5] + (lay["z_dust"][5],)})
    # the leg's bottom face on C5_plant's riser stub (the standard riser inlet turned upside down): the stub's
    # axis in the part (-+a, yd), its top face the height z_end over C5's roof; L the horizontal gap (0: axis to axis)
    r5 = c5_riser(g)
    ra = apply(R5, ((-1.0 if out5 else 1.0) * r5["x"], r5["y"], 0.0))
    joints.append({"what": f"gooseneck leg {k} -> C5_{k} riser inlet", "kind": "face",
                   "L": math.hypot(axis[5][0] + ra[0] - gn["x_mouth"], axis[5][1] + ra[1] - gn["y_mouth"]),
                   "z": (z_arm, lay["z_dust"][5] + cyclone(g, "C5")["height"] + c5_leg_end_over_roof(g)),
                   "note": "round leg (D_leg) on the stub's round face, the same bore"})
    below = 5
    for n in (4, 3, 2):
        d = (axis[below][0] - axis[n][0], axis[below][1] - axis[n][1])     # the riser: towards the cyclone below
        r = ri4 if n == 4 else ri[4]
        R = rz(math.atan2(d[1], d[0]) - math.atan2(r["y"], r["x"]))
        # user 28 Nov 2026: each riser is one cylindrical duct, owned by the cyclone it feeds: the C4 / C3
        # slots (C4_r4, C4_s3) and C5_plant have no outlet pipe above their roofs, the riser inlet of the
        # next slot runs down to that roof (the old pipe and the 1 D stub in one: RISER_OWN_STUB_OVER_D x D);
        # C2's slot (C4_s2) keeps its outlet pipe (R1, over it, is the twin's)
        parts.append({"name": f"C{n}_{k}", "file": {4: "C4_r4.SLDPRT", 3: "C4_s3.SLDPRT", 2: "C4_s2.SLDPRT"}[n], "R": R,
                      "o": axis[n] + (lay["z_dust"][n],)})
        rp = apply(R, (r["x"], r["y"], 0.0))
        top_below = lay["z_dust"][below] + c[below]["height"]
        stub_own = lay["riser_vertical"][n]            # the riser's vertical, the roof below to the elbow's seam
        foot = lay["z_dust"][n] + c[n]["height"] - r["drop"] - stub_own
        joints.append({"what": f"C{below}_{k} roof -> C{n}_{k} riser", "kind": "overlap",
                       "L": top_below - foot, "riser_at": (axis[n][0] + rp[0], axis[n][1] + rp[1]),
                       "axis_below": axis[below], "D": (c[below]["D_vortex"], r["D"])})
        below = n
    # the C1 twin, turned half round (its C1 either side of C3's riser): R1 on C2's axis
    # (layout.c1_twin_turn_deg: 0 = the pair's line along the plant's x; it followed the column until 30 Nov 2026)
    Rt = rz(math.radians(v(g["layout"]["c1_twin_turn_deg"])))
    r1 = apply(Rt, (0.0, tw["y_branch"], 0.0))
    o = (axis[2][0] - r1[0], axis[2][1] - r1[1], lay["z_dust"][1])
    parts.append({"name": f"C1_twin_{k}", "file": "C1_twin.SLDPRT", "R": Rt, "o": o})
    # R1's floor (the twin's gas inlet) on C2's outlet face: L the gap (0: face to face)
    joints.append({"what": f"C2_{k} outlet pipe -> R1_{k}", "kind": "face",
                   "L": lay["z_r1_foot"] - (lay["z_dust"][2] + c[2]["height"] + c[2]["outlet_rise"])})
    # string 2: string 1's mirror in the plane x = 0 (user, 24 Nov 2026: the
    # strings mirrored, as plants have them). Its parts are the mirrors of
    # string 1's solids (plant_assembly.bas mirror_parts: x -> -x in the
    # part's frame), so a part point p' = (-p_x, p_y, p_z); the plant point
    # is M (o + p R) with M: x -> -x, so the rows become (-M R0, M R1, M R2)
    # (a proper rotation again) and the origin M o. Its cyclones turn the
    # other way.
    for q in [q for q in parts if q["name"].endswith("_1")]:
        R = q["R"]
        parts.append({"name": q["name"][:-2] + "_2", "file": swap(q["file"]),
                      "R": (tuple(-x for x in mx(R[0])), mx(R[1]), mx(R[2])), "o": mx(q["o"])})
    for j in [j for j in joints if j["what"].count("_1")]:
        m = dict(j)
        m["what"] = j["what"].replace("_1", "_2").replace("arm 1", "arm 2")
        for key in ("riser_at", "axis_below"):
            if key in m:
                m[key] = (-m[key][0], m[key][1])
        joints.append(m)

    # the kiln's end (kiln_outlet_assembly, the kiln frame: z the axis from
    # the back end to the hood, y up across it, x across) out of the
    # chamber's mouth: its back end at the mouth's centre (a, z_axis), its
    # axis falling at the slope towards -y, across the strings' line (user,
    # 24 Nov 2026: the tower stays; the tertiary air duct runs parallel to
    # the kiln into the calciner)
    sec = chamber_section(g)
    al = sec["alpha"]
    sa, ca = math.sin(al), math.cos(al)
    Rk = ((fk, 0.0, 0.0), (0.0, -fk * sa, ca), (0.0, -fk * ca, -sa))
    ok = (0.0, -fk * sec["a"], lay["z_chamber_floor"] + sec["z_axis"])
    parts.append({"name": "kiln_outlet", "file": "kiln_outlet_assembly.SLDASM", "R": Rk, "o": ok})
    # the meal pipes (meal_pipes.SLDPRT, built in the plant frame; meal_routes())
    parts.append({"name": "meal_pipes", "file": "meal_pipes.SLDPRT",
                  "R": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), "o": (0.0, 0.0, 0.0)})
    # the tertiary air duct (ta_duct.SLDPRT, the plant frame; tertiary_air_duct())
    parts.append({"name": "ta_duct", "file": "ta_duct.SLDPRT",
                  "R": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), "o": (0.0, 0.0, 0.0)})
    # the preheater's steel support frame (steel_tower.SLDPRT, user request 29 Nov 2026; one envelope box per
    # member, both strings in the one part; tools/steel_tower.py). Unlike meal_pipes / ta_duct it is built in
    # SolidWorks' frame (y up; plant (x, y, z) -> (x, z, -y)) already, so its plant-frame R is that map's
    # inverse (part y -> plant z, part z -> plant -y) and the assembly's transform comes out the identity.
    parts.append({"name": "steel_tower", "file": "steel_tower.SLDPRT",
                  "R": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)), "o": (0.0, 0.0, 0.0)})
    # the C1 outlet Y's down pipes of both strings (c1_outlet_y_drop.SLDPRT, user 30 Nov 2026; the plant frame; the Y itself
    # is part of the twin C1's CFD solid, which takes it as a section with a short tail)
    if int(v(g["c1_outlet_y"]["enabled"])) in (1, 2):
        parts.append({"name": "c1_outlet_y_drop", "file": "c1_outlet_y_drop.SLDPRT",
                      "R": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), "o": (0.0, 0.0, 0.0)})
    # the chamber's stub end (kiln_gas_inlet) is kiln.SLDPRT's back face (kiln_back, z_cfd0)
    se = sec["stub_end"]
    p_ch = (0.0, -fk * se[0], lay["z_chamber_floor"] + se[1])
    p_kl = tuple(ok[i] + kl["z_cfd0"] * Rk[2][i] for i in range(3))
    joints.append({"what": "kiln_inlet_chamber kiln_gas_inlet -> kiln kiln_back", "kind": "face",
                   "L": math.dist(p_ch, p_kl)})
    return {"parts": parts, "joints": joints, "y_arm": y_arm, "z_arm": z_arm}


def meal_routes(g):
    """The meal pipes in the tower (user, 24 Nov 2026), string 1 then its
    mirror, in the plant frame: each a polyline from a dust outlet (or
    C1's) to where its meal goes, D from meal_pipes(). The rules of
    plant_topology_2d (14 Oct 2026), laid in 3D on tower_layout():
      C1 (both of the twin) -> R2, C3's CFD outlet pipe, one from each side
         (+-x, across R2's bend towards C2);
      C2 -> R3 (C4's outlet pipe), C3 -> R4 (C5's): each stands over that
         pipe; it leaves at once (drop_over_riser) at the meal slope away
         from the riser's bend, clears the riser's inclined roof, drops
         side_L beside the pipe, and runs in at the slope to its wall
         entry_up over the roof below;
      C4 -> the calciner's meal pipe on its side (its end face), straight
         after c4_drop;
      C5 -> the calciner's throat (user, 24 Nov 2026: "boğaz"), its wall
         at mid height on C5's side, straight after c5_drop.
    Each run's slope from the horizontal; the straight runs have to be
    min_slope or steeper. Points end r past the target (into it)."""
    mr, lay, tl = g["meal_route"], layout(g), tower_layout(g)
    mp = meal_pipes(g)
    tp = tower_placement(g)
    cal_in = calciner_inlets(g)["meal"]
    sec = chamber_section(g)
    slope = math.radians(v(g["cyclone_domain"]["meal_slope"]))
    ts = math.tan(slope)
    cols = tl["cols"]
    c = {n: cyclone(g, f"C{n}") for n in range(1, 6)}
    tw = c1_twin(g)
    twin = next(q for q in tp["parts"] if q["name"] == "C1_twin_1")

    def unit(a, b):
        d = (b[0] - a[0], b[1] - a[1])
        n = math.hypot(*d)
        return (d[0] / n, d[1] / n)

    entry = {}                 # the last into_riser's box (kept on the pipe for the assembly)

    # the column's own x: +x turned with the column (tower_c4_dir_deg 90 deg: +x itself), what `want_x` sides mean
    ph_c = math.radians(v(g["layout"]["tower_c4_dir_deg"]) - 90.0)
    ex = (math.cos(ph_c), math.sin(ph_c))

    def into_riser(name, p0, drop, below, want_x=None, D=None):
        """p0 the dust outlet; below: the cyclone whose outlet pipe takes
        the meal; want_x: the x side (+-1) of the riser the pipe comes down on (None: the side the dust outlet is on).
        The meal ends in a dispersion box on that pipe's wall (dispersion_box():
        a cube, its mid height entry_up over the roof below) through a vertical
        run down onto the box's top face centre."""
        A, rp = cols[below], 0.5 * c[below]["D_vortex"]
        D = mp[int(name[1])]["D"] if D is None else D
        # user 28 Nov 2026: the meal pipe passes the riser's side face (across the elbow's duct direction),
        # neither the elbow's side nor its back: away = that side's unit vector on the x side asked for
        part_el = next(q for q in tp["parts"] if q["name"] == f"C{below - 1}_1")
        e_el = (part_el["R"][0][0], part_el["R"][0][1])
        away = (-e_el[1], e_el[0])
        toward = (away[0] * (p0[0] - A[0]) + away[1] * (p0[1] - A[1])) if want_x is None else (away[0] * ex[0] + away[1] * ex[1]) * want_x
        if toward < 0.0:
            away = (-away[0], -away[1])
        # entry_up over the roof's casing (its outer face: the cyclone below's stack; user, 30 Nov 2026: the box
        # stood in C5's roof steel once its depth counted from the riser's casing), not its hot face
        z_in = lay["z_roof"][below] + c[below]["lining"]["thickness"] + v(mr["entry_up"])
        # the depth counts from the riser's casing (R(below-1)'s stack, the cyclone it feeds: user, 30 Nov
        # 2026), so the pipe stands outside the steel, as the calciner's (d11a302) and R1's
        wt = riser_lining(g, below - 1, 2.0 * rp)["thickness"]
        box = dispersion_box(g, rp, D, 0.0, wall_t=wt)
        box = dispersion_box(g, rp, D, z_in - 0.5 * box["height"], wall_t=wt)
        pipe = (A[0] + away[0] * box["rho_pipe"], A[1] + away[1] * box["rho_pipe"])
        # the elbow of the riser R(below-1) above the pipe (its sides D / width0 wide, down to its seam
        # `drop` under the roof of C(below-1)): the meal pipe comes down outboard of it by riser_clear
        # (user 28 Nov 2026: the pipes touched the elbows), then in to the box under the seam
        rs_el = lay["riser"][below - 1]
        z_seam = lay["z_roof"][below - 1] - rs_el["drop"]
        r_p = 0.5 * D
        clr = v(mr["riser_clear"])
        # the elbow's inclined duct in plan: a strip hw wide along the duct's axis (the cyclone C(below-1)'s
        # level-duct direction in the plant frame) from the riser's axis to its barrel; and that barrel
        part = next(q for q in tp["parts"] if q["name"] == f"C{below - 1}_1")
        e_d = (part["R"][0][0], part["R"][0][1])
        hw = 0.5 * max(rs_el["width0"], 2.0 * rp)
        s_len = rs_el["run"] + rs_el["level"] + 0.5 * c[below - 1]["D_barrel"]
        barrel = cols[below - 1]
        Rb = 0.5 * c[below - 1]["D_barrel"]

        def free(t):
            qx, qy = A[0] + away[0] * t, A[1] + away[1] * t
            sd = max(0.0, min(s_len, (qx - A[0]) * e_d[0] + (qy - A[1]) * e_d[1]))
            dd = math.hypot(qx - A[0] - sd * e_d[0], qy - A[1] - sd * e_d[1])
            return dd >= hw + r_p + clr and math.hypot(qx - barrel[0], qy - barrel[1]) >= Rb + r_p + clr

        qx, qy = p0[0] - A[0], p0[1] - A[1]
        sd0 = max(0.0, min(s_len, qx * e_d[0] + qy * e_d[1]))
        if want_x is None and math.hypot(qx - sd0 * e_d[0], qy - sd0 * e_d[1]) < hw + r_p:
            raise ValueError(f"meal_routes {name}: the dust outlet's pipe starts over the riser's elbow duct "
                             f"(turn the cyclones further: layout.tower_swing_deg / tower_swing_c2_deg)")
        far = box["rho_pipe"]
        while not free(far):
            far += 0.01
            if far > rp + 8.0:
                raise ValueError(f"meal_routes {name}: no clear lane past the riser's elbow")
        p1 = (p0[0], p0[1], p0[2] - drop)
        pts_t = []
        # fewest bends (user 28 Nov 2026): the pipe stands on the box's top face where the clear lane is, when
        # that lane is on the face (its outer edge), so one slanted run and one vertical run; only a lane
        # beyond the face needs the way back in
        if far <= box["rho_out"] - r_p + 0.02:                    # (a pipe flush with the face, to 2 cm)
            pipe = (A[0] + away[0] * far, A[1] + away[1] * far)
            far = box["rho_pipe"]
        if far > box["rho_pipe"] + 1e-9:
            far_xy = (A[0] + away[0] * far, A[1] + away[1] * far)
            h_far = math.hypot(far_xy[0] - p1[0], far_xy[1] - p1[1])
            z_a = p1[2] - h_far * ts
            z_b = min(z_a, z_seam - clr)                           # the vertical run ends under the elbow's seam
            z_c = z_b - (far - box["rho_pipe"]) * ts                # then in at the meal slope to the box's pipe
            z_end = box["z_top"] - 0.1
            if z_c <= z_end + 0.2:
                raise ValueError(f"meal_routes {name}: no room to clear the riser's elbow and drop onto the box "
                                 f"(far {far:.2f}, run to it {h_far:.2f} m ends at z {z_a:.2f}, elbow seam clear {z_b:.2f}, "
                                 f"back in to {z_c:.2f}, box top {z_end:.2f})")
            pts_t = [(far_xy[0], far_xy[1], z_a)]
            if z_b < z_a - 1e-9:
                pts_t.append((far_xy[0], far_xy[1], z_b))
            pts_t.append((pipe[0], pipe[1], z_c))
        h = math.hypot(pipe[0] - p1[0], pipe[1] - p1[1])
        # the last vertical run onto the box at least box_vertical_min: the slanted run is meal_slope or
        # shallower (down to min_slope) so that the bend stands that high over the box
        ts_run = ts if h < 1e-9 else min(ts, (p1[2] - box["z_top"] - v(mr["box_vertical_min"])) / h)
        if ts_run < math.tan(math.radians(v(mr["min_slope"]))) - 1e-9:
            raise ValueError(f"meal_routes {name}: no room for a {v(mr['box_vertical_min']):g} m vertical run onto "
                             f"the box under a run at min_slope (plan run {h:.2f} m, drops from z {p1[2]:.2f} to the box top "
                             f"{box['z_top']:.2f}: {p1[2] - box['z_top']:.2f} m)")
        p2 = (pipe[0], pipe[1], p1[2] - h * ts_run)
        p3 = (pipe[0], pipe[1], box["z_top"] - v(mr["box_entry_into"]))          # into the box, the pipe's outer edge kept over the ramp floor
        if not pts_t and p3[2] >= p2[2]:
            raise ValueError(f"meal_routes {name}: no room to drop onto the dispersion box ({p2[2]:.2f} <= {p3[2]:.2f})")
        entry.clear()
        entry.update({"box": box, "A": A, "away": away, "R": rp, "z_in": z_in, "toward_bend": away[0] * e_el[0] + away[1] * e_el[1]})
        return [p0, p1] + (pts_t if pts_t else [p2]) + [p3]

    pipes = []
    # C1: the twin's two C1 (its frame turned as tower_placement turned it); user 28 Nov 2026: their pipes
    # join in a Y over the box, one trunk (the two flows' bore) down onto the one box on R2's side face
    d_c1 = 0.5 * tw["spacing"]
    outs = [tuple(twin["o"][k] + sx * d_c1 * twin["R"][0][k] for k in range(3)) for sx in (-1.0, 1.0)]
    mid = tuple(0.5 * (outs[0][k] + outs[1][k]) for k in range(3))
    D1, Dt = mp[1]["D"], mp[1]["D"] * math.sqrt(2.0)
    t_pts = into_riser("C1", mid, v(mr["drop"]), 3, math.copysign(1.0, (mid[0] - cols[3][0]) * ex[0] + (mid[1] - cols[3][1]) * ex[1]), D=Dt)
    t_entry = dict(entry)
    J_xy = t_pts[2][:2]
    drop1 = v(mr["drop"])
    p1s = [(o[0], o[1], o[2] - drop1) for o in outs]
    # the farther branch falls at y_slope_deg (the nearer one steeper): the junction as high as the slope allows,
    # clear of R2's elbow under it
    ts_y = math.tan(math.radians(v(mr["y_slope_deg"])))
    z_J = min(p1[2] - math.hypot(J_xy[0] - p1[0], J_xy[1] - p1[1]) * ts_y for p1 in p1s)
    J = (J_xy[0], J_xy[1], z_J)
    if z_J <= t_pts[-1][2] + 0.2:
        raise ValueError("meal_routes C1: no room for the Y's trunk over the box")
    for o, p1 in zip(outs, p1s):
        pipes.append({"name": "C1_out" if o[0] > mid[0] else "C1_in", "stage": 1, "to": "the Y over R2's box",
                      "pts": [o, p1, J]})
    pipes.append({"name": "C1", "stage": 1, "D": Dt, "to": "R2 (C3 outlet pipe), one entry",
                  "pts": [J] + t_pts[3:], "entry": t_entry})
    # C2 -> R3 over C4, C3 -> R4 over C5: away from the bend (towards the cyclone above it)
    for n, below, bend_to in ((2, 4, 3), (3, 5, 4)):
        p0 = cols[n] + (lay["z_dust"][n],)
        pts = into_riser(f"C{n}", p0, v(mr["drop_over_riser"]), below)
        # the dust outlet is off the riser by the swing: its pipe never crosses the riser's roof; the
        # clearance kept is the outlet pipe's wall to the riser's wall, in plan
        rs = lay["riser"][n + 1]
        clear = math.hypot(p0[0] - cols[below][0], p0[1] - cols[below][1]) - 0.5 * rs["D"] - 0.5 * mp[n]["D"]
        if clear < v(mr["riser_clear"]):
            raise ValueError(f"meal_routes C{n}: the dust outlet's pipe is {clear:.2f} m off the riser under it, "
                             f"under riser_clear (turn C{n} further: layout.tower_swing_deg)")
        pipes.append({"name": f"C{n}", "stage": n, "to": f"R{n + 1} (C{below} outlet pipe)",
                      "pts": pts, "riser_clearance": clear, "entry": dict(entry)})
    # C4 -> the calciner's dispersion box on this side (+x): straight down to
    # c4_entry_run over its vertical pipe's top face, then vertically 0.1 m into that pipe
    p0 = cols[4] + (lay["z_dust"][4],)
    p1 = (p0[0], p0[1], p0[2] - v(mr["c4_drop"]))
    z0 = lay["z_calciner_throat"]
    e = (cal_in["end"][0], 0.0, z0 + cal_in["end"][1])
    pipes.append({"name": "C4", "stage": 4, "to": "calciner dispersion box",
                  "pts": [p0, p1, (e[0], e[1], e[2] + v(mr["c4_entry_run"])), (e[0], e[1], e[2] - v(mr["c4_into_pipe"]))]})
    # C5 -> the calciner's throat: a dispersion box on its wall at mid height, towards C5
    # (user 28 Nov 2026: every meal inlet gets the box); the pipe ends in a vertical run onto it
    cal = calciner(g)
    p0 = cols[5] + (lay["z_dust"][5],)
    p1 = (p0[0], p0[1], p0[2] - v(mr["c5_drop"]))
    u = unit((0.0, 0.0), cols[5])
    r5 = 0.5 * mp[5]["D"]
    z_mid = z0 + 0.5 * cal["z_throat_top"] - v(mr["c5_box_below_mid"])
    box = dispersion_box(g, cal["r_throat"], mp[5]["D"], 0.0)
    box = dispersion_box(g, cal["r_throat"], mp[5]["D"], z_mid - 0.5 * box["height"])
    P = (box["rho_pipe"] * u[0], box["rho_pipe"] * u[1])
    # user 28 Nov 2026: one bend only. The slanted run goes straight on to the box: its axis meets the top face
    # at the box's pipe position P (the run's slope from p1 to P), and it goes c5_into_box on, the macro cutting
    # its end flat on the top face (meal_pipes.bas, C5_CAP_Z): no stub, no second bend
    h1 = math.hypot(P[0] - p1[0], P[1] - p1[1])
    dz = p1[2] - box["z_top"]
    if dz <= 0.0:
        raise ValueError("meal_routes C5: no room to drop onto the throat's dispersion box")
    ts5 = dz / h1
    d_in = v(mr["c5_into_box"])
    pe = (P[0] + (P[0] - p1[0]) / h1 * d_in / ts5, P[1] + (P[1] - p1[1]) / h1 * d_in / ts5, box["z_top"] - d_in)
    pipes.append({"name": "C5", "stage": 5, "to": "calciner throat dispersion box", "pts": [p0, p1, pe],
                  "cap_z": box["z_top"],
                  "entry": {"box": box, "A": (0.0, 0.0), "away": u, "R": cal["r_throat"], "z_in": z_mid}})

    lo = v(mr["min_slope"])
    for q in pipes:
        q["D"] = q.get("D", mp[q["stage"]]["D"])
        q["string"] = 1
        sl = []
        for a_, b_ in zip(q["pts"], q["pts"][1:]):
            h = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
            sl.append(math.degrees(math.atan2(a_[2] - b_[2], h)))
        q["slopes"] = sl
        if min(sl) < lo - 1e-9:
            raise ValueError(f"meal_routes {q['name']}: a run at {min(sl):.1f} deg, under {lo:g}")
    out = list(pipes)
    for q in pipes:
        m = dict(q)
        m["string"] = 2
        m["pts"] = [(-p[0], p[1], p[2]) for p in q["pts"]]
        if "entry" in q:
            e_ = q["entry"]
            m["entry"] = dict(e_, A=(-e_["A"][0], e_["A"][1]), away=(-e_["away"][0], e_["away"][1]))
        out.append(m)
    return out


def tertiary_air_duct(g):
    """The tertiary air duct as the plant has it (user, 30 Nov 2026: ONE smooth swept solid, no separate bends or pipes), in
    the plant frame: from the hood mouth's outlet face (kiln_flame's tertiary_air_out, carried by the kiln_outlet part's
    placement) along the mouth's axis and _ta_line()'s corners (each turned by a tangent arc), level into the stub, r past the
    inlet's face. "path": the dense centreline. Also the clearance of the path to the kiln's tyres."""
    tp = tower_placement(g)
    k = next(q for q in tp["parts"] if q["name"] == "kiln_outlet")
    f = kiln_flame(g)
    face = next(q for q in f["faces"] if q[0] == "tertiary_air_out")
    P0 = tuple(k["o"][j] + sum(face[1][i] * k["R"][i][j] for i in range(3)) for j in range(3))
    d0 = tuple(sum(face[2][i] * k["R"][i][j] for i in range(3)) for j in range(3))
    Bw = tuple(P0[j] - f["L_ta"] * d0[j] for j in range(3))          # where the axis crosses the hood's back wall
    ln = _ta_line(g, Bw)
    if max(abs(ln["d0"][j] - d0[j]) for j in range(3)) > 1e-9:
        raise ValueError("tertiary_air_duct: the mouth's axis is not the duct's line")
    r, E, tE = ln["r"], ln["E"], ln["tE"]
    Eend = tuple(E[j] + r * tE[j] for j in range(3))
    corners = [P0] + list(ln["C"]) + [Eend]
    pts, ts = _fillet_path(corners, ln["R"], step=0.05)
    length = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
    kr = kiln_rotax(g)
    clear = []
    for zt in (kr["z_tyre_inlet"], kr["z_tyre_outlet"]):
        Q = np.array([k["o"][j] + zt * k["R"][2][j] for j in range(3)])
        clear.append(float(np.linalg.norm(pts - Q, axis=1).min()) - r - kr["r_tyre"])
    run_L = math.dist(P0, ln["C"][0]) - ts[1]                             # the mouth's straight, to the first arc
    # the wall (yaml tertiary_air_duct.lining_*): radii outward from the bore; the bends' share of the path (each corner's arc R x turn)
    c = g["tertiary_air_duct"]
    t_br, t_bd, t_sh = v(c["lining_brick_t"]), v(c["lining_board_t"]), v(c["shell_t"])
    t_bc = v(c["lining_bend_castable_t"])
    # the wall's flat start disc (radius r_shell) lies wholly inside the hood: the back wall is tilted against the axis by `tilt`
    tilt = math.acos(max(-1.0, min(1.0, -sum(a * b for a, b in zip(f["ta_dir"], f["Hd"])))))
    Mw = tuple(Bw[j] - (t_br + t_bd + t_sh + r) * math.tan(tilt) * d0[j] - 0.02 * d0[j] for j in range(3))
    t_bi = t_br + t_bd - t_bc                                              # the bends' insulation: the shell keeps one OD
    if t_bi < 0.0:
        raise ValueError("tertiary_air_duct: the bends' castable is thicker than the straight's brick and board")
    arcs = 0.0
    for q in range(1, len(corners) - 1):
        u0 = np.array(corners[q]) - np.array(corners[q - 1])
        u1 = np.array(corners[q + 1]) - np.array(corners[q])
        th = math.acos(max(-1.0, min(1.0, float(u0 @ u1) / float(np.linalg.norm(u0) * np.linalg.norm(u1)))))
        arcs += ln["R"] * th
    lining = {"r_hot": r, "r_board": r + t_br, "r_shell_in": r + t_br + t_bd, "r_shell": r + t_br + t_bd + t_sh,
              "brick_t": t_br, "board_t": t_bd, "shell_t": t_sh, "bend_castable_t": t_bc, "bend_insul_t": t_bi,
              "L_bends": arcs, "L_straight": length - arcs,
              "L_mouth": float(np.linalg.norm(np.array(P0) - np.array(Mw)))}
    return {"D": 2.0 * r, "start": P0, "mouth_start": Mw, "end": E, "d": d0, "C": ln["C"], "ts": ts, "corners": corners, "R": ln["R"], "tE": tE, "path": pts, "length": length,
            "run_L": run_L, "tyre_clearance": tuple(clear), "run_slope_deg": math.degrees(math.asin(d0[2])),
            "x_max": float(np.abs(pts[:, 0]).max()), "volume": math.pi * r * r * length, "lining": lining}


def _polyline_bodies(prefix, pts, r, rgb):
    """Each run of a polyline a cylinder of radius r, lengthened at a bend
    by r tan(turn / 2) so the two runs close the bend's outside; kinds and
    fields as cooler_body()."""
    bodies = []
    dirs = []
    for a, b in zip(pts, pts[1:]):
        d = [b[k] - a[k] for k in range(3)]
        n = math.sqrt(sum(x * x for x in d))
        dirs.append((tuple(x / n for x in d), n))
    for i, (u, n) in enumerate(dirs):
        e0 = e1 = 0.0
        if i > 0:
            cosT = max(-1.0, min(1.0, sum(x * y for x, y in zip(dirs[i - 1][0], u))))
            e0 = r * math.tan(0.5 * math.acos(cosT))
        if i < len(dirs) - 1:
            cosT = max(-1.0, min(1.0, sum(x * y for x, y in zip(u, dirs[i + 1][0]))))
            e1 = r * math.tan(0.5 * math.acos(cosT))
        base = tuple(pts[i][k] - e0 * u[k] for k in range(3))
        L = n + e0 + e1
        end = tuple(base[k] + L * u[k] for k in range(3))
        half = tuple(r * math.sqrt(max(0.0, 1.0 - x * x)) for x in u)
        lo = tuple(min(p, e) - h for p, e, h in zip(base, end, half))
        hi = tuple(max(p, e) + h for p, e, h in zip(base, end, half))
        bodies.append({"name": f"{prefix}_{i + 1}", "kind": "cyl",
                       "p": base + u + (r, L), "V": math.pi * r * r * L, "box": lo + hi, "rgb": rgb})
    return bodies


def tertiary_air_duct_bodies(g):
    """ta_duct.bas's bodies: the duct's flow bore, ONE swept solid (kind "tsweep": a circle swept along a smooth curve through the
    path's points, in the frame whose z is the mouth's axis), its wall (lining, shell: kind "twall"), the expansion bands on the shell
    and the trestles under it."""
    t = tertiary_air_duct(g)
    r, P0, s_, pts = 0.5 * t["D"], np.array(t["start"]), np.array(t["d"]), t["path"]
    zhat = np.array([0.0, 0.0, 1.0])
    m_ = np.cross(zhat, s_)
    m_ /= np.linalg.norm(m_)
    a_ = np.cross(s_, m_)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    # the sweep's N_SWEEP points, even along the path's length (closer to SolidWorks' spline than a curvature weighting), the ends kept
    tg = np.gradient(pts, axis=0)
    tg /= np.linalg.norm(tg, axis=1)[:, None]
    kap = np.zeros(len(pts))
    kap[1:-1] = np.linalg.norm(tg[2:] - tg[:-2], axis=1) / (cum[2:] - cum[:-2])
    wgt = np.concatenate([[0.0], np.cumsum(0.5 * (kap[1:] + kap[:-1]) * 0.0 * seg + seg)])
    nodes = np.interp(np.linspace(0.0, wgt[-1], N_SWEEP), wgt, cum)
    cps = np.stack([np.interp(nodes, cum, pts[:, c]) for c in range(3)], axis=1) - P0
    canon = np.stack([cps @ m_, cps @ a_, cps @ s_], axis=1)
    flat = [float(x) for q in canon for x in q]
    head = tuple(P0) + tuple(s_) + tuple(m_) + tuple(flat)
    duct = {"name": "ta_duct_1", "kind": "tsweep", "p": head + (r,),
            "V": math.pi * r * r * t["length"], "box": _tube_box(pts, r), "rgb": (0.66, 0.68, 0.71)}
    # the wall: the path is straight runs and circular arcs (_fillet_path), so each layer is built exactly: a hollow cylinder (kind "tring")
    # per straight and a hollow torus segment (kind "twb") per arc, the lining (flow bore to the shell's inside) and the steel shell
    lw = t["lining"]
    walls = (_ta_wall_segments(t, "ta_lining", lw["r_hot"], lw["r_shell_in"], (0.80, 0.45, 0.30))
             + _ta_wall_segments(t, "ta_shell", lw["r_shell_in"], lw["r_shell"], (0.66, 0.68, 0.71)))
    rs = lw["r_shell"]
    return [duct] + walls + _ta_bands(g, pts, cum, rs) + _ta_towers(g, pts, rs)


def _ta_wall_segments(t, name, ri, ro, rgb):
    """One wall layer of the tertiary air duct, between the radii ri and ro round the path's centreline: its corners and arcs as
    _fillet_path() turns them (tangent length ts[q] at corner q, arc radius R): a hollow cylinder (kind "tring": base, axis, ri, ro,
    width) per straight run and a hollow torus segment (kind "twb": the tbend's fields of the outer radius, then ri and the inner's
    canonical box) per arc."""
    c = [np.array(q, float) for q in t["corners"]]
    ts, R = t["ts"], t["R"]
    m = len(c) - 1
    us = [(c[i + 1] - c[i]) / np.linalg.norm(c[i + 1] - c[i]) for i in range(m)]
    out = []
    for q in range(m):
        a = c[q] + us[q] * ts[q]
        b = c[q + 1] - us[q] * ts[q + 1]
        if q == 0:                                       # the hood mouth's own stub (kiln_flame's tertiary_air_mouth, L_ta outside the hood) is part of the wall
            a = np.array(t["mouth_start"], float)
        w = float(np.linalg.norm(b - a))
        if w > 1e-9:
            half = ro * np.sqrt(np.maximum(0.0, 1.0 - us[q] * us[q]))
            out.append({"name": f"{name}_s{q + 1}", "kind": "tring",
                        "p": tuple(float(x) for x in a) + tuple(float(x) for x in us[q]) + (ri, ro, w),
                        "V": math.pi * (ro * ro - ri * ri) * w,
                        "box": tuple(float(x) for x in np.minimum(a, b) - half) + tuple(float(x) for x in np.maximum(a, b) + half), "rgb": rgb})
        if q + 1 < m:                                    # the arc at corner q + 1
            ph = math.acos(max(-1.0, min(1.0, float(us[q] @ us[q + 1]))))
            if ph > 1e-9:
                A = c[q + 1] - us[q] * ts[q + 1]
                mm = (us[q + 1] - us[q] * math.cos(ph)) / math.sin(ph)
                rec = _rec_tbend(A, us[q], mm, R, ph, ro)
                cbi = _bend_box((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), R, ph, ri)
                out.append({"name": f"{name}_a{q + 1}", "kind": "twb", "p": rec["p"] + (ri,) + tuple(float(x) for x in cbi),
                            "V": math.pi * (ro * ro - ri * ri) * R * ph, "box": rec["box"], "rgb": rgb})
    return out


def _cyl_rec(name, a, b, rr, rgb):
    dv = np.array(b, float) - np.array(a, float)
    Ln = float(np.linalg.norm(dv))
    u = dv / Ln
    half = rr * np.sqrt(np.maximum(0.0, 1.0 - u * u))
    lo = np.minimum(a, b) - half
    hi = np.maximum(a, b) + half
    return {"name": name, "kind": "cyl", "p": tuple(float(x) for x in a) + tuple(float(x) for x in u) + (rr, Ln),
            "V": math.pi * rr * rr * Ln, "box": tuple(float(x) for x in lo) + tuple(float(x) for x in hi), "rgb": rgb}


def _ta_bands(g, pts, cum, r):
    """The duct's expansion-joint bands (kind "tring": base, axis, inner r, outer r, width; hollow rings round the duct, outside
    the bore wall; user, 30 Nov 2026: as the reference image), band_first on at band_spacing along the path, the ring's axis the
    path's tangent there; none within 2 m of the path's end."""
    c = g["tertiary_air_duct"]
    w, tb = v(c["band_width"]), v(c["band_thickness"])
    ro = r + tb
    out = []
    k, sc = 0, v(c["band_first"])
    tg = np.gradient(pts, axis=0)
    tg /= np.linalg.norm(tg, axis=1)[:, None]
    while sc + 0.5 * w <= cum[-1] - 2.0:
        k += 1
        i = int(np.searchsorted(cum, sc))
        d = tg[i]
        base = pts[i] - 0.5 * w * d
        end = base + w * d
        half = ro * np.sqrt(np.maximum(0.0, 1.0 - d * d))
        out.append({"name": f"ta_band_{k}", "kind": "tring",
                    "p": tuple(float(x) for x in base) + tuple(float(x) for x in d) + (r, ro, w),
                    "V": math.pi * (ro * ro - r * r) * w,
                    "box": tuple(float(x) for x in np.minimum(base, end) - half) + tuple(float(x) for x in np.maximum(base, end) + half),
                    "rgb": (0.48, 0.50, 0.53)})                          # darker grey than the duct
        sc += v(c["band_spacing"])
    return out


def _ta_towers(g, pts, r):
    """The duct's trestles (user, 30 Nov 2026: four vertical square profiles, square frames round them between; envelope bodies,
    no structural analysis), where the path is at least tower_min_x from the kiln's axis (x), at least tower_spacing apart along
    y; of those sites tower_count at most, the two end ones kept: four legs (square tower_member, on the corners of a tower_w
    square under the duct) from the ground to the top plate, a square frame of four beams between them every tower_ring_spacing
    up from the ground (the top one under the plate), X braces in every panel of each face, the top plate and the duct's
    saddle block."""
    c = g["tertiary_air_duct"]
    zg = v(c["ground_z"])
    tw, mb, tp_, rs = v(c["tower_w"]), v(c["tower_member"]), v(c["tower_plate_t"]), v(c["tower_ring_spacing"])
    br = v(c["tower_brace_r"])
    sw, sl, sh = v(c["portal_saddle_w"]), v(c["portal_saddle_l"]), v(c["portal_saddle_h"])
    xmin, sp, nmax = v(c["tower_min_x"]), v(c["tower_spacing"]), int(v(c["tower_count"]))
    grey = (0.66, 0.68, 0.71)                               # metallic grey, as the duct (user, 30 Nov 2026)
    ys, xs, zs = pts[::-1, 1], pts[::-1, 0], pts[::-1, 2]            # y falls along the path
    placed = []
    for y in np.arange(ys[-1] - 2.0, ys[0] + 2.0, -0.25):
        if not ys[0] < y < ys[-1] or any(abs(y - q) < sp for q in placed):
            continue
        if abs(float(np.interp(y, ys, xs))) < xmin:
            continue
        placed.append(float(y))
    if len(placed) > nmax:                               # more sites than trestles: keep the end ones, the rest evenly between
        placed = [placed[int(round(q))] for q in np.linspace(0, len(placed) - 1, nmax)]
    out = []

    def bx(name, x0, x1, y0, y1, z0, z1):
        out.append({"name": name, "kind": "box", "p": (x0, x1, y0, y1, z0, z1), "V": (x1 - x0) * (y1 - y0) * (z1 - z0),
                    "box": (x0, y0, z0, x1, y1, z1), "rgb": grey})

    for n, y in enumerate(placed, start=1):
        xa, za = float(np.interp(y, ys, xs)), float(np.interp(y, ys, zs))
        top = za - r - 0.08                                  # the saddle's top, just under the bore (the path may slope under it)
        sb = top - sh
        pb = sb - tp_                                        # the plate's bottom = the legs' top
        if pb <= zg + rs:
            raise ValueError(f"tertiary_air_duct: trestle {n} at y = {y:.1f} m: no height under the duct")
        h = 0.5 * tw                                         # the legs' centres at +-h
        bx(f"ta_tower_{n}_saddle", xa - 0.5 * sw, xa + 0.5 * sw, y - 0.5 * sl, y + 0.5 * sl, sb, top)
        hp = h + 0.5 * mb
        bx(f"ta_tower_{n}_plate", xa - hp, xa + hp, y - hp, y + hp, pb, sb)
        for q, (i, j) in enumerate(((1, 1), (1, -1), (-1, -1), (-1, 1)), start=1):
            bx(f"ta_tower_{n}_leg_{q}", xa + i * h - 0.5 * mb, xa + i * h + 0.5 * mb, y + j * h - 0.5 * mb, y + j * h + 0.5 * mb, zg, pb)
        levels = list(np.arange(zg + rs, pb - 0.5 * rs, rs)) + [pb - mb]       # the frames' bottoms; the top one under the plate
        # X braces (user, 30 Nov 2026): in every panel of each face (ground to the first frame, frame to frame), two round
        # diagonals corner to corner in the face's plane through the legs' centre lines
        cs = ((1, 1), (1, -1), (-1, -1), (-1, 1))
        zp = [zg] + [z0 + mb for z0 in levels]                                 # a panel from zp[k] up to the next frame's bottom
        for k in range(len(levels)):
            za_, zb_ = zp[k], levels[k]
            for q in range(4):
                (i0, j0), (i1, j1) = cs[q], cs[(q + 1) % 4]
                pa0, pa1 = (xa + i0 * h, y + j0 * h), (xa + i1 * h, y + j1 * h)
                out.append(dict(_cyl_rec(f"ta_tower_{n}_x{k + 1}_{q + 1}a", (pa0[0], pa0[1], za_), (pa1[0], pa1[1], zb_), br, grey)))
                out.append(dict(_cyl_rec(f"ta_tower_{n}_x{k + 1}_{q + 1}b", (pa1[0], pa1[1], za_), (pa0[0], pa0[1], zb_), br, grey)))
        for k, z0 in enumerate(levels, start=1):
            z1 = z0 + mb
            for sgn, tag in ((1, "p"), (-1, "m")):           # between the legs' inner faces: two along x, two along y
                bx(f"ta_tower_{n}_f{k}_x{tag}", xa - h + 0.5 * mb, xa + h - 0.5 * mb, y + sgn * h - 0.5 * mb, y + sgn * h + 0.5 * mb, z0, z1)
                bx(f"ta_tower_{n}_f{k}_y{tag}", xa + sgn * h - 0.5 * mb, xa + sgn * h + 0.5 * mb, y - h + 0.5 * mb, y + h - 0.5 * mb, z0, z1)
    return out


def meal_dispersion_boxes(g):
    """The dispersion box (dispersion_box(): one design, the pipe's own
    bore) at each meal pipe's entry onto a wall, as meal_routes() lays them
    (C1 -> R2, C2 -> R3, C3 -> R4, C5 -> the calciner's throat, both strings).
    C4's meal goes into the calciner, whose CFD solid carries its boxes.
    Each: the oriented wedge's section frame (centre of its run on the floor,
    the outward unit vector u, width, run, height, slope, level lead-in) and
    the exact extents of its eight corners (the box as a polyhedron)."""
    out = []
    for q in meal_routes(g):
        e = q.get("entry")
        if e is None:
            continue
        b = e["box"]
        ax, ay = e["A"]
        ux, uy = e["away"]
        nx, ny = -uy, ux
        hw = 0.5 * b["width"]
        # the section polygon (s along u, z): floor level to the tangent plane, the ramp up to the back face's foot
        pts = [(b["rho_in"], b["z_bottom"]), (b["rho_flat"], b["z_bottom"]), (b["rho_out"], b["z_back_foot"])]
        if b["back_h"] > 1e-9:
            pts.append((b["rho_out"], b["z_top"]))
        pts.append((b["rho_in"], b["z_top"]))
        if b["back_h"] > 1e-9:
            raise NotImplementedError("a back face on the wedge body")
        corners = [(ax + ux * sr + nx * t, ay + uy * sr + ny * t, z) for sr, z in pts for t in (-hw, hw)]
        lo = tuple(min(c[k] for c in corners) for k in range(3))
        hi = tuple(max(c[k] for c in corners) for k in range(3))
        run = b["rho_out"] - b["rho_in"]
        tan = math.tan(math.radians(b["slope_deg"]))
        out.append({"name": f"dbox_{q['name']}_{q['string']}", "box": lo + hi, "away": (ux, uy), "dims": b,
                    "centre": (ax + ux * (b["rho_in"] + 0.5 * run), ay + uy * (b["rho_in"] + 0.5 * run)),
                    "run": run,
                    # the wedge body: the lead-in (rho_in .. R) at full height, the ramp beyond
                    "V": b["width"] * ((b["rho_flat"] - b["rho_in"]) * b["height"] + 0.5 * tan * b["run"] ** 2)})
    return out


def meal_pipe_bodies(g):
    """meal_pipes.bas's bodies: each run of meal_routes() a cylinder (the
    pipe's bore, D), lengthened at a bend by r tan(turn / 2) so the two
    runs close the bend's outside; kinds and fields as cooler_body()."""
    bodies = []
    ORANGE = (0.93, 0.55, 0.13)
    for q in meal_routes(g):
        bodies += _polyline_bodies(f"meal_{q['name']}_{q['string']}", q["pts"], 0.5 * q["D"], ORANGE)
    # a dispersion box at each wall entry: the wedge (level top, level lead-in, 60 deg floor ramp), kind "owedge"
    for b in meal_dispersion_boxes(g):
        d = b["dims"]
        cx, cy = b["centre"]
        ux, uy = b["away"]
        bodies.append({"name": b["name"], "kind": "owedge",
                       "p": (cx, cy, d["z_bottom"], ux, uy, d["width"], b["run"], d["height"], d["slope_deg"],
                             d["rho_flat"] - d["rho_in"]),
                       "V": b["V"], "box": b["box"], "rgb": (0.55, 0.55, 0.6)})
    return bodies


def cooler_fans(g):
    """One cooling fan per segment (user, 23 Nov 2026), hot end first: the
    segment's air (cooler_air) at fan_air_T, the pressure linear from
    fan_dp_first to fan_dp_last, sized by the fan laws as id_fan(): tip
    speed u = sqrt(2 dp / (rho psi)), wheel D2 = u / (pi n), eye
    D1 = sqrt(4 Q / (pi c0)); shaft power Q dp / eta."""
    b = g["cooler_body"]
    m = cooler_air(g)["m"]
    T = v(b["fan_air_T"])
    rho = 101325.0 * AIR_M / (R_GAS * T)
    n = v(b["fan_speed"]) / 60.0
    p0, p1 = v(b["fan_dp_first"]), v(b["fan_dp_last"])
    out = []
    for i, mi in enumerate(m):
        dp = p0 + (p1 - p0) * i / max(1, len(m) - 1)
        q = mi / rho
        u = math.sqrt(2.0 * dp / (rho * v(b["fan_pressure_coefficient"])))
        d2 = u / (math.pi * n)
        d1 = math.sqrt(4.0 * q / (math.pi * v(b["fan_eye_velocity"])))
        if d1 >= d2:
            raise ValueError(f"cooler_fans: fan {i + 1}'s eye ({d1:.2f} m) is not inside its wheel ({d2:.2f} m)")
        out.append({"m": mi, "q": q, "dp": dp, "rho": rho, "u_tip": u, "D2": d2, "D1": d1,
                    "b2": d1 * d1 / (4.0 * d2),               # the eye's meridional velocity kept to the tip
                    "P": q * dp / v(b["fan_efficiency"])})
    return out


def cooler_body(g):
    """The cooler's mechanical parts as simple envelopes (user, 23 Nov
    2026; cooler_body.bas builds them; not a CFD input): the casing round
    the CFD volume (cooler_cfd()), the undergrate housing with one
    compartment per segment, its air distribution plates, the cross bar
    lanes' hydraulic cylinders, a cooling fan per segment (volute, inlet
    cone, motor, duct into its compartment) and the roller crusher's
    housing at the discharge end. The cooler's frame (x along the grate
    from the hot end, y across, z up from the grate); the undergrate's
    floor on the plant's ground under the hood end.

    "bodies" as kiln_rotax(): kinds box (x0, x1, y0, y1, z0, z1) and cyl
    (base, unit axis, r, length)."""
    b, co, f = g["cooler_body"], cooler(g), cooler_cfd(g)
    kl, cp = kiln(g), cooler_placement(g)
    L, w, H, seg, n = co["length"], co["width"], co["casing_height"], co["segment_L"], co["segments"]
    w2 = 0.5 * w
    tc, tu, tp, tg = v(b["casing_wall_t"]), v(b["undergrate_wall_t"]), v(b["partition_t"]), v(b["grate_t"])
    # the ground: the plant's ground under the kiln's hood end (kiln_rotax),
    # its height under the grate along the cooler's up
    alpha = math.atan(v(g["kiln"]["slope"]) / 100.0)
    P_g = (0.0, -(v(g["layout"]["kiln_axis_z"]) - kl["L"] * math.sin(alpha)), kl["L"])
    U = cp["R"][2]
    h_u = sum((cp["o"][i] - P_g[i]) * U[i] for i in range(3))     # grate over the ground
    if h_u < 1.0:
        raise ValueError(f"cooler_body: the grate is {h_u:.2f} m over the ground, no room for the undergrate")
    zg = -h_u
    bodies = []

    def box(name, x0, x1, y0, y1, z0, z1, rgb):
        bodies.append({"name": name, "kind": "box", "p": (x0, x1, y0, y1, z0, z1),
                       "V": (x1 - x0) * (y1 - y0) * (z1 - z0),
                       "box": (x0, y0, z0, x1, y1, z1), "rgb": rgb})

    def cyl(name, base, axis, r, length, rgb):
        end = tuple(bb + length * a for bb, a in zip(base, axis))
        half = tuple(r * math.sqrt(max(0.0, 1.0 - a * a)) for a in axis)
        lo = tuple(min(p, e) - h for p, e, h in zip(base, end, half))
        hi = tuple(max(p, e) + h for p, e, h in zip(base, end, half))
        bodies.append({"name": name, "kind": "cyl", "p": tuple(base) + tuple(axis) + (r, length),
                       "V": math.pi * r * r * length, "box": lo + hi, "rgb": rgb})

    BLUE, STEEL, GREY, BRICK, CONCRETE = ((0.1, 0.16, 0.72), (0.62, 0.64, 0.66), (0.45, 0.46, 0.48),
                                          (0.72, 0.42, 0.30), (0.78, 0.77, 0.74))
    yo = w2 + tc                                   # the casing's outer side
    gc = g["cooler"]
    L_h = f["hrb_L"]
    Lt = L + L_h
    # casing over the grate: side walls, the back wall under the hood, the
    # roof past the hood's opening (round the vent duct)
    for nm, sy in (("m", -1.0), ("p", 1.0)):
        y0, y1 = sorted((sy * w2, sy * yo))
        box(f"casing_side_{nm}", 0.0, Lt, y0, y1, 0.0, H + tc, BRICK)
    box("casing_back", -tc, 0.0, -yo, yo, zg, H + tc, BRICK)
    x_h, x_v, r_v = co["hood_L"], f["vent_x"], 0.5 * f["vent_D"]
    box("casing_roof_1", x_h, x_v - r_v, -w2, w2, H, H + tc, BRICK)
    box("casing_roof_2", x_v + r_v, Lt, -w2, w2, H, H + tc, BRICK)
    box("casing_roof_3", x_v - r_v, x_v + r_v, -w2, -r_v, H, H + tc, BRICK)
    box("casing_roof_4", x_v - r_v, x_v + r_v, r_v, w2, H, H + tc, BRICK)
    # the casing's end wall past the HRB deck, ground to roof
    box("casing_end", Lt, Lt + tc, -yo, yo, zg, H + tc, BRICK)
    # the undergrate: air distribution plates under the grate line, the
    # housing's side walls and the partitions between the compartments
    box("grate_plates", 0.0, L, -w2, w2, -tg, 0.0, GREY)
    for nm, sy in (("m", -1.0), ("p", 1.0)):
        y0, y1 = sorted((sy * (yo - tu), sy * yo))
        box(f"undergrate_side_{nm}", 0.0, Lt, y0, y1, zg, 0.0, STEEL)     # on past the grate: the chute's sides
    for i in range(1, n + 1):                          # the last one: the chute's back wall
        box(f"partition_{i:02d}", i * seg - 0.5 * tp, i * seg + 0.5 * tp, -(yo - tu), yo - tu, zg, -tg, STEEL)
    # cross bar lanes' hydraulic cylinders (the brochure's 2 per line)
    n_l = max(1, round(w / (v(b["lane_unit_width"]) / v(b["frames_per_unit"]))))
    wl = w / n_l
    r_c, L_c, z_c = 0.5 * v(b["cylinder_D"]), v(b["cylinder_L"]), v(b["cylinder_z"])
    chambers = [int(v(b["cylinder_chamber_a"])), int(v(b["cylinder_chamber_b"]))][: int(v(b["cylinders_per_lane"]))]
    for k in range(n_l):
        y = -w2 + (k + 0.5) * wl
        for c in chambers:
            if not 2 <= c <= n:
                raise ValueError(f"cooler_body: a cylinder in chamber {c} (none in the first, {n} in all)")
            cyl(f"cylinder_{k + 1}_{c:02d}", ((c - 0.5) * seg - 0.5 * L_c, y, z_c), (1.0, 0.0, 0.0), r_c, L_c, BLUE)
    # a fan per segment on alternate sides, its axis along x: inlet cone
    # (hot end side), volute, shaft, motor; a duct from the volute across
    # into the compartment
    fans = cooler_fans(g)
    gap = v(b["fan_gap"])
    for i, fn in enumerate(fans):
        sy = -1.0 if i % 2 == 0 else 1.0
        nm = f"{i + 1:02d}"
        r_v_ = v(b["fan_volute_ratio"]) * 0.5 * fn["D2"]
        B = v(g["id_fan"]["volute_width_ratio"]) * fn["b2"]
        xc = (i + 0.5) * seg
        zc = zg + r_v_
        yc = sy * (yo + gap + r_v_)
        cyl(f"fan_volute_{nm}", (xc - 0.5 * B, yc, zc), (1.0, 0.0, 0.0), r_v_, B, BLUE)
        r_in = 0.5 * v(g["id_fan"]["cone_inlet_ratio"]) * fn["D1"]
        L_in = 0.5 * fn["D1"]
        cyl(f"fan_inlet_{nm}", (xc - 0.5 * B - L_in, yc, zc), (1.0, 0.0, 0.0), r_in, L_in, GREY)
        a_m = v(b["motor_side_ref"]) * (fn["P"] / 1.0e5) ** (1.0 / 3.0)
        L_m = v(b["motor_length_ratio"]) * a_m
        x_m = xc + 0.5 * B + 0.3
        cyl(f"fan_shaft_{nm}", (xc + 0.5 * B, yc, zc), (1.0, 0.0, 0.0), 0.06, 0.3, GREY)
        box(f"fan_motor_{nm}", x_m, x_m + L_m, yc - 0.5 * a_m, yc + 0.5 * a_m, zg, zg + a_m, GREY)
        a_d = math.sqrt(fn["q"] / v(b["fan_duct_velocity"]))
        if a_d > min(seg - tp, h_u - tg):
            raise ValueError(f"cooler_body: fan {i + 1}'s duct ({a_d:.2f} m) does not fit its compartment")
        zd = min(max(zc, zg + 0.5 * a_d), -tg - 0.5 * a_d)
        y0, y1 = sorted((sy * yo, yc))
        box(f"fan_duct_{nm}", xc - 0.5 * a_d, xc + 0.5 * a_d, y0, y1, zd - 0.5 * a_d, zd + 0.5 * a_d, STEEL)
        if x_m + L_m > (i + 1.5) * seg or xc - 0.5 * B - L_in < (i - 0.5) * seg:
            raise ValueError(f"cooler_body: fan {i + 1} runs into its neighbour on that side")
    # the clinker outlet: the HRB deck's rollers in line with the grate
    # (tops at z = 0, the last one hrb_drop lower), their geared motors off
    # the +y side; the chute under them between the undergrate's walls
    r_h, p_h, n_h = 0.5 * v(gc["hrb_roller_D"]), v(gc["hrb_pitch"]), int(v(gc["hrb_rollers"]))
    a_hm, L_hm = v(b["hrb_motor_side"]), v(b["hrb_motor_L"])
    for k in range(n_h):
        xr = L + (k + 0.5) * p_h
        zr = -r_h - (v(gc["hrb_drop"]) if k == n_h - 1 else 0.0)
        if zr - r_h < zg + 0.3:
            raise ValueError("cooler_body: the HRB's rollers reach the ground")
        cyl(f"hrb_roller_{k + 1}", (xr, -(yo - tu), zr), (0.0, 1.0, 0.0), r_h, 2.0 * (yo - tu), STEEL)
        cyl(f"hrb_shaft_{k + 1}", (xr, yo - tu, zr), (0.0, 1.0, 0.0), 0.12, tu + 0.4, GREY)
        box(f"hrb_motor_{k + 1}", xr - 0.5 * a_hm, xr + 0.5 * a_hm, yo + 0.4, yo + 0.4 + L_hm,
            zr - 0.5 * a_hm, zr + 0.5 * a_hm, BLUE)
    # the ground slab, open under the chute (the clinker falls through it to
    # the conveyor below; user, 23 Nov 2026)
    ys = yo + gap + 2.0 * max(v(b["fan_volute_ratio"]) * 0.5 * fn["D2"] for fn in fans) + 0.5
    yc_ = yo - tu                                      # the chute's inner sides
    box("ground_slab", -tc, L, -ys, ys, zg - 0.3, zg, CONCRETE)
    box("ground_slab_end", Lt, Lt + tc, -ys, ys, zg - 0.3, zg, CONCRETE)
    box("ground_slab_m", L, Lt, -ys, -yc_, zg - 0.3, zg, CONCRETE)
    box("ground_slab_p", L, Lt, yc_, ys, zg - 0.3, zg, CONCRETE)
    solid = bodies
    box_all = tuple(min(q["box"][i] for q in solid) for i in range(3)) + tuple(max(q["box"][i] for q in solid) for i in range(3, 6))
    return {"bodies": bodies, "box": box_all, "h_undergrate": h_u, "z_ground": zg, "lanes": n_l,
            "lane_w": wl, "fans": fans, "hrb_L": L_h,
            "h_undergrate_holderbank": 0.56 * w}


def _air_h(T, T_ref=298.15):
    """Dry air's sensible enthalpy [J/kg] from T_ref, cp of physics/shell.py
    (cp_air, a polynomial in T) integrated exactly."""
    c = (1034.09, -0.2849, 7.8173e-4, -4.9701e-7, 1.0777e-10)

    def H(t):
        return sum(ci * t ** (i + 1) / (i + 1) for i, ci in enumerate(c))
    return H(T) - H(T_ref)


def _air_T_of_h(h, lo=200.0, hi=2500.0):
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _air_h(mid) < h:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


@lru_cache(maxsize=None)
def _fuel_as_fired(path):
    from chemistry.fuel import fuel_fineness, fuel_particle_density, load_fuel_analysis
    a = load_fuel_analysis(path)
    return {"name": a.name, "source": a.source,
            "fineness": fuel_fineness(a), "particle_density": fuel_particle_density(a)}


def fuel_as_fired():
    """The twin's fuel as fired, for the flame CFD's coal inlet: its
    Rosin-Rammler fineness {d_mean, n, d_min, d_max} [m, -] and particle
    density [kg/m3]. Not geometry: the fuel analysis the twin config
    selects (configs/fuels/<fuel>.yaml `physical`, chemistry/fuel.py)."""
    from chemistry.fuel import configured_fuel_analysis_path
    out = _fuel_as_fired(str(configured_fuel_analysis_path()))
    return {**out, "fineness": dict(out["fineness"])}


def kiln_flame_boundaries(g):
    """The flame volume's boundary values, one per kiln_flame() face (CFD
    set-up input, kiln frame). Air streams from kiln_air_split() and the
    burner (kiln_burner()), the tertiary air from the calciner's boundary
    (calciner_boundaries()).

    The outlet seal's cold leak has no face of its own (user decision,
    23 Nov 2026): it enters with the secondary air through segment 1, at
    the mixed temperature (an enthalpy balance, dry air); listed apart in
    "streams". The local cold jet at the seal is not modelled.

    Each: {"kind": mass_flow_inlet | mass_flow_outlet | pressure_outlet,
    "m" [kg/s] (None: the solver's), "T" [K] (None: the solver's), "gas":
    air | None, "particles": {...} | None, "note"}. "streams" lists every
    stream in [kg/s]; "balance" in = out (the fuel burns into gas and
    ash, all leaving by the kiln gas outlet)."""
    b, h = g["kiln_burner"], g["kiln_hood"]
    split, ch = kiln_air_split(g), kiln_burner(g)
    ta = calciner_boundaries(g)["tertiary_air_inlet"]
    T0, T_sec = v(b["primary_air_T"]), v(h["secondary_air_T"])
    m_sec, m_seal = split["secondary"], split["seal"]
    m_in1 = m_sec + m_seal
    T_in1 = _air_T_of_h((m_sec * _air_h(T_sec) + m_seal * _air_h(T0)) / m_in1)
    fuel = v(b["fuel_flow"])
    fa = fuel_as_fired()
    streams = {
        "secondary_air": m_sec, "seal_leak": m_seal, "tertiary_air": ta["flow"],
        "axial_air": ch["m_axial"], "swirl_air": ch["m_swirl"], "conveying_air": ch["m_transport"],
        "coal": fuel,
    }
    m_in = sum(streams.values())
    m_ta_out = ta["flow"]
    bc = {
        "secondary_air_in": {"kind": "mass_flow_inlet", "m": m_in1, "T": T_in1, "gas": "air", "particles": None,
                             "note": "secondary air + the outlet seal's leak (no face of its own), mixed"},
        "tertiary_supply_in": {"kind": "mass_flow_inlet", "m": ta["flow"], "T": ta["T"], "gas": "air",
                               "particles": None, "note": "cooler segment 2: the tertiary air's supply"},
        "tertiary_air_out": {"kind": "mass_flow_outlet", "m": m_ta_out, "T": None, "gas": None, "particles": None,
                             "note": "to the calciner: the calciner's tertiary air inlet flow"},
        "kiln_gas_out": {"kind": "pressure_outlet", "m": None, "T": None, "gas": None, "particles": None,
                         "note": "0 Pa gauge (reference); carries the rest"},
        "coal_in": {"kind": "mass_flow_inlet", "m": ch["m_transport"], "T": T0, "gas": "air",
                    "particles": {"m": fuel, "T": T0, "density": fa["particle_density"], "size": {
                        "dist": "rosin_rammler", **fa["fineness"]}},
                    "note": "conveying air (not in the twin) + the petcoke"},
        "axial_in": {"kind": "mass_flow_inlet", "m": ch["m_axial"], "T": T0, "gas": "air", "particles": None,
                     "note": "the twin's primary air, axial share"},
        "swirl_in": {"kind": "mass_flow_inlet", "m": ch["m_swirl"], "T": T0, "gas": "air", "particles": None,
                     "note": "the twin's primary air, swirl share"},
    }
    names = {f[0] for f in kiln_flame(g)["faces"]}
    if set(bc) != names:
        raise ValueError(f"kiln_flame_boundaries: faces {sorted(names ^ set(bc))} without a value")
    return {"bc": bc, "streams": streams,
            "balance": {"in": m_in, "tertiary_out": m_ta_out, "kiln_gas_out": m_in - m_ta_out},
            "T_secondary_mixed": T_in1}


def chamber_section(g):
    """The chamber's x-z section (user sketch, 21 Nov 2026), x from the
    calciner axis (the kiln on +x), z up from the chamber's floor level
    (the kiln axis a over it at x = a, a = kiln D / 2 + the layout
    margin), the plan 2 a across (y):

    - the calciner's throat, D_throat, its walls x = +-r: the left one
      runs down to the ramp's top, the right one to the kiln's roof
      line; the chamber's top (the calciner's throat foot, user decision
      22 Nov 2026: the calciner sits on the roof, no throat extension)
      is the roof's highest point under the throat, at x = -r, so the
      throat in the chamber is only the wedge between the sloping roof
      and that level (0 at x = -r, 2 r tan(alpha) at x = +r);
    - the roof: the kiln tube's top line carried in at kiln.slope, from
      the mouth to x = -r; the left wall x = -r from the roof down to
      the ramp's top;
    - the floor: the ramp, ramp_deg from the throat's left wall to a
      foot ramp_foot long, the foot the kiln's bottom line carried in;
    - the mouth: the kiln's end face, square to its axis at x = a (its
      lips a R sin(alpha) either side of x = a), and on it the kiln
      tube's stub (mouth_stub_over_D D long; the kiln gas inlet is its
      end disc).
    The topology drawing (plant_topology_2d.bas) draws the mouth plumb
    at x = a; the R sin(alpha) = 0.07 m between the two is invisible
    at its scale."""

    kl, cal = kiln(g), calciner(g)
    kic = g["kiln_inlet_chamber"]
    a = 0.5 * kl["D"] + v(g["layout"]["chamber_margin"])
    R = 0.5 * kl["D"]
    r = 0.5 * cal["D_throat"]
    alpha = math.atan(0.01 * kl["slope"])
    ramp = math.radians(v(kic["ramp_deg"]))
    foot = v(kic["ramp_foot"])
    z_ax = a                                         # the kiln axis at x = a
    sa, ca, ta = math.sin(alpha), math.cos(alpha), math.tan(alpha)

    def roof(x):                                     # the kiln's top line
        return z_ax + R / ca + (a - x) * ta

    def bottom(x):                                   # the kiln's bottom line
        return z_ax - R / ca + (a - x) * ta

    lip_low = (a - R * sa, z_ax - R * ca)
    lip_up = (a + R * sa, z_ax + R * ca)
    toe = (a - foot, bottom(a - foot))
    ramp_top = (-r, toe[1] + (toe[0] + r) * math.tan(ramp))
    roof_left = (-r, roof(-r))
    height = roof_left[1]                            # the calciner's throat foot
    profile = [ramp_top, toe, lip_low, lip_up, roof_left]
    area = 0.5 * abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(profile, profile[1:] + profile[:1])))
    L_stub = v(kic["mouth_stub_over_D"]) * kl["D"]
    stub_end = (a + L_stub * ca, z_ax - L_stub * sa)
    v_box = area * 2.0 * a
    v_throat = math.pi * r * r * (height - roof(0.0))   # the wedge: roof linear in x, its mean over the disc
    v_stub = math.pi * R * R * L_stub
    return {
        "a": a,
        "side": 2.0 * a,
        "height": height,
        "D_throat": cal["D_throat"],
        "r_throat": r,
        "R_mouth": R,
        "alpha": alpha,
        "z_axis": z_ax,
        "ramp_deg": math.degrees(ramp),
        "ramp_foot": foot,
        "lip_low": lip_low,
        "lip_up": lip_up,
        "toe": toe,
        "ramp_top": ramp_top,
        "roof_left": roof_left,
        "roof_at_throat": roof(r),
        "profile": profile,
        "profile_area": area,
        "L_stub": L_stub,
        "stub_end": stub_end,
        "V_box": v_box,
        "V_throat": v_throat,
        "V_stub": v_stub,
        "volume": v_box + v_throat + v_stub,
        "plan_area": (a + r) * 2.0 * a,          # the chamber's plan, throat wall to mouth
    }


def kiln_inlet_chamber(g):
    """The chamber is the same square round the kiln end: the kiln gas
    leaves the tube (inner D) into it and rises through its plan area to
    the calciner's throat; its velocity there is held to the literature's
    kiln-inlet limit, as the tube's own is reported."""

    kg = calciner_boundaries(g)["kiln_gas_inlet"]
    kl = kiln(g)
    side = 2.0 * layout(g)["a_chamber"]
    q = kg["flow"] / kg["rho"]
    vmax = v(g["kiln_inlet_chamber"]["gas_velocity_max"])
    sec = chamber_section(g)
    return {
        **sec,
        "q": q,
        "side": side,
        "u_kiln": q / (0.25 * math.pi * kl["D"] ** 2),
        "u_chamber": q / sec["plan_area"],
        "side_min": math.sqrt(q / vmax),
        "u_max": vmax,
    }


# ======================================================================
# The meal pipes C1-C5: scaled from the calciner's feed pipe by mass flux
# ======================================================================
def meal_pipes(g):
    """Each stage's meal pipe at the mass flux of the one literature pipe,
    the calciner's feed pipe (D_feed, one string's C4 meal): C1 has two
    pipes per string (each half the string's meal), C2-C4 one (the string's
    meal), C5 one (the meal leaving the calciner for the kiln). The slope is
    the calciner pipe's (cyclone_domain.meal_slope); length, route and flap
    position are the layout's and unknown.

    flux_dust is the same meal through the cyclone's dust outlet (an FLS
    ratio, cyclone(g).D_dust), dust_over_pipe its ratio to the pipe's
    flux. The two sizes rest on different sources and are kept apart:
    C1's outlet (FLS dust_D/D ~0.092, against ~0.13 for C2-C5) carries
    ~2.25x the pipe's flux. No source gives a design flux for a preheater
    cyclone's outlet; the CFD and the twin see it only as a boundary."""

    m = g["meal_pipe"]
    m_feed = v(m["feed_per_string"])
    d_ref = v(g["calciner"]["D_feed"])
    a_ref = 0.25 * math.pi * d_ref ** 2
    flux = m_feed / a_ref
    slope = v(g["cyclone_domain"]["meal_slope"])
    flows = {1: 0.5 * m_feed, 2: m_feed, 3: m_feed, 4: m_feed, 5: v(m["c5_meal_per_string"])}
    count = {1: 2, 2: 1, 3: 1, 4: 1, 5: 1}
    out = {}
    for s_, mdot in flows.items():
        area = mdot / flux
        d_dust = cyclone(g, f"C{s_}")["D_dust"]
        flux_dust = mdot / (0.25 * math.pi * d_dust ** 2)
        out[s_] = {
            "count_per_string": count[s_],
            "m": mdot,
            "flux": flux,
            "D": math.sqrt(4.0 * area / math.pi),
            "area": area,
            "slope": slope,
            "D_dust": d_dust,
            "flux_dust": flux_dust,
            "dust_over_pipe": flux_dust / flux,
        }
    return out


# ======================================================================
# A cyclone's slot inlet and outlet pipe (cyclone.bas Derive)
# ======================================================================
def cyclone_slot_inlet(g, name):
    """The straight, sloped tangential inlet duct of a cyclone without
    a volute (C1), in the macro's frame: axis z from the dust outlet,
    the gas entering towards +x, the duct's outer wall tangent to the
    barrel at y = R. The top of the opening sits inlet_roof_clearance
    below the roof where the duct's inner wall meets the barrel; the
    face is inlet_duct_length back along the duct axis from where the
    centreline crosses the tangent plane x = 0; the duct stops
    volute_tongue short of the barrel (x = -x_trim, the cut-water)."""

    c = cyclone(g, name)
    if c["volute"]:
        raise ValueError(f"{name} has a volute, not a slot inlet")
    d = g["cyclone_domain"]
    R = 0.5 * c["D_barrel"]
    z_roof = c["height"]
    y_outer = R - v(d["inlet_tangent_relief"])
    y_inner = R - c["W_inlet"]
    th = math.radians(c["inlet_slope"])
    dx, dz = math.cos(th), -math.sin(th)
    nx, nz = math.sin(th), math.cos(th)

    reach = math.sqrt(R * R - y_inner * y_inner)
    z_top0 = z_roof - v(d["inlet_roof_clearance"]) - reach * (nx / nz)
    z_bot0 = z_top0 - c["H_inlet"] / nz
    L_in = v(d["inlet_duct_length"])
    ce_x = -L_in * dx
    ce_z = 0.5 * (z_top0 + z_bot0) - L_in * dz
    t = v(d["volute_tongue"])
    return {
        "y_inner": y_inner,
        "y_outer": y_outer,
        "slope_deg": c["inlet_slope"],
        "axis": (dx, dz),
        "normal": (nx, nz),
        "reach": reach,
        "z_top0": z_top0,
        "z_bot0": z_bot0,
        "face_centre": (ce_x, 0.5 * (y_inner + y_outer), ce_z),
        "x_trim": math.sqrt(t * (2.0 * R - t)),
        "length": L_in,
    }


def cyclone_duct_inlet(g, name):
    """The inlet duct's end face and axis, slot or volute, in the
    macro's frame (gas entering towards +x): what a riser in front of
    the duct joins onto. A slot is cyclone_slot_inlet. A volute's duct
    (cyclone.bas VOLUTE_ON) is horizontal and flush with the roof, its
    inner wall volute_tongue outside the barrel's tangent line, its
    face inlet_duct_length back from the tangent plane x = 0."""

    c = cyclone(g, name)
    if not c["volute"]:
        return cyclone_slot_inlet(g, name)
    if c["inlet_slope"] != 0.0:
        raise ValueError(f"{name}: a volute is built horizontal (inlet_slope 0)")
    d = g["cyclone_domain"]
    R = 0.5 * c["D_barrel"]
    z_roof = c["height"]
    y_inner = R + v(d["volute_tongue"])
    y_outer = y_inner + c["W_inlet"]
    L_in = c["inlet_duct_length"]
    return {
        "y_inner": y_inner,
        "y_outer": y_outer,
        "slope_deg": 0.0,
        "axis": (1.0, 0.0),
        "normal": (0.0, 1.0),
        "z_top0": z_roof,
        "z_bot0": z_roof - c["H_inlet"],
        "face_centre": (-L_in, 0.5 * (y_inner + y_outer), z_roof - 0.5 * c["H_inlet"]),
        "length": L_in,
    }


def cyclone_volute_extent(g, name):
    """How far a volute's scroll reaches outside the barrel, as
    cyclone.bas samples it: the Archimedean spiral r = R + t + W (1 -
    phi / pi), phi clockwise from +y, over a half turn, then easing
    onto the barrel as r = R + t (1 - u)^2 over 2 pi t / W (22 Nov
    2026: tangent to it, no step), at 3600 steps.
    x_max on the far side of the duct's tangent plane, y_min where the
    scroll closes behind the barrel."""

    c = cyclone(g, name)
    d = g["cyclone_domain"]
    r_t = 0.5 * c["D_barrel"] + v(d["volute_tongue"])
    W = c["W_inlet"]
    x_max = y_min = 0.0
    t = v(d["volute_tongue"])
    ph_end = math.pi + 2.0 * math.pi * t / W
    for k in range(3601):
        ph = ph_end * k / 3600.0
        if ph <= math.pi:
            r = r_t + W - W * ph / math.pi
        else:
            u = (ph - math.pi) / (ph_end - math.pi)
            r = r_t - t + t * (1.0 - u) ** 2
        x_max = max(x_max, r * math.sin(ph))
        y_min = min(y_min, r * math.cos(ph))
    return {"x_max": x_max, "y_min": y_min, "r_start": r_t + W, "r_end": r_t - t}


def riser_inlet(g, name, D_riser=None, offset=None):
    """A riser's top into C(name)'s level inlet duct (R2-R4 into C2-C4,
    and the C4 CFD domain's own inlet; user decisions, 17 Nov and 22 Nov
    2026), in cyclone_duct_inlet's frame (x along the duct towards the
    volute, its face at x = -L_in; y across; z from the roof down as
    "drop").

    The riser (D_riser, the cyclone below's outlet bore; C(name)'s own
    D_x if not given) stands vertical under the duct's axis (y = the
    duct's middle) and an inclined flat-faced duct climbs from it into
    the level duct (riser_elbow). Its axis is riser_duct_run_min back
    from the face at least, the riser riser_barrel_clearance clear of
    the barrel; `offset` (a column spacing shared by several risers)
    puts it further out (the inclined duct then longer)."""

    c = cyclone(g, name)
    if not c["inlet_riser"]:
        raise ValueError(f"{name} has no riser inlet")
    s = cyclone_duct_inlet(g, name)
    d = g["cyclone_domain"]
    D = c["D_vortex"] if D_riser is None else D_riser
    R = 0.5 * c["D_barrel"]
    H, W = c["H_inlet"], c["W_inlet"]
    y_d = 0.5 * (s["y_inner"] + s["y_outer"])
    clr = v(d["riser_barrel_clearance"])
    slope, taper = v(d["riser_duct_slope_deg"]), v(d["riser_taper_deg"])
    run_min = riser_duct_run_min(D, W, H, slope, taper)
    least = max(R + 0.5 * D + clr, math.hypot(s["length"] + run_min, y_d))
    off = least if offset is None else offset
    if off < least - 1e-9:
        raise ValueError(f"{name}: a riser {off:.3f} m off its axis is closer than its elbow or the barrel allow "
                         f"(needs {least:.3f})")
    # casing to casing (report only): C(name)'s lining and its riser's, which takes the stack of the cyclone it feeds,
    # C(name); None for C5's leg (the gooseneck, not a riser R<k>)
    rk = f"R{name[1:]}"
    clear_outer = (off - R - 0.5 * D - c["lining"]["thickness"] - riser_lining(g, int(name[1:]), D)["thickness"]
                   if rk in g["risers"] else None)
    x_j = math.sqrt(off * off - y_d * y_d)       # the riser axis back from x = 0
    run = x_j - s["length"]                       # riser axis back from the duct face
    el = riser_elbow(run, D, W, H, slope, taper)
    w = 0.5 * W
    dots = (s["length"] * x_j + (y_d + w) * y_d, s["length"] * x_j + (y_d - w) * y_d)
    out = {
        "D": D,
        "offset": off,
        "clearance": off - R - 0.5 * D,
        "clearance_outer": clear_outer,
        "x": -x_j,
        "y": y_d,
        "run": run,
        "level": s["length"],
        # the duct face's outer / inner corners in the plant section
        # (the vertical plane of both axes; t from the riser's axis
        # towards the cyclone's), for plant_topology_2d.bas
        "t_out": off - max(dots) / off,
        "t_in": off - min(dots) / off,
        "duct_volume": W * H * s["length"],
        "duct_wall_area": 2.0 * (W + H) * s["length"],
    }
    out.update(el)
    return out


def riser_duct_run_min(D, W, H, slope_deg, taper_deg):
    """The least run (riser axis back from the level duct's face) of
    riser_elbow: the mitre's roof corner (H/2) tan(slope/2) behind the
    face, the side walls' taper from the riser's D to W at taper_deg
    each, and the riser's radius."""
    taper = max(0.0, 0.5 * (D - W)) / math.tan(math.radians(taper_deg))
    return 0.5 * H * math.tan(0.5 * math.radians(slope_deg)) + taper + 0.5 * D


def riser_elbow(run, D, W, H, slope_deg, taper_deg, n=4000):
    """A riser's top into C(k)'s level duct (user decision, 22 Nov 2026,
    "aynısını yapalım", from a plant image: the riser goes straight up
    and a flat-faced rectangular duct climbs from it to the cyclone's
    inlet). In the level duct's frame (x along it, its face at x = 0
    here; z from its centreline, H high): the inclined duct's centreline
    rises at slope_deg (a) through the face's centre, its section H
    (normal to it) by w(x); the union with the level duct mitres them --
    the roof lines meet (H/2) tan(a/2) behind the face, the floors as far
    in front. The riser (D, axis `run` behind the face) stands up into
    it and is cut by the inclined roof; the inclined floor -- one plane,
    constant slope -- meets the riser's front half along half an ellipse
    (the "parabolic" seam). The duct is D wide back to the riser's axis
    (its sides tangent to the riser, its back the riser itself) and
    narrows to W at taper_deg at most, from the riser's front to the
    roof's mitre. No step anywhere.

    drop: the level duct's roof down to the seam's lowest points (the
    riser's sides, where its straight part ends); drop_top: down to the
    riser's top on its axis (the inclined roof). Volume and wall (exact,
    the union above the seam's foot, the level duct x > -0 not counted
    but for the mitre's floor wedge under it): the riser's back half,
    the inclined duct, the mitre's wedge."""
    a = math.radians(slope_deg)
    if run < riser_duct_run_min(D, W, H, slope_deg, taper_deg) - 1e-9:
        raise ValueError(f"a riser {run:.3f} m behind the duct face leaves no room for the inclined duct")
    r = 0.5 * D
    w0 = max(D, W)
    ta, ca = math.tan(a), math.cos(a)
    hv = H / ca                                     # the inclined duct's vertical depth
    x_r = -run                                      # riser axis
    x_rm = -0.5 * H * math.tan(0.5 * a)             # roofs meet
    x_fm = -x_rm                                    # floors meet
    x_t0, x_t1 = x_r + r, x_rm                      # the sides narrow, w0 -> W

    def floor(x):
        return x * ta - 0.5 * hv                    # z from the level duct's centreline

    def roof(x):
        return x * ta + 0.5 * hv

    def width(x):
        if x <= x_t0:
            return w0
        if x >= x_t1:
            return W
        return w0 + (W - w0) * (x - x_t0) / (x_t1 - x_t0)

    def h_side(x):                                  # the side walls' depth outside the level duct
        if x <= x_rm:
            return hv
        if x <= 0.0:
            return 0.5 * H - floor(x)
        return max(0.0, -0.5 * H - floor(x))

    xs = np.linspace(x_r, x_fm, n + 1)
    ws = np.array([width(x) for x in xs])
    hs = np.array([h_side(x) for x in xs])
    slope_w = np.gradient(ws, xs)
    vol = np.trapz(ws * hs, xs) + 0.5 * math.pi * r * r * hv
    taper_len = x_t1 - x_t0
    ang = math.degrees(math.atan(0.5 * (w0 - W) / taper_len)) if taper_len > 0 else 0.0
    a_floor = np.trapz(ws, xs) / ca - 0.5 * math.pi * r * r / ca
    m_roof = xs <= x_rm
    a_roof = np.trapz(ws[m_roof], xs[m_roof]) / ca
    a_side = 2.0 * np.trapz(hs * np.sqrt(1.0 + (0.5 * slope_w) ** 2), xs)
    a_riser = math.pi * r * hv + 0.5 * math.pi * r * r / ca
    # the level roof gains W x (-x_rm) behind the face, its floor loses
    # as much in front of it (x_fm = -x_rm): they cancel
    drop = 0.5 * H - floor(x_r)
    return {
        "slope_deg": slope_deg,
        "taper_deg": ang,
        "taper_L": taper_len,
        "width0": w0,
        "mitre_back": -x_rm,                        # the roofs' corner behind the face
        "mitre_front": x_fm,                        # the floors' corner in front of it
        "drop": drop,
        "drop_top": 0.5 * H - roof(x_r),
        "length": 0.5 * hv + run / ca,              # riser axis from the seam's foot, then the duct's centreline
        "volume": vol,
        "wall_area": a_floor + a_roof + a_side + a_riser,
    }


def cfd_riser_inlet_r4(g):
    """C4 as the plant's R4 stands it (C4_r4.SLDPRT, cyclone.bas c4_r4; user
    28 Nov 2026: a riser's bore is one size all through): the C4 CFD
    domain's riser inlet with D the C5's outlet pipe's (the cyclone below
    it), cfd_riser_inlet's offset, stub of riser_cfd_stub_over_D of it."""
    r = dict(riser_inlet(g, "C4", cyclone(g, "C5")["D_vortex"], layout(g)["column_offset"]))
    r["stub"] = v(g["cyclone_domain"]["riser_cfd_stub_over_D"]) * r["D"]
    return r


def cfd_riser_inlet(g, name):
    """The riser inlet of the C4 CFD domain (C2-C4 are C4; C5 is it x
    its scale): R2 / R3 as the plant has them -- C4's own D_x, the
    columns' shared offset -- and riser_cfd_stub_over_D of vertical
    riser under the transition, where the domain's gas inlet is."""
    base = "C4"
    r = dict(riser_inlet(g, base, None, layout(g)["column_offset"]))
    r["stub"] = v(g["cyclone_domain"]["riser_cfd_stub_over_D"]) * r["D"]
    k = cyclone_scale(g, name) if name != base else 1.0
    if k != 1.0:
        for key in ("D", "offset", "clearance", "x", "y", "run", "level", "stub"):
            r[key] *= k
        for key in ("duct_volume",):
            r[key] *= k ** 3
        for key in ("duct_wall_area",):
            r[key] *= k ** 2
        # the volute's tongue is not scaled (cyclone.bas, C5_TONGUE), so
        # the duct's middle -- the riser's y -- is C(name)'s own, and the
        # riser's x and run (and so the elbow's radius) follow from it at
        # the scaled offset (the solid's frame)
        c = cyclone(g, name)
        d = g["cyclone_domain"]
        r["y"] = 0.5 * c["D_barrel"] + v(d["volute_tongue"]) + 0.5 * c["W_inlet"]
        x_j = math.sqrt(r["offset"] ** 2 - r["y"] ** 2)
        r["x"] = -x_j
        r["run"] = x_j - r["level"]
        r.update(riser_elbow(r["run"], r["D"], c["W_inlet"], c["H_inlet"], v(d["riser_duct_slope_deg"]),
                             v(d["riser_taper_deg"])))
        w = 0.5 * c["W_inlet"]
        dots = (r["level"] * x_j + (r["y"] + w) * r["y"], r["level"] * x_j + (r["y"] - w) * r["y"])
        r["t_out"] = r["offset"] - max(dots) / r["offset"]
        r["t_in"] = r["offset"] - min(dots) / r["offset"]
    return r


def cyclone_outlet(g, name):
    """The outlet pipe above the roof, in the slot inlet's frame: it
    rises outlet_rise from the roof, then ends there (0 deg), or bends
    through outlet_turn about an axis outlet_bend_R out along +x and
    drops (180 deg, down to outlet_run below the bend start) or runs on
    along +x (90 deg). outlet_side -1 (C1 since 24 Nov 2026): the 180
    deg bend goes along -x, back over the inlet duct; leg_x stays the
    distance, "side" the sign."""

    c = cyclone(g, name)
    z_roof = c["height"]
    z_bend = z_roof + c["outlet_rise"]
    r_bend = c["outlet_bend_R"]
    out = {
        "D": c["D_vortex"],
        "z_roof": z_roof,
        "z_bend": z_bend,
        "bend_R": r_bend,
        "bend_centre": (c["outlet_side"] * r_bend, z_bend),
        "turn_deg": c["outlet_turn"],
        "side": c["outlet_side"],
    }
    if c["outlet_turn"] == 0.0:
        # straight up (C2-C5 since 17 Nov 2026): the CFD domain ends in
        # a level disc outlet_rise over the roof, on the axis
        out["z_end"] = z_bend
        out["z_top"] = z_bend
        out["leg_x"] = 0.0
    elif c["outlet_turn"] == 180.0:
        out["leg_x"] = 2.0 * r_bend
        out["z_end"] = z_bend - c["outlet_run"]
    else:
        out["z_leg"] = z_bend + r_bend
        out["x_end"] = r_bend + c["outlet_run"]
    return out


# ======================================================================
# C1's own riser branch (cyclone.bas Derive, the C1 case)
# ======================================================================
def r1_D(g):
    """R1's bore: C2's outlet pipe (its vortex finder) straight up, no
    reducer (user decision, 21 Nov 2026; it was the published 3.07)."""
    return cyclone(g, "C2")["D_vortex"]


def c1_branch(g):
    """C1's CFD riser branch, heights from its dust outlet and x from
    its axis (the inlet duct towards -x): the branch D (half R1's
    area), its bend radius, the bend's start (top of the straight
    branch), the feed and the domain's floor, and the branch axis's
    distance from the C1 axis."""

    d = g["cyclone_domain"]
    s = cyclone_duct_inlet(g, "C1")
    dx, dz = s["axis"]
    nx, nz = s["normal"]
    ce_x, _, ce_z = s["face_centre"]

    D_r1 = r1_D(g)
    r = math.sqrt(v(d["c1_riser_area_share"]) * 0.25 * D_r1 * D_r1)
    r_bend = v(d["c1_riser_bend_R_over_D"]) * 2.0 * r
    trans = v(d["c1_riser_transition"])
    g_x, g_z = ce_x - trans * dx, ce_z - trans * dz
    x_axis = g_x - r_bend * nx
    z_bend = g_z - r_bend * nz
    z_feed = z_bend - v(d["c1_riser_above_feed"])
    return {
        "D": 2.0 * r,
        "bend_R": r_bend,
        "bend_deg": 90.0 + s["slope_deg"],
        "x": -(x_axis - r_bend),
        "z_bend": z_bend,
        "z_feed": z_feed,
        "z_floor": z_feed - v(d["c1_riser_below_feed"]),
        "inlet_face_x": -ce_x,
        "transition": trans,
    }


# ======================================================================
# The twin C1 and R1's Y (c1_twin.bas; user decision, 13 Nov 2026)
# ======================================================================
def c1_twin(g):
    """The twin C1 as a mirror pair over one R1, in the pair's frame:
    z from the C1 dust outlets, x across the pair (mirror plane x = 0),
    y the inlet ducts' direction. Each C1 is its CFD domain (with its
    riser branch, c1_branch) turned 90 deg so its duct runs along +y on
    the barrel's side facing the other; the second is the first's
    mirror. The branches then rise side by side at x = +-b, c1_branch's
    x in front of the barrels, and R1 between them on the mirror plane.

    The spacing is the tightest the branches allow: their walls (the
    widest part: the branch circle, its bend and transition) c1_twin_gap
    apart. R1's Y is plant_topology_2d.bas's: R1's walls open at 45 deg
    to the branches' outer walls, the branches' inner walls rise 45 deg
    from the crotch on R1's axis, each branch keeping its width; the
    branches' straight run starts at the CFD domain's floor."""

    br = c1_branch(g)
    s = cyclone_duct_inlet(g, "C1")
    c = cyclone(g, "C1")
    R = 0.5 * c["D_barrel"]
    r = 0.5 * r1_D(g)
    rb = 0.5 * br["D"]
    gap = v(g["layout"]["c1_twin_gap"])
    y_duct = 0.5 * (s["y_inner"] + s["y_outer"])   # the duct's (and branch's) axis from the C1 axis
    spacing = 2.0 * (y_duct + rb) + gap
    b = 0.5 * spacing - y_duct
    y_rise = b - rb + 2.0 * math.sqrt(2.0) * rb - r
    return {
        "spacing": spacing,
        "barrel_gap": spacing - 2.0 * R,
        "branch_half": b,
        "branch_gap": 2.0 * (b - rb),
        "y_duct": y_duct,
        "y_branch": -br["x"],
        "y_rise": y_rise,
        "z_split": br["z_floor"] - y_rise,
        "z_branch": br["z_floor"],
        "gap": gap,
    }



@lru_cache(maxsize=None)
def _y_union(r_a, r_n, x_b, z_b, z_j, z_n0, z_n1, gamma, l_arm, nn=300):
    """Volume of the Y's straight arms and neck together (midpoint grid, error about 0.3 %): two arm
    cylinders of radius r_a from (+-x_b, 0, z_b) leaning in at gamma to the joint (0, 0, z_j), flat at both
    ends (the bends' end discs, the neck), and the neck's vertical cylinder of radius r_n from z_n0 to z_n1."""
    sg_, cg_ = math.sin(gamma), math.cos(gamma)
    hx, hy = x_b + r_a + 0.2, r_n + 0.1
    z0, z1 = z_b - 0.2, z_n1 + 0.2
    nx = nn
    ny = max(8, int(nn * hy / hx))
    nz = max(8, int(nn * (z1 - z0) / (2.0 * hx)))
    dx, dy, dz = 2.0 * hx / nx, 2.0 * hy / ny, (z1 - z0) / nz
    y = ((np.arange(ny) + 0.5) * dy - hy + 0.00227)[None, :, None]
    z = (z0 + (np.arange(nz) + 0.5) * dz + 0.00173)[None, None, :]
    total = 0.0
    for i0 in range(0, nx, 25):
        x = ((np.arange(i0, min(i0 + 25, nx)) + 0.5) * dx - hx + 0.00311)[:, None, None]
        m = (x * x + y * y <= r_n * r_n) & (z >= z_n0) & (z <= z_n1)
        m = m | _cyl(x, y, z, (-x_b, 0.0, z_b), (sg_, 0.0, cg_), l_arm, r_a)
        m = m | _cyl(x, y, z, (x_b, 0.0, z_b), (-sg_, 0.0, cg_), l_arm, r_a)
        total += float(np.count_nonzero(m))
    return total * dx * dy * dz


def _rec_cyl(p0, d, r, L):
    """A flat-ended cylinder record (axis from p0 along d, length L)."""
    return {"kind": "cyl", "p": tuple(p0) + tuple(d) + (r, L), "V": math.pi * r * r * L, "box": _cyl_box(p0, d, r, L),
            "axis": (tuple(p0), tuple(p0[i] + d[i] * L for i in range(3)))}


def _cone_box(p0, d, r0, r1, h, m=2000):
    """The exact extent of a cone frustum (base centre p0, axis d, radii r0 -> r1, height h): its two end circles hold the extremes."""
    d = np.array(d, float)
    e1 = np.cross(d, [0.0, 0.0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(d, e1)
    ph = np.linspace(0.0, 2.0 * math.pi, m)[:, None]
    p0 = np.array(p0, float)
    pts = np.vstack([p0 + r0 * (np.cos(ph) * e1 + np.sin(ph) * e2), p0 + h * d + r1 * (np.cos(ph) * e1 + np.sin(ph) * e2)])
    return tuple(pts.min(axis=0)) + tuple(pts.max(axis=0))


def _rec_cone(p0, d, r0, r1, h):
    """A frustum (kind "cone"): base centre p0, unit axis d, base radius r0 growing to r1 over the height h."""
    return {"kind": "cone", "p": tuple(p0) + tuple(d) + (r0, r1, h), "V": math.pi * h / 3.0 * (r0 * r0 + r0 * r1 + r1 * r1),
            "box": _cone_box(p0, d, r0, r1, h), "axis": (tuple(p0), tuple(p0[i] + d[i] * h for i in range(3)))}


def _rec_tbend(P0, s, m, Rb, phi, r):
    """A swept bend (kind "tbend"): a torus segment of centreline radius Rb and bore radius r from P0, leaving along the unit
    vector s and turning through phi towards the unit vector m (square to s). The macro builds it in its own frame (start at
    the origin along z, turning towards x: the record carries that frame's exact box) and moves it."""
    cb = _bend_box((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), Rb, phi, r)
    end = tuple(P0[i] + Rb * (s[i] * math.sin(phi) + m[i] * (1.0 - math.cos(phi))) for i in range(3))
    return {"kind": "tbend", "p": tuple(P0) + tuple(s) + tuple(m) + (Rb, phi, r) + cb, "V": math.pi * r * r * Rb * phi,
            "box": _bend_box(P0, m, s, Rb, phi, r), "axis": (tuple(P0), end)}


def _rec_mcyl(a, d, r, L, plane_a, plane_b):
    """The piece from node a along d, length L (between the nodes, on the axis), cut at its start by plane_a and at its end
    by plane_b (each (point, normal) or None = flat, square to the axis)."""
    ext = r * 1.2                                   # past the node: the cut takes it off
    base = tuple(a[i] - d[i] * (ext if plane_a else 0.0) for i in range(3))
    length = L + (ext if plane_a else 0.0) + (ext if plane_b else 0.0)
    pa = plane_a if plane_a else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    pb = plane_b if plane_b else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    s0 = _plane_axis_s(base, d, plane_a) if plane_a else 0.0
    s1 = _plane_axis_s(base, d, plane_b) if plane_b else length
    return {"kind": "mcyl", "p": tuple(base) + tuple(d) + (r, length) + tuple(pa[0]) + tuple(pa[1]) + tuple(pb[0]) + tuple(pb[1]),
            "V": math.pi * r * r * (s1 - s0), "box": _mcyl_box(base, d, r, length, plane_a, plane_b),
            "axis": (tuple(base[i] + d[i] * s0 for i in range(3)), tuple(base[i] + d[i] * s1 for i in range(3)))}


def _in_rec(x, y, z, b):
    """Membership of the points in a cylinder record (flat ends, or cut by its mitre planes)."""
    p = b["p"]
    if b["kind"] == "tbend":
        s_, m_ = np.array(p[3:6]), np.array(p[6:9])
        a_ = np.cross(s_, m_)
        cc = np.array(p[:3]) + p[9] * m_
        qx, qy, qz = x - cc[0], y - cc[1], z - cc[2]
        za = qx * a_[0] + qy * a_[1] + qz * a_[2]
        um = -(qx * m_[0] + qy * m_[1] + qz * m_[2])                 # along the start radius (from the centre back to P0)
        us = qx * s_[0] + qy * s_[1] + qz * s_[2]
        rho = np.sqrt(um * um + us * us)
        th = np.arctan2(us, um)
        return (th >= 0.0) & (th <= p[10]) & ((rho - p[9]) ** 2 + za * za <= p[11] ** 2)
    ax = (x - p[0]) * p[3] + (y - p[1]) * p[4] + (z - p[2]) * p[5]
    dx, dy, dz = x - p[0], y - p[1], z - p[2]
    if b["kind"] == "cone":
        rr = p[6] + (p[7] - p[6]) * ax / p[8]
        return (ax >= 0.0) & (ax <= p[8]) & (dx * dx + dy * dy + dz * dz - ax * ax <= rr * rr)
    m = (dx * dx + dy * dy + dz * dz - ax * ax <= p[6] * p[6])
    if b["kind"] == "cyl":
        return m & (ax >= 0.0) & (ax <= p[7])
    if any(p[11:14]):
        m = m & ((x - p[8]) * p[11] + (y - p[9]) * p[12] + (z - p[10]) * p[13] >= 0.0)
    else:
        m = m & (ax >= 0.0)
    if any(p[17:20]):
        m = m & ((x - p[14]) * p[17] + (y - p[15]) * p[18] + (z - p[16]) * p[19] <= 0.0)
    else:
        m = m & (ax <= p[7])
    return m


N_SWEEP = 48                                       # points of an arm's sweep path in its record


def _fillet_path(corners, R, step=0.04):
    """The dense points of the polyline `corners` with every interior corner turned into a tangent arc of radius R (the pipe's
    centreline, a smooth curve: user, 30 Nov 2026, "draw a curve from the vortex finder, then sweep along it"). Returns
    (points (n, 3), the arcs' tangent lengths); a segment shorter than its two tangent lengths is an error."""
    c = [np.array(q, float) for q in corners]
    m = len(c) - 1
    us = [(c[i + 1] - c[i]) / np.linalg.norm(c[i + 1] - c[i]) for i in range(m)]
    ts = [0.0] + [R * math.tan(0.5 * math.acos(max(-1.0, min(1.0, float(us[i - 1] @ us[i]))))) for i in range(1, m)] + [0.0]
    for i in range(m):
        if np.linalg.norm(c[i + 1] - c[i]) < ts[i] + ts[i + 1] - 1e-9:
            raise ValueError(f"the Y arm's bends do not fit: segment {i + 1} is shorter than its two tangent lengths")
    pts = []
    for i in range(m):                                  # segment i: from its start tangent point to its end tangent point
        a = c[i] + us[i] * ts[i]
        b = c[i + 1] - us[i] * ts[i + 1]
        n = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
        pts += [a + (b - a) * k / n for k in range(n)]
        if i + 1 < m:                                    # the arc at corner i + 1
            ph = math.acos(max(-1.0, min(1.0, float(us[i] @ us[i + 1]))))
            if ph > 1e-9:
                mm = (us[i + 1] - us[i] * math.cos(ph)) / math.sin(ph)
                na = max(2, int(math.ceil(R * ph / step)))
                pts += [b + R * (us[i] * math.sin(ph * k / na) + mm * (1.0 - math.cos(ph * k / na))) for k in range(na)]
    pts.append(c[-1])
    return np.array(pts), ts


def _tube_box(pts, r):
    """The extent of a tube of radius r along the polyline pts (flat ends): along each axis the centreline's coordinate
    +- r sqrt(1 - T_e^2), T the unit tangent."""
    t = np.gradient(pts, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    w = r * np.sqrt(np.maximum(0.0, 1.0 - t * t))
    return tuple((pts - w).min(axis=0)) + tuple((pts + w).max(axis=0))


def _resample(pts, n):
    """n points evenly along the polyline's length, the first and the last kept."""
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s_ = np.concatenate([[0.0], np.cumsum(seg)])
    u = np.linspace(0.0, s_[-1], n)
    return np.stack([np.interp(u, s_, pts[:, k]) for k in range(3)], axis=1), float(s_[-1])


def _rec_sweep(P0, pts, r):
    """An arm as one swept pipe (kind "sweep"): a circle of radius r, square to the path at its start (P0, going up), swept along the
    smooth curve through N_SWEEP points (relative to P0, the first at the origin). Volume and extent from the dense path."""
    P0 = np.array(P0, float)
    rel = pts - pts[0]
    cps, length = _resample(rel, N_SWEEP)
    flat = [float(x) for q in cps for x in q]
    ab = pts + P0 - pts[0]
    return {"kind": "sweep", "p": tuple(P0) + tuple(flat) + (r,), "V": math.pi * r * r * length, "box": _tube_box(ab, r),
            "axis": (tuple(ab[0]), tuple(ab[-1])), "dense": ab, "len": length}


_Y2_CACHE = {}


def _y2_params(yy, r_a, spacing, v0, L1, sl, L0):
    """The level Y's numbers (c1_outlet_y.enabled 2) as plain floats from the yaml block `yy`."""
    r_n = r_a * math.sqrt(2.0)
    D = 2.0 * r_a
    return {"r_a": r_a, "r_n": r_n, "hs": 0.5 * spacing, "v0": v0, "L1": L1, "sl": sl, "L0": L0,
            "gam": math.radians(v(yy["arm_angle"])), "dip": math.radians(v(yy["y_dip_deg"])),
            "gam_e": math.radians(v(yy["y_arm_end_angle_deg"])), "Rb": v(yy["y_arm_bend_R_over_D_arm"]) * D,
            "ls": v(yy["y_arm_end_straight_over_r_a"]) * r_a, "ds": v(yy["y_neck_start_over_r_a"]) * r_a,
            "cap_half": math.radians(v(yy["y_cap_half_deg"])), "r_top": v(yy["y_cap_top_over_r_a"]) * r_a,
            "l_n": v(yy["y_neck_over_D_neck"]) * 2.0 * r_n, "R_neck": v(yy["y_neck_bend_R_over_D_neck"]) * 2.0 * r_n,
            "tail": v(yy["cfd_tail_over_D_neck"]) * 2.0 * r_n, "z_end": v(yy["drop_end_z"])}


def _y2_recs(P, starts):
    """The level Y's records (user, 30 Nov 2026), per outlet from the disc: one swept pipe along a smooth curve (the centreline:
    up, a piece at the slope, level behind the tower, in towards the mirror plane by `gam` and down by `dip`, then to `gam_e` from the
    neck's axis and straight on to J, every corner a tangent arc of radius Rb). The neck (D x sqrt 2, tipped down by `dip` about x)
    starts `ds` upstream of J on the axis; its upstream end is a cone cap (half angle cap_half) the arms pass through, so the two
    arms merge into the neck as an ordinary Y (no step, no area lost: the arms' areas add up to the neck's).
    Returns ({sg: [the sweep]}, cap, neck, info)."""
    r_a, r_n, hs, Rb = P["r_a"], P["r_n"], P["hs"], P["Rb"]
    gam, gam_e, dip = P["gam"], P["gam_e"], P["dip"]
    h, up = (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)
    hn = (0.0, -math.cos(dip), -math.sin(dip))
    sl_ = (0.0, -math.sin(P["sl"]), math.cos(P["sl"]))
    ph2 = gam - gam_e
    l_e = Rb * math.tan(0.5 * ph2) + P["ls"]            # from the second corner B to J
    s_ab = (hs - math.sin(gam_e) * l_e) / math.sin(gam)
    arms, ends = {}, []
    for sg, p0 in starts.items():
        d = np.array((-sg * math.sin(gam), -math.cos(gam) * math.cos(dip), -math.cos(gam) * math.sin(dip)))
        d2 = np.array((-sg * math.sin(gam_e), -math.cos(gam_e) * math.cos(dip), -math.cos(gam_e) * math.sin(dip)))
        c = [np.zeros(3)]
        for u_, L in ((up, P["v0"]), (sl_, P["L1"]), (h, P["L0"]), (d, s_ab), (d2, l_e)):
            c.append(c[-1] + np.array(u_) * L)
        dense, ts = _fillet_path(c, Rb)
        rec = _rec_sweep(p0, dense, r_a)
        rec["d_end"] = tuple(d2)
        arms[sg] = [rec]
        ends.append(np.array(p0) + c[-1])
    J = tuple(0.5 * (ends[0] + ends[1]))
    N0 = tuple(J[i] - hn[i] * P["ds"] for i in range(3))
    h_cap = (r_n - P["r_top"]) / math.tan(P["cap_half"])
    cap = _rec_cone(N0, tuple(-x for x in hn), r_n, P["r_top"], h_cap)
    neck = _rec_cyl(N0, hn, r_n, P["l_n"])
    neck["end_face"] = tuple(N0[i] + hn[i] * P["l_n"] for i in range(3))
    return arms, cap, neck, {"J": J, "N0": N0, "h_cap": h_cap, "s_ab": s_ab, "l_e": l_e}


def _y2_fall(P, neck, drop=True):
    """The neck's continuation (user, 30 Nov 2026: "the long parts that go down"): a swept bend (R_neck) from the neck's tipped axis to
    vertical down, a short vertical tail (the C1 twin's CFD solid ends there, in a level disc) and the long vertical drop to
    z_end (the mill's mouth, not modelled). Returns (bend, tail, drop) records; the neck's own mouth face is dropped."""
    r_n, Rn = P["r_n"], P["R_neck"]
    s_ = np.array(neck["p"][3:6])
    E = np.array(neck["p"][:3]) + s_ * neck["p"][7]
    w = np.array([0.0, 0.0, -1.0])
    ph = math.acos(float(s_ @ w))
    m_ = (w - s_ * float(s_ @ w)) / math.sin(ph)
    bend = _rec_tbend(E, s_, m_, Rn, ph, r_n)
    F = np.array(bend["axis"][1])
    tail = _rec_cyl(F, w, r_n, P["tail"])
    if not drop:                                         # in the pair's local frame (z from the discs) there is no ground to drop to
        return bend, tail, None
    z0 = F[2] - P["tail"]
    if z0 <= P["z_end"]:
        raise ValueError("the Y's down pipe ends above its bend")
    drop = _rec_cyl(F + w * P["tail"], w, r_n, z0 - P["z_end"])
    return bend, tail, drop


def _y2_volume(arms, cap, neck, info, nn=190):
    """The level Y's volume: each arm's swept pipe, the cap and the neck are exact; where they overlap (a box round J) the overlap is
    taken off by a grid (inclusion-exclusion in the box: sum of the grids of the pipes less the grid of their union)."""
    from scipy.spatial import cKDTree
    J = np.array(info["J"])
    half = 3.4
    ax = np.linspace(-half, half, nn, endpoint=False) + half / nn
    dd = 2.0 * half / nn
    gx, gy, gz = np.meshgrid(ax + J[0], ax + J[1], ax + J[2], indexing="ij")
    P_ = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], axis=1)
    inside_arm = []
    for recs in arms.values():
        rec = recs[0]
        dn = rec["dense"]
        near = dn[np.all(np.abs(dn - J) <= half + rec["p"][-1], axis=1)]
        m = np.zeros(len(P_), bool)
        if len(near):
            dist, _ = cKDTree(near).query(P_, distance_upper_bound=rec["p"][-1])
            m = np.isfinite(dist) & ((P_ - J) @ np.array(rec["d_end"]) <= 0.0)       # the flat end at J
        inside_arm.append(m)
    mc = _in_rec(P_[:, 0], P_[:, 1], P_[:, 2], cap) | _in_rec(P_[:, 0], P_[:, 1], P_[:, 2], neck)
    union = mc.copy()
    for m in inside_arm:
        union |= m
    cell = dd ** 3
    tot = sum(r[0]["V"] for r in arms.values()) + cap["V"] + neck["V"]
    tot -= (sum(float(m.sum()) for m in inside_arm) + float(mc.sum()) - float(union.sum())) * cell
    return tot


def c1_outlet_y(g):
    """The two C1 outlets of a string in a Y (user, 30 Nov 2026; smooth bends after his reference image), in the
    pair's frame: x across the pair (mirror plane x = 0), z up from the outlet discs' plane z_disc = 0, the Y in the
    x-z plane. Each arm (the vortex finder's bore) leaves its disc's centre in a bend (centreline R arm_bend_R)
    turning in to `arm_angle` from the vertical, then runs straight to the joint on x = 0 at z_join. The neck
    (D_x x sqrt 2, velocity kept) rises neck_length and turns over in one bend of elbow_R (the level run_length
    between, 0 for an upside-down U) to fall behind the tower (c1_outlet_y_drop). The straight arms and the neck
    share a volume (grid, _y_union); the bends and the run are exact."""

    y = g["c1_outlet_y"]
    c = cyclone(g, "C1")
    spacing = c1_twin(g)["spacing"]
    r_a = 0.5 * c["D_vortex"]
    mode = int(v(y["enabled"]))
    if mode in (0, 2):
        # the outlets one by one: vertical, a piece at the slope, a level piece (mode 0: and a piece falling at the slope);
        # mode 2 (user, 30 Nov 2026): no falling piece, the two level pieces turn in at arm_angle from the level and join
        # in a level neck of D_arm x sqrt 2 that ends flat, behind the tower
        sl = math.radians(v(y["single_slope_deg"]))
        D = 2.0 * r_a
        v0, L1, L0 = (v(y[k]) * D for k in ("single_vertical_over_D_arm", "single_slope_over_D_arm", "single_level_over_D_arm"))
        out = {"enabled": False, "mode": mode, "D_arm": D, "D_neck": D, "vertical": v0, "slope": L1, "level": L0, "slope_deg": math.degrees(sl),
               "spacing": spacing, "z_disc": 0.0, "z_run": v0 + L1 * math.cos(sl), "reach": 2.0 * L1 * math.sin(sl) + L0,
               "volume": 2.0 * math.pi * r_a * r_a * (v0 + 2.0 * L1 + L0),
               "wall_area": 2.0 * math.pi * D * (v0 + 2.0 * L1 + L0)}
        if mode == 2:
            P = _y2_params(y, r_a, spacing, v0, L1, sl, L0)
            key = tuple(round(q, 9) for q in P.values())
            if key not in _Y2_CACHE:                                  # the grid union is slow: once per set of numbers
                arms, cap, neck, ck = _y2_recs(P, {-1.0: (-P["hs"], 0.0, 0.0), 1.0: (P["hs"], 0.0, 0.0)})
                wall = sum(2.0 * math.pi * r_a * (b["V"] / (math.pi * r_a * r_a)) for recs in arms.values() for b in recs) + 2.0 * math.pi * P["r_n"] * P["l_n"]
                _Y2_CACHE[key] = (_y2_volume(arms, cap, neck, ck), wall, ck)
            vol, wall, ck = _Y2_CACHE[key]
            neck_ = {"p": (0.0,) * 3 + (0.0, -math.cos(P["dip"]), -math.sin(P["dip"])) + (P["r_n"], P["l_n"])}
            bnd_, tl_, _ = _y2_fall(P, neck_, drop=False)
            vol += bnd_["V"] + tl_["V"]                                 # the CFD twin takes the Y, the bend and the short tail
            wall += 2.0 * math.pi * P["r_n"] * (bnd_["V"] + tl_["V"]) / (math.pi * P["r_n"] ** 2)
            out.update({"D_neck": 2.0 * P["r_n"], "arm_angle": math.degrees(P["gam"]), "dip_deg": math.degrees(P["dip"]),
                        "neck_length": P["l_n"], "arm_bend_R": P["Rb"], "arm_end_angle": math.degrees(P["gam_e"]),
                        "neck_start": P["ds"], "volume": vol, "wall_area": wall, "y2": P})
        return out
    r_n = r_a * math.sqrt(2.0)
    D_n = 2.0 * r_n
    gamma = math.radians(v(y["arm_angle"]))
    hs = 0.5 * spacing
    Ra = v(y["arm_bend_R_over_D_arm"]) * 2.0 * r_a
    x_b = hs - Ra * (1.0 - math.cos(gamma))         # where an arm's bend ends and its straight run starts
    z_b = Ra * math.sin(gamma)
    if x_b <= 0.0:
        raise ValueError("the Y's arm bends reach past the mirror plane")
    l_arm = x_b / math.sin(gamma)
    z_join = z_b + l_arm * math.cos(gamma)
    l_n = v(y["neck_over_D_neck"]) * D_n
    R = v(y["elbow_R_over_D_neck"]) * D_n
    run = v(y["run_over_D_neck"]) * D_n
    z_n0 = z_join - r_a * math.sin(gamma)           # the neck's foot: under the arms' end discs
    z_n1 = z_join + l_n
    union = _y_union(round(r_a, 12), round(r_n, 12), round(x_b, 12), round(z_b, 12), round(z_join, 12),
                     round(z_n0, 12), round(z_n1, 12), gamma, round(l_arm, 12))
    a_n, a_a = math.pi * r_n * r_n, math.pi * r_a * r_a
    arm_bends = 2.0 * a_a * Ra * gamma
    volume = union + arm_bends + a_n * (0.5 * math.pi * R + run)
    wall = 2.0 * math.pi * r_a * (l_arm + Ra * gamma) * 2.0 + math.pi * D_n * (l_n + 0.5 * math.pi * R + run)
    return {
        "enabled": True,
        "D_arm": 2.0 * r_a,
        "D_neck": D_n,
        "arm_angle": math.degrees(gamma),
        "arm_bend_R": Ra,
        "x_b": x_b,
        "z_b": z_b,
        "arm_length": l_arm,
        "arm_axis_length_total": 2.0 * (l_arm + Ra * gamma),
        "neck_length": l_n,
        "elbow_R": R,
        "run_length": run,
        "spacing": spacing,
        "z_disc": 0.0,
        "z_join": z_join,
        "z_neck_base": z_n0,
        "z_run": z_n1 + R,
        "y_mouth": R + run,
        "y_mouth_run": R + run,                       # the level run's end behind the neck axis (a bend's R + the run)
        "volume_union": union,
        "volume": volume,
        "wall_area": wall,
    }


def c1_outlet_y_drop(g):
    """The Y's down pipe behind the tower (user, 30 Nov 2026): the neck's bend (and the level run, if any) turn
    over and a second bend of the same R turns it down; the pipe falls from the second bend's foot to drop_end_z
    (the mill's mouth, not modelled). Plant z; `tail`, the part the C1 twin's CFD solid takes."""
    y = c1_outlet_y(g)
    c = cyclone(g, "C1")
    z_disc = layout(g)["z_dust"][1] + c["height"] + c["outlet_rise"]
    z_run = z_disc + y["z_run"]
    z_foot = z_run - y["elbow_R"]
    z_end = v(g["c1_outlet_y"]["drop_end_z"])
    if z_foot <= z_end:
        raise ValueError("the Y's down pipe ends above its bend")
    a_n = math.pi * 0.25 * y["D_neck"] ** 2
    length = z_foot - z_end
    return {"tail": v(g["c1_outlet_y"]["cfd_tail_over_D_neck"]) * y["D_neck"], "z_run": z_run, "z_foot": z_foot,
            "z_end": z_end, "length": length,
            "volume": a_n * (0.5 * math.pi * y["elbow_R"] + length),
            "wall_area": math.pi * y["D_neck"] * (0.5 * math.pi * y["elbow_R"] + length)}


def _plane_axis_s(p0, d, plane):
    """The axial distance from p0 at which the axis along d meets the plane (point, normal)."""
    P, n = plane
    return sum(n[i] * (P[i] - p0[i]) for i in range(3)) / sum(n[i] * d[i] for i in range(3))


def _mcyl_box(p0, d, r, L, plane_a, plane_b, m=4000):
    """The exact extent of a cylinder (axis from p0 along d, length L) cut at its start by plane_a and at its end by
    plane_b (a (point, normal) or None for a flat end): the body is convex, so the two end curves (a circle, or the
    ellipse where the surface meets the plane) hold its extremes."""
    d = np.array(d, float)
    e1 = np.cross(d, [0.0, 0.0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(d, e1)
    ph = np.linspace(0.0, 2.0 * math.pi, m)[:, None]
    ring = r * (np.cos(ph) * e1 + np.sin(ph) * e2)
    p0 = np.array(p0, float)
    out = []
    for plane, s_flat in ((plane_a, 0.0), (plane_b, L)):
        if plane is None:
            out.append(p0 + s_flat * d + ring)
        else:
            P, n = np.array(plane[0], float), np.array(plane[1], float)
            s = (n @ (P - p0) - ring @ n) / float(n @ d)
            out.append(p0 + s[:, None] * d + ring)
    allp = np.vstack(out)
    return tuple(allp.min(axis=0)) + tuple(allp.max(axis=0))


def _bend_box(P0, h, zt, Rb, phi, r, n=4000):
    """The exact extent of a bend (kind "bend": start P0, the horizontal direction h, the up direction zt, radius Rb,
    turn phi, bore radius r; it starts along zt and turns towards h): along each axis the centreline's coordinate
    +- r sqrt(1 - T_e^2), T the unit tangent, extremised over the turn (the two end discs included)."""
    lo, hi = [1e30] * 3, [-1e30] * 3
    for jj in range(n + 1):
        ps = phi * jj / n
        tan = tuple(h[i] * math.sin(ps) + zt[i] * math.cos(ps) for i in range(3))
        for i in range(3):
            cc = P0[i] + Rb * (h[i] * (1.0 - math.cos(ps)) + zt[i] * math.sin(ps))
            w = r * math.sqrt(max(0.0, 1.0 - tan[i] ** 2))
            lo[i], hi[i] = min(lo[i], cc - w), max(hi[i], cc + w)
    return tuple(lo) + tuple(hi)


def _cyl_box(p0, d, r, L):
    half = tuple(r * math.sqrt(max(0.0, 1.0 - x * x)) for x in d)
    e = tuple(p0[i] + d[i] * L for i in range(3))
    return (tuple(min(p0[i], e[i]) - half[i] for i in range(3)) + tuple(max(p0[i], e[i]) + half[i] for i in range(3)))


def c1_outlet_y_bodies(g):
    """c1_outlet_y.bas's bodies, in the plant frame (string 1 from the twin's placement, string 2 its x mirror):
    per string the two arms' bends (kind "bend", from the outlet discs' centres) and straight arms (cylinders),
    the neck, the neck's bend, the level run (only if run_length > 0), the second bend (the first run backwards:
    from its foot up and towards +y), the down pipe's tail and the rest. The run leaves along plant -y, behind
    the tower (the twin's placement is turned, so it is not the twin's y). The arms and the neck overlap at the
    joint; each body keeps its own volume (c1_outlet_y(g)["volume"] is the union)."""
    y = c1_outlet_y(g)
    tp = next(q for q in tower_placement(g)["parts"] if q["name"] == "C1_twin_1")
    R, o = tp["R"], tp["o"]
    c = cyclone(g, "C1")
    z_disc = c["height"] + c["outlet_rise"]          # from the dust outlet, = twin z

    def pl(p):                                        # twin frame -> plant frame
        return tuple(o[k] + sum(p[i] * R[i][k] for i in range(3)) for k in range(3))

    def dirp(d):
        return tuple(sum(d[i] * R[i][k] for i in range(3)) for k in range(3))

    r_a, r_n = 0.5 * y["D_arm"], 0.5 * y["D_neck"]
    rgb = (0.85, 0.35, 0.1)
    up = (0.0, 0.0, 1.0)
    if not y["enabled"]:
        a = 0.0
        n_top = n_base = None
    else:
        a = math.radians(y["arm_angle"])
        n_top = (0.0, 0.0, z_disc + y["z_join"] + y["neck_length"])
        n_base = (0.0, 0.0, z_disc + y["z_neck_base"])

    def cyl(name, p0, d, r, length):
        return {"name": name, "kind": "cyl", "p": tuple(p0) + tuple(d) + (r, length),
                "V": math.pi * r * r * length, "box": _cyl_box(p0, d, r, length), "rgb": rgb}

    def bend(name, P0, h, Rb, phi, r):
        return {"name": name, "kind": "bend", "p": tuple(P0) + tuple(h) + (Rb, phi, r),
                "V": math.pi * r * r * Rb * phi, "box": _bend_box(P0, h, up, Rb, phi, r), "rgb": rgb}

    def mcyl(name, a, d, r, L, plane_a, plane_b):
        """The piece from node a along d, length L (between the nodes, on the axis), cut at its start by plane_a and at
        its end by plane_b (each (point, normal) or None = flat, square to the axis)."""
        ext = r * 1.2                                   # past the node: the cut takes it off
        base = tuple(a[i] - d[i] * (ext if plane_a else 0.0) for i in range(3))
        length = L + (ext if plane_a else 0.0) + (ext if plane_b else 0.0)
        pa = plane_a if plane_a else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
        pb = plane_b if plane_b else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
        s0 = _plane_axis_s(base, d, plane_a) if plane_a else 0.0
        s1 = _plane_axis_s(base, d, plane_b) if plane_b else length
        return {"name": name, "kind": "mcyl", "p": tuple(base) + tuple(d) + (r, length) + tuple(pa[0]) + tuple(pa[1]) + tuple(pb[0]) + tuple(pb[1]),
                "V": math.pi * r * r * (s1 - s0), "box": _mcyl_box(base, d, r, length, plane_a, plane_b),
                "axis": (tuple(base[i] + d[i] * s0 for i in range(3)), tuple(base[i] + d[i] * s1 for i in range(3))), "rgb": rgb}

    one = []
    if not y["enabled"] and y["mode"] == 2:
        hs = 0.5 * y["spacing"]
        arms, cap, neck, ck = _y2_recs(y["y2"], {-1.0: pl((-hs, 0.0, z_disc)), 1.0: pl((hs, 0.0, z_disc))})
        for tag, sg in (("a", -1.0), ("b", 1.0)):
            one.append(dict(arms[sg][0], name=f"c1y_ARM_{tag}", rgb=rgb))
        one.append(dict(cap, name="c1y_CAP", rgb=rgb))
        neck.pop("end_face", None)
        one.append(dict(neck, name="c1y_NECK", rgb=rgb))
        bnd, tl, dr = _y2_fall(y["y2"], neck)
        tl["end_face"] = tuple(tl["axis"][1])
        one += [dict(bnd, name="c1y_BEND", rgb=rgb), dict(tl, name="c1y_TAIL", rgb=rgb), dict(dr, name="c1y_DROP", rgb=rgb)]
        return _mirrored_bodies(one)
    if not y["enabled"]:
        hs = 0.5 * y["spacing"]
        sl = math.radians(y["slope_deg"])
        h = (0.0, -1.0, 0.0)                          # behind the tower: plant -y
        # the unit axes of the four pieces: up, up-and-out at the slope (from the vertical), level, down-and-out
        ts = [up,
              tuple(math.sin(sl) * h[i] + math.cos(sl) * up[i] for i in range(3)),
              h,
              tuple(math.sin(sl) * h[i] - math.cos(sl) * up[i] for i in range(3))]
        lens = [y["vertical"], y["slope"], y["level"], y["slope"]]
        for tag, sg in (("a", -1.0), ("b", 1.0)):
            nodes = [pl((sg * hs, 0.0, z_disc))]
            for k in range(4):
                nodes.append(tuple(nodes[-1][i] + ts[k][i] * lens[k] for i in range(3)))
            planes = [None]
            for k in range(1, 4):                      # the mitre plane at node k: through it, normal the mean of the two axes
                nn = tuple(ts[k - 1][i] + ts[k][i] for i in range(3))
                nl = math.sqrt(sum(x * x for x in nn))
                planes.append((nodes[k], tuple(x / nl for x in nn)))
            planes.append(None)
            for k in range(4):
                one.append(mcyl(f"c1y_P{k + 1}_{tag}", nodes[k], ts[k], r_a, lens[k], planes[k], planes[k + 1]))
            one[-1]["end_face"] = nodes[4]
        return _mirrored_bodies(one)
    for tag, sg in (("a", -1.0), ("b", 1.0)):
        # the arm leaves its disc going up and turns in (towards the mirror plane) by gamma, then runs straight
        h_in = dirp((-sg, 0.0, 0.0))
        one.append(bend(f"c1y_ARM_BEND_{tag}", pl((sg * (y["x_b"] + y["arm_bend_R"] * (1.0 - math.cos(a))), 0.0, z_disc)),
                        h_in, y["arm_bend_R"], a, r_a))
        d = dirp((-sg * math.sin(a), 0.0, math.cos(a)))
        one.append(cyl(f"c1y_ARM_{tag}", pl((sg * y["x_b"], 0.0, z_disc + y["z_b"])), d, r_a, y["arm_length"]))
    one.append(cyl("c1y_NECK", pl(n_base), dirp(up), r_n, n_top[2] - n_base[2]))
    P0 = pl(n_top)
    h = (0.0, -1.0, 0.0)                              # the run leaves behind the tower: plant -y (user, 30 Nov 2026)
    Rb, phi = y["elbow_R"], 0.5 * math.pi
    one.append(bend("c1y_BEND", P0, h, Rb, phi, r_n))
    S = (P0[0] + Rb * h[0], P0[1] + Rb * h[1], P0[2] + Rb)
    if y["run_length"] > 0.0:
        one.append(cyl("c1y_RUN", S, h, r_n, y["run_length"]))
    E = (S[0] + y["run_length"] * h[0], S[1] + y["run_length"] * h[1], S[2])
    dp = c1_outlet_y_drop(g)
    foot = (E[0], E[1] + Rb * h[1], E[2] - Rb)      # y: E.y - Rb (further behind)
    one.append(bend("c1y_BEND2", foot, (0.0, 1.0, 0.0), Rb, phi, r_n))
    # the down pipe in two bodies: the tail (the C1 twin's CFD solid takes up to here) and the rest
    tail = min(dp["tail"], dp["length"])
    one.append(cyl("c1y_TAIL", (foot[0], foot[1], foot[2] - tail), up, r_n, tail))
    one.append(cyl("c1y_DROP", (foot[0], foot[1], dp["z_end"]), up, r_n, dp["length"] - tail))

    return _mirrored_bodies(one)


def _mirrored_bodies(one):
    """String 1's bodies named c1y_1_*, string 2's their x mirror c1y_2_*; the bends first (the macro revolves
    them: a revolve merges with what it touches)."""
    def mirror(b):                                   # string 2: x -> -x
        p = list(b["p"])
        for k in ((0, 3, 8, 11, 14, 17) if b["kind"] == "mcyl" else (0, 3, 6) if b["kind"] == "tbend"
                  else tuple(range(0, 3 + 3 * N_SWEEP, 3)) if b["kind"] == "sweep" else (0, 3)):
            p[k] = -p[k]
        bx = b["box"]
        out = dict(b, p=tuple(p), box=(-bx[3], bx[1], bx[2], -bx[0], bx[4], bx[5]))
        for key in ("end_face",):
            if key in b:
                out[key] = (-b[key][0],) + tuple(b[key][1:])
        if "axis" in b:
            out["axis"] = tuple((-q[0],) + tuple(q[1:]) for q in b["axis"])
        if "dense" in b:
            out["dense"] = b["dense"] * np.array([-1.0, 1.0, 1.0])
        if "d_end" in b:
            out["d_end"] = (-b["d_end"][0],) + tuple(b["d_end"][1:])
        return out

    bodies = [dict(b, name=b["name"].replace("c1y_", "c1y_1_")) for b in one]
    bodies += [dict(mirror(b), name=b["name"].replace("c1y_", "c1y_2_")) for b in one]
    bodies.sort(key=lambda b: b["kind"] not in ("bend", "tbend", "sweep"))
    return bodies


def c1_outlet_y_twin(g):
    """The C1 twin's CFD solid takes the Y system of string 1 as a section (user, 30 Nov 2026): the bodies of
    c1_outlet_y_bodies() but the down pipe's rest, turned into the twin's frame (x across the pair, y the ducts'
    direction, z from the dust outlets: p_twin_i = sum_k (p_k - o_k) R[i][k] with the placement's R, o), each with
    its exact extent there; the box of all, the outlet's level end z and the system's volume (the arms and the
    neck's union, the bends, the run, the tail)."""
    tp = next(q for q in tower_placement(g)["parts"] if q["name"] == "C1_twin_1")
    R, o = tp["R"], tp["o"]
    y = c1_outlet_y(g)
    dp = c1_outlet_y_drop(g) if y["enabled"] else None

    def pt(p):
        return tuple(sum((p[k] - o[k]) * R[i][k] for k in range(3)) for i in range(3))

    def dr(d):
        return tuple(sum(d[k] * R[i][k] for k in range(3)) for i in range(3))

    out = []
    for b in c1_outlet_y_bodies(g):
        if not b["name"].startswith("c1y_1_") or b["name"].endswith("_DROP"):
            continue
        p = b["p"]
        if b["kind"] == "cyl":
            box = _cyl_box(pt(p[:3]), dr(p[3:6]), p[6], p[7])
        elif b["kind"] == "mcyl":
            pa = None if not any(p[11:14]) else (pt(p[8:11]), dr(p[11:14]))
            pb = None if not any(p[17:20]) else (pt(p[14:17]), dr(p[17:20]))
            box = _mcyl_box(pt(p[:3]), dr(p[3:6]), p[6], p[7], pa, pb)
        elif b["kind"] == "sweep":
            box = _tube_box(np.array([pt(q) for q in b["dense"]]), p[-1])
        elif b["kind"] == "tbend":
            box = _bend_box(pt(p[:3]), dr(p[6:9]), dr(p[3:6]), p[9], p[10], p[11])
        elif b["kind"] == "cone":
            box = _cone_box(pt(p[:3]), dr(p[3:6]), p[6], p[7], p[8])
        else:
            box = _bend_box(pt(p[:3]), dr(p[3:6]), dr((0.0, 0.0, 1.0)), p[6], p[7], p[8])
        out.append({"name": b["name"][len("c1y_1_"):], "box": box})
    box = tuple(min(q["box"][i] for q in out) for i in range(3)) + tuple(max(q["box"][i + 3] for q in out) for i in range(3))
    r_n = 0.5 * y["D_neck"]
    if y["enabled"]:
        tail = min(dp["tail"], dp["length"])
        vol = y["volume"] + math.pi * r_n * r_n * (0.5 * math.pi * y["elbow_R"] + tail)
    else:
        vol = y["volume"]
    # the outlet faces' centres (twin frame): the end of the tail, or of each outlet's mouth
    ends = []
    for b in c1_outlet_y_bodies(g):
        if b["name"].startswith("c1y_1_") and b["name"].endswith("_TAIL"):
            p0, d, L = pt(b["p"][:3]), dr(b["p"][3:6]), b["p"][7]
            ends.append(tuple(p0[i] + d[i] * L for i in range(3)))
        elif b["name"].startswith("c1y_1_") and "end_face" in b:
            ends.append(pt(b["end_face"]))
    return {"bodies": out, "box": box, "R": R, "o": o, "ends": ends, "volume": vol, "overlap": 0.0}


# ======================================================================
# Layout (plant_topology_2d.bas Derive): one string, x > 0 outboard
# ======================================================================
def column_offset(g):
    """The two columns' offset: as far apart as the widest riser asks."""
    c = {s: cyclone(g, f"C{s}") for s in range(2, 6)}
    rs = {s: riser_inlet(g, f"C{s}", c[s + 1]["D_vortex"]) for s in (4, 3, 2)}
    return max(r["offset"] for r in rs.values())


def c5_riser(g):
    """C5's inlet as the plant has it (user, 30 Nov 2026: "the standard riser and elbow", turned upside down
    for the gooseneck's leg coming down from above): the CFD C5's own riser inlet (riser_inlet), of the leg's
    bore, mirrored in z about the level duct's centreline."""
    return riser_inlet(g, "C5", v(g["gooseneck"]["D_leg"]))


def c5_leg_to_axis(g):
    """The leg's axis to C5's barrel axis plane along the inlet duct (x)."""
    return -c5_riser(g)["x"]


def c5_leg_end_over_roof(g):
    """The leg's bottom face (C5_plant's stub top) over C5's roof plane: the mirrored seam's foot,
    drop - H_inlet over it, then the stub `c5_riser_stub` of the leg's bore above that."""
    return c5_riser(g)["drop"] - cyclone(g, "C5")["H_inlet"] + v(g["gooseneck"]["c5_riser_stub"])


def c5_offset_from_leg(g):
    """C5's axis relative to the leg's axis (x_leg, 0), plan (user, 30 Nov 2026: the elbows lean back, -y,
    and the C5 stand behind the calciner, between the two legs, not beside it): the elbow carries the flow
    `elbow_length x sin(elbow_angle)` back to the mouth's centre, C5's duct runs on back from there
    (c5_leg_to_axis to the barrel's axis), the barrel inboard of it by the duct's offset yd (C5_plant
    turned -90 deg about z: its +x duct towards -y, its barrel on the duct's -y side = towards the axis;
    c5_barrel_outboard 1: the mirrored solid turned +90 deg, the barrel outboard, away from the axis)."""
    gn = g["gooseneck"]
    duct5 = cyclone_duct_inlet(g, "C5")
    yd = 0.5 * (duct5["y_inner"] + duct5["y_outer"])
    run = v(gn["elbow_length"]) * math.sin(math.radians(v(gn["elbow_angle"])))
    side = 1.0 if v(gn["c5_barrel_outboard"]) > 0 else -1.0
    return (side * yd, -(run + c5_leg_to_axis(g)))


def tower_x_leg(g):
    """The legs' axes, x (string 1; y = 0): the least that keeps the legs `leg_calciner_gap` off the
    vessel's wall, C5 and C4 `tower_calciner_gap` clear of the calciner (bore to bore) and of the other
    string (mirror in x = 0)."""
    cal, c5, c4 = calciner(g), cyclone(g, "C5"), cyclone(g, "C4")
    gap = v(g["layout"]["tower_calciner_gap"])
    ph = math.radians(v(g["layout"]["tower_c4_dir_deg"]))
    off = column_offset(g)
    ox5, oy5 = c5_offset_from_leg(g)
    x = cal["R"] + 0.5 * v(g["gooseneck"]["D_leg"]) + v(g["gooseneck"]["leg_calciner_gap"])
    for r_c, ox, oy in ((0.5 * c5["D_barrel"], ox5, oy5),
                        (0.5 * c4["D_barrel"], ox5 + off * math.cos(ph), oy5 + off * math.sin(ph))):
        d = cal["R"] + r_c + gap
        if d > abs(oy):
            x = max(x, math.sqrt(d * d - oy * oy) - ox)
        x = max(x, 0.5 * (2.0 * r_c + gap) - ox)       # the two strings' barrels apart
    return x


def tower_x5(g):
    """Where C5's axis stands, x (string 1): the leg's axis (tower_x_leg) and C5's offset from it."""
    return tower_x_leg(g) + c5_offset_from_leg(g)[0]


def layout(g):
    """Where everything stands, z above ground, x from the calciner
    axis on one string's side: the kiln inlet chamber, the calciner on
    it, the tertiary air duct, C5 by the gooseneck leg, C4..C2 each
    roof flush with the top of the outlet bend below it, R1 straight up
    on C2's axis and the twin C1 over it. C4..C2 each over the outlet
    pipe of the one below, which rises beside it into its inlet."""

    L = g["layout"]
    cal, gn, kl = calciner(g), gooseneck(g), kiln(g)
    c = {s: cyclone(g, f"C{s}") for s in range(1, 6)}
    br = c1_branch(g)

    a_ch = 0.5 * kl["D"] + v(L["chamber_margin"])
    z_ch0 = v(L["kiln_axis_z"]) - a_ch
    sec = chamber_section(g)
    z0 = z_ch0 + sec["height"]                    # the calciner's throat foot, the top of the chamber's throat
    z_cone_top = z0 + cal["z_cone_top"]
    z_roof_cal = z0 + cal["z_roof"]
    z_gn_top = z0 + gn["crown"]                   # the arch's top
    z_gn_end = z0 + gn["z_end"]                   # the CFD's outlet faces
    ta = calciner_inlets(g)["tertiary_air"]
    r_ta = 0.5 * ta["D"]
    z_ta = z0 + ta["z"]

    r_leg = 0.5 * gn["D_leg"]
    x_inner = tower_x5(g)                         # C5's axis: the leg stands over the start of its inlet duct (28 Nov 2026)
    # R4..R2 (user decision, 17 Nov 2026): each the outlet pipe of the
    # cyclone below, straight up under the inlet of the one above and
    # turning in at its top; the two columns as far apart as the widest
    # riser asks, every riser then set at that spacing
    offset = column_offset(g)
    rs = {s: riser_inlet(g, f"C{s}", c[s + 1]["D_vortex"], offset) for s in (4, 3, 2)}
    x_outer = x_inner + offset
    col = {5: x_inner, 4: x_outer, 3: x_inner, 2: x_outer}

    # C5's inlet axis is the arms' level runs' axis (the CFD's outlet faces, which gooseneck()
    # puts at the same height by the same rule)
    z_dust = {5: z_ta + r_ta + v(L["c5_over_tertiary_air"])}

    def top(s):        # the outlet pipe's top, where its bend starts
        return z_dust[s] + c[s]["height"] + c[s]["outlet_rise"]

    # each C4..C2 stands with its dust outlet dust_over_roof over the roof
    # under it (the cyclone two below shares its column, its riser's top
    # just under this one's roof), or as high as the CFD outlet pipe
    # below and the riser's turn ask
    gap = v(L["dust_over_roof"])
    riser_vertical = {}
    for s in (4, 3, 2):
        below = s + 1
        roof_below = z_dust[below] + c[below]["height"]
        # user 28 Nov 2026: a riser is one cylindrical duct, owned by the cyclone it feeds (the plant
        # variants C4_r4 / C4_s3 / C4_s2: it runs from the roof of the cyclone below to the elbow's seam)
        # and as short as the stack allows: C(s)'s dust outlet dust_over_roof over that roof, the riser's
        # vertical what is left under the elbow bend (shortened from 8.5 m by the 1.47 m of gap, user:
        # "kule kalsinatöre göre çok yüksek")
        step = c[s]["height"] + gap
        if step - rs[s]["drop"] <= 0.0:
            raise ValueError(f"layout: C{s}'s riser would have no vertical ({step - rs[s]['drop']:.2f} m)")
        z_dust[s] = roof_below + step - c[s]["height"]
        riser_vertical[s] = step - rs[s]["drop"]

    tw = c1_twin(g)
    y_rise = tw["y_rise"]
    # R1 straight up on C2's axis (user decision, 17 Nov 2026): C2's
    # outlet pipe, its bore unchanged (21 Nov 2026), up to the Y
    z_foot = top(2)
    # C1 over C2's outlet pipe by the stage gap (its meal reaching R2),
    # or as high as R1's rise and Y ask before the C1 CFD branch's floor
    z_dust[1] = max(
        top(2) + v(L["stage_gap"]),
        z_foot + v(L["r1_up_min"]) + y_rise - br["z_floor"],
    )
    d_c1 = 0.5 * tw["spacing"]        # the twin's ducts face each other across R1's axis

    # The kiln out of the chamber's +x side, falling at its slope; the
    # cooler under its discharge, the hood (the chamber's mirror) on it
    alpha = math.atan(0.01 * kl["slope"])
    x_kiln_end = a_ch + kl["L"] * math.cos(alpha)
    z_kiln_end = v(L["kiln_axis_z"]) - kl["L"] * math.sin(alpha)
    co = cooler(g)
    z_cooler = z_kiln_end - 0.5 * kl["D"] - v(L["cooler_drop"]) - co["casing_height"]
    hd = kiln_hood(g)
    z_hood = z_kiln_end - hd["below"]               # on the cooler's roof
    # The chamber's section (user sketch, 21 Nov 2026): chamber_section
    x_toe, z_toe = sec["toe"][0], z_ch0 + sec["toe"][1]
    z_ramp_top = z_ch0 + sec["ramp_top"][1]

    return {
        "a_chamber": a_ch,
        "z_chamber_floor": z_ch0,
        "z_calciner_throat": z0,
        "z_calciner_cone_top": z_cone_top,
        "z_calciner_roof": z_roof_cal,
        "z_gooseneck_top": z_gn_top,
        "y_gooseneck": gn["y_off"],
        "z_gooseneck_cfd_end": z_gn_end,
        "z_tertiary_air": z_ta,
        "x_inner": x_inner,
        "x_outer": x_outer,
        "column_offset": offset,
        "col": col,
        "riser": rs,
        "riser_vertical": riser_vertical,
        "z_dust": z_dust,
        "z_roof": {s: z_dust[s] + c[s]["height"] for s in z_dust},
        "z_top": {s: top(s) for s in z_dust},
        "z_c5_inlet": z_dust[5] + c[5]["height"],
        "x_r1": x_outer,
        "d_c1": d_c1,
        "x_c1": (x_outer - d_c1, x_outer + d_c1),
        "z_r1_foot": z_foot,
        "z_r1_split": z_dust[1] + br["z_floor"] - y_rise,
        "z_tower": z_dust[1] + c[1]["height"] + c[1]["outlet_rise"] + c1_outlet_y(g)["z_run"] + 0.5 * c1_outlet_y(g)["D_neck"],
        "x_gooseneck_leg": gn["x_leg"],
        "chamber_ramp_deg": sec["ramp_deg"],
        "chamber_ramp_toe": (x_toe, z_toe),
        "z_chamber_ramp_top": z_ramp_top,
        "kiln_end": (x_kiln_end, z_kiln_end),
        "cooler_x": (x_kiln_end, x_kiln_end + co["length"]),
        "cooler_z": (z_cooler, z_cooler + co["casing_height"]),
        "hood_x": (x_kiln_end, x_kiln_end + hd["depth"]),
        "hood_z": (z_hood, z_hood + hd["H"]),
    }


# ======================================================================
# The gas paths between the stages (user decisions, 14 Oct 2026)
# ======================================================================
def _pipe(D, length):
    return {
        "D": D,
        "length": length,
        "volume": 0.25 * math.pi * D * D * length,
        "wall_area": math.pi * D * length,
    }


def _sum(*parts):
    return {
        "volume": sum(p["volume"] for p in parts),
        "wall_area": sum(p["wall_area"] for p in parts),
        "parts": parts,
    }


def stage_riser(g, k):
    """R(k), k = 2..4: the gas from C(k+1) up to C(k) (user decision,
    17 Nov 2026): C(k+1)'s outlet pipe straight up from its roof beside
    C(k) (its first outlet_rise the CFD domain's), the transition whose
    walls turn in at riser_slope_deg (circle -> the volute inlet) and
    the level duct into C(k)'s volute. Before, it was C(k+1)'s CFD
    outlet pipe, its 90 deg bend and a level leg 15 m over to C(k)."""
    s = k + 1
    c = cyclone(g, f"C{s}")
    L = layout(g)
    r = L["riser"][k]
    trans = {"D": r["D"], "length": r["length"], "volume": r["volume"], "wall_area": r["wall_area"]}
    duct = {"length": r["level"], "volume": r["duct_volume"], "wall_area": r["duct_wall_area"]}
    out = _sum(_pipe(c["D_vortex"], L["riser_vertical"][k]), trans, duct)
    out["riser"] = r
    out["lining"] = riser_lining(g, k, c["D_vortex"])
    return out


def r1_path(g):
    """R1, the gas from C2 up to the twin C1, per string: C2's CFD
    outlet pipe (its rise over the roof), then the same bore straight
    up on C2's axis to its Y (user decisions, 17 Nov 2026; 21 Nov 2026
    no reducer: R1 = C2's D_x), then each twin's branch (half R1's
    area) up to its bend, the bend, the transition and the inlet duct
    to the barrel. The Y's own short pieces are taken as the branches'
    run."""
    c2, br, L = cyclone(g, "C2"), c1_branch(g), layout(g)
    D2 = c2["D_vortex"]
    D1 = r1_D(g)
    up = L["z_r1_split"] - L["z_r1_foot"]
    branch_up = (L["z_dust"][1] + br["z_bend"]) - L["z_r1_split"]
    bend = math.radians(br["bend_deg"]) * br["bend_R"]
    duct = br["transition"] + v(g["cyclone_domain"]["inlet_duct_length"])
    n = cyclone(g, "C1")["per_string"]
    branch = _pipe(br["D"], branch_up + bend + duct)
    branches = {"volume": n * branch["volume"], "wall_area": n * branch["wall_area"]}
    out = _sum(
        _pipe(D2, c2["outlet_rise"]),
        _pipe(D1, up),
        branches,
    )
    out["branch"] = branch
    out["branches"] = n
    out["lining"] = riser_lining(g, 1, D1)                 # the trunk (C2's outlet rise: D2 = D1, no reducer)
    out["branch_lining"] = riser_lining(g, 1, br["D"])
    return out


def gooseneck_plant(g):
    """The gooseneck as the plant has it (user decisions, 14 Oct 2026 and
    28 Nov 2026): the neck, arms and legs as the CFD's; each leg comes down
    over its C5's axis and ends in its oblique cut at C5's inlet axis, so no
    run is added to the CFD's. Volume and wall area, both legs."""
    gn = gooseneck(g)
    return {
        "leg_length": 0.0,
        "volume": gn["volume"],
        "wall_area": gn["wall_area"],
    }


# ======================================================================
# The twin's geometry (main.load_cfg puts it into the config)
# ======================================================================
# The config keys that are geometry: they come from here and must not
# be written in configs/twin_cfg.yaml.
TWIN_KEYS = {
    "kiln": ("length", "diameter", "lining", "coating_max_t",
             "burner_momentum_per_MW"),
    "transition": ("length",),
    "motion": ("inclination_pct",),
    "calciner": ("length", "diameter", "zone_segments"),
    "preheater": ("strings", "stages"),
    "cooler": ("length", "width", "casing_height"),
}


def twin_sections(g=None):
    """The config keys of TWIN_KEYS, derived from the source.

    preheater.stages, in the twin's gas order (Stage 1 = C4 ... C1):
    each the riser below the cyclone plus the cyclone, per string --
    R4..R2 the CFD outlet pipes of C5..C3, R1 C2's outlet, R1 and the
    twin branches. calciner.zone_segments: the vessel above the meal's
    entry (calciner_above_feed; the fuel burns there), the gooseneck to
    the C5 inlets, the C5s (all strings)."""

    g = g or load()
    k, cal, coo, L = kiln(g), calciner(g), cooler(g), layout(g)
    kb = kiln_burner(g)
    strings = v(g["plant"]["strings"])

    stages = []
    for s in (4, 3, 2, 1):
        c = cyclone(g, f"C{s}")
        if s == 1:
            r = r1_path(g)
            br = c1_branch(g)
            h = L["z_dust"][1] + br["z_bend"] - L["z_roof"][2]
        else:
            r = stage_riser(g, s)
            h = L["z_roof"][s] - L["z_roof"][s + 1]          # the riser, roof below to roof
        stages.append({
            "cyclone": f"C{s}",
            "cyclones_per_string": c["per_string"],
            "cyclone_volume": c["volume"],
            "cyclone_wall_area": c["wet_area"],
            "cyclone_height": c["height"],
            "riser_volume": r["volume"],
            "riser_wall_area": r["wall_area"],
            "riser_height": h,
            "riser_lining_of": r["lining"]["of"],                   # yaml risers.R<k>.lining_of
        })

    c5 = cyclone(g, "C5")
    gp = gooseneck_plant(g)
    vf = calciner_above_feed(g)
    n5 = strings * c5["per_string"]

    return {
        # diameter: the brick's hot face; the gas and the bed's free bore
        # inside the coating is solved (main.Twin.run, physics/coating.py)
        "kiln": {"length": k["L"], "diameter": k["D"],
                 "lining": dict(k["lining"]),
                 "coating_max_t": k["coating_max_t"],
                 # the burner's momentum per MW (kiln_burner(): JETFLEX
                 # channel pressures; physics/flame.py); the fuel's
                 # fineness is the fuel analysis's (chemistry/fuel.py)
                 "burner_momentum_per_MW": kb["momentum_per_MW"]},
        "transition": {"length": k["transition_L"]},
        "motion": {"inclination_pct": k["slope"]},
        "calciner": {
            "length": cal["H"],
            "diameter": cal["D"],
            "zone_segments": [
                {"name": "vessel", "volume": vf["volume"],
                 "wall_area": vf["wall_area"], "fuel": True},
                {"name": "gooseneck", "volume": gp["volume"], "wall_area": gp["wall_area"]},
                {"name": "C5", "volume": n5 * c5["volume"], "wall_area": n5 * c5["wet_area"]},
            ],
        },
        "preheater": {"strings": strings, "stages": stages},
        "cooler": {"length": coo["length"], "width": coo["width"],
                   "casing_height": coo["casing_height"]},
    }


def apply_to_config(cfg, g=None):
    """Put the twin's geometry into a loaded config, in place. A
    geometry key already written in the config is an error: the
    single source would have two values."""
    for section, keys in TWIN_KEYS.items():
        for key in keys:
            if key in (cfg.get(section) or {}):
                raise ValueError(
                    f"configs: {section}.{key} is geometry; it comes from "
                    "geometry/plant_geometry.yaml and must not be written in the config"
                )
    for section, values in twin_sections(g).items():
        if cfg.get(section) is None:
            cfg[section] = {}
        cfg[section].update(values)
    return cfg


def load_config(path):
    """A twin config file with the plant's geometry put in."""
    with open(path, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    return apply_to_config(cfg)


# ======================================================================
# Raw-material VRM (user, 29 Nov 2026): mechanical envelope, not a CFD input
# ======================================================================
def raw_mill(g):
    """The raw-material VRM as simple envelopes (geometry/mill/raw_mill.md), in
    the mill's own frame: origin on the table's axis at the ground, z up, azimuths
    in plan from +x counter-clockwise. A three-roller mill with a cage-rotor
    separator, sized from the vendor table's table diameter and the images' ratios
    (plant_geometry.yaml: raw_mill). It takes string 2's preheater exhaust.

    "bodies" as kiln_rotax(): ring, box, cyl, plus the new
      cone  p = (r_bottom, r_top, z0, z1, t)   frustum shell about z, outer radii, wall t
    "ports": named openings {centre, dir (the flow's direction through it), D}.
    "drying": the gas's heat balance against the meal's; "w_max" is the highest feed
    moisture (wet basis) the string's gas dries, the limit the plant must meet."""
    m = g["raw_mill"]
    f = g["id_fan"]
    Dt = v(m["table_D"])
    Rt = 0.5 * Dt
    wt = v(m["wall_t"])
    z_tt = v(m["table_t"])

    # -- the duty: string 2's exhaust through the mill ------------------------
    m_in, T_in = v(f["exhaust_flow_per_string"]), v(f["exhaust_T"])
    M_g = v(f["exhaust_molar_mass"]) * 1.0e-3
    P = P_ATM - v(f["inlet_underpressure"])
    rho_in = P * M_g / (R_GAS * T_in)
    q_in = m_in / rho_in
    D_in = math.sqrt(4.0 * q_in / (math.pi * v(m["inlet_duct_velocity"])))
    m_dry = v(m["design_throughput"])
    w_ref = v(m["moisture_ref"])
    T_out = v(m["outlet_T"])
    leak = m_in * v(m["false_air"])
    evap = m_dry * w_ref / (1.0 - w_ref)
    m_out = m_in + leak + evap
    n_out = m_in / M_g + leak / AIR_M + evap / MOLAR_MASS["H2O"]
    rho_out = P * (m_out / n_out) / (R_GAS * T_out)
    q_out = m_out / rho_out
    D_out = math.sqrt(4.0 * q_out / (math.pi * v(m["outlet_duct_velocity"])))
    # drying: the gas's sensible heat from T_in to T_out; the meal and the leak air take their
    # share to T_out, the rest evaporates water (liquid heated to T_out + latent heat)
    q_avail = m_in * v(m["gas_cp"]) * (T_in - T_out)
    q_leak = leak * v(m["gas_cp"]) * (T_out - v(m["feed_T"]))
    q_meal = m_dry * v(m["meal_cp"]) * (T_out - v(m["feed_T"]))
    h_ev = v(m["latent_heat"]) + v(m["water_cp"]) * (T_out - v(m["feed_T"]))
    e_max = max(0.0, (q_avail - q_leak - q_meal) / h_ev)
    drying = {"q_avail": q_avail, "q_leak": q_leak, "q_meal": q_meal, "evap_max": e_max,
              "w_max": e_max / (m_dry + e_max), "w_ref": w_ref, "evap_ref": evap,
              "ok_ref": e_max >= evap}

    # -- the shell ------------------------------------------------------------
    R_b = 0.5 * v(m["base_D_over_table"]) * Dt
    z_t = v(m["base_h_over_table"]) * Dt                 # table top
    z_b = z_t - z_tt                                     # base top, table bottom
    R_l = 0.5 * v(m["lower_D_over_table"]) * Dt
    z_l1 = z_t + v(m["lower_h_over_table"]) * Dt
    R_s = 0.5 * v(m["sep_D_over_table"]) * Dt
    z_c1 = z_l1 + v(m["cone_h_over_table"]) * Dt
    z_s1 = z_c1 + v(m["sep_h_over_table"]) * Dt
    R_rot = 0.5 * v(m["rotor_D_over_table"]) * Dt
    z_r0 = z_c1 + v(m["rotor_base_over_table"]) * Dt
    z_r1 = z_r0 + v(m["rotor_h_over_table"]) * Dt
    if not (R_b < R_l and R_s < R_l and R_rot < R_s and z_r1 < z_s1):
        raise ValueError("raw_mill: the shell's stack is not nested")
    R_roof = 0.5 * v(m["roof_top_D_over_table"]) * Dt
    z_roof = z_s1 + v(m["roof_h_over_table"]) * Dt

    # -- the rollers ----------------------------------------------------------
    n_r = int(v(m["roller_n"]))
    r_m = 0.5 * v(m["track_D_over_table"]) * Dt
    r_r = 0.5 * v(m["roller_D_over_table"]) * Dt
    w_r = v(m["roller_w_over_table"]) * Dt
    z_rc = z_t + r_r - v(m["roller_bed"])
    r_in = r_m - 0.5 * w_r
    if r_m + 0.5 * w_r > Rt:
        raise ValueError("raw_mill: a roller runs past the table's edge")
    if n_r > 1 and 2.0 * r_in * math.sin(math.pi / n_r) < 2.0 * r_r + 0.05:
        raise ValueError("raw_mill: neighbouring rollers touch")
    R_rej = 0.5 * v(m["reject_outlet_D_over_table"]) * Dt
    z_rb = z_rc + r_r + v(m["reject_gap"])
    if z_rb > z_r0 - 0.5:
        raise ValueError("raw_mill: no room for the reject cone")

    bodies = []

    def add(name, kind, p, V, box, rgb):
        bodies.append({"name": name, "kind": kind, "p": tuple(p), "V": V, "box": tuple(box), "rgb": rgb})

    STEEL, RED, BLUE, GREY = (0.62, 0.64, 0.66), (0.75, 0.15, 0.15), (0.1, 0.16, 0.72), (0.45, 0.46, 0.48)

    def ring(name, r0, r1, z0, z1, rgb):
        add(name, "ring", (r0, r1, z0, z1), math.pi * (r1 * r1 - r0 * r0) * (z1 - z0), (-r1, -r1, z0, r1, r1, z1), rgb)

    def cone(name, rb, rt, z0, z1, t, rgb):
        def vol(a, b):
            return math.pi * (z1 - z0) / 3.0 * (a * a + a * b + b * b)
        add(name, "cone", (rb, rt, z0, z1, t), vol(rb, rt) - vol(rb - t, rt - t),
            (-max(rb, rt), -max(rb, rt), z0, max(rb, rt), max(rb, rt), z1), rgb)

    def cyl(name, base, d, r, L, rgb):
        e = tuple(base[i] + d[i] * L for i in range(3))
        half = tuple(r * math.sqrt(max(0.0, 1.0 - d[i] ** 2)) for i in range(3))
        lo = tuple(min(base[i], e[i]) - half[i] for i in range(3))
        hi = tuple(max(base[i], e[i]) + half[i] for i in range(3))
        add(name, "cyl", tuple(base) + tuple(d) + (r, L), math.pi * r * r * L, lo + hi, rgb)

    def box(name, x0, x1, y0, y1, z0, z1, rgb):
        add(name, "box", (x0, x1, y0, y1, z0, z1), (x1 - x0) * (y1 - y0) * (z1 - z0), (x0, y0, z0, x1, y1, z1), rgb)

    def u_of(az):
        a = math.radians(az)
        return math.cos(a), math.sin(a)

    def axis_u(az):                                      # a box's side direction: a quarter turn only
        ux, uy = u_of(az)
        if min(abs(ux), abs(uy)) > 1e-9:
            raise ValueError("raw_mill: a motor's azimuth must be a multiple of 90 deg (its box is axis-aligned)")
        return round(ux), round(uy)

    def side_box(name, u, r0, L, a, z0, a_z, rgb):
        # a box a (across) x a_z (high) from r0 to r0 + L along the axis-aligned direction u
        xs = sorted((u[0] * r0, u[0] * (r0 + L))) if u[0] else (-0.5 * a, 0.5 * a)
        ys = sorted((u[1] * r0, u[1] * (r0 + L))) if u[1] else (-0.5 * a, 0.5 * a)
        box(name, xs[0], xs[1], ys[0], ys[1], z0, z0 + a_z, rgb)

    # base, table, louver ring
    ring("base", R_b - v(m["base_wall_t"]), R_b, 0.0, z_b, STEEL)
    ring("table", 0.0, Rt, z_b, z_t, BLUE)
    ring("louver_ring", Rt + 0.05, Rt + 0.05 + v(m["louver_width"]), z_b, z_t + 0.1, GREY)
    # housings
    ring("lower_housing", R_l - wt, R_l, z_b, z_l1, STEEL)
    cone("upper_cone", R_l, R_s, z_l1, z_c1, wt, STEEL)
    ring("separator_housing", R_s - wt, R_s, z_c1, z_s1, STEEL)
    cone("roof", R_s, R_roof, z_s1, z_roof, wt, STEEL)
    ring("cage_rotor", R_rot - 0.15, R_rot, z_r0, z_r1, RED)
    cone("reject_cone", R_rej, R_rot, z_rb, z_r0, wt, STEEL)
    # rollers and their arms
    for k in range(n_r):
        ux, uy = u_of(v(m["roller_azimuth"]) + 360.0 * k / n_r)
        cyl(f"roller_{k + 1}", (ux * r_in, uy * r_in, z_rc), (ux, uy, 0.0), r_r, w_r, BLUE)
        r_a0 = r_m + 0.5 * w_r
        cyl(f"roller_arm_{k + 1}", (ux * r_a0, uy * r_a0, z_rc), (ux, uy, 0.0), 0.5 * v(m["arm_D"]),
            R_l + v(m["arm_out"]) - r_a0, GREY)
    # main motor (at ground, off the base) and the separator's drive on the roof
    a_m = v(m["motor_side_ref"]) * (v(m["main_motor_P"]) / 1.0e5) ** (1.0 / 3.0)
    L_m = v(m["motor_length_ratio"]) * a_m
    side_box("main_motor", axis_u(v(m["motor_azimuth"])), R_b + v(m["motor_gap"]), L_m, a_m, 0.0, a_m, BLUE)
    a_s = v(m["motor_side_ref"]) * (v(m["sep_drive_P"]) / 1.0e5) ** (1.0 / 3.0)
    s_g = v(m["sep_gearbox_side"])
    cyl("separator_pedestal", (0.0, 0.0, z_roof), (0.0, 0.0, 1.0), 0.55, 1.2, GREY)
    box("separator_gearbox", -0.5 * s_g, 0.5 * s_g, -0.5 * s_g, 0.5 * s_g, z_roof + 1.2, z_roof + 1.2 + s_g, GREY)
    u_sm = axis_u(v(m["outlet_azimuth"]) + 180.0)
    side_box("separator_motor", u_sm, 0.5 * s_g, v(m["motor_length_ratio"]) * a_s, a_s, z_roof + 1.2, a_s, BLUE)
    # the ducts and the chute
    ports = {}
    ux, uy = u_of(v(m["gas_azimuth"]))
    z_g = z_b + 0.5 * D_in
    L_g = v(m["gas_leg"]) + 0.2
    cyl("hot_gas_duct", ((R_l - 0.2) * ux, (R_l - 0.2) * uy, z_g), (ux, uy, 0.0), 0.5 * D_in, L_g, STEEL)
    ports["hot_gas_in"] = {"centre": ((R_l + v(m["gas_leg"])) * ux, (R_l + v(m["gas_leg"])) * uy, z_g),
                           "dir": (-ux, -uy, 0.0), "D": D_in, "m": m_in, "T": T_in}
    th = math.radians(v(m["outlet_angle"]))
    ux, uy = u_of(v(m["outlet_azimuth"]))
    d_o = (math.cos(th) * ux, math.cos(th) * uy, math.sin(th))
    b_o = ((R_s - 0.3) * ux, (R_s - 0.3) * uy, z_s1 - 1.0)
    L_o = v(m["outlet_leg"])
    cyl("outlet_duct", b_o, d_o, 0.5 * D_out, L_o, STEEL)
    ports["product_out"] = {"centre": tuple(b_o[i] + d_o[i] * L_o for i in range(3)), "dir": d_o,
                            "D": D_out, "m": m_out, "T": T_out}
    th = math.radians(v(m["chute_angle"]))
    ux, uy = u_of(v(m["feed_azimuth"]))
    z_w = z_t + v(m["chute_z_over_table"]) * Dt
    if not z_l1 <= z_w <= z_c1:
        raise ValueError("raw_mill: the chute meets the wall outside the upper cone")
    r_w = R_l - (R_l - R_s) * (z_w - z_l1) / (z_c1 - z_l1)
    L_c = v(m["chute_len"])
    mouth = (r_w * ux + L_c * math.cos(th) * ux, r_w * uy + L_c * math.cos(th) * uy, z_w + L_c * math.sin(th))
    d_c = (-math.cos(th) * ux, -math.cos(th) * uy, -math.sin(th))
    cyl("feed_chute", mouth, d_c, 0.5 * v(m["chute_D"]), L_c, GREY)
    ports["feed_in"] = {"centre": mouth, "dir": d_c, "D": v(m["chute_D"]), "m": m_dry}

    lo = tuple(min(b["box"][i] for b in bodies) for i in range(3))
    hi = tuple(max(b["box"][i] for b in bodies) for i in range(3, 6))
    return {"bodies": bodies, "box": lo + tuple(hi), "ports": ports, "drying": drying,
            "table_D": Dt, "z_table": z_t, "R_lower": R_l, "R_sep": R_s, "z_top": z_roof + 1.2 + s_g,
            "D_gas_in": D_in, "D_gas_out": D_out, "q_in": q_in, "q_out": q_out,
            "main_motor_side": a_m, "roller_R": r_r, "roller_z": z_rc}
