"""
rawmix.analysis / rawmix.oxides: raw material analyses on their bases,
their checks, and the sourced analyses in configs/raw_materials/.
"""
import copy
import unittest
import warnings

from rawmix.analysis import (
    RawMaterialAnalysisWarning,
    build_raw_material,
    composition,
    load_raw_materials,
)
from rawmix.oxides import OXIDES, to_basis

SMITH = (
    "limestone_smith2026",
    "kaolinite_clay_smith2026",
    "silica_sand_smith2026",
    "fe2o3_corrective_smith2026",
)

BASE = {
    "name": "test",
    "basis": "d",
    "unit": "%",
    "moisture": None,
    "loi": {"value": 40.0, "unit": "%", "basis": "d"},
    "oxides": {"SiO2": 5.0, "Al2O3": 1.0, "Fe2O3": 1.0, "CaO": 52.0, "MgO": 1.0},
}


def build(data):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RawMaterialAnalysisWarning)
        return build_raw_material(data)


class BasisTest(unittest.TestCase):

    def test_by_hand(self):
        # 50 % CaO dry, 5 % moisture, 40 % LOI (dry)
        self.assertAlmostEqual(to_basis(0.50, "d", "ar", 0.05, 0.40), 0.50 * 0.95, places=15)
        self.assertAlmostEqual(to_basis(0.50, "d", "ign", 0.05, 0.40), 0.50 / 0.60, places=15)

    def test_round_trip(self):
        y = x = 0.4321
        for a, b in (("ar", "ign"), ("ign", "d"), ("d", "ar")):
            y = to_basis(y, a, b, 0.071, 0.358)
        self.assertAlmostEqual(y, x, delta=1e-15)

    def test_ar_input(self):
        # The same material reported as received at 10 % moisture.
        d = copy.deepcopy(BASE)
        d["moisture"] = {"value": 10.0, "unit": "%"}
        d["basis"] = "ar"
        d["loi"] = {"value": 36.0, "unit": "%", "basis": "ar"}
        d["oxides"] = {k: v * 0.9 for k, v in BASE["oxides"].items()}
        a, b = build(d), build(BASE)
        self.assertAlmostEqual(a.LOI_d, b.LOI_d, places=15)
        for ox in OXIDES:
            self.assertAlmostEqual(a.dry[ox], b.dry[ox], places=15)

    def test_ignited(self):
        # A closed analysis's oxides sum to 1 once the LOI is gone.
        a = build(BASE)
        self.assertAlmostEqual(sum(composition(a, "ign").values()), 1.0, places=14)


class CheckTest(unittest.TestCase):

    def test_bdl_and_not_reported_are_told_apart(self):
        d = copy.deepcopy(BASE)
        d["oxides"]["K2O"] = None
        a = build(d)
        self.assertEqual(a.below_detection, ("K2O",))
        self.assertIn("SO3", a.not_reported)
        self.assertNotIn("K2O", a.not_reported)
        self.assertEqual(a.dry["K2O"], 0.0)

    def test_unknown_oxide_refused(self):
        d = copy.deepcopy(BASE)
        d["oxides"]["Si02"] = 1.0
        with self.assertRaises(ValueError):
            build(d)

    def test_closure(self):
        d = copy.deepcopy(BASE)          # 100.0 %
        self.assertAlmostEqual(build(d).unanalysed, 0.0, places=15)
        d["oxides"]["CaO"] = 51.3        # 99.3 %: accepted with a warning
        with self.assertWarns(RawMaterialAnalysisWarning):
            build_raw_material(d)
        d["oxides"]["CaO"] = 50.8        # 98.8 %: refused
        with self.assertRaises(ValueError):
            build(d)
        d["oxides"]["CaO"] = 53.2        # 101.2 %: refused
        with self.assertRaises(ValueError):
            build(d)

    def test_out_of_range(self):
        d = copy.deepcopy(BASE)
        d["oxides"]["CaO"] = -1.0
        with self.assertRaises(ValueError):
            build(d)
        d = copy.deepcopy(BASE)
        d["loi"]["basis"] = "ign"
        with self.assertRaises(ValueError):
            build(d)


class SmithTest(unittest.TestCase):
    """Smith et al., Materials 19 (2026) 3336, Tables 2 and 4."""

    @classmethod
    def setUpClass(cls):
        with warnings.catch_warnings():
            warnings.simplefilter("error", RawMaterialAnalysisWarning)
            cls.m = load_raw_materials(SMITH)

    def test_table_4_as_read(self):
        lime = self.m["limestone_smith2026"]
        self.assertAlmostEqual(lime.dry["CaO"], 0.5492, places=15)
        self.assertAlmostEqual(lime.LOI_d, 0.4306, places=15)
        self.assertAlmostEqual(lime.closure, 0.9962, places=12)
        self.assertAlmostEqual(self.m["kaolinite_clay_smith2026"].closure, 0.9953, places=12)
        self.assertAlmostEqual(self.m["silica_sand_smith2026"].closure, 0.9998, places=12)

    def test_reference_meal_moduli(self):
        # Table 2 reference meal, its proportions on the materials' own
        # (dry) basis; the source states LSF 0.98, SM 2.5, AM 1.6.
        x = {
            "limestone_smith2026": 0.7928,
            "kaolinite_clay_smith2026": 0.0908,
            "silica_sand_smith2026": 0.0957,
            "fe2o3_corrective_smith2026": 0.0207,
        }
        o = {ox: sum(x[n] * self.m[n].dry[ox] for n in x) for ox in OXIDES}
        C, S, A, F = o["CaO"], o["SiO2"], o["Al2O3"], o["Fe2O3"]
        self.assertAlmostEqual(C / (2.8 * S + 1.18 * A + 0.65 * F), 0.98, delta=0.005)
        self.assertAlmostEqual(S / (A + F), 2.5, delta=0.005)
        self.assertAlmostEqual(A / F, 1.6, delta=0.005)


if __name__ == "__main__":
    unittest.main()
