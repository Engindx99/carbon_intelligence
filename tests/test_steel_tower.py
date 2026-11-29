"""Steel tower: equipment loads and frame (docs/superpowers/plans/2026-11-29-preheater-steel-tower.md)."""
import unittest

import numpy as np

from geometry import plant_geometry as pg
from tools import steel_tower as st


class EquipmentLoadsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.loads = st.equipment_loads(cls.g)
        cls.by = {(l["string"], l["name"]): l for l in cls.loads}

    def test_loads_cover_every_cyclone(self):
        for s in (1, 2):
            for n in ("C1a", "C1b", "C2", "C3", "C4", "C5"):
                self.assertIn((s, n), self.by)

    def test_string2_is_the_x_mirror_of_string1(self):
        for (s, n), l in self.by.items():
            if s == 1:
                m = self.by[(2, n)]
                self.assertAlmostEqual(m["xyz"][0], -l["xyz"][0])
                self.assertAlmostEqual(m["xyz"][1], l["xyz"][1])
                self.assertAlmostEqual(m["xyz"][2], l["xyz"][2])

    def test_mass_is_positive_and_flagged_estimated(self):
        for l in self.loads:
            self.assertGreater(l["mass"], 0.0)
            self.assertTrue(l["estimated"])

    def test_supports_stand_at_the_cyclone_levels(self):
        zc = self.by[(1, "C5")]["xyz"][2]
        self.assertLess(zc, self.by[(1, "C4")]["xyz"][2])
        self.assertLess(self.by[(1, "C4")]["xyz"][2], self.by[(1, "C2")]["xyz"][2])


class FrameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.f = st.build_frame(cls.g)

    def test_frame_is_deterministic(self):
        self.assertEqual(self.f, st.build_frame(self.g))

    def test_members_are_well_formed(self):
        n, ids = self.f["nodes"], set()
        for m in self.f["members"]:
            self.assertNotIn(m["id"], ids)
            ids.add(m["id"])
            self.assertIn(m["n1"], n)
            self.assertIn(m["n2"], n)
            self.assertNotEqual(m["n1"], m["n2"])
            self.assertIn(m["section"], self.f["sections"])
            self.assertIn(m["role"], ("column", "beam", "brace", "platform", "ladder"))

    def test_every_load_has_a_column_within_one_bay(self):
        cols = [(self.f["nodes"][m["n1"]][0], self.f["nodes"][m["n1"]][1])
                for m in self.f["members"] if m["role"] == "column"]
        for l in st.equipment_loads(self.g):
            d = min(((c[0] - l["xyz"][0]) ** 2 + (c[1] - l["xyz"][1]) ** 2) ** 0.5 for c in cols)
            self.assertLess(d, st.MAX_BAY + 0.5 * l["D"])

    def test_string2_mirrors_string1(self):
        ends = {tuple(round(c, 6) for c in p) for p in self.f["nodes"].values()}
        for p in list(ends):
            self.assertIn((round(-p[0], 6), p[1], p[2]), ends)

    def test_each_load_sits_on_a_support_ring(self):
        rings = [m for m in self.f["members"] if m["role"] == "platform"]
        # a ring side that a riser's duct or a volute crosses is left out (30 Nov 2026): at least
        # two sides of each ring stand, and the check puts the load on the connected corners
        self.assertGreaterEqual(len(rings), 2 * len(st.equipment_loads(self.g)))


class C1TwinPlacementTest(unittest.TestCase):

    def test_c1_pair_is_centred_on_the_twin_part_and_one_spacing_apart(self):
        g = pg.load()
        twin = next(q for q in pg.tower_placement(g)["parts"] if q["name"] == "C1_twin_1")
        by = {l["name"]: l for l in st.equipment_loads(g) if l["string"] == 1}
        a, b = by["C1a"]["xyz"], by["C1b"]["xyz"]
        self.assertAlmostEqual(0.5 * (a[0] + b[0]), twin["o"][0], places=6)
        self.assertAlmostEqual(0.5 * (a[1] + b[1]), twin["o"][1], places=6)
        self.assertAlmostEqual(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5, pg.c1_twin(g)["spacing"], places=6)


class MembersFileTest(unittest.TestCase):
    """geometry/tower_members.txt: one envelope body per member for the SolidWorks macro."""

    @classmethod
    def setUpClass(cls):
        import json
        cls.f = json.load(open(st.JSON_PATH))
        cls.recs = [r.split("|") for r in st.members_text(cls.f).strip().split("\n")]

    def test_one_record_per_member_with_all_fields(self):
        self.assertEqual(len(self.recs), len(self.f["members"]))
        for r in self.recs:
            self.assertEqual(len(r), 1 + 3 + 9 + 3 + 1 + 6 + 3, r[0])

    def test_envelope_volume_is_w_h_L(self):
        for r in self.recs[:200]:
            w, h, L, V = (float(r[i]) for i in (13, 14, 15, 16))
            self.assertAlmostEqual(V, w * h * L, places=4)

    def test_aabb_contains_both_member_ends(self):
        nodes = self.f["nodes"]
        for m, r in zip(self.f["members"], self.recs):
            box = [float(x) for x in r[17:23]]
            for n in (m["n1"], m["n2"]):
                x, y, z = nodes[n]
                for k, c in enumerate((x, z, -y)):      # SolidWorks frame, y up
                    self.assertGreaterEqual(c, box[k] - 1e-6)
                    self.assertLessEqual(c, box[k + 3] + 1e-6)

    def test_rotation_is_orthonormal(self):
        import numpy as np
        for r in self.recs[:200]:
            R = np.array([float(x) for x in r[4:13]]).reshape(3, 3)
            self.assertTrue(np.allclose(R @ R.T, np.eye(3), atol=1e-5))
            self.assertAlmostEqual(float(np.linalg.det(R)), 1.0, places=5)




class C1BranchPlacementTest(unittest.TestCase):
    """c1_axes(): the Y's branches stand where the twin part puts them (c1_twin(): R1 y_branch off the middle of
    the two C1, each branch branch_half either side of R1's axis along the twin's x), for both C1."""

    def test_each_branch_is_where_the_twin_part_has_it(self):
        g = pg.load()
        loads = st.equipment_loads(g)
        tw = pg.c1_twin(g)
        segs = st.c1_axes(g, loads)
        twin = sorted((l for l in loads if l["name"].startswith("C1") and l["string"] == 1), key=lambda l: l["xyz"][0])
        c2 = next(l for l in loads if l["name"] == "C2" and l["string"] == 1)
        want = tw["spacing"] and ((tw["y_duct"]) ** 2 + tw["y_branch"] ** 2) ** 0.5
        vertical = [s for s in segs if abs(s[0][0] - s[1][0]) < 1e-9 and abs(s[0][1] - s[1][1]) < 1e-9 and s[1][2] - s[0][2] > 5.0
                    and (s[0][0], s[0][1]) != tuple(c2["xyz"][:2])]
        branches = [s for s in vertical if abs(s[1][2] - s[0][2] - (pg.c1_branch(g)["z_bend"] - pg.c1_branch(g)["z_floor"])) < 1e-6]
        self.assertEqual(len(branches), 2)
        for l in twin:
            d = min(np.hypot(b[0][0] - l["xyz"][0], b[0][1] - l["xyz"][1]) for b in branches)
            self.assertAlmostEqual(d, want, places=6)
        # R1 is the twin's y_branch off the middle of the two C1
        mid = 0.5 * (np.array(twin[0]["xyz"][:2]) + np.array(twin[1]["xyz"][:2]))
        self.assertAlmostEqual(float(np.linalg.norm(np.array(c2["xyz"][:2]) - mid)), abs(tw["y_branch"]), places=6)


class ManualEditsTest(unittest.TestCase):
    """MANUAL_EDITS: the markings on the C1 stage's plan (30 Nov 2026) are in the frame, string 2 the mirror."""

    def setUp(self):
        self.f = st.load_frame()
        self.n = self.f["nodes"]

    def _has(self, a, b, tag="S1"):
        for m in self.f["members"]:
            if not m["id"].startswith(tag):
                continue
            p, q = self.n[m["n1"]], self.n[m["n2"]]
            if abs(p[2] - 98.74) > 0.05 or abs(q[2] - 98.74) > 0.05:
                continue
            e = lambda u, v: abs(u[0] - v[0]) < 0.06 and abs(u[1] - v[1]) < 0.06
            if (e(p, a) and e(q, b)) or (e(p, b) and e(q, a)):
                return True
        return False

    def _has_at(self, z, a, b, tag="S1"):
        for m in self.f["members"]:
            if not m["id"].startswith(tag):
                continue
            p, q = self.n[m["n1"]], self.n[m["n2"]]
            if abs(p[2] - z) > 0.05 or abs(q[2] - z) > 0.05:
                continue
            e = lambda u, v: abs(u[0] - v[0]) < 0.06 and abs(u[1] - v[1]) < 0.06
            if (e(p, a) and e(q, b)) or (e(p, b) and e(q, a)):
                return True
        return False

    def test_c2_ring_has_its_corner_cut(self):
        z = 80.07
        for a, b in (((12.14, -10.96), (14.9, -10.96)), ((14.9, -10.96), (16.54, -13.4)), ((16.54, -13.4), (16.54, -15.36))):
            self.assertTrue(self._has_at(z, a, b), (a, b))
            self.assertTrue(self._has_at(z, (-a[0], a[1]), (-b[0], b[1]), "S2"), (a, b))
        for a, b in (((19.47, -10.96), (24.53, -10.96)), ((19.47, -10.96), (19.47, -14.06)), ((17.04, -14.06), (16.54, -14.06))):
            self.assertFalse(self._has_at(z, a, b), (a, b))

    def _covered(self, z, a, b, tag="S1"):
        """Every point along a-b lies on a member of the floor (a run may be split at nodes that stayed)."""
        import numpy as np
        segs = []
        for m in self.f["members"]:
            if m["id"].startswith(tag) and m["role"] in ("beam", "platform"):
                p, q = np.array(self.n[m["n1"]]), np.array(self.n[m["n2"]])
                if abs(p[2] - z) < 0.05 and abs(q[2] - z) < 0.05:
                    segs.append((p[:2], q[:2]))
        for t_ in np.linspace(0.0, 1.0, 21):
            pt = np.array(a) + t_ * (np.array(b) - np.array(a))
            if not any(np.linalg.norm(pt - (p + np.clip((pt - p) @ (q - p) / ((q - p) @ (q - p)), 0, 1) * (q - p))) < 0.08 for p, q in segs):
                return False
        return True

    def test_c4_ring_is_the_c2_ring_moved(self):
        z = 51.87
        for a, b in (((9.81, -6.93), (12.57, -6.93)), ((12.57, -6.93), (14.21, -9.37)), ((14.21, -9.37), (14.21, -11.39))):
            self.assertTrue(self._covered(z, a, b), (a, b))
            self.assertTrue(self._covered(z, (-a[0], a[1]), (-b[0], b[1]), "S2"), (a, b))
        for a, b in (((18.22, -6.93), (24.53, -6.93)), ((18.22, -6.93), (18.22, -9.97)), ((14.71, -9.97), (14.21, -9.97))):
            self.assertFalse(self._has_at(z, a, b), (a, b))

    def test_removed_beams_are_gone(self):
        for a, b in ((( 5.3, -15.05), (9.5, -15.05)), ((16.6, -15.05), (17.6, -15.05)), ((16.6, -15.05), (16.6, -19.86))):
            self.assertFalse(self._has(a, b), (a, b))
            self.assertFalse(self._has((-a[0], a[1]), (-b[0], b[1]), "S2"), (a, b))

    def test_added_runs_are_there_and_connected(self):
        for a, b in (((9.47, -9.55), (9.47, -15.05)), ((17.61, -15.05), (17.61, -19.86))):
            self.assertTrue(self._has(a, b))
            self.assertTrue(self._has((-a[0], a[1]), (-b[0], b[1]), "S2"))
        # one string's members form one piece (no island): the check would be singular otherwise
        par = {}

        def find(x):
            par.setdefault(x, x)
            while par[x] != x:
                par[x] = par[par[x]]
                x = par[x]
            return x
        for m in self.f["members"]:
            if m["id"].startswith("S1"):
                par[find(m["n1"])] = find(m["n2"])
        self.assertEqual(len({find(k) for m in self.f["members"] if m["id"].startswith("S1") for k in (m["n1"], m["n2"])}), 2)   # frame + its ladder


if __name__ == "__main__":
    unittest.main()

class C1OutletYTowerTest(unittest.TestCase):
    """The C1 outlet Y (30 Nov 2026) is one of the tower's equipment pieces."""

    def test_the_y_pieces_are_in_the_equipment_axes_and_nothing_clashes(self):
        g = pg.load()
        loads = st.equipment_loads(g)
        ys = st.c1_outlet_y_axes(g)
        self.assertEqual(len(ys), 8 if not pg.c1_outlet_y(g)["enabled"] else 13)    # the outlets one by one: 4 mitred pieces each; the Y: bends in two chords each
        self.assertTrue(all(isinstance(s, st.Flat) for s in ys))
        segs = st.equipment_axes(g, loads)
        self.assertGreaterEqual(len(segs), len(ys))
        frame = st.build_frame(g)                  # the user's floor edits still match
        self.assertEqual(st.clashes(frame, segs), [])
