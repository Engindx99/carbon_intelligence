"""
Tertiary air duct heat loss (user, 30 Nov 2026: refractory in the TAD).

Until now the twin handed the cooler's tertiary-air enthalpy to the
calciner unchanged (raw_meal_inlet.resolve_inlet_conditions): the duct
between them lost nothing. The duct is ~53 m of lined steel
(geometry/plant_geometry.yaml tertiary_air_duct.lining_*; the solid
ta_duct.SLDPRT), so it loses heat through its wall and the tertiary air
reaches the calciner cooler than it left the cooler.

MODEL (and what it leaves out, CLAUDE.md rule 10)
  Included: conduction through the lining stack and the steel plate
  (physics/shell.py: cylindrical series resistance, the same closure the
  kiln uses) and the outer skin's natural convection and radiation to the
  ambient, solved per cell along the duct; the gas cooling as it loses
  heat (enthalpy of the cooler's air mixture, AIR_MIXTURE).
  Two zones, marched in this order: the straight runs, then the bends
  (their share of the path from the geometry); the order moves the result
  by a fraction of a kelvin.
  Excluded: the wall's heat capacity (quasi-steady: a fast transient moves
  the loss by the wall's thermal time constant, hours, against the twin's
  seconds), the gas-side film (a few per cent of the wall's resistance, so
  the loss is slightly high), dust build-up, anchors and joints, the
  tertiary mass flow's own change (no leak, no dust drop-out in the duct).
  Outputs affected: the calciner inlet gas enthalpy and temperature, the
  global energy balance (the loss is a wall loss: Wall_loss_tertiary_duct).
  Validation evidence: a hand calculation of the same stack (tests/
  test_tertiary_duct.py) and the energy balance of the march.
"""

import numpy as np

from physics.gas_thermo import AIR_MIXTURE
from physics.shell import shell_closure, wall_stack


class TertiaryDuct:
    """The duct's wall resolved onto its two zones."""

    N_CELLS = 24                     # per zone (the march's resolution)

    def __init__(self, cfg=None, T_amb=300.0, T_ref=298.15):

        from geometry import plant_geometry

        t = plant_geometry.tertiary_air_duct(plant_geometry.load())
        lw = t["lining"]

        self.T_amb = float(T_amb)
        self.T_ref = float(T_ref)
        self.length = float(t["length"])
        self.zones = []

        for zone, L_zone in (
            ("tad_straight", lw["L_straight"]),
            ("tad_bends", lw["L_bends"]),
        ):
            stack = wall_stack(cfg, zone)
            L_cell = L_zone / self.N_CELLS
            geom = stack.geometry(
                r_inner=lw["r_hot"],
                L_cell=L_cell,
                L_char=2.0 * lw["r_shell"],
            )
            self.zones.append((zone, geom))

        # for the diagnostics' shell table
        self.T_shell_max = 0.0
        self.area_outer = float(sum(g.A_outer_cell * self.N_CELLS for _z, g in self.zones))
        self.R_cond_area = float(
            sum(g.R_cond * g.A_outer_cell ** 2 * self.N_CELLS for _z, g in self.zones) / self.area_outer
        )
        self.stack_text = " | ".join(
            f"{z[4:]}: " + " + ".join(f"{l.name} {l.thickness * 1e3:.0f} mm" for l in g.stack.layers)
            for z, g in self.zones
        )

    def _h(self, T):
        return float(AIR_MIXTURE.h(float(T), self.T_ref))

    def _T_from_h(self, h, T_guess):
        T = float(T_guess)
        for _ in range(8):
            cp = 0.5 * (self._h(T + 1.0) - self._h(T - 1.0))
            dT = (h - self._h(T)) / cp
            T += dT
            if abs(dT) < 1.0e-9:
                break
        return T

    def heat_loss(self, T_gas, m_dot):
        """
        Heat lost along the whole duct [W] and the gas temperature at its
        end [K], for gas entering at T_gas [K] at m_dot [kg/s].
        """

        T_gas = float(T_gas)
        m_dot = float(m_dot)

        if m_dot <= 0.0 or T_gas <= self.T_amb:
            return 0.0, T_gas

        T = T_gas
        h = self._h(T)
        Q_total = 0.0
        self.T_shell_max = 0.0

        for _zone, geom in self.zones:
            for _ in range(self.N_CELLS):
                # the cell's loss at its entry temperature: the hot
                # face is the gas (the gas-side film is left out)
                R_total, T_s, _info = shell_closure(
                    float(T), geom, self.T_amb
                )
                self.T_shell_max = max(self.T_shell_max, float(T_s))
                Q_cell = (T - self.T_amb) / float(R_total)
                Q_total += Q_cell
                h -= Q_cell / m_dot
                T = self._T_from_h(h, T)

        return Q_total, T
