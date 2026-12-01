"""
The kiln gas's dissociation (physics/gas_equilibrium.py; user, 1 Dec
2026) against Cantera 3.2: an HP equilibrium of a frozen flame-core gas
over CO2, CO, O2, H2O, H2, OH, N2 and Ar with Cantera's nasa_gas.yaml
data. The reference temperatures were computed once (1 Dec 2026) and
are pinned here, so the test needs no Cantera.
"""

import unittest

from physics.gas_equilibrium import EquilibriumGasMixture, equilibrium_moles
from physics.gas_thermo import AIR, GasMixture, MOLAR_MASS

CORE = {"N2": 0.70, "O2": 0.03, "Ar": 0.012, "CO2": 0.22, "H2O": 0.038}

# frozen T -> Cantera's HP-equilibrium T at the same enthalpy, 1 atm
CANTERA = {1800.0: 1797.31, 2100.0: 2078.46, 2400.0: 2314.25}


class GasEquilibriumTest(unittest.TestCase):

    def test_the_equilibrium_temperature_matches_cantera(self):
        frozen, eq = GasMixture(CORE), EquilibriumGasMixture(CORE)
        for T, T_ref in CANTERA.items():
            with self.subTest(T=T):
                T_eq = eq.T_from_h(frozen.h(T), 298.15, 298.15, 4000.0)
                self.assertAlmostEqual(T_eq, T_ref, delta=1.0)

    def test_dissociation_vanishes_in_a_cool_gas_and_in_air(self):
        eq = EquilibriumGasMixture(CORE)
        # the cut-off leaves a step far below any inversion tolerance
        self.assertLess(eq.dissociation_enthalpy(EquilibriumGasMixture.T_NEGLIGIBLE + 1e-9), 1e-5)
        self.assertLess(eq.dissociation_enthalpy(1100.0) / eq.h(1100.0), 1e-5)
        # air (0.05 % CO2) barely dissociates even at 2400 K
        self.assertLess(EquilibriumGasMixture(AIR).dissociation_enthalpy(2400.0) / eq.h(2400.0), 1e-3)
        self.assertGreater(eq.dissociation_enthalpy(2400.0) / eq.h(2400.0), 0.01)

    def test_the_enthalpy_inverts_exactly(self):
        eq = EquilibriumGasMixture(CORE)
        for T in (900.0, 1600.0, 2250.0):
            with self.subTest(T=T):
                self.assertAlmostEqual(
                    eq.T_from_h(eq.h(T), 298.15, 298.15, 4000.0), T, places=6)

    def test_cp_is_the_derivative_of_h(self):
        eq = EquilibriumGasMixture(CORE)
        T, dT = 2300.0, 0.5
        fd = (eq.h(T + dT) - eq.h(T - dT)) / (2.0 * dT)
        self.assertAlmostEqual(eq.cp(T) / fd, 1.0, delta=2e-3)

    def test_elements_are_conserved(self):
        n = {s: CORE[s] / MOLAR_MASS[s] for s in CORE}
        a, b, c = equilibrium_moles(n, 2400.0)
        CO2, H2O = n["CO2"] - a, n["H2O"] - b - 0.5 * c
        O2 = n["O2"] + 0.5 * a + 0.5 * b - 0.25 * c
        self.assertGreater(min(a, b, c, CO2, H2O, O2), 0.0)
        # O atoms: 2 CO2 + CO + H2O + 2 O2 + OH unchanged
        O_frozen = 2 * n["CO2"] + n["H2O"] + 2 * n["O2"]
        O_eq = 2 * CO2 + a + H2O + 2 * O2 + c
        self.assertAlmostEqual(O_eq / O_frozen, 1.0, places=12)
        H_eq = 2 * H2O + 2 * b + c
        self.assertAlmostEqual(H_eq / (2 * n["H2O"]), 1.0, places=12)


if __name__ == "__main__":
    unittest.main()
