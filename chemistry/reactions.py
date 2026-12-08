import math

import numpy as np

from chemistry.drying import DryingModel
from chemistry.dehydroxylation import DehydroxylationModel
from chemistry.calcination import CalcinationModel
from chemistry import parcels

from chemistry.belite import BeliteModel
from chemistry.sulfation import SulfationModel
from chemistry.alite import AliteModel
from chemistry.c3a import C3AModel
from chemistry.c4af import C4AFModel

from chemistry.phases import get_cell_solid_flow
from chemistry.phases import raw_meal_solid_flow
from chemistry.phases import set_cell_solid_flow


class ChemistryModel:

    # Largest k*h allowed per Strang sub-step in the burning
    # flow march; see apply_burning().
    _MAX_RATE_SUBSTEP = 0.02

    def __init__(self):

        self.drying = DryingModel()

        self.dehydroxylation = (
            DehydroxylationModel()
        )

        self.calcination = (
            CalcinationModel()
        )

        self.belite = BeliteModel()

        self.sulfation = SulfationModel()

        self.alite = AliteModel()

        self.c3a = C3AModel()

        self.c4af = C4AFModel()


    # ======================================================
    # PREHEATER CHEMISTRY
    # ======================================================

    # ------------------------------------------------------
    # Steady-state drying on species mass FLOWS [kg/s].
    #
    # Fresh raw meal (state.m_dot_s_preheater, moisture
    # included) enters cyclone stage 4 (C1, index N-1); the solid
    # then passes stage 3 -> ... -> stage 1 (C4, index 0), which
    # hands it to the calciner. In each stage the free
    # moisture is exposed to that stage's solid temperature
    # for the stage residence time residence_time[i] [s],
    # supplied by the preheater from its own stage volumes
    # (Preheater.stage_residence_time).
    #
    # The evaporated water LEAVES the solid stream and joins
    # the gas stream; per-stage amounts are written to
    # state.material_flows["preheater"].gases.H2O and their
    # total to state.m_dot_H2O_evaporated_preheater, which the
    # preheater stage balances and the plant mass model use.
    #
    # Stage temperatures are those of the previous pass
    # (state.Ts_preheater), the same lag every zone's
    # chemistry already has.
    # ------------------------------------------------------
    def apply_preheater(self, state, residence_time):

        Ts = np.asarray(state.Ts_preheater, dtype=float)

        N = Ts.size

        tau = np.broadcast_to(
            np.asarray(residence_time, dtype=float), (N,)
        )

        if not (np.all(np.isfinite(tau)) and np.all(tau > 0.0)):
            raise ValueError("Preheater stage residence times must be > 0.")

        flows = state.material_flows["preheater"]

        flow = raw_meal_solid_flow(state.m_dot_s_preheater)

        Q_cells = np.zeros(N)

        # Clay water released stage by stage (dehydroxylation
        # runs after drying in the same stage, on the same tau).
        Q_dh_cells = np.zeros(N)
        released_cells = np.zeros(N)

        for i in range(N - 1, -1, -1):

            m_dot_s_in = sum(flow.values())

            if m_dot_s_in > 0.0:

                Q_cells[i], evaporated = self.drying.react_flow(
                    flow,
                    float(Ts[i]),
                    float(tau[i]),
                )

                Q_dh_cells[i], released_cells[i] = (
                    self.dehydroxylation.react_flow(
                        flow,
                        float(Ts[i]),
                        float(tau[i]),
                    )
                )

            else:

                evaporated = 0.0

            # All the water the stage hands the gas: free
            # moisture AND clay water. Every reader of this
            # channel (stage flows, gas species, the plant mass
            # chain) counts it as vapour, whatever its origin.
            flows.gases.H2O[i] = evaporated + released_cells[i]

            set_cell_solid_flow(
                flows.solids,
                i,
                flow,
            )

        state.Drying_Q_sink_cells = Q_cells

        state.Drying_Q_sink = float(np.sum(Q_cells))

        # Own fields: the calciner's Dehydroxylation_Q_sink and
        # m_dot_H2O_generated_dehydroxylation are written by its
        # own pass, and step() runs calciner -> preheater ->
        # calciner, so sharing them would overwrite one another.
        state.Dehydroxylation_Q_sink_preheater = float(
            np.sum(Q_dh_cells)
        )

        state.m_dot_BoundH2O_reacted_preheater = float(
            np.sum(released_cells)
        )

        # Water to the gas, free AND clay (the name predates the
        # clay water; m_dot_BoundH2O_reacted_preheater is its
        # clay part).
        state.m_dot_H2O_evaporated_preheater = float(
            np.sum(flows.gases.H2O)
        )

        # Per-stage reaction heat the stage balances draw.
        state.Preheater_Q_sink_cells = Q_cells + Q_dh_cells

        state.Preheater_Q_sink = float(
            state.Drying_Q_sink
            + state.Dehydroxylation_Q_sink_preheater
        )

        return state



    # ======================================================
    # CALCINER CHEMISTRY
    # ======================================================

    def apply_calciner(
        self,
        state,
        dz,
        u_s,
        commit_phases=True,
        m_dot_CaCO3_in=None,
        m_dot_BoundH2O_in=None,
        gas_in=None,
        inlet_flow=None,
    ):

        # Dehydroxylation runs first: it only touches Bound_H2O,
        # but CalcinationModel.apply()'s handoff to the transition
        # zone (copy_solid_phases) copies every solid species, so
        # Bound_H2O must already be reacted before that copy runs.
        #
        # m_dot_BoundH2O_in [kg/s]: Bound_H2O entering the
        # calciner. When None it falls back to m_dot_s_calciner
        # times the raw-meal Bound_H2O fraction, the same
        # fallback CalcinationModel.apply() uses for CaCO3.
        state = self.dehydroxylation.apply_spatial(
            state,
            dz,
            u_s,
            m_dot_BoundH2O_in=m_dot_BoundH2O_in,
            commit_phases=commit_phases,
        )

        # m_dot_CaCO3_in [kg/s]: CaCO3 entering the calciner.
        # When None the calcination model falls back to
        # m_dot_s_calciner times the raw-meal CaCO3 fraction,
        # which is only right while no mass leaves the solid
        # upstream (e.g. before evaporated moisture is removed).
        state = self.calcination.apply(
            state,
            dz,
            u_s,
            m_dot_CaCO3_in=m_dot_CaCO3_in,
            commit_phases=commit_phases,
            # gas_in: the gas entering the riser, so each cell
            # rates against its own CO2 (CalcinationModel.apply).
            # It needs the water dehydroxylation just released,
            # which is why that runs first here as well.
            gas_in=gas_in,
        )

        # Belite after calcination, on the CaO it just released.
        # inlet_flow [kg/s species dict]: the solid entering the
        # riser; without it (callers that only want calcination)
        # no belite is formed and the published terms are zero.
        state = self.react_calciner_belite(state, dz, u_s, inlet_flow)

        # SO2 capture last, on the lime left after belite and in
        # the gas each cell holds (chemistry.sulfation).
        state = self.react_calciner_sulfation(state, inlet_flow, gas_in)

        state.Calciner_Q_sink = (
            state.Calcination_Q_sink
            + state.Dehydroxylation_Q_sink
            + state.Calciner_belite_Q_sink
            + state.Calciner_sulfation_Q_sink
        )

        return state

    # ------------------------------------------------------
    # SO2 CAPTURE IN THE CALCINER (steady, flows [kg/s])
    #
    # Co-current, so cell i's gas is the riser's inlet gas plus
    # what cells 0..i released (calcination CO2, clay water) less
    # what cells 0..i-1 captured; cell i takes it to equilibrium
    # at its bed temperature (SulfationModel.captured), bounded by
    # the lime it holds after calcination and belite. Without an
    # inlet stream or inlet gas nothing is captured.
    # ------------------------------------------------------
    def react_calciner_sulfation(self, state, inlet_flow, gas_in):

        T = np.asarray(state.Ts_calciner, dtype=float)
        N = len(T)

        captured_cells = np.zeros(N)
        Q_cells = np.zeros(N)

        if inlet_flow is not None and gas_in is not None:

            sul = self.sulfation
            calc = self.calcination
            belite = self.belite

            CaCO3_in = float(inlet_flow.get("CaCO3", 0.0))
            CaCO3_out = np.asarray(state.m_dot_CaCO3_out_cells, dtype=float)
            CO2_cum = np.cumsum(
                np.asarray(state.m_dot_CaCO3_reacted_cells, dtype=float)
                * calc.CO2_ratio
            )
            H2O_cum = np.cumsum(
                np.asarray(state.m_dot_H2O_generated_cells, dtype=float)
            )
            belite_cum = np.cumsum(
                np.asarray(state.Calciner_belite_SiO2_reacted_cells, dtype=float)
            )

            done = 0.0

            for i in range(N):

                gas = dict(gas_in)
                gas["CO2"] = gas.get("CO2", 0.0) + float(CO2_cum[i])
                gas["H2O"] = gas.get("H2O", 0.0) + float(H2O_cum[i])
                gas["SO2"] = gas.get("SO2", 0.0) - done
                gas["O2"] = gas.get("O2", 0.0) - done * sul.O2_ratio

                calcined = max(CaCO3_in - min(float(CaCO3_out[i]), CaCO3_in), 0.0)
                CaO = (
                    float(inlet_flow.get("CaO", 0.0))
                    + calcined * calc.CaO_ratio
                    - float(belite_cum[i]) * belite.CaO_required
                    - done * sul.CaO_ratio
                )

                m = sul.captured(gas, float(T[i]), CaO)

                captured_cells[i] = m
                Q_cells[i] = sul.heat(m, float(T[i]))

                done += m

        state.Calciner_SO2_captured_cells = captured_cells
        state.Calciner_SO2_captured = float(np.sum(captured_cells))
        state.Calciner_sulfation_Q_cells = Q_cells
        state.Calciner_sulfation_Q_sink = float(np.sum(Q_cells))

        return state

    def calciner_sulfation_flow_profile(self, state, solids):
        """Write the capture into the calciner's species flows (after
        belite's profile): cell i carries the CaSO4 cells 0..i formed.
        The bed GAINS the SO2 and O2: CaO + (SO2 + O2/2) = CaSO4."""

        sul = self.sulfation

        cumulative = np.cumsum(
            np.asarray(state.Calciner_SO2_captured_cells, dtype=float)
        )

        for i, done in enumerate(cumulative):
            flow = get_cell_solid_flow(solids, i)
            flow["CaO"] -= done * sul.CaO_ratio
            flow["CaSO4"] += done * sul.CaSO4_ratio
            set_cell_solid_flow(solids, i, flow)

    # ------------------------------------------------------
    # BELITE IN THE CALCINER (steady, species flows [kg/s])
    #
    # CEMCAP D3.2 Fig. 3.4 (the VDZ reference kiln) has ~30 % of
    # the silica already combined at the kiln inlet, i.e. formed
    # in the calciner and C5. Alonso et al. 2019's Jander law
    # (chemistry/belite.py) was fitted at 815-920 C, which is the
    # calciner's own temperature, so here it is used INSIDE its
    # measured range.
    #
    # Each cell sees the CaO calcination has released up to its
    # outlet (operator split: calcination first, then belite over
    # the same tau = dz/u_s at the cell's Ts). The Jander
    # conversion counts calcium in every form, so the split only
    # matters through the CaO cap.
    #
    # Excluded, and why: C5's own residence (a few seconds at the
    # riser outlet temperature, not modelled as a reactor here);
    # C3A and C4AF, which the twin starts at 973 K but whose
    # anchors are kiln residence times; the held-up inventory
    # (state.materials), which no zone reads for the kiln inlet
    # any more -- the transition takes material_flows.
    #
    # The heat is EXOTHERMIC (negative sink) and enters the solid
    # row's source only, not its diagonal: a negative dQ/dTs would
    # remove the diagonal dominance the slope exists to add
    # (thermal_solver). The transition treats its belite the same
    # way (calcination slope only).
    # ------------------------------------------------------
    def react_calciner_belite(self, state, dz, u_s, inlet_flow):

        T = np.asarray(state.Ts_calciner, dtype=float)
        N = len(T)

        reacted_cells = np.zeros(N)
        Q_cells = np.zeros(N)

        if inlet_flow is not None:

            belite = self.belite
            calc = self.calcination
            tau = float(dz) / float(u_s)

            CaCO3_in = float(inlet_flow.get("CaCO3", 0.0))
            CaCO3_out = np.asarray(state.m_dot_CaCO3_out_cells, dtype=float)

            cumulative = 0.0

            for i in range(N):

                flow = dict(inlet_flow)
                calcined = max(CaCO3_in - min(float(CaCO3_out[i]), CaCO3_in), 0.0)
                flow["CaCO3"] = CaCO3_in - calcined
                flow["CaO"] = (
                    float(inlet_flow.get("CaO", 0.0))
                    + calcined * calc.CaO_ratio
                    - cumulative * belite.CaO_required
                )
                flow["SiO2"] = float(inlet_flow.get("SiO2", 0.0)) - cumulative
                flow["C2S"] = (
                    float(inlet_flow.get("C2S", 0.0))
                    + cumulative * belite.C2S_produced
                )

                k = float(belite.reaction_rate(float(T[i])))

                reacted = belite.jander_reacted(flow, k, tau)

                reacted_cells[i] = reacted
                Q_cells[i] = float(belite.heat_sink(reacted, float(T[i])))

                cumulative += reacted

        state.Calciner_belite_SiO2_reacted_cells = reacted_cells
        state.Calciner_belite_Q_cells = Q_cells
        state.Calciner_belite_Q_sink = float(np.sum(Q_cells))

        return state

    def calciner_belite_flow_profile(self, state, solids):
        """Write the belite march into the calciner's species flows
        (after calcination's and dehydroxylation's profiles): cell i
        carries everything cells 0..i formed. Solid mass is
        conserved, since CaO_required + 1 = C2S_produced."""

        cumulative = np.cumsum(
            np.asarray(state.Calciner_belite_SiO2_reacted_cells, dtype=float)
        )

        for i, done in enumerate(cumulative):
            flow = get_cell_solid_flow(solids, i)
            flow["SiO2"] -= done
            flow["CaO"] -= done * self.belite.CaO_required
            flow["C2S"] += done * self.belite.C2S_produced
            set_cell_solid_flow(solids, i, flow)



        # ======================================================
        # BURNING CHEMISTRY
        # ======================================================

    # ------------------------------------------------------
    # Steady-state clinkering on species mass FLOWS [kg/s].
    #
    # The solid stream entering the kiln is the flow leaving
    # the last transition cell (state.material_flows). It is
    # marched cell by cell (solid direction 0 -> N-1); in each
    # cell every reaction integrates its first-order kinetics
    # exactly over the cell residence time tau = dz / u_s at
    # the cell solid temperature, so reacted amounts are kg/s
    # and heats W -- independent of state.dt, and converging
    # with N instead of scaling as 1/N like the held-up
    # inventory form did.
    #
    # The four reactions compete for CaO and belite feeds
    # alite, so within a cell they are coupled. They are
    # applied as a symmetric (Strang) sequence,
    #
    #   belite, alite, C3A (h/2) -> C4AF (h)
    #   -> C3A, alite, belite (h/2)
    #
    # over M sub-steps h = tau / M. Strang splitting is only
    # accurate while k*h is small: in the hottest cells the
    # reactions saturate (k*tau ~ 3-7 at N=20), and a single
    # step per cell then shares CaO by sequence order rather
    # than by kinetics. Measured on a frozen N=40 profile,
    # that made the clinkering heat oscillate with the mesh
    # (2.06 / 2.51 / 2.33 / 2.36 MW at N = 10/20/40/80).
    # M is therefore chosen per cell so that k_max*h <=
    # _MAX_RATE_SUBSTEP; at 0.02 the splitting error is below
    # the spatial error at every N tested, which then
    # converges at order ~2.3-2.6 (reference N=320). Rates
    # depend only on the cell temperature, so they are
    # evaluated once per cell.
    #
    # dz [m] and u_s [m/s] are the Burning zone's own cell
    # length and solid axial velocity.
    # ------------------------------------------------------
    # ======================================================
    # BURNING-ZONE REACTIONS OVER ONE STRETCH OF TIME
    #
    # Shared by the steady flow march (apply_burning, one cell's
    # residence time tau at a time) and the dynamic parcel train
    # (chemistry/parcels.py, a parcel's time in a cell within one
    # step). Both apply it to species amounts: a flow [kg/s] or a
    # parcel [kg]. Every reaction here scales linearly with the
    # amount: calcination, alite, C3A and C4AF are first order in
    # an amount (or the min of amounts), and belite's Jander law
    # reads its conversion off composition RATIOS, so its reacted
    # amount scales too. The two uses are the same operation.
    # ======================================================
    def burning_rates(self, T):
        """Rate [1/s] of each clinkering reaction at T, and of
        calcination."""

        rate = {
            model: float(model.reaction_rate(T))
            for model in (
                self.belite,
                self.alite,
                self.c3a,
                self.c4af,
            )
        }

        return rate, float(self.calcination.reaction_rate(T))

    # Below this share of the cell's solid, a reaction's
    # limiting-reactant pool is treated as spent for the substep
    # count only; it still reacts, exactly, in the sequence.
    _LIVE_FRACTION = 1e-6

    def _live_clinkering(self, flow):
        """The clinkering reactions with reactant left, counting
        what the cell can still MAKE: CaO from residual CaCO3, and
        alite's C2S from belite's SiO2."""

        total = sum(flow.values())

        CaO_pool = flow["CaO"] + flow["CaCO3"] * (56.08 / 100.09)

        capacity = {
            self.belite: min(
                flow["SiO2"],
                CaO_pool / self.belite.CaO_required,
            ),
            self.alite: min(
                flow["C2S"] + flow["SiO2"] * self.belite.C2S_produced,
                CaO_pool / self.alite.CaO_required,
            ),
            self.c3a: min(
                flow["Al2O3"],
                CaO_pool / self.c3a.CaO_required,
            ),
            self.c4af: min(
                flow["Al2O3"],
                CaO_pool / self.c4af.CaO_required,
                flow["Fe2O3"] / self.c4af.Fe2O3_required,
            ),
        }

        return [
            model
            for model, amount in capacity.items()
            if amount > self._LIVE_FRACTION * total
        ]

    def react_burning(
        self,
        flow,
        T,
        length,
        rate,
        rate_calcination,
        heat,
    ):
        """Advance `flow` (mutated) by `length` [s] at T.

        Adds each clinkering heat to heat[model] and returns
        (total heat, calcination heat, CO2 released), in the
        units of `flow` times seconds over seconds -- W and kg/s
        for a flow, J and kg for a parcel."""

        half_sequence = (
            self.belite,
            self.alite,
            self.c3a,
        )

        # Substep count is set by the CLINKERING rates only.
        #
        # _MAX_RATE_SUBSTEP bounds the STRANG SPLITTING error,
        # and that error is a property of the four reactions
        # that compete for one CaO pool -- splitting them means
        # each is advanced while the others are frozen, which
        # is only accurate while k*h is small.
        #
        # Calcination is not in that sequence (see apply_burning)
        # and is not split against anything: it is a first-order
        # decay of CaCO3 integrated EXACTLY by
        # ReactionBase.reacted_mass as available*(1-exp(-k*h)),
        # which is unconditionally accurate for any h. Including
        # its rate here therefore bought no accuracy and instead
        # made the substep count scale with a reaction that does
        # not need substepping at all.
        #
        # That was harmless only while the calcination rate was
        # orders of magnitude below the clinkering rates. At the
        # literature rate the kiln reaches k ~ 76-300 1/s, and
        # with tau ~ 190 s per cell the old criterion demanded
        # ~1e5-1e6 substeps per cell, so a single plant sweep
        # never completed.
        #
        # Only reactions that still HAVE something to react count
        # (_live_clinkering). The split error is the coupling of
        # reacting amounts; a reaction whose reactants are gone
        # contributes none, however fast its k. Counting C3A and
        # C4AF at full rate after their Al2O3 was spent cost ~1e6
        # substeps per cell on a hot bed and minutes per sweep.
        live = self._live_clinkering(flow)

        # Belite follows a diffusion (Jander) law, not first order:
        # its coefficient k is not a decay rate, and at kiln
        # temperatures it is orders of magnitude above what the
        # silica actually does in a substep. What bounds the split
        # error is the share of reactant taken per substep, so
        # belite enters the count through its first-order
        # equivalent over this length (BeliteModel.substep_rate).
        def split_rate(model):
            if model is self.belite:
                return self.belite.substep_rate(
                    flow, rate[model], length
                )
            return rate[model]

        n_sub = max(
            1,
            math.ceil(
                max((split_rate(model) for model in live), default=0.0)
                * length
                / self._MAX_RATE_SUBSTEP
            ),
        )

        h = length / n_sub

        Q_total = 0.0

        Q_calcination = 0.0

        dm_CO2_total = 0.0

        def calcine(length):
            nonlocal Q_total, Q_calcination, dm_CO2_total

            q_calc, dm_CO2 = self.calcination.react_flow(
                flow,
                T,
                length,
                rate_calcination,
            )

            Q_calcination += q_calc
            dm_CO2_total += dm_CO2
            Q_total += q_calc

        for _ in range(n_sub):

            # Calcination in two halves around the clinkering
            # sequence, so the whole substep is a symmetric (Strang)
            # split. It competes with nothing for CaCO3, but it FEEDS
            # the CaO pool the four below draw on, and through the
            # burning zone belite is CaO-limited (CaO/required
            # 3.4-7.9 kg/s against 9.8-11.6 of SiO2). Released whole
            # at the start of each substep, as it was, it handed them
            # a substep's CaO early: a first-order split error that
            # put the clinker 3.3 % high in C3S and 2.2 % in C2S
            # against the converged ODE (substep -> 0). Halved, the
            # error is second order: 5e-4 in C3S at the same substep
            # count. Its total over the substep is unchanged --
            # exp(-k h/2)^2 = exp(-k h).
            calcine(0.5 * h)

            for model in half_sequence:
                q = model.react_flow(flow, T, 0.5 * h, rate[model])
                heat[model] += q
                Q_total += q

            q = self.c4af.react_flow(flow, T, h, rate[self.c4af])
            heat[self.c4af] += q
            Q_total += q

            for model in reversed(half_sequence):
                q = model.react_flow(flow, T, 0.5 * h, rate[model])
                heat[model] += q
                Q_total += q

            calcine(0.5 * h)

        return Q_total, Q_calcination, dm_CO2_total

    # ======================================================
    # BURNING ZONE, DYNAMIC STEP (chemistry/parcels.py)
    #
    # apply_burning's outputs from the burning zone's parcel
    # train: the parcels inside at the start of the step, plus
    # what left the transition during it, stepped at the bed
    # temperatures in state.Ts_burning. Re-steps the same
    # start-of-step train on every call, so it stands in for the
    # steady march at each Picard iterate. The step is left on
    # state for the zone's rows and for Twin.advance to commit.
    # ======================================================
    def apply_burning_train(self, state, dz, u_s):

        dt = float(state.transient_dt)

        step = parcels.advance_train(
            state.kiln_train_burning,
            state.kiln_step_transition.leaving,
            np.asarray(state.Ts_burning, dtype=float),
            float(u_s) / float(dz),
            dt,
            lambda T: parcels.BurningReactor(self, T),
        )

        state.kiln_step_burning = step

        for i, face in enumerate(step.face_species[1:]):
            set_cell_solid_flow(
                state.material_flows["burning"].solids,
                i,
                face,
            )

        heat = step.clinkering_heat

        state.Belite_Q_sink = heat.get(self.belite, 0.0)
        state.Alite_Q_sink = heat.get(self.alite, 0.0)
        state.C3A_Q_sink = heat.get(self.c3a, 0.0)
        state.C4AF_Q_sink = heat.get(self.c4af, 0.0)

        state.Calcination_Q_burning = float(
            np.sum(step.Q_calcination_cells)
        )
        state.Calcination_Q_burning_cells = step.Q_calcination_cells
        state.Calcination_Q_burning_slope_cells = (
            step.Q_calcination_slope_cells
        )

        state.m_dot_CO2_generated_burning_cells = step.dm_CO2_cells
        state.m_dot_CO2_generated_burning = float(
            np.sum(step.dm_CO2_cells)
        )

        state.Burning_Q_sink_cells = step.Q_cells

        state.Burning_Q_sink = (
            state.Belite_Q_sink
            + state.Alite_Q_sink
            + state.C3A_Q_sink
            + state.C4AF_Q_sink
            + state.Calcination_Q_burning
        )

        return state

    def apply_burning(self, state, dz, u_s):

        dz = float(dz)
        u_s = float(u_s)

        if not (np.isfinite(dz) and dz > 0.0):
            raise ValueError("Burning dz must be > 0.")

        if not (np.isfinite(u_s) and u_s > 0.0):
            raise ValueError("Burning solid velocity u_s must be > 0.")

        tau = dz / u_s

        Ts = np.asarray(state.Ts_burning, dtype=float)

        N = Ts.size

        flows = state.material_flows

        N_transition = flows["transition"].solids.CaCO3.size

        flow = get_cell_solid_flow(
            flows["transition"].solids,
            N_transition - 1,
        )

        heat = {
            self.belite: 0.0,
            self.alite: 0.0,
            self.c3a: 0.0,
            self.c4af: 0.0,
        }

        Q_cells = np.zeros(N)

        # Residual calcination in the kiln. The meal arrives still
        # carbonated, and until now nothing here consumed it: CaCO3
        # crossed the burning zone with in == out and left as
        # "clinker". It is not counted in the substep criterion --
        # its decay is integrated exactly for any length -- but it
        # is split symmetrically around the clinkering sequence,
        # because it feeds their CaO pool (react_burning).
        #
        # Its CO2 leaves the solid stream, so it is accumulated
        # separately and handed to the zone as a per-cell mass
        # release, the same quantity the transition and calciner
        # already publish.
        dm_CO2_cells = np.zeros(N)

        Q_calcination_cells = np.zeros(N)

        # dQ/dTs of the calcination term, for the source-term
        # linearisation in
        # physics.variable_flow_rows.apply_solid_energy_balance.
        #
        # ONLY calcination. Patankar's rule applies to any subset
        # of a source; a term left un-linearised simply stays in b
        # as it was. Calcination is the stiff one -- k crosses
        # orders of magnitude within a cell's temperature span --
        # while the four clinkering reactions are the ones the
        # Strang split exists for, and an exact slope through that
        # split is a different and much larger problem.
        #
        # The substepping does not complicate it. Calcination is a
        # first-order decay run at full step length once per
        # substep, so n_sub steps of available*(1-exp(-k h)) leave
        # exactly CaCO3_in*exp(-k*tau): the cell total is
        # CaCO3_in*(1-exp(-k tau))*deltaH however many substeps the
        # clinkering rates demanded. Nor do the other four
        # interfere -- they consume CaO, never CaCO3.
        Q_calcination_slope_cells = np.zeros(N)

        for i in range(N):

            T_i = float(Ts[i])

            # The CaCO3 entering this cell, read before the
            # substep loop consumes it.
            CaCO3_in_cell = float(flow["CaCO3"])

            rate, rate_calcination = self.burning_rates(T_i)

            (
                Q_cell,
                Q_calcination_cell,
                dm_CO2_cell,
            ) = self.react_burning(
                flow,
                T_i,
                tau,
                rate,
                rate_calcination,
                heat,
            )

            Q_cells[i] = Q_cell

            Q_calcination_cells[i] = Q_calcination_cell

            Q_calcination_slope_cells[i] = (
                self.calcination.reaction_heat_slope(
                    CaCO3_in_cell,
                    T_i,
                    tau,
                )
            )

            dm_CO2_cells[i] = dm_CO2_cell

            set_cell_solid_flow(
                flows["burning"].solids,
                i,
                flow,
            )

        state.Belite_Q_sink = heat[self.belite]
        state.Alite_Q_sink = heat[self.alite]
        state.C3A_Q_sink = heat[self.c3a]
        state.C4AF_Q_sink = heat[self.c4af]

        # Kept separate from the four clinkering terms because it
        # is the one that also moves mass, and the burning zone
        # needs the CO2 profile, not just the heat.
        state.Calcination_Q_burning = float(
            np.sum(Q_calcination_cells)
        )

        state.Calcination_Q_burning_cells = Q_calcination_cells

        state.Calcination_Q_burning_slope_cells = (
            Q_calcination_slope_cells
        )

        state.m_dot_CO2_generated_burning_cells = dm_CO2_cells

        state.m_dot_CO2_generated_burning = float(
            np.sum(dm_CO2_cells)
        )

        state.Burning_Q_sink_cells = Q_cells

        # Must include calcination, because Q_cells does: the two
        # are the same quantity at different resolutions and the
        # zone balance reads the scalar while the solid row reads
        # the array. Summing only the four clinkering terms here
        # would have left the balance short by the calcination
        # heat with nothing to flag it.
        state.Burning_Q_sink = (
            state.Belite_Q_sink
            + state.Alite_Q_sink
            + state.C3A_Q_sink
            + state.C4AF_Q_sink
            + state.Calcination_Q_burning
        )

        return state