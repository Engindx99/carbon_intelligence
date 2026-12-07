import numpy as np

from chemistry.base import ReactionBase
from chemistry.base import anchored_prefactor


class C3AModel(ReactionBase):

    def __init__(self):

        super().__init__()

        # ================= KINETICS =================
        #
        # Mastorakos (1999) activation energy; prefactor from the
        # anchor in chemistry/base.py, set below with the window.
        self.activation_energy = 3.10e5

        # ================= THERMODYNAMICS =================
        #
        # 3 CaO + Al2O3 -> Ca3Al2O6
        #
        # From standard enthalpies of formation at 298.15 K
        # (chemistry.thermo_data) [kJ/mol]: CaO -635.094 and
        # corundum -1675.711 (Haas et al. 1981), C3A -3587.8
        # (Hanein et al. 2020):
        #
        #   dH = -3587.8 - (3(-635.094) + (-1675.711))
        #      = -6.81 kJ/mol       (exothermic, but small)
        #
        # BASIS: per kg Al2O3, the limiting reactant:
        # -6.676e4 J/kg Al2O3 (-25.2 kJ/kg C3A produced).
        self.use_thermochemistry("c3a")

        # ================= STOICHIOMETRY =================
        # 3 CaO + Al2O3 -> C3A. The product is the sum of what
        # reacts, so the reaction conserves mass exactly. It was
        # 270.16 / 101.96 against 3 x 56.08 + 101.96 = 270.20,
        # which destroyed 3.9e-4 of every kg of Al2O3 reacted
        # (6.4e-5 kg/s in the burning zone).
        self.CaO_required = 168.24 / 101.96
        self.C3A_produced = 1.0 + self.CaO_required

        # ================= TEMPERATURE =================
        #
        # Incipient aluminate forms in the solid from 700-900 C and
        # is complete below 1300 C (it then melts and re-freezes,
        # which is the melt's heat, not this reaction's). Onset
        # as a 1 K step at 973 K (700 C); same anchor belite used to
        # have (it now follows a measured Jander law, chemistry/belite.py).
        self.T_start = 973.0
        self.T_end = 974.0

        self.prefactor = anchored_prefactor(
            self.activation_energy,
            T_anchor=1473.0,
            t_anchor=600.0,
            conversion=0.99,
        )


    # ======================================================
    # APPLY (HELD-UP INVENTORY FORM)
    #
    # Advances state.materials["burning"] by one state.dt.
    # Its reacted mass is kg per time step, so its heat is J
    # per step rather than W, and it scales with dt; it is no
    # longer called by ChemistryModel.apply_burning(), which
    # runs the steady-state flow form react_flow() below.
    # Kept unchanged for the inventory interface.
    # ======================================================
    def apply(self, state):

        # ======================================================
        # MATERIAL INVENTORY (BURNING)
        # ======================================================
        mat = state.materials["burning"]

        # ======================================================
        # REACTION RATE
        # ======================================================
        rate = self.reaction_rate(
            state.Ts_burning
        )

        # ======================================================
        # LIMITING REACTANT
        # ======================================================
        available = np.minimum(
            mat.solids.Al2O3,
            mat.solids.CaO / self.CaO_required,
        )

        # ======================================================
        # REACTED MASS
        # ======================================================
        reacted = self.reacted_mass(
            available,
            rate,
            state.dt,
        )

        # ======================================================
        # UPDATE SOLID PHASES
        # ======================================================
        mat.solids.Al2O3 -= reacted

        mat.solids.CaO -= (
            reacted
            * self.CaO_required
        )

        mat.solids.C3A += (
            reacted
            * self.C3A_produced
        )

        # ======================================================
        # REACTION HEAT
        # ======================================================
        state.C3A_Q_sink = np.sum(
            self.heat_sink(
                reacted,
                state.Ts_burning,
            )
        )

        return state


    # ======================================================
    # REACT FLOW (STEADY-STATE, ONE CELL)
    #
    # Species flows `flow` [kg/s] pass through a cell at solid
    # temperature T [K] for a residence time tau [s]. The same
    # first-order kinetics as apply() are integrated exactly
    # over that exposure time,
    #
    #   reacted = available * (1 - exp(-k(T) * tau))   [kg/s]
    #
    # so the heat returned is kg/s * J/kg = W. `flow` is
    # updated in place; stoichiometry is identical to apply().
    #
    # `rate` [1/s] may be passed in when the caller already
    # evaluated reaction_rate(T) for this cell, since it is
    # constant over the sub-steps of one cell.
    # ======================================================
    def react_flow(self, flow, T, tau, rate=None):

        if rate is None:
            rate = float(self.reaction_rate(T))

        available = min(
            flow["Al2O3"],
            flow["CaO"] / self.CaO_required,
        )

        reacted = float(
            self.reacted_mass(available, rate, tau)
        )

        flow["Al2O3"] -= reacted
        flow["CaO"] -= reacted * self.CaO_required
        flow["C3A"] += reacted * self.C3A_produced

        return float(self.heat_sink(reacted, T))
