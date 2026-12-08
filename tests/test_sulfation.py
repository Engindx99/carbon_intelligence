"""CaO + SO2 + 1/2 O2 -> CaSO4 in the calciner (chemistry.sulfation)."""

import math
import unittest

from chemistry.sulfation import P_GAS, P_STANDARD, SulfationModel
from chemistry.thermo_data import H, SPECIES, molar_mass, reaction_enthalpy
from physics.gas_thermo import MOLAR_MASS, GasMixture, add, air


class ThermochemistryTest(unittest.TestCase):

    def test_anhydrite_reproduces_robie_hemingway(self):
        # Bulletin 2131 p. 285: Cp 101.23 and 160.04 J/(mol K)
        self.assertAlmostEqual(SPECIES["CaSO4"].cp(298.15), 101.23, delta=0.01)
        self.assertAlmostEqual(SPECIES["CaSO4"].cp(1000.0), 160.04, delta=0.01)

    def test_sulfation_enthalpy_at_298(self):
        # -1434.4 - (-635.094 - 296.84) = -502.5 kJ/mol
        st = {"CaO": -1.0, "SO2": -1.0, "O2": -0.5, "CaSO4": 1.0}
        self.assertAlmostEqual(reaction_enthalpy(st, 298.15) / 1e3, -502.46, delta=0.05)

    def test_mass_closes(self):
        s = SulfationModel()
        # per kg SO2: CaO + SO2 + O2/2 = CaSO4
        self.assertAlmostEqual(s.CaO_ratio + 1.0 + s.O2_ratio, s.CaSO4_ratio, places=4)

    def test_heat_is_kirchhoff_less_the_transfer(self):
        # q + nu (h_gas - h_solid) = dH_r(T) per kg SO2 (base.effective_enthalpy)
        from physics.physics import h_solid
        s = SulfationModel()
        T = 1150.0
        gas, nu = s.released_gas
        q = s.effective_enthalpy(T)
        dH = reaction_enthalpy(
            {"CaO": -1.0, "SO2": -1.0, "O2": -0.5, "CaSO4": 1.0}, T
        ) / molar_mass("SO2")
        self.assertAlmostEqual(q + nu * (gas.h(T, 298.15) - h_solid(T, 298.15)), dH, delta=1e-6 * abs(dH))
        self.assertLess(q, 0.0)


class EquilibriumTest(unittest.TestCase):

    def setUp(self):
        self.s = SulfationModel()
        # ~kiln-plus-calciner gas: burnt air with 0.4 vol % SO2
        self.gas = add(air(80.0), {"CO2": 25.0, "H2O": 4.0, "SO2": 0.7})
        self.gas["O2"] -= 15.0

    def _p_SO2(self, gas):
        n = {k: v / MOLAR_MASS[k] for k, v in gas.items() if v > 0}
        return n.get("SO2", 0.0) / sum(n.values()) * P_GAS / P_STANDARD

    def test_takes_the_gas_to_equilibrium(self):
        T = 1150.0
        m = self.s.captured(self.gas, T, m_CaO=30.0)
        left = dict(self.gas)
        left["SO2"] -= m
        left["O2"] -= m * self.s.O2_ratio
        n = {k: v / MOLAR_MASS[k] for k, v in left.items() if v > 0}
        p_O2 = n["O2"] / sum(n.values()) * P_GAS / P_STANDARD
        # p_SO2 sqrt(p_O2) K = 1 at equilibrium
        lnQ = math.log(self._p_SO2(left)) + 0.5 * math.log(p_O2) + self.s.ln_K(T)
        self.assertAlmostEqual(lnQ, 0.0, delta=1e-6)
        self.assertGreater(m / self.gas["SO2"], 0.9999)

    def test_bounded_by_the_lime(self):
        m_CaO = 0.1
        m = self.s.captured(self.gas, 1150.0, m_CaO=m_CaO)
        self.assertAlmostEqual(m, m_CaO / self.s.CaO_ratio, places=12)

    def test_no_capture_above_equilibrium_temperature(self):
        # Hot enough that the gas's SO2 is below p_eq: nothing taken
        # (and CaSO4 is not decomposed here; that is the kiln's step).
        gas = dict(self.gas)
        gas["SO2"] = 1e-6
        self.assertEqual(self.s.captured(gas, 1700.0, m_CaO=30.0), 0.0)

    def test_nothing_without_so2_or_lime(self):
        gas = dict(self.gas)
        gas["SO2"] = 0.0
        self.assertEqual(self.s.captured(gas, 1150.0, 30.0), 0.0)
        self.assertEqual(self.s.captured(self.gas, 1150.0, 0.0), 0.0)


if __name__ == "__main__":
    unittest.main()
