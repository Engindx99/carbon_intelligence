"""
The reaction heat a cell sinks is Kirchhoff's dH_r at the cell's
temperature, once the cell's own flows are counted.

An isothermal cell at T, with the twin's bookkeeping
(physics.variable_flow_rows; the preheater's stage balance books the
same difference):

    solid in   m_in  h_solid(T)
    solid out  (m_in - nu r) h_solid(T)
    gas out    nu r  h_gas(T)        (the released gas, at the bed T)
    sink       r q(T)                (ReactionBase.effective_enthalpy)

so the heat the cell must be given to stay at T is

    Q_ext = nu r (h_gas - h_solid) + r q(T)

and physics requires Q_ext = r dH_r(T), products and reactants all at
T. That identity is what this file pins, for every reaction, against
dH_r(T) built here from chemistry.thermo_data's species H directly.
"""

import unittest

from chemistry import thermo_data as td
from chemistry.alite import AliteModel
from chemistry.belite import BeliteModel
from chemistry.c3a import C3AModel
from chemistry.c4af import C4AFModel
from chemistry.calcination import CalcinationModel
from chemistry.dehydroxylation import DehydroxylationModel
from chemistry.drying import DryingModel
from physics.gas_thermo import CO2_GAS, H2O_GAS
from physics.physics import h_solid


def kirchhoff_per_kg(stoich, basis, T, cap=None):
    """dH_r(T) [J/kg basis] from the species' absolute H."""
    cap = cap or {}
    total = sum(nu * td.H(s, min(T, cap.get(s, T))) for s, nu in stoich.items())
    return total / td.molar_mass(basis)


GAS_RELEASING = [
    # model, reaction key, released gas, kg gas / kg basis
    (CalcinationModel, "calcination", CO2_GAS, 44.01 / 100.09),
    (DryingModel, "drying", H2O_GAS, 1.0),
    (DehydroxylationModel, "dehydroxylation", H2O_GAS, 1.0),
]

SOLID_SOLID = [
    (BeliteModel, "belite"),
    (AliteModel, "alite"),
    (C3AModel, "c3a"),
    (C4AFModel, "c4af"),
]


class IsothermalCellTest(unittest.TestCase):

    def test_gas_releasing_reactions(self):
        for cls, key, gas, nu in GAS_RELEASING:
            model = cls()
            stoich, basis, *cap = td.REACTIONS[key]
            for T in (350.0, 700.0, 1000.0, 1100.0, 1250.0):
                with self.subTest(reaction=key, T=T):
                    r = 2.5  # kg/s of basis reacted
                    Q_ext = (
                        nu * r * (gas.h(T) - h_solid(T, td.T_REF))
                        + r * model.effective_enthalpy(T)
                    )
                    expected = r * kirchhoff_per_kg(
                        stoich, basis, T, cap[0] if cap else None
                    )
                    # A capped reactant (drying's liquid) never got
                    # above its limit, but the bed rows priced it up
                    # to T on h_solid: physics removes that part.
                    T_lim = min(cap[0].values()) if cap else T
                    if T > T_lim:
                        expected -= r * (
                            h_solid(T, td.T_REF) - h_solid(T_lim, td.T_REF)
                        )
                    self.assertAlmostEqual(Q_ext, expected, delta=1e-9 * abs(expected))

    def test_drying_sink_is_its_boiling_point_value_above_it(self):
        model = DryingModel()
        q_boil = model.effective_enthalpy(td.T_BOIL_WATER)
        for T in (400.0, 600.0, 1100.0):
            with self.subTest(T=T):
                self.assertEqual(model.effective_enthalpy(T), q_boil)

    def test_solid_solid_reactions_sink_the_kirchhoff_value(self):
        for cls, key in SOLID_SOLID:
            model = cls()
            stoich, basis = td.REACTIONS[key][:2]
            for T in (900.0, 1300.0, 1600.0, 1750.0):
                with self.subTest(reaction=key, T=T):
                    self.assertAlmostEqual(
                        model.effective_enthalpy(T),
                        kirchhoff_per_kg(stoich, basis, T),
                        delta=1e-9 * abs(model.effective_enthalpy(T)),
                    )

    def test_heat_sink_takes_the_reaction_temperature(self):
        model = CalcinationModel()
        self.assertAlmostEqual(
            model.heat_sink(3.0, 1100.0), 3.0 * model.effective_enthalpy(1100.0)
        )
        # arrays of reacted mass with one temperature each
        import numpy as np

        r = np.array([1.0, 2.0, 0.0])
        T = np.array([900.0, 1100.0, 1200.0])
        np.testing.assert_allclose(
            model.heat_sink(r, T),
            [model.effective_enthalpy(t) * x for t, x in zip(T, r)],
        )

    def test_calcination_sink_is_below_the_old_constant_at_the_calciner(self):
        """What the step changes: the old 1.78e6 J/kg at 298.15 K,
        plus the nu (h_gas - h_solid) the rows add, overstated the
        heat at the calciner's ~1100 K by ~14 kJ/mol."""
        model = CalcinationModel()
        T = 1100.0
        nu = model.CO2_ratio
        old_total = 1.78e6 + nu * (CO2_GAS.h(T) - h_solid(T, td.T_REF))
        new_total = model.reaction_enthalpy(T)
        overstatement = (old_total - new_total) * 0.10009 / 1e3  # kJ/mol
        self.assertGreater(overstatement, 12.0)
        self.assertLess(overstatement, 16.0)


if __name__ == "__main__":
    unittest.main()
