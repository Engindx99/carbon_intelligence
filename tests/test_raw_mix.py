"""
rawmix.moduli: LSF / SM / AM, their exact linear rows, the clinker of a
mix and the Bogue calculation, checked against the twin's raw meal
(chemistry.composition) and its own clinker stoichiometry
(chemistry.alite.lime_budget).
"""
import dataclasses
import os
import tempfile
import unittest
import warnings

import numpy as np

from chemistry import thermo_data
from chemistry.alite import lime_budget
from chemistry.composition import RAW_MEAL_COMPOSITION as MEAL
from chemistry.phases import SolidPhases
from rawmix.analysis import RawMaterialAnalysisWarning, load_raw_materials
from rawmix.moduli import (
    bogue,
    clinker_oxides,
    mix_composition,
    modulus_row,
    modulus_terms,
    moduli,
)
from rawmix.oxides import MOLAR_MASS, OXIDES
from rawmix.solve import solve_exact, solve_lp, solve_nearest
from rawmix.to_twin import RAW_MIX_CONFIG, RawMealWarning, design_raw_meal, meal_species

SMITH = (
    "limestone_smith2026",
    "kaolinite_clay_smith2026",
    "silica_sand_smith2026",
    "fe2o3_corrective_smith2026",
)


def twin_clinker():
    """The twin's meal burned: CaCO3 as CaO, water and CO2 gone."""
    M = MOLAR_MASS
    o = {ox: 0.0 for ox in OXIDES}
    o["CaO"] = MEAL["CaCO3"] * M["CaO"] / M["CaCO3"]
    for ox in ("SiO2", "Al2O3", "Fe2O3"):
        o[ox] = MEAL[ox]
    total = sum(o.values())
    return {k: v / total for k, v in o.items()}


def bogue_astm(c):
    """ASTM C150 Bogue with its published, rounded coefficients."""
    C, S, A, F = c["CaO"], c["SiO2"], c["Al2O3"], c["Fe2O3"]
    C3S = 4.071 * C - 7.600 * S - 6.718 * A - 1.430 * F
    return {
        "C3S": C3S,
        "C2S": 2.867 * S - 0.7544 * C3S,
        "C3A": 2.650 * A - 1.692 * F,
        "C4AF": 3.043 * F,
    }


class MolarMassTest(unittest.TestCase):

    def test_against_thermo_data(self):
        for name in ("CaO", "SiO2", "Al2O3", "Fe2O3", "CaCO3", "C2S", "C3S", "C3A", "C4AF"):
            with self.subTest(name):
                self.assertAlmostEqual(
                    MOLAR_MASS[name] / thermo_data.molar_mass(name), 1.0, delta=1e-4
                )


class ModuliTest(unittest.TestCase):

    def test_twin_meal(self):
        m = moduli(twin_clinker())
        self.assertAlmostEqual(m["LSF"], 0.9497, delta=5e-4)
        self.assertAlmostEqual(m["SM"], 13.0 / 7.0, places=12)
        self.assertAlmostEqual(m["AM"], 4.0 / 3.0, places=12)

    def test_basis_invariance(self):
        c = twin_clinker()
        scaled = {k: 0.37 * v for k, v in c.items()}
        for name, value in moduli(c).items():
            self.assertAlmostEqual(moduli(scaled)[name], value, places=12)

    def test_rows_are_exact(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RawMaterialAnalysisWarning)
            mats = list(load_raw_materials(SMITH).values())
        dry = [a.dry for a in mats]
        rng = np.random.default_rng(0)
        for _ in range(20):
            x = rng.dirichlet(np.ones(len(mats)))
            o, _, _ = mix_composition(x, mats)
            for name in ("LSF", "SM", "AM"):
                num, den = modulus_terms(name, dry)
                self.assertAlmostEqual((num @ x) / (den @ x), moduli(o)[name], places=12)
                # the row vanishes at the mix's own modulus
                g = modulus_row(name, moduli(o)[name], dry)
                self.assertAlmostEqual(g @ x, 0.0, delta=1e-14)


class ClinkerTest(unittest.TestCase):

    def test_no_ash_is_the_ignited_meal(self):
        o = {ox: 0.0 for ox in OXIDES}
        o.update(CaO=0.43, SiO2=0.14, Al2O3=0.03, Fe2O3=0.02)
        c = clinker_oxides(o, 0.36)
        self.assertAlmostEqual(c["CaO"], 0.43 / 0.64, places=15)
        self.assertAlmostEqual(sum(c.values()), 0.62 / 0.64, places=15)

    def test_ash_lowers_lsf(self):
        o = twin_clinker()
        ash = {ox: 0.0 for ox in OXIDES}
        ash.update(SiO2=0.5, Al2O3=0.3, Fe2O3=0.2)
        self.assertLess(
            moduli(clinker_oxides(o, 0.0, ash, 0.01))["LSF"], moduli(o)["LSF"]
        )
        with self.assertRaises(ValueError):
            clinker_oxides(o, 0.0, None, 0.01)


class BogueTest(unittest.TestCase):

    def test_astm_coefficients(self):
        # Bogue is linear in the oxides: its partial derivatives are the
        # ASTM C150 coefficients, here exact, there rounded.
        base = {"CaO": 0.65, "SiO2": 0.21, "Al2O3": 0.05, "Fe2O3": 0.03}
        b0 = bogue(base)
        expected = {
            "C3S": {"CaO": 4.071, "SiO2": -7.600, "Al2O3": -6.718, "Fe2O3": -1.430},
            "C3A": {"CaO": 0.0, "SiO2": 0.0, "Al2O3": 2.650, "Fe2O3": -1.692},
            "C4AF": {"CaO": 0.0, "SiO2": 0.0, "Al2O3": 0.0, "Fe2O3": 3.043},
        }
        for phase, coeffs in expected.items():
            for ox, k in coeffs.items():
                d = dict(base)
                d[ox] += 1e-3
                with self.subTest(phase=phase, oxide=ox):
                    self.assertAlmostEqual((bogue(d)[phase] - b0[phase]) / 1e-3, k, delta=1e-3)
        self.assertAlmostEqual(
            b0["C2S"], 2.867 * base["SiO2"] - 0.7544 * b0["C3S"], delta=2e-4
        )

    def test_twin_meal(self):
        c = twin_clinker()
        b, ref = bogue(c), bogue_astm(c)
        for phase in ref:
            self.assertAlmostEqual(b[phase], ref[phase], delta=5e-4)
        self.assertAlmostEqual(b["C3S"], 0.6001, delta=5e-4)
        self.assertAlmostEqual(b["C2S"], 0.1593, delta=5e-4)
        self.assertAlmostEqual(b["C3A"], 0.0907, delta=5e-4)
        self.assertAlmostEqual(b["C4AF"], 0.1499, delta=5e-4)
        # pure phases: their mass is the clinker's
        self.assertAlmostEqual(sum(b.values()), 1.0, places=12)

    def test_is_the_twins_end_point(self):
        # lime_budget: CaO left once C4AF, C3A and C2S (all SiO2) have
        # taken theirs; that CaO turns C2S into C3S mol for mol.
        CaO_free, clinker = lime_budget(MEAL)
        C3S = CaO_free / MOLAR_MASS["CaO"] * MOLAR_MASS["C3S"] / clinker
        self.assertAlmostEqual(bogue(twin_clinker())["C3S"] / C3S, 1.0, delta=1e-3)

    def test_free_lime_and_bounds(self):
        c = twin_clinker()
        self.assertLess(bogue(c, free_CaO=0.01)["C3S"], bogue(c)["C3S"])
        # LSF above 1: C2S goes negative, reported, not clipped
        rich = dict(c, CaO=c["CaO"] * 1.1)
        self.assertGreater(moduli(rich)["LSF"], 1.0)
        self.assertLess(bogue(rich)["C2S"], 0.0)
        with self.assertRaises(ValueError):
            bogue(dict(c, Al2O3=0.5 * c["Fe2O3"]))


def smith():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RawMaterialAnalysisWarning)
        return list(load_raw_materials(SMITH).values())


# Smith et al. 2026, Table 2: the reference meal and its targets.
TABLE_2_X = (0.7928, 0.0908, 0.0957, 0.0207)
TARGETS = {"LSF": 0.98, "SM": 2.5, "AM": 1.6}
# The same source's Table 1, OPC ranges.
OPC_BANDS = {"LSF": (0.92, 0.98), "SM": (2.0, 3.0), "AM": (1.0, 4.0)}


class ExactTest(unittest.TestCase):

    def test_reproduces_table_2(self):
        r = solve_exact(smith(), TARGETS)
        self.assertEqual(r.status, "exact")
        np.testing.assert_allclose(r.x, TABLE_2_X, atol=1e-4)
        for m, v in r.residuals.items():
            self.assertAlmostEqual(v, 0.0, delta=1e-12, msg=m)
        self.assertAlmostEqual(r.x.sum(), 1.0, places=14)
        self.assertLess(r.cond, 1e3)

    def test_three_materials_two_targets(self):
        r = solve_exact(smith()[:3], {"LSF": 0.98, "SM": 2.5})
        self.assertEqual(r.status, "exact")
        self.assertAlmostEqual(r.moduli["LSF"], 0.98, places=12)
        self.assertAlmostEqual(r.moduli["SM"], 2.5, places=12)

    def test_not_square(self):
        with self.assertRaises(ValueError):
            solve_exact(smith()[:3], TARGETS)

    def test_unreachable_is_reported_unclipped(self):
        # The clay is the most aluminous material, AM 89: AM 100 is
        # outside what these four can make.
        r = solve_exact(smith(), dict(TARGETS, AM=100.0))
        self.assertEqual(r.status, "infeasible")
        self.assertTrue(np.any(r.x < 0.0))
        self.assertAlmostEqual(r.x.sum(), 1.0, places=12)

    def test_sensitivity(self):
        mats = smith()
        r = solve_exact(mats, TARGETS)
        for m in TARGETS:
            h = 1e-6
            r2 = solve_exact(mats, dict(TARGETS, **{m: TARGETS[m] + h}))
            np.testing.assert_allclose(r.sensitivity[m], (r2.x - r.x) / h, rtol=1e-4, atol=1e-6)


class LPTest(unittest.TestCase):

    def test_equal_bands_are_the_exact_mix(self):
        mats = smith()
        lp = solve_lp(mats, {m: (v, v) for m, v in TARGETS.items()})
        self.assertEqual(lp.status, "optimal")
        np.testing.assert_allclose(lp.x, solve_exact(mats, TARGETS).x, atol=1e-9)

    def test_unreachable(self):
        lp = solve_lp(smith(), dict(OPC_BANDS, AM=(100.0, 120.0)))
        self.assertEqual(lp.status, "infeasible")
        self.assertIsNone(lp.x)

    def test_least_cost_within_bands(self):
        mats = smith()
        cost = np.array([1.0, 3.0, 2.0, 20.0])      # per kg dry, illustrative
        lp = solve_lp(mats, OPC_BANDS, cost=cost)
        self.assertEqual(lp.status, "optimal")
        for m, (lo, hi) in OPC_BANDS.items():
            self.assertGreaterEqual(lp.moduli[m], lo - 1e-9)
            self.assertLessEqual(lp.moduli[m], hi + 1e-9)
        # never dearer than the Table 2 mix, which is also in the bands
        self.assertLessEqual(lp.cost, cost @ solve_exact(mats, TARGETS).x + 1e-12)

    def test_clinker_oxide_limit(self):
        # MgO in the Table 2 clinker: the limestone's 1.25 % brought
        # through 79 % of the mix less its LOI.
        mats = smith()
        x = solve_exact(mats, TARGETS).x
        o, LOI, _ = mix_composition(x, mats)
        MgO = clinker_oxides(o, LOI)["MgO"]
        eq = {m: (v, v) for m, v in TARGETS.items()}
        self.assertEqual(solve_lp(mats, eq, clinker_max={"MgO": MgO * 1.001}).status, "optimal")
        self.assertEqual(solve_lp(mats, eq, clinker_max={"MgO": MgO * 0.999}).status, "infeasible")

    def test_feeder_bounds(self):
        lp = solve_lp(smith(), OPC_BANDS, cost=[1.0, 3.0, 2.0, 20.0],
                      bounds=[(0, 1), (0.10, 1), (0, 1), (0, 1)])
        self.assertEqual(lp.status, "optimal")
        self.assertGreaterEqual(lp.x[1], 0.10 - 1e-12)


class NearestTest(unittest.TestCase):

    def test_reachable_is_exact(self):
        r = solve_nearest(smith(), TARGETS)
        np.testing.assert_allclose(r.x, solve_exact(smith(), TARGETS).x, atol=1e-9)

    def test_priority(self):
        # Without iron, AM 1.6 cannot be met: LSF and SM are, and AM is
        # what is left, the three-material mix's.
        mats = smith()
        r = solve_nearest(mats[:3], TARGETS)
        self.assertEqual(r.status, "nearest")
        self.assertAlmostEqual(r.residuals["LSF"], 0.0, delta=1e-9)
        self.assertAlmostEqual(r.residuals["SM"], 0.0, delta=1e-9)
        ref = solve_exact(mats[:3], {"LSF": 0.98, "SM": 2.5})
        self.assertAlmostEqual(r.moduli["AM"], ref.moduli["AM"], delta=1e-8)

    def test_held_at_the_end_of_the_range(self):
        # AM 100 is above anything reachable with LSF and SM held: AM
        # stops at its maximum, which is the iron-free mix.
        r = solve_nearest(smith(), dict(TARGETS, AM=100.0))
        self.assertAlmostEqual(r.residuals["LSF"], 0.0, delta=1e-9)
        self.assertAlmostEqual(r.residuals["SM"], 0.0, delta=1e-9)
        self.assertAlmostEqual(r.x[3], 0.0, delta=1e-9)
        self.assertLess(r.moduli["AM"], 100.0)

    def test_moisture(self):
        r = solve_exact(smith(), TARGETS)
        with self.assertRaises(ValueError):
            r.x_as_received()
        wet = [dataclasses.replace(a, M_ar=0.05) for a in smith()]
        np.testing.assert_allclose(solve_exact(wet, TARGETS).x_as_received(), r.x, atol=1e-12)
        wet[0] = dataclasses.replace(wet[0], M_ar=0.10)
        xw = solve_exact(wet, TARGETS).x_as_received()
        self.assertGreater(xw[0], r.x[0])


# chemistry/composition.py up to 7 Dec 2026 [kg].
NOMINAL_KG = {
    "H2O": 1000, "Bound_H2O": 2000, "CaCO3": 73000, "CaO": 0.0,
    "SiO2": 13000, "Al2O3": 4000, "Fe2O3": 3000,
    "C2S": 0.0, "C3S": 0.0, "C3A": 0.0, "C4AF": 0.0, "CaSO4": 0.0,
    "Minor": 0.0,     # SolidPhases.Minor (7 Dec 2026): the nominal meal has none
}


def designed(**design):
    """design_raw_meal on a copy of configs/raw_mix.yaml in designed mode."""
    import yaml
    with open(RAW_MIX_CONFIG, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["mode"] = "designed"
    cfg["designed"].update(design)
    fd, path = tempfile.mkstemp(suffix=".yaml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RawMaterialAnalysisWarning)
            return design_raw_meal(path)
    finally:
        os.remove(path)


class ToTwinTest(unittest.TestCase):

    def test_nominal_is_the_old_meal(self):
        total = sum(NOMINAL_KG.values())
        self.assertEqual(list(MEAL), list(NOMINAL_KG))
        # and in SolidPhases' order, so raw_meal_solid_flow takes it whole
        self.assertEqual(list(MEAL), [f.name for f in dataclasses.fields(SolidPhases)])
        self.assertAlmostEqual(sum(MEAL.values()), 1.0, places=15)
        for k, kg in NOMINAL_KG.items():
            with self.subTest(k):
                self.assertAlmostEqual(MEAL[k], kg / total, delta=1e-14)

    def test_designed_meal_closes(self):
        species, report = designed()
        self.assertEqual(report["status"], "exact")
        self.assertAlmostEqual(sum(species.values()), 1.0, places=14)
        self.assertGreater(species["Minor"], 0.0)
        self.assertGreater(species["Bound_H2O"], 0.0)
        self.assertAlmostEqual(report["moduli"]["LSF"], 0.98, places=12)
        # the oxides are the mix's, scaled to the meal as fed
        dry = 1.0 - report["moisture"]
        self.assertAlmostEqual(species["SiO2"], dry * report["oxides_d"]["SiO2"], places=15)

    def test_mapping(self):
        o = {ox: 0.0 for ox in OXIDES}
        o.update(CaO=0.43, SiO2=0.14, Al2O3=0.03, Fe2O3=0.02, MgO=0.01)
        CO2 = 0.43 * MOLAR_MASS["CO2"] / MOLAR_MASS["CaO"]
        LOI = CO2 + 0.02
        rest = 1.0 - sum(o.values()) - LOI        # the analysis closes
        s = meal_species(o, LOI, rest, 0.05)
        self.assertAlmostEqual(s["Bound_H2O"], 0.95 * 0.02, places=15)
        self.assertAlmostEqual(s["Minor"], 0.95 * (0.01 + rest), places=15)
        self.assertAlmostEqual(sum(s.values()), 1.0, places=15)
        with self.assertRaises(ValueError):       # LOI short of the calcite's CO2
            meal_species(o, CO2 - 0.001, 0.0, 0.05)
        with self.assertRaises(ValueError):       # over-closed analyses
            meal_species(o, CO2 + 0.02, -0.02, 0.05)
        with self.assertWarns(RawMealWarning):
            meal_species(dict(o, MgO=0.03), CO2 + 0.02, 0.0, 0.05)


if __name__ == "__main__":
    unittest.main()
