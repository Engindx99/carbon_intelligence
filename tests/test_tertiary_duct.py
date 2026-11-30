"""Tertiary air duct heat loss (pyroprocess/tertiary_duct.py; user, 30 Nov 2026)."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from geometry import plant_geometry as pg
from physics.gas_thermo import AIR_MIXTURE
from physics.shell import natural_convection_coefficient, radiative_coefficient, wall_stack
from pyroprocess.tertiary_duct import TertiaryDuct

T_AMB = 300.0


class TertiaryDuctLossTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.duct = TertiaryDuct(None, T_amb=T_AMB, T_ref=298.15)
        cls.t = pg.tertiary_air_duct(pg.load())

    def test_the_stack_is_the_geometrys_lining(self):
        lw = self.t["lining"]
        for zone, thick in (("tad_straight", lw["brick_t"] + lw["board_t"] + lw["shell_t"]),
                            ("tad_bends", lw["bend_castable_t"] + lw["bend_insul_t"] + lw["shell_t"])):
            self.assertAlmostEqual(wall_stack(None, zone).thickness, thick)
        for _z, g in self.duct.zones:
            self.assertAlmostEqual(g.r_inner, lw["r_hot"])
            self.assertAlmostEqual(g.r_outer, lw["r_shell"])                 # one shell OD in both zones
        L = sum(g.L_cell * self.duct.N_CELLS for _z, g in self.duct.zones)
        self.assertAlmostEqual(L, self.t["length"], places=6)

    def test_energy_balance_of_the_march(self):
        # the gas' enthalpy change is exactly the heat the wall took
        m, T = 54.9, 1172.0
        Q, T_out = self.duct.heat_loss(T, m)
        dh = AIR_MIXTURE.h(T, 298.15) - AIR_MIXTURE.h(T_out, 298.15)
        self.assertAlmostEqual(m * dh, Q, delta=1e-6 * Q)
        self.assertGreater(Q, 0.0)
        self.assertLess(T_out, T)
        self.assertGreater(T_out, T - 60.0)                                  # a lined duct: tens of kelvin at most

    def test_one_cell_against_a_hand_calculation(self):
        # a single straight cell at a fixed hot face: Q = (T - T_amb) / (R_cond + 1 / ((h_conv + h_rad) A_outer))
        # with the outer film solved on the skin temperature (fixed point), the plane of shell_closure's own balance
        from physics.shell import shell_closure
        _z, g = self.duct.zones[0]
        T_hf = 1100.0
        R, T_s, _ = shell_closure(T_hf, g, T_AMB)
        Q = (T_hf - T_AMB) / R
        # the same Q through the conduction and through the film
        self.assertAlmostEqual((T_hf - T_s) / g.R_cond, Q, delta=1e-6 * Q)
        h_tot = Q / (g.A_outer_cell * (T_s - T_AMB))
        self.assertGreater(h_tot, 8.0)                                       # natural convection + radiation of a ~400-500 K skin
        self.assertLess(h_tot, 30.0)
        self.assertLess(T_s, 520.0)                                          # a lagged duct, not a bare one
        self.assertGreater(T_s, 380.0)

    def test_no_flow_or_cold_gas_loses_nothing(self):
        self.assertEqual(self.duct.heat_loss(1172.0, 0.0), (0.0, 1172.0))
        self.assertEqual(self.duct.heat_loss(T_AMB - 5.0, 50.0), (0.0, T_AMB - 5.0))

    def test_a_hotter_gas_loses_more_and_a_bigger_flow_cools_less(self):
        Q1, _ = self.duct.heat_loss(1000.0, 50.0)
        Q2, _ = self.duct.heat_loss(1200.0, 50.0)
        self.assertGreater(Q2, Q1)
        _, Ta = self.duct.heat_loss(1100.0, 30.0)
        _, Tb = self.duct.heat_loss(1100.0, 60.0)
        self.assertGreater(Tb, Ta)


if __name__ == "__main__":
    unittest.main()
