"""C1 outlet Y: the two C1 outlets of a string join in one pipe (user, 30 Nov 2026)."""
import math
import unittest

import numpy as np

from geometry import plant_geometry as pg


class C1OutletYTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.y = pg.c1_outlet_y(cls.g)

    def test_arms_start_on_the_two_outlet_discs(self):
        y, g = self.y, self.g
        self.assertEqual(y["spacing"], pg.c1_twin(g)["spacing"])
        self.assertEqual(y["D_arm"], pg.cyclone(g, "C1")["D_vortex"])
        self.assertAlmostEqual(y["D_neck"], y["D_arm"] * math.sqrt(2.0), places=12)

    def test_neck_is_the_joint_of_the_arms(self):
        y = self.y
        a = math.radians(y["arm_angle"])
        # each arm leaves its disc in a bend (R, turn gamma), then runs straight to the joint on the mirror plane
        self.assertAlmostEqual(y["x_b"], 0.5 * y["spacing"] - y["arm_bend_R"] * (1.0 - math.cos(a)), places=9)
        self.assertAlmostEqual(y["arm_length"] * math.sin(a), y["x_b"], places=9)
        self.assertAlmostEqual(y["z_join"] - y["z_disc"], y["arm_bend_R"] * math.sin(a) + y["arm_length"] * math.cos(a), places=9)

    def test_run_is_level_at_the_elbows_top(self):
        y = self.y
        self.assertAlmostEqual(y["z_run"], y["z_join"] + y["neck_length"] + y["elbow_R"], places=9)

    def test_volume_matches_a_voxel_estimate(self):
        y = self.y
        r_a, r_n = 0.5 * y["D_arm"], 0.5 * y["D_neck"]
        a = math.radians(y["arm_angle"])
        s, c = math.sin(a), math.cos(a)
        z_j, xb = y["z_join"], y["x_b"]
        z_n0, z_n1 = y["z_neck_base"], z_j + y["neck_length"]
        h = 0.05
        xs = np.arange(-xb - r_a - 0.3 + h / 2, xb + r_a + 0.3, h)
        ys = np.arange(-r_n - 0.1 + h / 2, r_n + 0.1, h)
        zs = np.arange(y["z_b"] - 0.3 + h / 2, z_n1 + 0.3, h)
        X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
        inside = (X ** 2 + Y ** 2 <= r_n ** 2) & (Z >= z_n0) & (Z <= z_n1)
        for sg in (-1.0, 1.0):                      # the straight arm from (sg x_b, 0, z_b) to the joint
            dx, dz = -sg * s, c
            px, pz = X - sg * xb, Z - y["z_b"]
            ax = px * dx + pz * dz
            perp2 = px ** 2 + Y ** 2 + pz ** 2 - ax ** 2
            inside |= (ax >= 0.0) & (ax <= y["arm_length"]) & (perp2 <= r_a ** 2)
        self.assertAlmostEqual(y["volume_union"] / (inside.sum() * h ** 3), 1.0, delta=0.01)
        pieces = (2.0 * math.pi * r_a ** 2 * y["arm_bend_R"] * a
                  + math.pi * r_n ** 2 * (0.5 * math.pi * y["elbow_R"] + y["run_length"]))
        self.assertAlmostEqual(y["volume"], y["volume_union"] + pieces, places=9)

    def test_c1_outlet_is_a_straight_disc(self):
        o = pg.cyclone_outlet(self.g, "C1")
        self.assertEqual(o["turn_deg"], 0.0)
        self.assertIn("z_top", o)

    def test_tower_top_is_the_y_crown(self):
        g, y = self.g, self.y
        L, c = pg.layout(g), pg.cyclone(g, "C1")
        z_disc = L["z_dust"][1] + c["height"] + c["outlet_rise"]
        self.assertAlmostEqual(L["z_tower"], z_disc + y["z_run"] + 0.5 * y["D_neck"], places=9)


    def test_y_bodies_start_on_the_c1_outlet_discs(self):
        """each arm's bend starts at the centre of a C1's outlet disc (the twin's placement), strings mirrored."""
        g = self.g
        tp = {p["name"]: p for p in pg.tower_placement(g)["parts"]}
        c = pg.cyclone(g, "C1")
        bodies = {b["name"]: b for b in pg.c1_outlet_y_bodies(g)}
        self.assertEqual(len(bodies), 18)       # per string: 2 arm bends, 2 arms, neck, bend, second bend, tail, down pipe
        for s in (1, 2):
            R, o = tp[f"C1_twin_{s}"]["R"], tp[f"C1_twin_{s}"]["o"]
            discs = []
            for sg in (-1.0, 1.0):
                loc = (sg * 0.5 * self.y["spacing"], 0.0, c["height"] + c["outlet_rise"])
                discs.append(tuple(o[k] + sum(loc[i] * R[i][k] for i in range(3)) for k in range(3)))
            starts = sorted(tuple(bodies[f"c1y_{s}_ARM_BEND_{t}"]["p"][:3]) for t in "ab")
            for a, b in zip(starts, sorted(discs)):
                for k in range(3):
                    self.assertAlmostEqual(a[k], b[k], delta=1e-3)
        # the second bend turns the first back: the pipe falls behind the neck, plant -y, both strings
        b1, b2 = bodies["c1y_1_BEND"]["p"], bodies["c1y_2_BEND"]["p"]
        self.assertAlmostEqual(b1[0], -b2[0], places=9)
        self.assertAlmostEqual(b1[4], -1.0, places=9)
        self.assertAlmostEqual(b2[4], -1.0, places=9)

    def test_down_pipe_falls_to_the_ground_behind_the_neck(self):
        d = pg.c1_outlet_y_drop(self.g)
        bodies = {x["name"]: x for x in pg.c1_outlet_y_bodies(self.g)}
        b, tail, bend = bodies["c1y_1_DROP"], bodies["c1y_1_TAIL"], bodies["c1y_1_BEND"]
        self.assertAlmostEqual(b["p"][2], d["z_end"], places=9)
        self.assertAlmostEqual(b["p"][2] + b["p"][7], tail["p"][2], places=9)          # the tail sits on the rest
        self.assertAlmostEqual(tail["p"][2] + tail["p"][7], d["z_foot"], places=9)
        # with no level run the U's two bends are one half circle: the drop's axis is 2 R behind the neck's
        self.assertEqual(self.y["run_length"], 0.0)
        self.assertAlmostEqual(b["p"][1], bend["p"][1] - 2.0 * self.y["elbow_R"], places=9)
        self.assertNotIn("c1y_1_RUN", bodies)

    def test_2d_drawing_labels_the_two_mills(self):
        import pathlib
        log = pathlib.Path(__file__).resolve().parent.parent / "geometry" / "output" / "2500" / "plant_topology_2d_build.log"
        if not log.is_file():
            self.skipTest("no 2D log")
        text = log.read_text(encoding="latin-1")
        self.assertIn("C1 R outlet Y -> to Petrokok VRM", text)
        self.assertIn("C1 L outlet Y -> to Hammadde VRM", text)


if __name__ == "__main__":
    unittest.main()
