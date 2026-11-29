"""Steel tower check: linear static 3D frame, load balance, utilisation, clashes.

SI. Loads (Estimated where not sourced): equipment weight on its support ring,
member self-weight, wind (EN 1991-1-4 principle: q = 1/2 rho v^2 (z/10)^0.4,
v_b, c_f below). Combinations ULS: 1.35 G, 1.35 G + 1.5 W_x, 1.35 G + 1.5 W_y.
Members: columns, beams and platform ring are rigid-jointed frame elements,
braces are pin-ended (axial only); ladders carry nothing (not in the model).
Utilisation: N/(chi A fy/gM1) + My/(Wy fy/gM0) + Mz/(Wz fy/gM0), a linear
(conservative) form of EN 1993-1-1 6.3.3, chi from 6.3.1 curve b about the
weak axis with the system length as buckling length.
"""
import math

import numpy as np

from geometry import plant_geometry as pg
from tools import steel_tower as st

G = 9.80665
V_B = 30.0            # m/s, Estimated basic wind speed
RHO_AIR = 1.25
C_F = 1.3             # Estimated force coefficient
GM0, GM1 = 1.0, 1.0


def _dofs(i):
    return range(6 * i, 6 * i + 6)


def _frame_k(L, A, Iy, Iz, J, E, Gs):
    k = np.zeros((12, 12))
    a, b = E * A / L, Gs * J / L
    k[0, 0] = k[6, 6] = a
    k[0, 6] = k[6, 0] = -a
    k[3, 3] = k[9, 9] = b
    k[3, 9] = k[9, 3] = -b
    for I, (v, th, sg) in ((Iz, (1, 5, 1.0)), (Iy, (2, 4, -1.0))):
        c = E * I / L ** 3
        v2, t2 = v + 6, th + 6
        k[v, v] += 12 * c
        k[v2, v2] += 12 * c
        k[v, v2] += -12 * c
        k[v2, v] += -12 * c
        k[v, th] += sg * 6 * L * c
        k[th, v] += sg * 6 * L * c
        k[v, t2] += sg * 6 * L * c
        k[t2, v] += sg * 6 * L * c
        k[v2, th] += -sg * 6 * L * c
        k[th, v2] += -sg * 6 * L * c
        k[v2, t2] += -sg * 6 * L * c
        k[t2, v2] += -sg * 6 * L * c
        k[th, th] += 4 * L * L * c
        k[t2, t2] += 4 * L * L * c
        k[th, t2] += 2 * L * L * c
        k[t2, th] += 2 * L * L * c
    return k


def _rot(p1, p2):
    x = np.array(p2) - np.array(p1)
    L = np.linalg.norm(x)
    x = x / L
    ref = np.array([0.0, 1.0, 0.0]) if abs(x[2]) > 0.99 else np.array([0.0, 0.0, 1.0])
    y = np.cross(ref, x)
    y /= np.linalg.norm(y)
    z = np.cross(x, y)
    R = np.array([x, y, z])
    T = np.zeros((12, 12))
    for i in range(4):
        T[3 * i:3 * i + 3, 3 * i:3 * i + 3] = R
    return L, T


def _chi(lam):
    if lam <= 0.2:
        return 1.0
    phi = 0.5 * (1 + 0.34 * (lam - 0.2) + lam * lam)
    return min(1.0, 1.0 / (phi + math.sqrt(max(phi * phi - lam * lam, 0.0))))


def _wind(frame, loads, v_b=V_B):
    """Nodal wind forces [N] for +x and +y: per level, the projected width of the
    frame plus the equipment standing at that level, times the storey height."""
    nodes = frame["nodes"]
    zs = frame["levels"]
    out = {"x": {}, "y": {}}
    xs = [p[0] for p in nodes.values()]
    ys = [p[1] for p in nodes.values()]
    wid = {"x": max(ys) - min(ys), "y": max(xs) - min(xs)}
    for i, z in enumerate(zs):
        dz = 0.5 * ((zs[i + 1] if i + 1 < len(zs) else z) - (zs[i - 1] if i else z))
        q = 0.5 * RHO_AIR * v_b ** 2 * (max(z, 10.0) / 10.0) ** 0.4
        eq = sum(l["D"] for l in loads if abs(l["xyz"][2] - z) < 1e-6) + 0.0
        for d in ("x", "y"):
            f = q * C_F * (0.15 * wid[d] + eq) * dz
            ids = [k for k, p in nodes.items() if abs(p[2] - z) < 1e-6 and
                   (abs(p[1 if d == "x" else 0]) >= 0)]
            out[d][z] = (f, ids)
    return out


equipment_axes, clashes = st.equipment_axes, st.clashes


def check(frame, loads, g=None):
    g = g or pg.load()
    nodes = frame["nodes"]
    ids = {k: i for i, k in enumerate(nodes)}
    ndof = 6 * len(ids)
    K = np.zeros((ndof, ndof))
    Fg = np.zeros(ndof)
    elems = []
    for m in frame["members"]:
        if m["role"] == "ladder":
            continue
        sec = frame["sections"][m["section"]]
        p1, p2 = nodes[m["n1"]], nodes[m["n2"]]
        L, T = _rot(p1, p2)
        Gs = sec["E"] / 2.6
        if m["role"] == "brace":     # pin-ended: axial only
            k = np.zeros((12, 12))
            a = sec["E"] * sec["A"] / L
            k[0, 0] = k[6, 6] = a
            k[0, 6] = k[6, 0] = -a
        else:
            k = _frame_k(L, sec["A"], sec["Iy"], sec["Iz"], sec["J"], sec["E"], Gs)
        d = [*_dofs(ids[m["n1"]]), *_dofs(ids[m["n2"]])]
        K[np.ix_(d, d)] += T.T @ k @ T
        w = sec["rho"] * sec["A"] * G * L
        Fg[d[2]] -= 0.5 * w
        Fg[d[8]] -= 0.5 * w
        elems.append((m, sec, L, T, k, d))
    # stabilise the rotational dofs of brace-only nodes
    for i in range(len(ids)):
        for j in (3, 4, 5):
            K[6 * i + j, 6 * i + j] += 1.0
    # equipment on the four ring corners
    # (a ring side that a riser's duct crosses is left out, so a corner can be left without a member:
    # the cyclone then rests on the corners that are connected)
    W_eq = 0.0
    used = {n for m, *_ in elems for n in (m["n1"], m["n2"])}
    for l in loads:
        x, y, z = l["xyz"]
        h = 0.5 * l["D"] + st.RING_CLEAR
        # (ring edges within 0.1 m of another ring's are one line, st.ring_boxes: the corner is the nearest node)
        keys = [min((k for k, p in nodes.items() if abs(p[2] - z) < 5e-4),
                    key=lambda k: math.hypot(nodes[k][0] - (x + sx * h), nodes[k][1] - (y + sy * h)))
                for sx in (-1, 1) for sy in (-1, 1)]
        keys = [k for k in keys if k in used]
        if not keys:
            raise ValueError(f"{l['name']} has no connected support corner")
        for key in keys:
            Fg[6 * ids[key] + 2] -= l["mass"] * G / len(keys)
        W_eq += l["mass"] * G
    W = _wind(frame, loads)
    fixed = [6 * ids[k] + j for k, p in nodes.items() if p[2] < 1e-9 or k not in used for j in range(6)]
    free = np.setdiff1d(np.arange(ndof), fixed)
    util, reac = {}, 0.0
    for case in ("g", "x", "y"):
        F = 1.35 * Fg.copy()
        if case != "g":
            for z, (f, ks) in W[case].items():
                for k in ks:
                    F[6 * ids[k] + (0 if case == "x" else 1)] += 1.5 * f / len(ks)
        u = np.zeros(ndof)
        u[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])
        if case == "g":
            R = K @ u - F
            reac = sum(R[6 * ids[k] + 2] for k, p in nodes.items() if p[2] < 1e-9) / 1.35
        for m, sec, L, T, k, d in elems:
            f = k @ (T @ u[d])
            N = 0.5 * (abs(f[0]) + abs(f[6]))
            Nc = max(f[0], -f[6], 0.0)       # compression: f[0] > 0, f[6] < 0 (f = k u, node 2 moving towards node 1)
            My = max(abs(f[4]), abs(f[10]))
            Mz = max(abs(f[5]), abs(f[11]))
            Wz = 2.0 * sec["Iz"] / sec["b"]
            lam = math.sqrt(sec["A"] * sec["fy"] / (math.pi ** 2 * sec["E"] * sec["Iz"] / L ** 2)) if sec["Iz"] > 0 else 0.0
            chi = _chi(lam) if Nc > 0 else 1.0
            u_ = (max(f[0], -f[6]) if Nc > 0 else N) / (chi * sec["A"] * sec["fy"] / GM1) \
                + My / (sec["Wel_y"] * sec["fy"] / GM0) + Mz / (Wz * sec["fy"] / GM0)
            util[m["id"]] = max(util.get(m["id"], 0.0), float(u_))
    return {"utilisation": util, "reactions_sum": float(reac) * 1.0,
            "weight_sum": float(-Fg.sum()), "equipment_weight": W_eq,
            "clashes": clashes(frame, equipment_axes(g, loads))}


LADDER = {"column": ["HEB600", "HEM600", "BOX800"],
          "beam": ["IPE500", "IPE600", "HEB500", "HEB600", "HEM600", "BOX800", "BOX1500"],
          "platform": ["HEB500", "HEB600", "HEM600", "BOX800", "BOX1500"],
          "brace": ["HEA200", "CHS508", "CHS813"]}


def _match_x_pairs(frame, fits=lambda m, sec: True):
    """The two diagonals of an X get the larger of their sections (one X, one size).
    Returns how many members changed."""
    order = LADDER["brace"]
    nodes, groups = frame["nodes"], {}
    for m in frame["members"]:
        if m["role"] == "brace":
            a, b = nodes[m["n1"]], nodes[m["n2"]]
            key = (round(min(a[2], b[2]), 4), round(max(a[2], b[2]), 4),
                   tuple(sorted({(round(a[0], 4), round(a[1], 4)), (round(b[0], 4), round(b[1], 4))})))
            groups.setdefault(key, []).append(m)
    n = 0
    for ms in groups.values():
        big = max((m["section"] for m in ms), key=order.index)
        for m in ms:
            if m["section"] != big and fits(m, big):
                m["section"] = big
                n += 1
    return n


def _match_ring_links(frame, short=2.0):
    """A short platform member that joins two rings' corners (the twin C1's rings) takes the section of the
    ring sides it joins, the larger of the two: one ring line, one section, not a box twice as deep
    between two rings. Returns how many members changed."""
    order, nodes, n = LADDER["platform"], frame["nodes"], 0
    plat = [m for m in frame["members"] if m["role"] == "platform"]
    at = {}
    for m in plat:
        at.setdefault(m["n1"], []).append(m)
        at.setdefault(m["n2"], []).append(m)
    for m in plat:
        if np.linalg.norm(np.array(nodes[m["n2"]]) - np.array(nodes[m["n1"]])) >= short:
            continue
        # the long platform members collinear with it at either end
        v = np.array(nodes[m["n2"]]) - np.array(nodes[m["n1"]])
        side = [o for k in (m["n1"], m["n2"]) for o in at[k] if o is not m and
                np.linalg.norm(np.array(nodes[o["n2"]]) - np.array(nodes[o["n1"]])) >= short and
                np.linalg.norm(np.cross(v, np.array(nodes[o["n2"]]) - np.array(nodes[o["n1"]]))) < 1e-6 * np.linalg.norm(v)]
        if len(side) == 2:
            big = max((o["section"] for o in side), key=order.index)
            if m["section"] != big:
                m["section"] = big
                n += 1
    return n


def _unify_rings(frame, segs):
    """One support ring, one section: the platform members that join up at a floor (a cyclone's ring, the twin
    C1's two rings with the run between them) all take the largest section of the group that every member
    still clears the equipment in. Sizing had given each side its own (HEB500, HEM600, BOX800 side by side:
    the ring's top surface and depth stepped at every joint). Returns how many members changed."""
    order, nodes = LADDER["platform"], frame["nodes"]
    plat = [m for m in frame["members"] if m["role"] == "platform"]
    par = {}

    def find(x):
        par.setdefault(x, x)
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for m in plat:
        par[find(m["n1"])] = find(m["n2"])
    groups = {}
    for m in plat:
        groups.setdefault((m["id"][:2], find(m["n1"])), []).append(m)
    n = 0
    for ms in groups.values():
        top = max(order.index(m["section"]) for m in ms)
        for k in range(top, -1, -1):
            if all(_fits(frame, m, order[k], segs) for m in ms):
                for m in ms:
                    if m["section"] != order[k]:
                        m["section"] = order[k]
                        n += 1
                break
    return n


def _unify_lines(frame, segs):
    """The beams on one straight line of a floor (a perimeter side, a grid line wall to wall) take one section,
    the largest of them that all still clear the equipment in: a line is one run of one profile, not
    IPE500, HEB500 and HEM600 end to end. Returns how many members changed."""
    order, nodes = LADDER["beam"], frame["nodes"]
    groups = {}
    for m in frame["members"]:
        if m["role"] != "beam":
            continue
        a, b = nodes[m["n1"]], nodes[m["n2"]]
        if abs(a[2] - b[2]) > 1e-6:
            continue
        if abs(a[1] - b[1]) < 1e-6:                      # along x
            key = (m["id"][:2], round(a[2], 3), "x", round(a[1], 1))
        elif abs(a[0] - b[0]) < 1e-6:                    # along y
            key = (m["id"][:2], round(a[2], 3), "y", round(a[0], 1))
        else:
            continue
        groups.setdefault(key, []).append(m)
    n = 0
    for ms in groups.values():
        if len(ms) < 2 or any(m["section"] not in order for m in ms):
            continue
        top = max(order.index(m["section"]) for m in ms)
        for k in range(top, -1, -1):
            if all(_fits(frame, m, order[k], segs) for m in ms):
                for m in ms:
                    if m["section"] != order[k]:
                        m["section"] = order[k]
                        n += 1
                break
    return n


def _fits(frame, m, section, segs):
    """Does member m, in `section`, still clear the equipment? A section that grows into a pipe or a
    volute is not an option: the tower is geometry here, statics is out of scope (user, 29 Nov 2026),
    so the sizing stops at the last section that fits and the utilisation shows what is left."""
    nodes = frame["nodes"]
    return st._gap(nodes[m["n1"]], nodes[m["n2"]], frame["sections"][section]["r"], segs) >= 0.0


def size_frame(frame, loads, g, limit=0.9, max_iter=25):
    """Upgrade every member whose utilisation exceeds `limit` to the next
    section of its role's ladder that clears the equipment, until none does or
    a ladder ends. Returns the frame (members changed in place) and the final check."""
    segs = st.equipment_axes(g, loads)
    for _ in range(max_iter):
        r = check(frame, loads, g)
        up = 0
        for m in frame["members"]:
            lad = LADDER.get(m["role"])
            if lad and r["utilisation"].get(m["id"], 0.0) > limit and m["section"] != lad[-1]:
                nxt = lad[lad.index(m["section"]) + 1]
                if _fits(frame, m, nxt, segs):
                    m["section"] = nxt
                    up += 1
        up += _match_x_pairs(frame, lambda m, sec: _fits(frame, m, sec, segs))
        up += _match_ring_links(frame)
        up += _unify_rings(frame, segs)
        up += _unify_lines(frame, segs)
        if not up:
            break
    return frame, check(frame, loads, g)


if __name__ == "__main__":
    import json
    import os
    g = pg.load()
    fr, res = size_frame(st.build_frame(g), st.equipment_loads(g), g)
    for w in st.EDIT_WARNINGS:
        print(w)
    with open(os.path.join(os.path.dirname(pg.__file__), "tower_steel.json"), "w", encoding="utf-8") as f:
        json.dump(fr, f, indent=1, sort_keys=True)
        f.write("\n")
    print("max utilisation", max(res["utilisation"].values()), "clashes", len(res["clashes"]))
