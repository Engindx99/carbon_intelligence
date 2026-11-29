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
    # the twin C1 stands over C2's column, one d_c1 either side along x
    c1 = pg.cyclone(g, "C1")
    x2, y2 = cols[2]
    z1 = lay["z_dust"][1] + c1["H_cone"]
    for n, sgn in (("C1a", -1.0), ("C1b", 1.0)):
        loads.append((n, (x2 + sgn * lay["d_c1"], y2, z1), c1))
    out = []
    for s, sign in ((1, 1.0), (2, -1.0)):
        for name, (x, y, z), c in loads:
            out.append({"name": name, "string": s, "xyz": (sign * x, y, z),
                        "mass": _mass(c), "D": c["D_barrel"], "H": c["height"],
                        "estimated": True})
    return out
