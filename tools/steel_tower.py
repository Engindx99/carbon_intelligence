"""Steel support tower of the preheater: loads, frame, member list.

Everything is derived from geometry/plant_geometry.py (tower_layout, layout,
cyclone); nothing is copied. SI units. Masses are Estimated (ESTIMATED_SPECIFIC).

    python3 -m tools.steel_tower     # writes geometry/tower_steel.json
"""
from geometry import plant_geometry as pg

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


# ------------------------------------------------------------------ frame
MAX_BAY = 12.0        # [m] largest post spacing on a perimeter face
MAX_STOREY = 8.0      # [m] largest storey height (intermediate perimeter levels are added)
MARGIN = 2.0          # [m] perimeter clear of the outermost cyclone wall
RING_CLEAR = 0.3      # [m] support ring clear of the barrel wall

# EN 10365 / manufacturer tables (values entered by hand: verify against a
# table before issue). A [m2], Iy, Iz [m4], Wel_y [m3], fy [Pa].
def _sec(A_cm2, Iy_cm4, Iz_cm4, W_cm3):
    return {"A": A_cm2 * 1e-4, "Iy": Iy_cm4 * 1e-8, "Iz": Iz_cm4 * 1e-8,
            "Wel_y": W_cm3 * 1e-6, "fy": 355e6, "E": 210e9, "rho": 7850.0,
            "source": "EN 10365 section tables, entered 29 Nov 2026, Estimated until checked"}


SECTIONS = {
    "HEB600": _sec(270.0, 171000.0, 13530.0, 5701.0),
    "HEB500": _sec(238.6, 107200.0, 12620.0, 4287.0),
    "IPE600": _sec(156.0, 92080.0, 3387.0, 3069.0),
    "IPE500": _sec(116.0, 48200.0, 2142.0, 1928.0),
    "HEA200": _sec(53.83, 3692.0, 1336.0, 389.6),
    "UPN100": _sec(13.5, 206.0, 29.3, 41.2),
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


def _string_frame(loads, tag):
    """One string's frame: nodes {id: [x,y,z]}, members [...]. Floors have a
    square support ring round each load (clear of the barrel wall, none through
    its axis where the cone and the outlet pipe go), a perimeter, and the grid
    of ring-line extensions between; segments inside a ring are dropped."""
    x_lo = min(l["xyz"][0] - 0.5 * l["D"] for l in loads) - MARGIN
    x_hi = max(l["xyz"][0] + 0.5 * l["D"] for l in loads) + MARGIN
    y_lo = min(l["xyz"][1] - 0.5 * l["D"] for l in loads) - MARGIN
    y_hi = max(l["xyz"][1] + 0.5 * l["D"] for l in loads) + MARGIN
    px, py = _posts(x_lo, x_hi), _posts(y_lo, y_hi)
    floors = {}
    for l in loads:
        floors.setdefault(round(l["xyz"][2], 6), []).append(l)
    levels = _levels(list(floors))
    nodes, members = {}, []

    def nid(x, y, z):
        k = f"{tag}_{x:.3f}_{y:.3f}_{z:.3f}"
        nodes[k] = [round(x, 6), round(y, 6), round(z, 6)]
        return k

    def add(a, b, role):
        if a != b:
            members.append({"id": f"{tag}_m{len(members):04d}", "n1": a, "n2": b,
                            "section": SECTION_OF[role], "role": role})

    # posts at the perimeter, and the perimeter points of every level
    post_xy = sorted({(x, y) for x in px for y in (y_lo, y_hi)} | {(x, y) for y in py for x in (x_lo, x_hi)})
    for z0, z1 in zip(levels, levels[1:]):
        for x, y in post_xy:
            add(nid(x, y, z0), nid(x, y, z1), "column")
        # X-bracing on each perimeter face bay
        for ya in (y_lo, y_hi):
            for xa, xb in zip(px, px[1:]):
                add(nid(xa, ya, z0), nid(xb, ya, z1), "brace")
                add(nid(xb, ya, z0), nid(xa, ya, z1), "brace")
        for xa in (x_lo, x_hi):
            for ya, yb in zip(py, py[1:]):
                add(nid(xa, ya, z0), nid(xa, yb, z1), "brace")
                add(nid(xa, yb, z0), nid(xa, ya, z1), "brace")
    # a ladder up one face, outside the first post
    for z0, z1 in zip(levels, levels[1:]):
        add(nid(x_lo - 0.8, y_lo, z0), nid(x_lo - 0.8, y_lo, z1), "ladder")

    for z in levels:
        fl = floors.get(round(z, 6), [])
        rings = [(l["xyz"][0] - 0.5 * l["D"] - RING_CLEAR, l["xyz"][0] + 0.5 * l["D"] + RING_CLEAR,
                  l["xyz"][1] - 0.5 * l["D"] - RING_CLEAR, l["xyz"][1] + 0.5 * l["D"] + RING_CLEAR)
                 for l in fl]
        xs = sorted({x_lo, x_hi, *[r[i] for r in rings for i in (0, 1)]})
        ys = sorted({y_lo, y_hi, *[r[i] for r in rings for i in (2, 3)]})
        # beam lines: perimeter lines carry the posts as extra nodes
        hl = [(y, [x for x in sorted(set(xs) | (set(px) if y in (y_lo, y_hi) else set()))]) for y in ys]
        vl = [(x, [y for y in sorted(set(ys) | (set(py) if x in (x_lo, x_hi) else set()))]) for x in xs]

        def inside(xm, ym):
            return any(r[0] + 1e-9 < xm < r[1] - 1e-9 and r[2] + 1e-9 < ym < r[3] - 1e-9 for r in rings)

        def on_ring(xm, ym):
            return any(r[0] - 1e-9 <= xm <= r[1] + 1e-9 and r[2] - 1e-9 <= ym <= r[3] + 1e-9
                       and (abs(xm - r[0]) < 1e-9 or abs(xm - r[1]) < 1e-9 or abs(ym - r[2]) < 1e-9 or abs(ym - r[3]) < 1e-9)
                       for r in rings)
        for y, line in hl:
            for xa, xb in zip(line, line[1:]):
                if not inside(0.5 * (xa + xb), y):
                    add(nid(xa, y, z), nid(xb, y, z), "platform" if on_ring(0.5 * (xa + xb), y) else "beam")
        for x, line in vl:
            for ya, yb in zip(line, line[1:]):
                if not inside(x, 0.5 * (ya + yb)):
                    add(nid(x, ya, z), nid(x, yb, z), "platform" if on_ring(x, 0.5 * (ya + yb)) else "beam")
    return nodes, members, levels


def build_frame(g):
    """The tower: {nodes, members, levels, sections}. Deterministic.
    String 1 is built from its loads, string 2 is its x-mirror (ids S2_...)."""
    loads = equipment_loads(g)
    s1 = [l for l in loads if l["string"] == 1]
    nodes, members, levels = _string_frame(s1, "S1")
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


if __name__ == "__main__":
    import os
    write_frame(os.path.join(os.path.dirname(pg.__file__), "tower_steel.json"))
