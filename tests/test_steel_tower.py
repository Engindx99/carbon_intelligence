"""Steel tower: equipment loads and frame (docs/superpowers/plans/2026-11-29-preheater-steel-tower.md)."""
import unittest

from geometry import plant_geometry as pg
from tools import steel_tower as st


class EquipmentLoadsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.g = pg.load()
        cls.loads = st.equipment_loads(cls.g)
        cls.by = {(l["string"], l["name"]): l for l in cls.loads}

    def test_loads_cover_every_cyclone(self):
        for s in (1, 2):
            for n in ("C1a", "C1b", "C2", "C3", "C4", "C5"):
                self.assertIn((s, n), self.by)

    def test_string2_is_the_x_mirror_of_string1(self):
        for (s, n), l in self.by.items():
            if s == 1:
                m = self.by[(2, n)]
                self.assertAlmostEqual(m["xyz"][0], -l["xyz"][0])
                self.assertAlmostEqual(m["xyz"][1], l["xyz"][1])
                self.assertAlmostEqual(m["xyz"][2], l["xyz"][2])

    def test_mass_is_positive_and_flagged_estimated(self):
        for l in self.loads:
            self.assertGreater(l["mass"], 0.0)
            self.assertTrue(l["estimated"])

    def test_supports_stand_at_the_cyclone_levels(self):
        zc = self.by[(1, "C5")]["xyz"][2]
        self.assertLess(zc, self.by[(1, "C4")]["xyz"][2])
        self.assertLess(self.by[(1, "C4")]["xyz"][2], self.by[(1, "C2")]["xyz"][2])


if __name__ == "__main__":
    unittest.main()
