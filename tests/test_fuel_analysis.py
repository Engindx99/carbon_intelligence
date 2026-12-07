"""
chemistry/fuel.py: the fuel's laboratory analysis on its bases (ASTM
D3180, ISO 1170), its checks, and the ash-free fuel the twin burns,
which must be the ECOS 2023 petcoke's exactly as it was defined in
physics.physics before the analysis moved to
configs/fuels/petcoke_ecos2023.yaml (7 Dec 2026).
"""
import copy
import tempfile
import unittest
import warnings
from pathlib import Path

import yaml

from chemistry.fuel import (
    DEFAULT_FUEL_ANALYSIS,
    TWIN_CFG,
    FuelAnalysisWarning,
    LATENT_HEAT_WATER_25C,
    ash_free_composition,
    build_fuel_analysis,
    composition,
    configured_fuel_analysis_path,
    fuel_analysis_path,
    lhv_ash_free,
    ncv,
    to_basis,
    volatile_share,
)
from physics.physics import (
    FUEL_ANALYSIS_PATH,
    FUEL_COMPOSITION,
    FUEL_LHV,
    check_fuel_analysis,
)

with open(DEFAULT_FUEL_ANALYSIS, encoding="utf-8") as _f:
    ECOS = yaml.safe_load(_f)


def build(data):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FuelAnalysisWarning)
        return build_fuel_analysis(data)


class BasisTest(unittest.TestCase):

    def test_d3180_by_hand(self):
        # 5 % ash ad, M_ad 2 %, M_ar 10 %: dry 5/0.98, ar 5 x 0.90/0.98
        self.assertAlmostEqual(to_basis(0.05, "ad", "d", 0.10, 0.02), 0.05 / 0.98, places=15)
        self.assertAlmostEqual(to_basis(0.05, "ad", "ar", 0.10, 0.02), 0.05 * 0.90 / 0.98, places=15)
        # daf: 80 % C dry at 5 % dry ash -> 80/0.95
        self.assertAlmostEqual(to_basis(0.80, "d", "daf", 0.10, A_d=0.05), 0.80 / 0.95, places=15)

    def test_round_trip(self):
        M_ar, M_ad, A_d = 0.083, 0.012, 0.0071
        x = 0.8521
        y = x
        for a, b in (("ar", "d"), ("d", "daf"), ("daf", "ad"), ("ad", "ar")):
            y = to_basis(y, a, b, M_ar, M_ad, A_d)
        self.assertAlmostEqual(y, x, delta=1e-12)


class EcosRegressionTest(unittest.TestCase):
    """The definitions physics.physics held up to 7 Dec 2026, recomputed
    here independently of chemistry.fuel."""

    DAF = {"C": 85.20, "H": 4.04, "N": 1.05, "O": 3.12, "S": 6.59}
    M, A = 0.0237, 0.0078

    def test_composition_is_unchanged(self):
        old = {k: v / 100.0 * (1.0 - self.M - self.A) / (1.0 - self.A) for k, v in self.DAF.items()}
        old["H2O"] = self.M / (1.0 - self.A)
        self.assertEqual(set(FUEL_COMPOSITION), set(old))
        for k, v in old.items():
            self.assertAlmostEqual(FUEL_COMPOSITION[k], v, places=14, msg=k)

    def test_lhv_is_unchanged(self):
        old = ((1.0 - self.M - self.A) * 34.13e6 - 2.442e6 * self.M) / (1.0 - self.A)
        self.assertAlmostEqual(FUEL_LHV / old, 1.0, delta=1e-13)

    def test_volatile_share_is_vm_over_vm_plus_fc(self):
        # 28.80 / (28.80 + 68.05); the config held it rounded, 0.2974
        self.assertAlmostEqual(volatile_share(build(ECOS)), 28.80 / 96.85, places=14)

    def test_the_ecos_volatiles_are_flagged_atypical(self):
        # 29.5 % dry against ASTM D6374's 8-16 %: used as published, visibly
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            build_fuel_analysis(ECOS)
        msgs = [str(x.message) for x in w if issubclass(x.category, FuelAnalysisWarning)]
        self.assertTrue(any(" VM " in m for m in msgs), msgs)
        self.assertFalse(any("Boie" in m for m in msgs), msgs)   # 0.15 % off


class ConsistencyTest(unittest.TestCase):

    def test_ash_free_fuel_sums_to_one(self):
        self.assertAlmostEqual(sum(ash_free_composition(build(ECOS)).values()), 1.0, places=14)

    def test_bases_agree(self):
        a = build(ECOS)
        ar = composition(a, "ar")
        self.assertAlmostEqual(sum(ar[k] for k in ("C", "H", "N", "S", "O", "A")) + a.M_ar, 1.0, places=14)
        self.assertAlmostEqual(ar["VM"] + ar["FC"] + ar["A"] + a.M_ar, 1.0, places=4)
        # the ar NCV charges the moisture's latent heat
        self.assertAlmostEqual(
            ncv(a, "ar"), ncv(a, "d") * (1.0 - a.M_ar) - LATENT_HEAT_WATER_25C * a.M_ar, places=6)

    def test_lhv_times_fuel_is_the_as_received_heat(self):
        a = build(ECOS)
        A_ar = a.dry["A"] * (1.0 - a.M_ar)
        self.assertAlmostEqual(lhv_ash_free(a) * (1.0 - A_ar), ncv(a, "ar"), places=6)

    def test_gcv_and_ncv_inputs_agree(self):
        a = build(ECOS)
        g = copy.deepcopy(ECOS)
        H_d = a.dry["H"]
        gcv_d = a.NCV_d + LATENT_HEAT_WATER_25C * 0.018015 / (2 * 0.001008) * H_d
        g["heating_value"] = {"GCV": {"value": gcv_d, "unit": "J/kg", "basis": "d"}}
        self.assertAlmostEqual(build(g).NCV_d / a.NCV_d, 1.0, delta=1e-14)

    def test_hydrogen_with_moisture_is_not_counted_twice(self):
        # the same fuel reported as received, H and O including the moisture's
        a = build(ECOS)
        ar = composition(a, "ar")
        M = a.M_ar
        d = copy.deepcopy(ECOS)
        d["hydrogen_convention"] = "incl_moisture"
        for k in ("C", "N", "S"):
            d["ultimate"][k] = {"value": ar[k], "unit": "kg/kg", "basis": "ar"}
        d["ultimate"]["H"] = {"value": ar["H"] + 2 * 0.001008 / 0.018015 * M, "unit": "kg/kg", "basis": "ar"}
        d["ultimate"]["O"] = {"value": ar["O"] + 0.015999 / 0.018015 * M, "unit": "kg/kg", "basis": "ar"}
        b = build(d)
        for k in ("C", "H", "N", "S", "O"):
            self.assertAlmostEqual(b.dry[k], a.dry[k], places=12, msg=k)


class ConfigSelectionTest(unittest.TestCase):
    """configs/twin_cfg.yaml fuel.analysis selects the analysis the twin
    burns (7 Dec 2026)."""

    def setUp(self):
        with open(TWIN_CFG, encoding="utf-8") as f:
            self.cfg = yaml.safe_load(f)

    def test_the_twin_burns_the_configured_analysis(self):
        self.assertEqual(configured_fuel_analysis_path(), FUEL_ANALYSIS_PATH)
        self.assertEqual(FUEL_ANALYSIS_PATH, DEFAULT_FUEL_ANALYSIS.resolve())

    def test_a_config_without_one_gets_the_default(self):
        self.assertEqual(fuel_analysis_path({}), DEFAULT_FUEL_ANALYSIS)
        self.assertEqual(fuel_analysis_path({"fuel": {"O2": 3.5}}), DEFAULT_FUEL_ANALYSIS)

    def test_a_missing_file_is_refused(self):
        with self.assertRaisesRegex(ValueError, "fuel.analysis"):
            fuel_analysis_path({"fuel": {"analysis": "configs/fuels/no_such_fuel.yaml"}})

    def test_the_twin_config_passes_the_check(self):
        check_fuel_analysis(self.cfg)

    def test_a_config_naming_another_analysis_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            other = Path(d) / "other_petcoke.yaml"
            other.write_text(yaml.safe_dump(ECOS), encoding="utf-8")
            cfg = copy.deepcopy(self.cfg)
            cfg["fuel"]["analysis"] = str(other)
            with self.assertRaisesRegex(ValueError, "fixed at import"):
                check_fuel_analysis(cfg)


class RejectionTest(unittest.TestCase):

    def test_an_analysis_that_does_not_close_is_refused(self):
        d = copy.deepcopy(ECOS)
        d["ultimate"]["C"]["value"] = 80.0
        with self.assertRaisesRegex(ValueError, "C\\+H\\+N\\+S\\+O\\+A"):
            build(d)

    def test_negative_moisture_is_refused(self):
        d = copy.deepcopy(ECOS)
        d["moisture"]["M_ar"]["value"] = -1.0
        with self.assertRaises(ValueError):
            build(d)

    def test_proximate_that_does_not_close_is_refused(self):
        d = copy.deepcopy(ECOS)
        d["proximate"]["FC"]["value"] = 60.0
        with self.assertRaisesRegex(ValueError, "VM\\+FC\\+A"):
            build(d)

    def test_an_ad_value_without_m_ad_is_refused_clearly(self):
        d = copy.deepcopy(ECOS)
        d["heating_value"]["NCV"]["basis"] = "ad"
        with self.assertRaisesRegex(ValueError, "M_ad"):
            build(d)

    def test_non_si_energy_unit_is_refused(self):
        d = copy.deepcopy(ECOS)
        d["heating_value"]["NCV"]["unit"] = "kcal/kg"
        with self.assertRaises(ValueError):
            build(d)


if __name__ == "__main__":
    unittest.main()
