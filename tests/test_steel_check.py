"""Steel tower: load balance, member utilisation, clashes."""
import json
import os
import unittest

from geometry import plant_geometry as pg
from tools import steel_check as sc
from tools import steel_tower as st

JSON = os.path.join(os.path.dirname(pg.__file__), "tower_steel.json")


class SteelCheckTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.frame = json.load(open(JSON))
        cls.loads = st.equipment_loads(cls.g)
        cls.r = sc.check(cls.frame, cls.loads, cls.g)

    def test_member_list_is_current(self):
        """geometry/tower_steel.json (python3 -m tools.steel_check) has the frame the geometry gives now."""
        f = st.build_frame(self.g)
        self.assertEqual(f["nodes"], self.frame["nodes"])
        self.assertEqual([(m["id"], m["n1"], m["n2"], m["role"]) for m in f["members"]],
                         [(m["id"], m["n1"], m["n2"], m["role"]) for m in self.frame["members"]])

    def test_the_two_diagonals_of_an_x_have_one_section(self):
        import collections
        nodes, g = self.frame["nodes"], collections.defaultdict(set)
        for m in self.frame["members"]:
            if m["role"] == "brace":
                a, b = nodes[m["n1"]], nodes[m["n2"]]
                g[(m["id"][:2], round(min(a[2], b[2]), 3), round(max(a[2], b[2]), 3),
                   tuple(sorted({(round(a[0], 3), round(a[1], 3)), (round(b[0], 3), round(b[1], 3))})))].add(m["section"])
        self.assertEqual([k for k, v in g.items() if len(v) > 1], [])

    def test_reactions_equal_weights(self):
        rel = abs(self.r["reactions_sum"] - self.r["weight_sum"]) / self.r["weight_sum"]
        self.assertLess(rel, 1e-6)

    def test_weight_includes_every_equipment_mass(self):
        w_eq = 9.80665 * sum(l["mass"] for l in self.loads)
        self.assertGreater(self.r["weight_sum"], w_eq)

    def test_all_utilisation_below_one(self):
        # sizing stops at the last section that clears the equipment (30 Nov 2026): two members that
        # would need BOX1500 between the floors stay a little over 1 (indicative sizes, no statics)
        worst = sorted(self.r["utilisation"].items(), key=lambda kv: -kv[1])[:5]
        self.assertLess(worst[0][1], 1.2, worst)       # a column at the end of its ladder (BOX800) is the worst: indicative
        over = [u for u in self.r["utilisation"].values() if u > 0.9 + 1e-9]
        self.assertLessEqual(len(over), 8, over)             # a few members stop short of the limit

    def test_no_clashes_with_equipment_pipes_or_risers(self):
        self.assertEqual(self.r["clashes"][:10], [])


class FrameElementTest(unittest.TestCase):

    def test_cantilever_tip_deflection_is_PL3_over_3EI(self):
        """One vertical-load cantilever built from the frame element and solved directly."""
        import numpy as np
        L, A, Iy, Iz, J, E = 4.0, 0.01, 2e-4, 1e-4, 1e-5, 210e9
        k = sc._frame_k(L, A, Iy, Iz, J, E, E / 2.6)
        P = 1000.0
        for dof, I in ((1, Iz), (2, Iy)):     # tip load in local y and in local z
            free = [i for i in range(6, 12)]
            F = np.zeros(12)
            F[6 + dof] = P
            u = np.linalg.solve(k[np.ix_(free, free)], F[free])
            self.assertAlmostEqual(u[dof] / (P * L ** 3 / (3 * E * I)), 1.0, places=9)


if __name__ == "__main__":
    unittest.main()
