"""
The kiln's clinker coating as a freeze front (physics/coating.py; user,
30 Nov 2026): its hot face at the melt's freezing point where the bed
carries melt, none where the bare wall is hotter than that or the bed has
no melt, the bound where the balance asks for more.
"""

import math
import unittest

import numpy as np

from physics.coating import (
    AT_MAX,
    BARE_ABOVE_FREEZE,
    COATED,
    NO_MELT,
    T_FREEZE,
    effective_flow_bore,
    freeze_front_thickness,
    shell_target_thickness,
)
from physics.physics import MELT_T_ONSET
from physics.shell import KILN_COATING, shell_closure, wall_stack

K_C = KILN_COATING["conductivity"]
RHO_CP = KILN_COATING["density"] * KILN_COATING["specific_heat"]
T_AMB = 300.0
DELTA_MAX = 0.30


class FreezeFrontTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        stack = wall_stack(None, "burning")
        cls.base = stack.geometry(2.4, 1.75, 4.8 + 2.0 * stack.thickness)
        # the bare wall's own flux at a hot face on the freezing point
        R_bare, _, _ = shell_closure(T_FREEZE, cls.base, T_AMB)
        cls.q_bare = (T_FREEZE - T_AMB) / R_bare

    def solve(self, q, Ts):
        return freeze_front_thickness(
            np.asarray(q, dtype=float), np.asarray(Ts, dtype=float),
            self.base, T_AMB, DELTA_MAX, K_C,
        )

    def test_the_freezing_point_is_the_melt_onset(self):
        self.assertEqual(T_FREEZE, MELT_T_ONSET)

    def test_the_coated_hot_face_sits_at_the_freezing_point(self):
        # less heat in than the bare wall loses at T_f: a coating stands
        q = np.array([0.3, 0.5, 0.8]) * self.q_bare
        delta, state, T_b = self.solve(q, np.full(3, 1650.0))
        self.assertTrue(np.all(state == COATED))
        self.assertTrue(np.all((delta > 0.0) & (delta < DELTA_MAX)))
        # less heat, thicker coating
        self.assertTrue(np.all(np.diff(delta) < 0.0))
        wall = self.base.with_coating(delta, K_C, RHO_CP)
        R, _, _ = shell_closure(np.full(3, T_FREEZE), wall, T_AMB)
        np.testing.assert_allclose((T_FREEZE - T_AMB) / R, q, rtol=1e-9)
        self.assertTrue(np.all(T_b < T_FREEZE))

    def test_no_coating_where_the_bare_wall_is_above_the_freezing_point(self):
        delta, state, _ = self.solve([1.2 * self.q_bare], [1650.0])
        self.assertEqual(delta[0], 0.0)
        self.assertEqual(state[0], BARE_ABOVE_FREEZE)

    def test_no_coating_without_melt(self):
        delta, state, _ = self.solve(
            [0.3 * self.q_bare, -1.0e3], [MELT_T_ONSET, 1400.0]
        )
        np.testing.assert_array_equal(delta, 0.0)
        np.testing.assert_array_equal(state, NO_MELT)

    def test_the_bound_where_the_balance_asks_for_more(self):
        delta, state, _ = self.solve(
            [-1.0e3, 0.0, 1.0e-3 * self.q_bare], np.full(3, 1650.0)
        )
        np.testing.assert_array_equal(delta, DELTA_MAX)
        np.testing.assert_array_equal(state, AT_MAX)


class CoatedWallGeometryTest(unittest.TestCase):

    def test_the_coating_is_an_inner_annulus_in_series(self):
        stack = wall_stack(None, "burning")
        base = stack.geometry(2.4, 2.0, 5.3)
        delta = np.array([0.0, 0.1, 0.25])
        wall = base.with_coating(delta, K_C, RHO_CP)
        r = 2.4 - delta
        np.testing.assert_allclose(wall.r_inner, r)
        np.testing.assert_allclose(
            wall.R_cond,
            base.R_cond + np.log(2.4 / r) / (2.0 * math.pi * K_C * 2.0),
        )
        np.testing.assert_allclose(
            wall.C_cell,
            base.C_cell + RHO_CP * math.pi * (2.4 ** 2 - r * r) * 2.0,
        )
        self.assertEqual(wall.r_outer, base.r_outer)
        self.assertEqual(wall.A_outer_cell, base.A_outer_cell)
        self.assertEqual(wall.L_char, base.L_char)

    def test_the_mean_bore_keeps_the_volume(self):
        delta = np.array([0.0, 0.0, 0.2, 0.3])
        D = effective_flow_bore(4.8, delta)
        A = math.pi * D * D / 4.0
        self.assertAlmostEqual(
            A, float(np.mean(math.pi * (2.4 - delta) ** 2)), places=12
        )
        self.assertAlmostEqual(effective_flow_bore(4.8, np.zeros(5)), 4.8, places=12)


class ShellTargetTest(unittest.TestCase):
    """The prescribed coating (user, 1 Dec 2026): in melt cells, the
    thickness that holds the shell at its target under the wall's hot
    face."""

    @classmethod
    def setUpClass(cls):
        stack = wall_stack(None, "burning")
        cls.base = stack.geometry(2.4, 1.75, 4.8 + 2.0 * stack.thickness)

    def test_the_coated_shell_sits_at_the_target(self):
        Tw = np.array([2000.0, 1800.0, 1700.0])
        Ts = np.full(3, MELT_T_ONSET + 50.0)
        d, st, _ = shell_target_thickness(Tw, Ts, self.base, T_AMB, DELTA_MAX, K_C, 478.15)
        self.assertTrue(np.all(st == COATED))
        wall = self.base.with_coating(d, K_C, RHO_CP)
        _, T_shell, _ = shell_closure(Tw, wall, T_AMB)
        np.testing.assert_allclose(T_shell, 478.15, atol=1e-6)
        self.assertTrue(d[0] > d[1] > d[2] > 0.0)

    def test_no_melt_no_coating_and_a_cool_wall_stays_bare(self):
        Ts = np.array([MELT_T_ONSET - 1.0, MELT_T_ONSET + 50.0])
        Tw = np.array([2000.0, 600.0])
        d, st, _ = shell_target_thickness(Tw, Ts, self.base, T_AMB, DELTA_MAX, K_C, 478.15)
        self.assertEqual(list(st), [NO_MELT, BARE_ABOVE_FREEZE])
        self.assertEqual(list(d), [0.0, 0.0])

    def test_the_bound(self):
        d, st, _ = shell_target_thickness(np.array([3900.0]), np.array([2000.0]),
                                          self.base, T_AMB, 0.05, K_C, 478.15)
        self.assertEqual(st[0], AT_MAX)
        self.assertEqual(d[0], 0.05)


if __name__ == "__main__":
    unittest.main()
