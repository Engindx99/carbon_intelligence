"""
The kiln burner's flame as a confined, entraining jet (physics/flame.py;
user, 30 Nov 2026): mass, oxygen and fuel close, the jet entrains at the
Ricou-Spalding rate until the secondary air is used up, and the particle
cloud makes the core radiate.
"""

import math
import unittest

import numpy as np

from physics.flame import (
    K_ENTRAIN,
    FlameSpec,
    core_emissivity,
    march,
    particle_kappa,
    rosin_rammler_classes,
)
from physics.gas_thermo import AIR, SPECIES
from physics.kiln_closures import gas_emissivity
from physics.physics import FUEL_COMPOSITION

N, DZ, A_GAS = 20, 1.75, 15.0


def spec(**over):
    d, w = rosin_rammler_classes(34.193e-6, 0.944, 0.724e-6, 138.038e-6, 6)
    base = dict(
        J0=7.45 * 67.0, m_primary_air=2.64, m_fuel=2.095, LHV=32.0e6,
        fuel_composition=FUEL_COMPOSITION, volatile_share=0.2974,
        moisture_share=FUEL_COMPOSITION["H2O"],
        rho_p=1423.5, d_classes=d, w_classes=w, devol_A=9.59e4,
        devol_E=8.26e7, char_C1=5e-12, char_A=0.01, char_E=1.05e8,
        char_Q=1.0, m_outer_in=23.76, dust_flow=0.47, dust_d=150e-6,
        dust_rho=1400.0, dust_Q=0.9,
    )
    base.update(over)
    return FlameSpec(**base)


def run(sp, Tc=1900.0, To=1050.0):
    return march(sp, np.full(N, Tc), np.full(N, To), A_GAS, DZ)


class FlameMarchTest(unittest.TestCase):

    def test_the_ricou_spalding_constant(self):
        # m(x)/m0 = 0.32 (x/d0) sqrt(rho_a/rho0) in momentum form
        self.assertAlmostEqual(K_ENTRAIN, 0.32 * math.sqrt(math.pi) / 2.0, places=15)

    def test_mass_is_conserved_cell_by_cell(self):
        sp = spec()
        f = run(sp)
        np.testing.assert_allclose(
            f["m_c_out"] + f["m_o_out"], f["m_c_in"] + f["m_o_in"], rtol=1e-14)
        np.testing.assert_allclose(f["m_c_out"] - f["m_c_in"], f["E"], rtol=1e-12, atol=1e-12)
        total = sp.m_primary_air + sp.m_fuel + sp.m_outer_in
        self.assertAlmostEqual(f["m_c_out"][0] + f["m_o_out"][0], total, places=10)
        sp0 = f["core_species"][0]
        self.assertAlmostEqual(sum(sp0[s] for s in SPECIES), f["m_c_out"][0], places=9)

    def test_the_fuel_burns_out_and_releases_its_heat(self):
        sp = spec()
        f = run(sp)
        self.assertLess(f["fuel_unburnt_out"], 1e-6)
        self.assertAlmostEqual(np.sum(f["q"]), sp.LHV * sp.m_fuel * (1 - f["fuel_unburnt_out"]),
                               delta=1e-6 * sp.LHV * sp.m_fuel)
        # oxygen: what is left is the air's less the fuel's demand
        O2_left = f["core_species"][0]["O2"]
        O2_air = 0.2314 * (sp.m_primary_air + sp.m_outer_in)
        self.assertGreater(O2_left, 0.0)
        self.assertLess(O2_left, O2_air)

    def test_the_moisture_evaporates_at_the_burner_apart_from_the_dry_fuel(self):
        # 2c: the moisture is H2O from the burner on; its latent heat is
        # the burner cell's; the dry fuel carries the rest of the heat,
        # so the whole fuel still releases LHV x m_fuel
        sp = spec()
        f = run(sp)
        h_fg = 2.442e6
        w = FUEL_COMPOSITION["H2O"]
        m_w, m_dry = sp.m_fuel * w, sp.m_fuel * (1.0 - w)
        self.assertAlmostEqual(f["m_water"], m_w, places=15)
        self.assertAlmostEqual(f["LHV_dry"], (sp.LHV * sp.m_fuel + h_fg * m_w) / m_dry,
                               delta=1e-9 * sp.LHV)
        i = N - 1
        self.assertAlmostEqual(f["q"][i], f["burnt"][i] * f["LHV_dry"] - h_fg * m_w,
                               delta=1e-9 * sp.LHV * sp.m_fuel)
        np.testing.assert_allclose(f["q"][:i], f["burnt"][:i] * f["LHV_dry"], rtol=1e-14)
        # burnt fuel is dry fuel: it burns out to m_dry
        self.assertAlmostEqual(np.sum(f["burnt"]), m_dry * (1 - f["fuel_unburnt_out"]), places=12)
        # hydrogen balance: H2O out = moisture + the dry fuel's H burnt
        M_H, M_O = 0.001008, 0.015999
        H_dry = FUEL_COMPOSITION["H"] * sp.m_fuel
        H2O_air = AIR.get("H2O", 0.0) * (sp.m_primary_air + sp.m_outer_in)
        burnt_share = 1 - f["fuel_unburnt_out"]
        expected = m_w + H_dry * burnt_share / (2 * M_H) * (2 * M_H + M_O) + H2O_air
        self.assertAlmostEqual(f["core_species"][0]["H2O"], expected, delta=1e-9)

    def test_dry_fuel_without_moisture_matches_the_old_split(self):
        comp = {k: x for k, x in FUEL_COMPOSITION.items() if k != "H2O"}
        s = sum(comp.values())
        comp = {k: x / s for k, x in comp.items()}
        sp = spec(fuel_composition=comp, moisture_share=0.0)
        f = run(sp)
        np.testing.assert_allclose(f["q"], f["burnt"] * sp.LHV, rtol=1e-14)
        self.assertEqual(f["m_water"], 0.0)

    def test_the_moisture_must_be_the_compositions(self):
        with self.assertRaises(ValueError):
            run(spec(moisture_share=0.0))

    def test_mixing_length_is_the_entrainment_rate(self):
        sp = spec()
        f = run(sp)
        rho_o = 101325 * 0.028965 / (8.314462618 * 1050.0)
        J_ex = f["J_ex"][N - 1]
        L = sp.m_outer_in / (K_ENTRAIN * math.sqrt(rho_o * J_ex))
        self.assertAlmostEqual(f["L_mix"], L, delta=0.05 * L)

    def test_more_momentum_mixes_sooner(self):
        L = [run(spec(J0=J))["L_mix"] for J in (300.0, 500.0, 800.0)]
        self.assertTrue(L[0] > L[1] > L[2])

    def test_the_jet_must_beat_the_secondary_air(self):
        with self.assertRaises(ValueError):
            run(spec(J0=1.0))

    def test_particles_make_the_core_radiate(self):
        f = run(spec())
        i = N - 1
        eps_gas_only = core_emissivity(gas_emissivity, 1900.0, 0.2, f["R_c"][i], 0.0)
        eps_with = core_emissivity(gas_emissivity, 1900.0, 0.2, f["R_c"][i],
                                   f["kappa_char"][i] + f["kappa_dust"][i])
        self.assertGreater(eps_with, eps_gas_only)
        self.assertAlmostEqual(particle_kappa(1e-3, 1400.0, 150e-6, 0.9),
                               1.5 * 0.9 * 1e-3 / (1400.0 * 150e-6), places=15)


if __name__ == "__main__":
    unittest.main()
