"""
The petcoke's stoichiometry is computed in four places (physics.physics.
gas_mass_balance, gas_thermo.burn_in / air_for_wet_O2, kiln_closures.
fuel_combustion_products). They read one FUEL_COMPOSITION (ECOS 2023,
user 1 Dec 2026); these checks keep them agreeing per kg of fuel.
"""

import unittest

from physics.gas_thermo import MOLAR_MASS, SPECIES, air, air_for_wet_O2, burn_in, burned
from physics.kiln_closures import fuel_combustion_products
from physics.physics import FUEL_COMPOSITION, FUEL_LHV, gas_mass_balance

M_C, M_S = 0.012011, 0.032065


class FuelStoichiometryTest(unittest.TestCase):

    def test_the_ash_free_fuel_sums_to_one(self):
        self.assertAlmostEqual(sum(FUEL_COMPOSITION.values()), 1.0, places=12)

    def test_the_lhv_is_the_ecos_value_as_received(self):
        # 0.9685 x 34.13 - 2.442 x 0.0237 = 32.997 MJ/kg as received,
        # per kg of the ash-free 99.22 %
        self.assertAlmostEqual(FUEL_LHV * 0.9922, 32.997e6, delta=2e3)

    def test_burning_conserves_mass_and_releases_n2_and_moisture(self):
        gas = air(30.0)
        out = burn_in(gas, 1.0, FUEL_COMPOSITION)
        self.assertAlmostEqual(sum(out.values()), sum(gas.values()) + 1.0, places=12)
        self.assertAlmostEqual(out["N2"] - gas["N2"], FUEL_COMPOSITION["N"], places=12)

    def test_the_radiating_products_match_the_burn(self):
        gas = air(30.0)
        out = burn_in(gas, 1.0, FUEL_COMPOSITION)
        m_CO2, m_H2O = fuel_combustion_products(1.0)
        m_SO2 = FUEL_COMPOSITION["S"] / M_S * (M_S + 2.0 * 0.015999)
        # kiln_closures keeps its own C and CO2 molar masses (2e-5 apart)
        self.assertAlmostEqual((out["CO2"] - gas["CO2"]) / m_CO2, 1.0, delta=1e-4)
        # the sulphur leaves as SO2, not booked as CO2 (7 Dec 2026)
        self.assertAlmostEqual(out["SO2"] / m_SO2, 1.0, delta=1e-12)
        self.assertAlmostEqual((out["H2O"] - gas["H2O"]) / m_H2O, 1.0, delta=1e-4)

    def test_the_sized_air_leaves_the_stack_o2_dry(self):
        # gas_mass_balance sizes the air for a DRY stack O2 [vol %]
        O2 = 3.5
        m_air = gas_mass_balance(1.0, O2) - 1.0
        out = burned(m_air, 1.0, FUEL_COMPOSITION)
        n = {s: out[s] / MOLAR_MASS[s] for s in SPECIES}
        dry = sum(n.values()) - n["H2O"]
        # gas_mass_balance's air is O2 + N2 at 21/79 by mole with
        # Y_O2 0.232, the twin's AIR carries Ar: 3.44 against 3.50 %,
        # the same with the old composition (pre-existing, not the fuel's)
        self.assertAlmostEqual(n["O2"] / dry * 100.0, O2, delta=0.1)

    def test_the_wet_o2_air_is_exact(self):
        m_air = air_for_wet_O2(1.0, 0.03, FUEL_COMPOSITION)
        out = burned(m_air, 1.0, FUEL_COMPOSITION)
        n = {s: out[s] / MOLAR_MASS[s] for s in SPECIES}
        self.assertAlmostEqual(n["O2"] / sum(n.values()), 0.03, places=10)


if __name__ == "__main__":
    unittest.main()
