"""Raw-material VRM mechanical envelope (user, 29 Nov 2026): geometry/mill/raw_mill.md."""
import math
import unittest

from geometry import plant_geometry as pg


class RawMillTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.r = pg.raw_mill(cls.g)
        cls.b = {q["name"]: q for q in cls.r["bodies"]}

    def test_three_rollers_and_arms(self):
        self.assertEqual(sum(n.startswith("roller_") and "arm" not in n for n in self.b), 3)
        self.assertEqual(sum(n.startswith("roller_arm_") for n in self.b), 3)

    def test_table_is_the_vendor_tables(self):
        self.assertEqual(self.r["table_D"], 5.0)
        t = self.b["table"]["p"]
        self.assertAlmostEqual(t[1], 2.5)

    def test_every_body_has_volume_and_a_box_that_holds_its_axis(self):
        for q in self.r["bodies"]:
            with self.subTest(body=q["name"]):
                self.assertGreater(q["V"], 0.0)
                b = q["box"]
                self.assertTrue(all(b[i] <= b[i + 3] for i in range(3)))
        lo, hi = self.r["box"][:3], self.r["box"][3:]
        self.assertEqual(lo[2], 0.0)
        for q in self.r["bodies"]:
            self.assertGreaterEqual(q["box"][2], lo[2] - 1e-9)

    def test_the_stack_is_nested(self):
        r = self.r
        self.assertLess(self.b["cage_rotor"]["p"][1], r["R_sep"])
        self.assertLess(r["R_sep"], r["R_lower"])
        self.assertLess(self.b["reject_cone"]["p"][2], self.b["cage_rotor"]["p"][2])

    def test_ports_are_the_gas_of_the_string(self):
        f = self.g["id_fan"]
        gi, po = self.r["ports"]["hot_gas_in"], self.r["ports"]["product_out"]
        self.assertEqual(gi["m"], pg.v(f["exhaust_flow_per_string"]))
        self.assertEqual(gi["T"], pg.v(f["exhaust_T"]))
        self.assertGreater(po["m"], gi["m"])                  # leak air and the evaporated water join it
        # the duct areas carry the design velocities
        m = self.g["raw_mill"]
        self.assertAlmostEqual(self.r["q_in"] / (0.25 * math.pi * gi["D"] ** 2), pg.v(m["inlet_duct_velocity"]), places=9)
        self.assertAlmostEqual(self.r["q_out"] / (0.25 * math.pi * po["D"] ** 2), pg.v(m["outlet_duct_velocity"]), places=9)

    def test_gas_enters_inward_and_product_leaves_upward(self):
        gi = self.r["ports"]["hot_gas_in"]
        c, d = gi["centre"], gi["dir"]
        self.assertLess(c[0] * d[0] + c[1] * d[1], 0.0)       # towards the axis
        self.assertGreater(self.r["ports"]["product_out"]["dir"][2], 0.0)
        self.assertLess(self.r["ports"]["feed_in"]["dir"][2], 0.0)

    def test_drying_balance_is_closed_and_states_its_limit(self):
        d = self.r["drying"]
        self.assertAlmostEqual(d["q_avail"] - d["q_leak"] - d["q_meal"],
                               d["evap_max"] * (pg.v(self.g["raw_mill"]["latent_heat"])
                                                + pg.v(self.g["raw_mill"]["water_cp"])
                                                * (pg.v(self.g["raw_mill"]["outlet_T"]) - pg.v(self.g["raw_mill"]["feed_T"]))), delta=1.0)
        self.assertGreater(d["w_max"], 0.0)
        self.assertLess(d["w_max"], 0.08)                     # the string's gas alone does not dry an 8 % feed


if __name__ == "__main__":
    unittest.main()
