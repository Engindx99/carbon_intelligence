"""
SO2 capture by the calciner's lime (user, 8 Dec 2026):

    CaO + SO2 + 1/2 O2 -> CaSO4                       (anhydrite)

AT EQUILIBRIUM, CELL BY CELL. Each calciner cell takes the SO2 its gas
holds down to the equilibrium partial pressure at the bed temperature,

    p_SO2,eq = (p0 / K) / sqrt(p_O2 / p0),    K = exp(-dG_r(Ts) / (R Ts))

with dG_r from chemistry.thermo_data (anhydrite: Robie & Hemingway
1995; SO2, O2: NIST-JANAF), solids at unit activity. At the riser's
~1150 K and a few % O2 that is ~1e-8 bar: the capture is complete
wherever lime and oxygen are present. It is bounded only by what the
cell holds -- its SO2, its CaO, its O2 -- not by any parameter.

WHY EQUILIBRIUM AND NOT KINETICS. The meal in the riser carries ~60
moles of fresh lime per mole of SO2 for a few seconds, and ILC
calciners are reported to remove most of the kiln's and their own
fuel's SO2. The published CaO-sulfation kinetics scatter too widely to
fit one rate without plant data (apparent activation energies 42-82
kJ/mol, rates proportional to a pore surface the twin does not track),
so the equilibrium bound is taken.

EXCLUDED, and what it affects:
  - kinetic and pore-plugging limits (CaSO4 has a larger molar volume
    than CaO and blocks the pores): the capture may be overstated; the
    stack SO2 is then a lower bound.
  - capture by CaCO3 in the preheater cyclones and by the kiln charge;
    SO2 from the raw meal's sulphides (its SO3 stays in Minor).
  - CaSO4 decomposition in the kiln and the sulphur cycle back to the
    calciner: CaSO4 is inert downstream for now, so it leaves in the
    clinker.
  - the absorbed SO2 and O2 cross into the bed at the BED temperature
    (physics.variable_flow_rows prices transferred gas at Ts): in the
    suspension Tg - Ts is a few K, ~1 kW on 0.85 kg/s of gas.

HEAT. Exothermic, ~-483 kJ/mol SO2 at 1150 K (Kirchhoff, thermo_data):
~5 MW for the fuel's 0.68 kg/s of SO2. Like the calciner's belite it
enters the solid row as a source, not its diagonal (a negative slope
would remove the diagonal dominance the slope exists to add).
"""

import math

from chemistry.base import ReactionBase
from chemistry.thermo_data import R_GAS
from chemistry.thermo_data import REACTIONS
from chemistry.thermo_data import molar_mass
from chemistry.thermo_data import reaction_gibbs
from physics.gas_thermo import GasMixture
from physics.gas_thermo import MOLAR_MASS

P_GAS = 101325.0      # Pa, the riser (a few hundred Pa below 1 atm)
P_STANDARD = 1.0e5    # Pa, the 1 bar of the standard Gibbs energies


class SulfationModel(ReactionBase):
    """CaO + SO2 + 1/2 O2 -> CaSO4, metered by the SO2 captured [kg]."""

    def __init__(self):

        super().__init__()

        self.use_thermochemistry("sulfation")

        M_SO2 = molar_mass("SO2")

        # Per kg of SO2 captured [kg]:
        self.O2_ratio = 0.5 * molar_mass("O2") / M_SO2
        self.CaO_ratio = molar_mass("CaO") / M_SO2
        self.CaSO4_ratio = molar_mass("CaSO4") / M_SO2

        # The bed takes up the SO2 and its O2 (released_gas with a
        # negative nu: gas leaves the gas for the bed), so
        # effective_enthalpy prices the cell's flows the same way it
        # does a release.
        self.released_gas = (
            GasMixture({"SO2": 1.0, "O2": self.O2_ratio}),
            -(1.0 + self.O2_ratio),
        )

        self._stoich = REACTIONS["sulfation"][0]

    # --------------------------------------------------
    # ln K(T), standard state 1 bar
    # --------------------------------------------------
    def ln_K(self, T):
        T = float(T)
        return -reaction_gibbs(self._stoich, T) / (R_GAS * T)

    def captured(self, gas, T, m_CaO):
        """SO2 [kg/s] the bed at T takes from `gas` {species: kg/s}
        down to equilibrium, bounded by the CaO m_CaO [kg/s] and the
        O2 the gas holds."""

        n = {k: float(v) / MOLAR_MASS[k] for k, v in gas.items() if v > 0.0}
        n_SO2 = n.get("SO2", 0.0)
        n_O2 = n.get("O2", 0.0)
        n_tot = sum(n.values())

        if n_SO2 <= 0.0 or n_O2 <= 0.0 or m_CaO <= 0.0:
            return 0.0

        P = P_GAS / P_STANDARD
        inv_K = math.exp(-self.ln_K(T))

        def p_eq(x):
            # bar, at the O2 left after capturing x
            p_O2 = (n_O2 - 0.5 * x) / (n_tot - 1.5 * x) * P
            return inv_K / math.sqrt(p_O2)

        # Nothing to take if the gas is already at or below equilibrium.
        if n_SO2 / n_tot * P <= p_eq(0.0):
            return 0.0

        # Reactant bounds: the cell's lime and the O2 (x <= 2 n_O2).
        x_max = min(
            n_SO2,
            float(m_CaO) / molar_mass("CaO"),
            2.0 * n_O2,
        )

        # (n_SO2 - x) / (n_tot - 1.5 x) P = p_eq(x): the left side
        # falls and the right rises in x, so the root is unique;
        # bisection on [0, x_max].
        def f(x):
            return (n_SO2 - x) / (n_tot - 1.5 * x) * P - p_eq(x)

        if f(x_max) >= 0.0:
            x = x_max
        else:
            lo, hi = 0.0, x_max
            for _ in range(200):
                mid = 0.5 * (lo + hi)
                if f(mid) > 0.0:
                    lo = mid
                else:
                    hi = mid
                if hi - lo <= 1e-15 * x_max:
                    break
            x = 0.5 * (lo + hi)

        return x * molar_mass("SO2")

    def heat(self, m_SO2, T):
        """Heat the cell's solid row sinks [W] for m_SO2 [kg/s] captured
        at T: negative, the reaction is exothermic."""
        return float(m_SO2) * self.effective_enthalpy(float(T))
