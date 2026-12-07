"""
chemistry.thermo_data: condensed-phase enthalpies and Kirchhoff
reaction enthalpies.

Every reference number below is read from the source the module
cites, independently of the module's own coefficients:

  HRH   Haas, Robinson & Hemingway, JPCRD 10 (1981) 575, tabulated
        rows (Cp and H - H298 at T)
  RH    Robie & Hemingway, USGS Bull. 2131 (1995), calcite table
  JANAF NIST-JANAF table Fe-030 (hematite)
  NIST  WebBook Shomate fits (Chase 1998), CaO and Al2O3
  H2020 Hanein, Glasser & Bannerman, CCR 132 (2020) 106043, files S1/S2
"""

import math
import unittest

from chemistry import thermo_data as td


def dH(name, T):
    """H(T) - H(298.15) [J/mol]."""
    return td.H(name, T) - td.H(name, td.T_REF)


def shomate_dH(c, T):
    A, B, C, D, E = c
    t, t0 = T / 1000.0, td.T_REF / 1000.0

    def f(t):
        return A * t + B * t * t / 2 + C * t ** 3 / 3 + D * t ** 4 / 4 - E / t

    return 1000.0 * (f(t) - f(t0))


NIST_CAO = (49.95403, 4.887916, -0.352056, 0.046187, -0.825097)
NIST_AL2O3 = (102.4290, 38.74980, -15.91090, 2.628181, -3.007551)


class SourceValuesTest(unittest.TestCase):

    def test_heat_capacities_at_298(self):
        # J/(mol K): HRH larnite row, RH calcite row, JANAF hematite
        # row, NIST Shomate for lime and corundum.
        cases = {
            "C2S": 128.401,
            "CaCO3": 83.47,
            "Fe2O3": 103.763,
            "CaO": 42.05,
            "Al2O3": 79.03,
        }
        for name, cp in cases.items():
            with self.subTest(species=name):
                self.assertAlmostEqual(
                    td.SPECIES[name].cp(td.T_REF), cp, delta=0.01 * cp
                )

    def test_relative_enthalpies(self):
        # (species, T, H - H298 [J/mol], tolerance [J/mol])
        cases = [
            ("C2S", 950.0, 105983.0, 5.0),     # HRH larnite row
            ("C2S", 1000.0, 116552.0, 5.0),    # HRH reference table
            ("C2S", 1400.0, 192186.0, 5.0),
            ("C2S", 1600.0, 233026.0, 5.0),
            ("C2S", 1700.0, 254334.0, 5.0),
            ("CaCO3", 1000.0, 77170.0, 20.0),  # RH: 77.17 kJ at 1000 K
            ("Fe2O3", 900.0, 83894.0, 150.0),  # JANAF; Cp linear
            ("Fe2O3", 1200.0, 129197.0, 150.0),  # between nodes
        ]
        for name, T, ref, tol in cases:
            with self.subTest(species=name, T=T):
                self.assertAlmostEqual(dH(name, T), ref, delta=tol)

    def test_haas_tables_for_the_other_phases(self):
        # HRH tabulated H - H298 [J/mol]: Ca3SiO5 (p. 654), quartz
        # (reference-state table p. 668, beta above 844 K) and
        # kaolinite (p. 615); and liquid water from the IAPWS steam
        # table, h_f(100 C) - h_f(25 C) = 419.17 - 104.83 kJ/kg.
        cases = [
            ("C3S", 500.0, 38760.0),
            ("C3S", 800.0, 105209.0),
            ("C3S", 1000.0, 152671.0),
            ("SiO2", 800.0, 30691.0),
            ("SiO2", 844.0, 34718.0),       # beta, just past 0.764 kJ
            ("SiO2", 1200.0, 59343.0),
            ("SiO2", 1600.0, 88531.0),
            ("kaolinite", 500.0, 57995.0),
            ("kaolinite", 800.0, 159381.0),
            ("kaolinite", 1000.0, 229937.0),
            ("H2O_l", 373.15, (419.17 - 104.83) * 18.0153),
        ]
        for name, T, ref in cases:
            with self.subTest(species=name, T=T):
                self.assertAlmostEqual(dH(name, T), ref, delta=10.0)

    def test_hanein_s2_columns_are_an_enthalpy_increment(self):
        """The identification of the unlabelled S2 columns: with
        H - H298 = C1 T + C2 1e-3 T^2 + C3 1e5 / T + C4, the file's
        own C4 must make H(298.15) vanish. This checks the FORM, not
        the data (no second source for C3A / C4AF is at hand)."""
        rows = {
            "C3A": (260.57952, 9.58136, 50.24984, -95399.38),
            "C4AF": (374.42616, 36.4008, 0.0, -114871.2),
        }
        T = td.T_REF
        for name, (C1, C2, C3, C4) in rows.items():
            with self.subTest(species=name):
                h = C1 * T + C2 * 1e-3 * T * T + C3 * 1e5 / T + C4
                self.assertLess(abs(h), 5.0)
                # and the module's Cp is that increment's derivative
                d = 0.01
                hp = C1 * (T + d) + C2 * 1e-3 * (T + d) ** 2 + C3 * 1e5 / (T + d)
                hm = C1 * (T - d) + C2 * 1e-3 * (T - d) ** 2 + C3 * 1e5 / (T - d)
                self.assertAlmostEqual(
                    td.SPECIES[name].cp(T), (hp - hm) / (2 * d), delta=1e-3
                )

    def test_lime_and_corundum_track_nist(self):
        # Two independent evaluations of the same calorimetry: they
        # agree to 0.2 % for lime and to 0.63 % for corundum (worst at
        # 600 K, ~180 J/mol), so 1 % separates source spread from a
        # transcription error.
        for name, c in (("CaO", NIST_CAO), ("Al2O3", NIST_AL2O3)):
            for T in (600.0, 1000.0, 1400.0, 1800.0):
                with self.subTest(species=name, T=T):
                    ref = shomate_dH(c, T)
                    self.assertAlmostEqual(dH(name, T) / ref, 1.0, delta=0.01)

    def test_high_phases_reproduce_hanein_formation_enthalpies(self):
        # H2020 S1 tabulates each high phase's hypothetical dfH298;
        # the module derives them from HRH transition enthalpies.
        cases = [
            ("C2S", 1, -2309.710e3),
            ("C2S", 2, -2317.614e3),
            ("SiO2", 1, -911.268e3),
        ]
        for name, k, ref in cases:
            with self.subTest(species=name, phase=k):
                self.assertAlmostEqual(
                    td.SPECIES[name].phase_dfH(k), ref, delta=30.0
                )


class StructureTest(unittest.TestCase):

    def test_cp_is_the_derivative_of_H(self):
        h = 1e-3
        for name in td.SPECIES:
            for T in (350.0, 700.0, 1100.0, 1500.0, 2000.0):
                # stay off the transitions, where H jumps
                if any(abs(T - Tt) < 1.0 for Tt in td.SPECIES[name].T_trs):
                    continue
                with self.subTest(species=name, T=T):
                    num = (td.H(name, T + h) - td.H(name, T - h)) / (2 * h)
                    self.assertAlmostEqual(
                        num, td.SPECIES[name].cp(T), delta=1e-3 * num
                    )

    def test_transitions_jump_by_their_enthalpy(self):
        for name, sp in td.SPECIES.items():
            for Tt, dHt in zip(sp.T_trs, sp.dH_trs):
                with self.subTest(species=name, T=Tt):
                    jump = td.H(name, Tt) - sp._H_on(
                        sp._phase(Tt) - 1, Tt
                    )
                    self.assertAlmostEqual(jump, dHt, delta=1e-6)
                    # Gibbs energy is continuous at an equilibrium
                    # transition: dH_trs = T dS_trs.
                    jumpS = td.S(name, Tt) - sp._S_on(sp._phase(Tt) - 1, Tt)
                    self.assertAlmostEqual(jumpS * Tt, dHt, delta=1e-6)

    def test_enthalpy_increases_with_temperature(self):
        for name in td.SPECIES:
            prev = td.H(name, 250.0)
            for T in range(300, 2600, 50):
                with self.subTest(species=name, T=T):
                    now = td.H(name, float(T))
                    self.assertGreater(now, prev)
                    prev = now

    def test_formation_enthalpy_is_the_298_anchor(self):
        self.assertAlmostEqual(td.H("CaO", td.T_REF), -635.094e3, places=6)
        self.assertAlmostEqual(td.H("CaCO3", td.T_REF), -1207.4e3, places=6)
        # gases from physics.gas_equilibrium, the JANAF datum; the
        # Shomate fit itself misses its own H at 298.15 K by 2.9 J/mol
        self.assertAlmostEqual(td.H("CO2", td.T_REF), -393.5224e3, delta=5.0)


class KirchhoffTest(unittest.TestCase):

    def test_standard_enthalpies_of_reaction(self):
        # kJ/mol of basis at 298.15 K, by hand from the dfH table
        cases = {
            "drying": -241.826 + 285.830,
            "calcination": -635.094 - 393.522 + 1207.4,
            "belite": -2306.697 - (2 * -635.094 - 910.699),
            "alite": -2933.130 - (-635.094 - 2306.697),
            "c3a": -3587.8 - (3 * -635.094 - 1675.711),
            "c4af": -5076.016 - (4 * -635.094 - 1675.711 - 825.503),
            "dehydroxylation": 0.5 * (-1675.711 + 2 * -910.699 + 4119.8)
            - 241.826,
        }
        for name, ref in cases.items():
            with self.subTest(reaction=name):
                stoich = td.REACTIONS[name][0]
                self.assertAlmostEqual(
                    td.reaction_enthalpy(stoich, td.T_REF) / 1e3,
                    ref,
                    delta=0.01,
                )

    def test_kirchhoff_integral(self):
        """dH(T) - dH(298) = int dCp dT, integrated independently."""
        for name, (stoich, *_) in td.REACTIONS.items():
            with self.subTest(reaction=name):
                # drying's liquid stops at its boiling point; integrate
                # it below that, everything else to the calciner
                T1 = 360.0 if name == "drying" else 1100.0
                n = 4000
                step = (T1 - td.T_REF) / n
                integral = 0.0
                for i in range(n):
                    T = td.T_REF + (i + 0.5) * step
                    dcp = 0.0
                    for s, nu in stoich.items():
                        if s in td.GASES:
                            dcp += nu * (td.H(s, T + 0.01) - td.H(s, T - 0.01)) / 0.02
                        else:
                            dcp += nu * td.SPECIES[s].cp(T)
                    integral += dcp * step
                # plus the transitions crossed below T1
                for s, nu in stoich.items():
                    if s in td.SPECIES:
                        for Tt, dHt in zip(td.SPECIES[s].T_trs, td.SPECIES[s].dH_trs):
                            if Tt < T1:
                                integral += nu * dHt
                lhs = (td.reaction_enthalpy(stoich, T1)
                       - td.reaction_enthalpy(stoich, td.T_REF))
                self.assertAlmostEqual(lhs, integral, delta=5.0)

    def test_calcination_at_the_calciner(self):
        # The model's constant 1.78e6 J/kg is 178.2 kJ/mol; Kirchhoff
        # takes it to ~168.5 at 1100 K.
        stoich = td.REACTIONS["calcination"][0]
        dH1100 = td.reaction_enthalpy(stoich, 1100.0) / 1e3
        self.assertGreater(dH1100, 166.0)
        self.assertLess(dH1100, 171.0)

    def test_calcination_equilibrium_pressure(self):
        """P_eq = exp(-dG/RT) against the decomposition curve the
        twin's calcination model is pinned to
        (tests/test_calcination_equilibrium.py) -- independent data."""
        stoich = td.REACTIONS["calcination"][0]
        tabulated_atm = {973.0: 0.028, 1073.0: 0.22, 1173.0: 1.04}
        for T, p in tabulated_atm.items():
            with self.subTest(T=T):
                p_bar = math.exp(-td.reaction_gibbs(stoich, T) / (td.R_GAS * T))
                p_atm = p_bar / 1.01325
                self.assertAlmostEqual(p_atm / p, 1.0, delta=0.20)

    def test_drying_takes_the_liquid_at_most_to_its_boiling_point(self):
        # Below 373.15 K it is the plain Kirchhoff value; above, the
        # liquid stays at 373.15 K and only the vapour follows T, so
        # the evaporation enthalpy keeps its sign at any bed T.
        stoich, _, cap = td.REACTIONS["drying"]
        self.assertAlmostEqual(
            td.reaction_enthalpy(stoich, 350.0, cap),
            td.reaction_enthalpy(stoich, 350.0),
        )
        at_boil = td.reaction_enthalpy(stoich, td.T_BOIL_WATER)
        self.assertAlmostEqual(at_boil / 1e3, 40.65, delta=0.3)  # NIST 40.65
        for T in (400.0, 800.0, 1500.0):
            with self.subTest(T=T):
                expected = at_boil + td.H("H2O", T) - td.H("H2O", td.T_BOIL_WATER)
                self.assertAlmostEqual(
                    td.reaction_enthalpy(stoich, T, cap), expected, delta=1e-6
                )
                self.assertGreater(td.reaction_enthalpy_per_kg("drying", T), 2.0e6)

    def test_per_kg_basis(self):
        stoich, basis = td.REACTIONS["calcination"][:2]
        self.assertAlmostEqual(
            td.reaction_enthalpy_per_kg("calcination", 900.0),
            td.reaction_enthalpy(stoich, 900.0) / td.molar_mass(basis),
        )
        # drying at 298.15 K: 2.4426 MJ/kg (NIST dfH difference)
        self.assertAlmostEqual(
            td.reaction_enthalpy_per_kg("drying", td.T_REF) / 1e6,
            2.4426,
            delta=0.0005,
        )


if __name__ == "__main__":
    unittest.main()
