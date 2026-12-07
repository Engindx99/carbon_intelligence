import numpy as np

from chemistry.base import ReactionBase
from chemistry.base import anchored_prefactor


class C4AFModel(ReactionBase):

    def __init__(self):

        super().__init__()

        # ================= KINETICS =================
        #
        # Mastorakos (1999) activation energy; prefactor from the
        # anchor in chemistry/base.py, set below with the window.
        self.activation_energy = 3.30e5

        # ================= THERMODYNAMICS =================
        #
        # 4 CaO + Al2O3 + Fe2O3 -> Ca4Al2Fe2O10
        #
        # From standard enthalpies of formation at 298.15 K
        # (chemistry.thermo_data) [kJ/mol]: CaO -635.094,
        # Al2O3 -1675.711 (Haas et al. 1981), Fe2O3 (hematite)
        # -825.503 (NIST-JANAF), C4AF -5076.016 (Hanein et al.
        # 2020):
        #
        #   dH = -5076.016 - (4(-635.094) + (-1675.711) + (-825.503))
        #      = -34.43 kJ/mol
        #
        # LEAST CERTAIN OF THE FOUR. Brownmillerite is a solid
        # solution and its tabulated formation enthalpy varies
        # by a few kJ/mol between sources (-5080.0 was used here
        # before, giving -39.74 kJ/mol); because this reaction
        # is a small difference between large numbers, that
        # uncertainty carries straight into dH. The sign is not
        # in doubt and the term is ~0.1 MW at plant scale.
        #
        # BASIS: per kg Al2O3, the limiting reactant:
        # -3.376e5 J/kg Al2O3 (-70.8 kJ/kg C4AF produced).
        self.use_thermochemistry("c4af")

        # ================= STOICHIOMETRY =================
        # per kg Al2O3 reacted

        self.CaO_required = (
            (4.0 * 56.08)
            / 101.96
        )

        self.Fe2O3_required = (
            159.69
            / 101.96
        )

        self.C4AF_produced = (
            485.97
            / 101.96
        )

        # ================= TEMPERATURE =================
        #
        # Incipient ferrite forms in the solid from 700-900 C and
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
        available = np.minimum.reduce([
            mat.solids.Al2O3,
            mat.solids.CaO / self.CaO_required,
            mat.solids.Fe2O3 / self.Fe2O3_required,
        ])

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

        mat.solids.Fe2O3 -= (
            reacted
            * self.Fe2O3_required
        )

        mat.solids.C4AF += (
            reacted
            * self.C4AF_produced
        )

        # ======================================================
        # REACTION HEAT
        # ======================================================
        state.C4AF_Q_sink = np.sum(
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
            flow["Fe2O3"] / self.Fe2O3_required,
        )

        reacted = float(
            self.reacted_mass(available, rate, tau)
        )

        flow["Al2O3"] -= reacted
        flow["CaO"] -= reacted * self.CaO_required
        flow["Fe2O3"] -= reacted * self.Fe2O3_required
        flow["C4AF"] += reacted * self.C4AF_produced

        return float(self.heat_sink(reacted, T))
