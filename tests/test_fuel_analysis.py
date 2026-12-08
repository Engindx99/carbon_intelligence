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
    DEFAULT_CO2_FACTORS_PETCOKE,
    DEFAULT_FUEL_ANALYSIS,
    TWIN_CFG,
    FuelAnalysisWarning,
    LATENT_HEAT_WATER_25C,
    ash_free_composition,
    build_fuel_analysis,
    co2_emission_factor,
    co2_per_kg,
    composition,
    configured_fuel_analysis_path,
    gcv,
    fuel_analysis_path,
    fuel_fineness,
    fuel_particle_density,
    lhv_ash_free,
    moisture_share,
    ncv,
    to_basis,
    volatile_share,
)
from physics.physics import (
    FUEL_ANALYSIS_PATH,
    FUEL_ASH_RATIO,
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

    def test_ash_per_kg_of_the_ash_free_fuel(self):
        # 0.78 % ash ar against the 99.22 % that burns
        self.assertAlmostEqual(FUEL_ASH_RATIO, self.A / (1.0 - self.A), places=14)

    def test_volatile_share_is_vm_over_vm_plus_fc(self):
        # 28.80 / (28.80 + 68.05); the config held it rounded, 0.2974
        self.assertAlmostEqual(volatile_share(build(ECOS)), 28.80 / 96.85, places=14)

    def test_the_fuel_as_fired(self):
        # Tables 5 and 12: RR 34.193 um, n 0.944, 0.724-138.038 um; 1423.5 kg/m3
        a = build(ECOS)
        self.assertEqual(fuel_fineness(a), {"d_mean": 34.193e-6, "n": 0.944,
                                            "d_min": 0.724e-6, "d_max": 138.038e-6})
        self.assertEqual(fuel_particle_density(a), 1423.5)
        self.assertAlmostEqual(moisture_share(a), self.M / (1.0 - self.A), places=15)

    def test_a_bad_fineness_or_density_is_an_error(self):
        for path, value in ((("fineness", "d_min", "value"), 50.0e-6),
                            (("fineness", "n", "value"), 0.0),
                            (("particle_density", "value"), -1.0)):
            data = copy.deepcopy(ECOS)
            node = data["physical"]
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] = value
            with self.subTest(path), self.assertRaises(ValueError):
                build(data)

    def test_no_physical_section_is_an_error_only_when_asked(self):
        data = copy.deepcopy(ECOS)
        del data["physical"]
        a = build(data)
        with self.assertRaises(ValueError):
            fuel_fineness(a)
        with self.assertRaises(ValueError):
            fuel_particle_density(a)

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


class EmissionFactorTest(unittest.TestCase):

    def test_gcv_adds_back_the_hydrogen_water(self):
        a = build(ECOS)
        H_d = a.dry["H"]
        self.assertAlmostEqual(
            gcv(a, "d") - ncv(a, "d"),
            LATENT_HEAT_WATER_25C * 0.018015 / (2 * 0.001008) * H_d, places=3)
        # as received: the moisture's latent heat is not charged on a gross basis
        self.assertAlmostEqual(gcv(a, "ar"), gcv(a, "d") * (1.0 - a.M_ar), places=3)
        # Boie's HHV on the same daf analysis (35.07 MJ/kg) within 0.5 %
        self.assertAlmostEqual(gcv(a, "daf") / 35.07e6, 1.0, delta=0.005)

    def test_co2_per_kg_is_the_carbon(self):
        a = build(ECOS)
        # 85.20 % C daf x (1 - 0.0237 - 0.0078) x 44.0095 / 12.011
        want = 0.8520 * (1.0 - 0.0237 - 0.0078) * 44.0095 / 12.011
        self.assertAlmostEqual(co2_per_kg(a, "ar"), want, places=12)

    def test_the_ecos_factor_lies_in_the_ipcc_interval(self):
        # IPCC 2006 Vol. 2 Table 1.4: 97.5 t/TJ, 95 % interval 82.9-115
        ef = co2_emission_factor(build(ECOS), "NCV") * 1e9
        self.assertGreater(ef, 82.9)
        self.assertLess(ef, 115.0)
        self.assertAlmostEqual(ef, 3.023476 / 32.99703 * 1e3, delta=1e-3)

    def test_the_defaults_in_si(self):
        d = DEFAULT_CO2_FACTORS_PETCOKE
        self.assertAlmostEqual(d["IPCC 2006 Vol.2 Table 1.4"][0], 97.5e-9, places=15)
        # 102.41 kg/mmBtu = 97.07 t/TJ (gross)
        self.assertAlmostEqual(d["EPA 40 CFR 98 Table C-1"][0] * 1e9, 97.066, delta=1e-3)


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
