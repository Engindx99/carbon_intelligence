"""C1 outlet Y: the two C1 outlets of a string join in one pipe (user, 30 Nov 2026)."""
import math
import unittest

import numpy as np

from geometry import plant_geometry as pg


def _y_on():
    return pg.c1_outlet_y(pg.load())["enabled"]


class C1OutletYTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.y = pg.c1_outlet_y(cls.g)

    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
    def test_arms_start_on_the_two_outlet_discs(self):
        y, g = self.y, self.g
        self.assertEqual(y["spacing"], pg.c1_twin(g)["spacing"])
        self.assertEqual(y["D_arm"], pg.cyclone(g, "C1")["D_vortex"])
        self.assertAlmostEqual(y["D_neck"], y["D_arm"] * math.sqrt(2.0), places=12)

    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
    def test_neck_is_the_joint_of_the_arms(self):
        y = self.y
        a = math.radians(y["arm_angle"])
        # each arm leaves its disc in a bend (R, turn gamma), then runs straight to the joint on the mirror plane
        self.assertAlmostEqual(y["x_b"], 0.5 * y["spacing"] - y["arm_bend_R"] * (1.0 - math.cos(a)), places=9)
        self.assertAlmostEqual(y["arm_length"] * math.sin(a), y["x_b"], places=9)
        self.assertAlmostEqual(y["z_join"] - y["z_disc"], y["arm_bend_R"] * math.sin(a) + y["arm_length"] * math.cos(a), places=9)

    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
    def test_run_is_level_at_the_elbows_top(self):
        y = self.y
        self.assertAlmostEqual(y["z_run"], y["z_join"] + y["neck_length"] + y["elbow_R"], places=9)

    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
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

    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
    def test_tower_top_is_the_y_crown(self):
        g, y = self.g, self.y
        L, c = pg.layout(g), pg.cyclone(g, "C1")
        z_disc = L["z_dust"][1] + c["height"] + c["outlet_rise"]
        self.assertAlmostEqual(L["z_tower"], z_disc + y["z_run"] + 0.5 * y["D_neck"], places=9)


    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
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

    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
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

    @unittest.skipUnless(_y_on(), "the outlets one by one (c1_outlet_y.enabled 0)")
    def test_2d_drawing_labels_the_two_mills(self):
        import pathlib
        log = pathlib.Path(__file__).resolve().parent.parent / "geometry" / "output" / "2500" / "plant_topology_2d_build.log"
        if not log.is_file():
            self.skipTest("no 2D log")
        text = log.read_text(encoding="latin-1")
        self.assertIn("C1 R outlet Y -> to Petrokok VRM", text)
        self.assertIn("C1 L outlet Y -> to Hammadde VRM", text)


class C1OutletsOneByOneTest(unittest.TestCase):
    """The outlets one by one (user, 30 Nov 2026): vertical, a piece at a constant 45 deg slope, a level piece and a
    piece falling at 45 deg, behind the tower, mitre joints; the diameters are the vortex finder's."""

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.y = pg.c1_outlet_y(cls.g)
        if cls.y.get("mode", 1) != 0:
            raise unittest.SkipTest("not the outlets one by one with a falling piece (c1_outlet_y.enabled 0)")

    def test_diameter_is_the_vortex_finders(self):
        self.assertEqual(self.y["D_arm"], pg.cyclone(self.g, "C1")["D_vortex"])

    def test_pieces_are_vertical_slope_level_slope_and_close_at_the_mitres(self):
        import numpy as np
        bodies = {b["name"]: b for b in pg.c1_outlet_y_bodies(self.g)}
        s = math.sin(math.radians(self.y["slope_deg"]))
        c = math.cos(math.radians(self.y["slope_deg"]))
        want = [(0.0, 0.0, 1.0), (0.0, -s, c), (0.0, -1.0, 0.0), (0.0, -s, -c)]
        for string in (1, 2):
            for tag in "ab":
                ends = None
                for k, d in enumerate(want, 1):
                    b = bodies[f"c1y_{string}_P{k}_{tag}"]
                    for i in range(3):
                        self.assertAlmostEqual(b["p"][3 + i], d[i], places=9)
                    a0, a1 = (np.array(q) for q in b["axis"])
                    if ends is not None:                      # this piece starts where the one before ended (its axis)
                        np.testing.assert_allclose(a0, ends, atol=1e-9)
                    ends = a1
                    self.assertAlmostEqual(np.linalg.norm(a1 - a0), (self.y["vertical"], self.y["slope"], self.y["level"], self.y["slope"])[k - 1], places=9)

    def test_first_piece_stands_on_each_outlet_disc(self):
        g = self.g
        tp = {p["name"]: p for p in pg.tower_placement(g)["parts"]}
        c = pg.cyclone(g, "C1")
        bodies = {b["name"]: b for b in pg.c1_outlet_y_bodies(g)}
        for s in (1, 2):
            R, o = tp[f"C1_twin_{s}"]["R"], tp[f"C1_twin_{s}"]["o"]
            discs = sorted(tuple(o[k] + sum(loc[i] * R[i][k] for i in range(3)) for k in range(3))
                           for loc in [(sg * 0.5 * self.y["spacing"], 0.0, c["height"] + c["outlet_rise"]) for sg in (-1.0, 1.0)])
            starts = sorted(tuple(bodies[f"c1y_{s}_P1_{t}"]["axis"][0]) for t in "ab")
            for a, b in zip(starts, discs):
                for k in range(3):
                    self.assertAlmostEqual(a[k], b[k], delta=1e-6)

    def test_volume_is_the_pieces_axis_lengths(self):
        r = 0.5 * self.y["D_arm"]
        self.assertAlmostEqual(self.y["volume"], 2.0 * math.pi * r * r * (self.y["vertical"] + 2.0 * self.y["slope"] + self.y["level"]), places=9)
        self.assertAlmostEqual(sum(b["V"] for b in pg.c1_outlet_y_bodies(self.g) if b["name"].startswith("c1y_1_")), self.y["volume"], places=6)

    def test_tower_top_is_the_level_pieces_crown(self):
        g, y = self.g, self.y
        L, c = pg.layout(g), pg.cyclone(g, "C1")
        z_disc = L["z_dust"][1] + c["height"] + c["outlet_rise"]
        self.assertAlmostEqual(L["z_tower"], z_disc + y["z_run"] + 0.5 * y["D_neck"], places=9)

    def test_the_mouths_are_the_outlets_faces(self):
        t = pg.c1_outlet_y_twin(self.g)
        self.assertEqual(len(t["ends"]), 2)


class C1LevelYTest(unittest.TestCase):
    """c1_outlet_y.enabled 2 (user, 30 Nov 2026): the outlets one by one up to the level piece, no falling piece, then the
    two level pieces turn in at arm_angle and join in a level neck that ends flat, behind the tower."""

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.y = pg.c1_outlet_y(cls.g)
        if cls.y.get("mode") != 2:
            raise unittest.SkipTest("c1_outlet_y.enabled is not 2")

    def test_arms_meet_on_the_necks_axis_inside_it(self):
        import numpy as np
        bodies = {b["name"]: b for b in pg.c1_outlet_y_bodies(self.g)}
        y = self.y
        for s in (1, 2):
            ends = [np.array(bodies[f"c1y_{s}_ARM_{t}"]["axis"][1]) for t in "ab"]
            np.testing.assert_allclose(ends[0], ends[1], atol=1e-6)            # both arms end at J, on the neck's axis
            cap, neck = bodies[f"c1y_{s}_CAP"], bodies[f"c1y_{s}_NECK"]
            dip = math.radians(y["dip_deg"])
            hn = np.array([0.0, -math.cos(dip), -math.sin(dip)])
            np.testing.assert_allclose(neck["p"][3:6], hn, atol=1e-9)
            np.testing.assert_allclose(neck["p"][:3], ends[0] - hn * y["neck_start"], atol=1e-6)   # the neck starts upstream of J
            np.testing.assert_allclose(cap["p"][:3], neck["p"][:3], atol=1e-9)                     # the cap closes its upstream end
            np.testing.assert_allclose(cap["p"][3:6], -hn, atol=1e-9)
            self.assertAlmostEqual(cap["p"][6], 0.5 * y["D_neck"], places=9)
            self.assertAlmostEqual(2.0 * y["D_arm"] ** 2, y["D_neck"] ** 2, places=9)   # the arms' areas add up to the neck's

    def test_each_arm_is_one_smooth_sweep_from_its_disc(self):
        import numpy as np
        bodies = {b["name"]: b for b in pg.c1_outlet_y_bodies(self.g)}
        tp = {p["name"]: p for p in pg.tower_placement(self.g)["parts"]}
        c = pg.cyclone(self.g, "C1")
        for t in "ab":
            b = bodies[f"c1y_1_ARM_{t}"]
            self.assertEqual(b["kind"], "sweep")
            d = b["dense"]
            tan = np.gradient(d, axis=0)
            tan /= np.linalg.norm(tan, axis=1)[:, None]
            self.assertAlmostEqual(tan[0][2], 1.0, places=6)                       # leaves the disc straight up
            cosang = np.sum(tan[1:] * tan[:-1], axis=1)
            self.assertGreater(cosang.min(), math.cos(math.radians(2.0)))         # no corner: the tangent turns a little at a time
        R, o = tp["C1_twin_1"]["R"], tp["C1_twin_1"]["o"]
        discs = sorted(tuple(o[k] + sum(loc[i] * R[i][k] for i in range(3)) for k in range(3))
                       for loc in [(sg * 0.5 * self.y["spacing"], 0.0, c["height"] + c["outlet_rise"]) for sg in (-1.0, 1.0)])
        starts = sorted(tuple(bodies[f"c1y_1_ARM_{t}"]["axis"][0]) for t in "ab")
        for a, b in zip(starts, discs):
            for k in range(3):
                self.assertAlmostEqual(a[k], b[k], delta=1e-6)

    def test_four_bodies_per_string_and_one_flat_mouth(self):
        bodies = {b["name"]: b for b in pg.c1_outlet_y_bodies(self.g)}
        self.assertEqual(len(pg.c1_outlet_y_twin(self.g)["ends"]), 1)
        self.assertEqual(sum(1 for b in bodies if b.startswith("c1y_1_")), 7)      # 2 arms, cap, neck, bend, tail, drop

    def test_the_neck_falls_on_to_a_vertical_drop_ending_at_drop_end_z(self):
        import numpy as np
        bodies = {b["name"]: b for b in pg.c1_outlet_y_bodies(self.g)}
        neck, bend, tail, drop = (bodies[f"c1y_1_{n}"] for n in ("NECK", "BEND", "TAIL", "DROP"))
        np.testing.assert_allclose(bend["p"][:3], neck["axis"][1], atol=1e-6)                  # the bend starts where the neck ends
        np.testing.assert_allclose(bend["p"][3:6], neck["p"][3:6], atol=1e-9)                  # tangent to the neck
        np.testing.assert_allclose(tail["p"][:3], bend["axis"][1], atol=1e-6)
        np.testing.assert_allclose(tail["p"][3:6], (0.0, 0.0, -1.0), atol=1e-9)               # then straight down
        np.testing.assert_allclose(drop["p"][:3], tail["axis"][1], atol=1e-6)
        self.assertAlmostEqual(drop["axis"][1][2], pg.v(self.g["c1_outlet_y"]["drop_end_z"]), places=6)
        self.assertAlmostEqual(bend["p"][9], pg.v(self.g["c1_outlet_y"]["y_neck_bend_R_over_D_neck"]) * self.y["D_neck"], places=9)
        self.assertEqual(len(pg.c1_outlet_y_twin(self.g)["bodies"]), 6)                       # the twin takes all but the drop

    def test_volume_is_the_sweeps_and_the_neck_less_the_overlap(self):
        y = self.y
        tot = sum(b["V"] for b in pg.c1_outlet_y_bodies(self.g) if b["name"].startswith("c1y_1_") and not b["name"].endswith("_DROP"))
        self.assertLessEqual(y["volume"], tot)
        self.assertGreater(y["volume"], 0.9 * tot)


if __name__ == "__main__":
    unittest.main()
