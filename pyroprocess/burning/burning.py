import math

import numpy as np

from physics.gas_thermo import GasMixture

from physics.physics import FUEL_ANALYSIS
from physics.physics import h_gas
from physics.physics import h_solid
from physics.physics import kiln_geometry
from physics.physics import wall_geometry
from physics.closure_config import closure_settings
from physics.shell import wall_stack
from physics.flame import rosin_rammler_classes

from chemistry.fuel import fuel_fineness
from chemistry.reactions import ChemistryModel

from . import burner
from . import gas_phase
from . import solid_phase
from . import heat_transfer


def load_cfg(path):
    # the config with the plant's geometry put in (one source)
    from geometry import plant_geometry

    return plant_geometry.load_config(path)


class Burning:
    def __init__(self, N=5, L=60.0, chemistry=None, cfg=None):
        # Falls back to reading the file so existing callers that
        # construct a zone on its own keep working, but an explicitly
        # passed cfg now WINS. It used to be ignored, which silently
        # defeated every in-memory config sweep: a relaxation sweep
        # earlier in this project returned identical results for
        # w = 0.25 and w = 0.05 for exactly this reason.
        cfg = cfg if cfg is not None else load_cfg("configs/twin_cfg.yaml")
        plant = cfg.get("plant", {})
        motion = cfg.get("motion", {})
        op = cfg.get("operational", {})

        self.zone = "burning"
        self.chemistry = chemistry or ChemistryModel()
        self.eps = 1e-9

        # ======================================================
        # GEOMETRY
        # ======================================================
        self.N = plant.get("N", N)

        # DERIVED, not configured. kiln.length is the whole rotary
        # tube and transition.length is its back end, so the
        # burning zone is the remainder and the two can never
        # disagree about how long the kiln is. Before this the
        # burning zone read its own length and the transition read
        # another, which made the tube 85 m -- L/D 20.2 at
        # D = 4.2 m, the wrong kiln type for a 60%-calciner plant.
        # See configs/twin_cfg.yaml `kiln`.
        kiln_length = float(
            cfg.get("kiln", {}).get("length", L)
        )

        transition_length = float(
            cfg.get("transition", {}).get("length", 0.0)
        )

        self.L = kiln_length - transition_length

        if self.L <= 0.0:
            raise ValueError(
                "burning zone length must be positive: "
                f"kiln.length={kiln_length} m minus "
                f"transition.length={transition_length} m "
                f"leaves {self.L} m"
            )

        self.dz = self.L / self.N

        # The rotating tube has ONE brick bore D_brick (cfg
        # kiln.diameter). The gas and the bed see the free bore inside
        # the clinker coating, a freeze front solved per cell
        # (physics/coating.py; user, 30 Nov 2026); main.Twin.run sets
        # the zone's mean free bore between sweeps (set_flow_bore).
        self.D_brick = float(cfg["kiln"]["diameter"])
        self.coating_max_t = float(cfg["kiln"]["coating_max_t"])
        # physics/coating.py: shell_target (prescribed, user 1 Dec
        # 2026) or freeze_front
        self.coating_model = str(cfg["kiln_coating"]["model"])
        self.coating_shell_T = float(cfg["kiln_coating"]["shell_temperature"])
        self.D = self.D_brick

        self.A_cross, self.V_total, self.V_cell = kiln_geometry(
            D=self.D,
            L=self.L,
            N=self.N
        )

        # ======================================================
        # ENERGY DIAGNOSTICS
        # ======================================================
        self.energy_in = 0.0
        self.energy_out = 0.0
        self.energy_residual = 0.0

        # ======================================================
        # INTERFACIAL AREAS
        #
        # Not set here any more. a_gs, a_ws and a_gw are derived
        # per solve from the bed cross-section in
        # heat_transfer.thermal_step (bed_segment_geometry on the
        # fill fraction from mass continuity), because they depend
        # on how much material is in the kiln and so cannot be
        # fixed at construction time.
        # ======================================================

        # ======================================================
        # REFRACTORY / SHELL
        #
        # Faz 6: the single (thickness, conductivity, h_ext)
        # triple is replaced by the layer stack in physics.shell.
        # refractory_thickness is the stack's total thickness; the
        # wall's thermal mass is the stack's own (shell.C_cell),
        # so the mass and the resistance cannot describe
        # different walls.
        # ======================================================
        self.wall_stack = wall_stack(cfg, self.zone)

        self.refractory_thickness = self.wall_stack.thickness

        # ======================================================
        # WALL GEOMETRY
        # ======================================================
        # wall_geometry's fourth return is the gas-wall area density
        # over the full perimeter. It is discarded: a_gw is now the
        # exposed arc only, split from a_ws by bed_segment_geometry in
        # thermal_step. A_wall_cell and V_wall below are unaffected --
        # those are refractory conduction quantities and the whole
        # perimeter is the right area for them.
        (
            self.wall_perimeter,
            self.A_wall_total,
            self.A_wall_cell,
            _a_gw_full_perimeter,
            self.V_wall
        ) = wall_geometry(
            D=self.D,
            L=self.L,
            N=self.N,
            V_cell=self.V_cell,
            refractory_thickness=self.refractory_thickness
        )

        # ======================================================
        # SHELL GEOMETRY
        #
        # The temperature-independent half of the loss closure:
        # cylindrical series conduction through the stack and the
        # outer area, per cell. Resolved once here because none of
        # it moves during a solve. The characteristic length for
        # the external film is the OUTER DIAMETER -- a rotary kiln
        # is a long horizontal cylinder in still air.
        # ======================================================
        # The bare stack, its hot face the brick bore; the coating
        # inside it is the freeze front's (ShellGeometry.with_coating).
        self.shell = self.wall_stack.geometry(
            r_inner=0.5 * self.D_brick,
            L_cell=self.dz,
            L_char=self.D_brick + 2.0 * self.wall_stack.thickness,
        )

        # ======================================================
        # PHYSICAL PROPERTIES
        # ======================================================
        self.rho_g = 0.30
        self.rho_s = 1100.0

        self.Cp_g = 1150.0
        # Solid Cp and enthalpy: physics.cp_solid / h_solid, one
        # definition for every solid stream in the plant.
        # The wall's heat capacity is the layer stack's own
        # (rho_j cp_j over each annulus, physics.shell), set below.

        # ======================================================
        # MOTION
        # ======================================================
        self.rpm_default = motion.get(
            "rpm_default",
            1.5
        )

        self.rpm_min = motion.get(
            "rpm_min",
            1.0
        )

        self.rpm_max = motion.get(
            "rpm_max",
            3.0
        )

        # Kiln inclination. Configured as a PERCENT, because that is
        # the unit a kiln is built and quoted in, and converted here
        # to the degrees physics.rotary_bed_motion's correlation
        # takes. The two are not interchangeable at the precision
        # that matters: 3 % is 1.72 deg, and the config used to say
        # `inclination_deg: 3.0`, i.e. 5.24 % -- well outside the
        # 2-4 % a cement kiln is laid on.
        self.slope_pct = float(motion.get("inclination_pct", 3.0))

        if not (0.0 < self.slope_pct < 100.0):
            raise ValueError(
                "motion.inclination_pct must be a positive percent "
                f"slope, got {self.slope_pct}"
            )

        self.slope_deg = math.degrees(
            math.atan(self.slope_pct / 100.0)
        )

        # Dynamic angle of repose of the bed [degrees]. A MATERIAL
        # property, and the only material property the transit
        # correlation reads: physics.rotary_bed_motion carries
        # sqrt(repose_deg) in Sullivan's numerator, which is what
        # the industry's shorthand constant 11.2 has folded into it.
        self.repose_deg = motion.get(
            "repose_angle_deg",
            40.0
        )

        # No fill_fraction here. It used to be read from
        # operational.kiln_load -- a capacity-utilisation figure the
        # config sets to 1.0 -- and handed to residence_time() as if it
        # were the bed cross-section fraction. The bed fill is now an
        # OUTPUT of the transit time through mass continuity, computed
        # in solid_phase.resolve_solid_motion and published as
        # state.bed_fill_fraction, so there is nothing to set here and
        # nothing left to confuse with kiln_load.

        self.u_s = 0.0
        self.u_g = 0.0

        # ======================================================
        # HEAT TRANSFER
        # ======================================================
        # Faz 5: hv_gs / hv_gw / hv_ws are gone from this zone. The
        # three coefficients are now solved per cell from the local
        # state by physics.kiln_closures.kiln_transfer_coefficients --
        # Tscheng-Watkinson for gas -> bed, Dittus-Boelter for
        # gas -> exposed wall, the Li et al. penetration model for
        # covered wall -> bed, and an explicit radiation network on
        # top of all three. ZONE_HT_CONFIG no longer carries an entry
        # for "burning"; the remaining zones still read it.
        self.closure = closure_settings(cfg)

        self.T_ref = op.get(
            "T_ref",
            298.15
        )

        # The reaction sinks (ReactionBase.effective_enthalpy) are
        # written against enthalpies on the 298.15 K datum; another
        # T_ref here would make the bed's sensible heat and the
        # reaction heat disagree.
        if self.T_ref != 298.15:
            raise ValueError(
                f"burning T_ref must be 298.15 K (the thermochemistry "
                f"datum), got {self.T_ref}"
            )

        self.T_amb = op.get(
            "T_amb",
            300.0
        )

        # ======================================================
        # SECONDARY AIR (primary/secondary split at kiln inlet)
        # ======================================================
        burning_cfg = cfg.get("burning", {})

        self.primary_air_fraction = burning_cfg.get(
            "primary_air_fraction",
            0.10
        )

        if not (0.0 <= self.primary_air_fraction <= 1.0):
            raise ValueError(
                "burning.primary_air_fraction must be in [0, 1], "
                f"got {self.primary_air_fraction}"
            )

        # Kiln-air share leaking in at ambient T through the kiln
        # outlet seal (configs/twin_cfg.yaml, sourced there). It
        # displaces secondary air: secondary = kiln air - primary
        # - seal (main._update_steady_state_mass_flow).
        self.kiln_seal_air_fraction = float(burning_cfg.get(
            "kiln_seal_air_fraction",
            0.0,
        ))

        if not (
            0.0 <= self.kiln_seal_air_fraction
            < 1.0 - self.primary_air_fraction
        ):
            raise ValueError(
                "burning.kiln_seal_air_fraction must be in "
                "[0, 1 - primary_air_fraction), got "
                f"{self.kiln_seal_air_fraction}"
            )

        # The burner flame (physics/flame.py; configs/twin_cfg.yaml
        # burning.flame, sourced there): the burner's momentum per MW
        # is geometry (cfg kiln), the fuel's fineness is the fuel
        # analysis's (chemistry/fuel.py, `physical`).
        self.flame_cfg = dict(burning_cfg["flame"])
        self.burner_momentum_per_MW = float(cfg["kiln"]["burner_momentum_per_MW"])
        rr = fuel_fineness(FUEL_ANALYSIS)
        self.fuel_d_classes, self.fuel_w_classes = rosin_rammler_classes(
            float(rr["d_mean"]), float(rr["n"]), float(rr["d_min"]),
            float(rr["d_max"]), int(self.flame_cfg["size_classes"]),
        )

        # Under-relaxation on the kiln's own calcination CO2.
        # Numerical only: at the fixed point the blend is the
        # identity, so this cannot change the converged answer.
        # See the comment at its use in apply().
        self.calcination_relaxation = burning_cfg.get(
            "calcination_relaxation",
            0.45,
        )

        if not (0.0 < self.calcination_relaxation <= 1.0):
            raise ValueError(
                "burning.calcination_relaxation must be in (0, 1], "
                f"got {self.calcination_relaxation}"
            )

        # ======================================================
        # FUEL SPLIT (kiln burner vs precalciner)
        #
        # Lives on Burning because this is the zone that spends
        # it, but it partitions a plant-level input, so the
        # precalciner reads the complement from the same key.
        # ======================================================
        fuel_cfg = cfg.get("fuel", {})

        self.kiln_fuel_fraction = fuel_cfg.get(
            "kiln_fraction",
            0.40,
        )

        if not (0.0 < self.kiln_fuel_fraction <= 1.0):
            raise ValueError(
                "fuel.kiln_fraction must be in (0, 1], "
                f"got {self.kiln_fuel_fraction}"
            )

        # The kiln flame's O2 [vol %, wet]; it sizes the kiln air
        # (main._update_steady_state_mass_flow). None keeps the old
        # rule, the kiln getting kiln_fraction of the plant air.
        self.kiln_O2_wet = fuel_cfg.get("kiln_O2_wet")

        # ======================================================
        # BUFFERS & CACHE
        # ======================================================
        self._dTg_dz = np.zeros(self.N)
        self._dTs_dz = np.zeros(self.N)

        self._rho_g_Vcell_Cp_g = (
            self.rho_g
            * self.V_cell
            * self.Cp_g
        )

        # [J/K] per cell: brick + steel, each with its own rho cp
        # over its own annulus -- the same wall the shell resistance
        # is built from; the coating's is added per cell in the solve.
        self._rho_wall_Vwall_cell_Cp = self.shell.C_cell
        if self._rho_wall_Vwall_cell_Cp is None:
            raise ValueError(
                f"wall_stack.{self.zone}: every layer needs rho and "
                "cp -- the kiln's wall mass is the stack's own"
            )


    def set_flow_bore(self, D):
        """The gas and the bed's free bore [m] inside the coating (the
        zone's mean, main.Twin.run): the cross-section, the volumes and
        the gas hold-up follow it; the wall (self.shell) does not. The
        Sullivan transit and the bed's arcs read self.D per solve."""

        # round-off of the mean bore of a bare wall stays the brick's
        if abs(D - self.D_brick) <= 1e-12 * self.D_brick:
            D = self.D_brick
        if not 0.0 < D <= self.D_brick:
            raise ValueError(
                f"burning: flow bore must be in (0, {self.D_brick}] m, got {D}"
            )
        self.D = float(D)
        self.A_cross, self.V_total, self.V_cell = kiln_geometry(
            D=self.D, L=self.L, N=self.N
        )
        self._rho_g_Vcell_Cp_g = self.rho_g * self.V_cell * self.Cp_g

    # ======================================================
    # THERMAL STEP
    #
    # Delegates to heat_transfer.thermal_step(). Kept as a
    # bound method (rather than deleted) so the public
    # interface Burning.thermal_step(...) is unchanged,
    # matching the pattern used by the other zone classes
    # (cooler.py, transition.py, preheater.py, precalciner).
    # ======================================================
    def thermal_step(self, Tg, Ts, Tw, state, inputs, u_g, u_s):

        return heat_transfer.thermal_step(
            self,
            Tg,
            Ts,
            Tw,
            state,
            inputs,
            u_g,
            u_s,
        )


    # ======================================================
    # STATE UPDATE
    # ======================================================

    def apply(self, state, inputs):

        # ======================================================
        # STATE INTEGRITY CHECK
        # ======================================================
        if not isinstance(state.Tg_burning, np.ndarray):
            raise TypeError("Tg_burning must be np.ndarray")

        if state.Tg_burning.shape != (self.N,):
            raise ValueError(
                f"Burning shape corrupted: {state.Tg_burning.shape}"
            )

        # ======================================================
        # SOLID MOTION & MASS FLOW
        # ======================================================
        u_s = solid_phase.resolve_solid_motion(self, state, inputs)

        # ======================================================
        # GAS MASS FLOW & VELOCITY
        # ======================================================
        u_g = burner.resolve_gas_flow(self, state, inputs)

        # ======================================================
        # GAS INLET HANDOFF
        # ======================================================
        gas_phase.resolve_gas_inlet(self, state)

        # ======================================================
        # SOLID INLET HANDOFF
        # ======================================================
        solid_phase.resolve_solid_inlet(self, state)

        # ======================================================
        # BURNING CHEMISTRY
        # ======================================================

        # Steady-state flow form: reacts the solid stream
        # handed over by Transition over this zone's own cell
        # residence time dz / u_s.
        def _previous(name, N):
            """Last sweep's per-cell array, or zeros on the first."""

            prev = getattr(state, name, None)

            if prev is None:
                return np.zeros(N)

            prev = np.asarray(prev, dtype=float)

            if prev.size != N:
                return np.zeros(N)

            return prev

        N_cells = len(state.Ts_burning)

        dm_previous = _previous(
            "m_dot_CO2_generated_burning_cells",
            N_cells,
        )

        Q_calc_previous = _previous(
            "Calcination_Q_burning_cells",
            N_cells,
        )

        # The whole reaction heat of the previous apply, already
        # relaxed: the clinkering part is relaxed with the same
        # weight as calcination's (see below).
        Q_total_previous = _previous(
            "Burning_Q_sink_cells",
            N_cells,
        )

        # Dynamic step: the zone's parcel train (chemistry/parcels.py)
        # instead of the steady march, with the same outputs.
        if heat_transfer.kiln_dynamic(state):
            state = self.chemistry.apply_burning_train(
                state,
                self.dz,
                u_s,
            )
        else:
            state = self.chemistry.apply_burning(
                state,
                self.dz,
                u_s,
            )

        # ======================================================
        # UNDER-RELAXED CALCINATION, PER CELL
        #
        # PATH ONLY -- this cannot move the answer. At the fixed
        # point the new arrays equal the previous ones and the
        # blend is the identity, so the converged solution is
        # exactly the un-relaxed one. It changes only how the
        # iteration gets there.
        #
        # Two separate instabilities made it necessary, and the
        # second is why the blend is ELEMENTWISE rather than a
        # single factor on the totals:
        #
        #   1. MAGNITUDE. The term goes from zero to its full
        #      value in one sweep. The kiln really does finish
        #      the calcination, but on the first sweeps the
        #      upstream zones have not calcined yet, so all of
        #      the meal's CaCO3 arrives here and decomposes at
        #      once. Clinker collapsed to 14.3 kg/s against the
        #      15.2 kg/s floor the cooler air split imposes, and
        #      the run died on an iterate nowhere near the
        #      solution. The fixed point is comfortably feasible
        #      (clinker 16.9, vent 3.8 kg/s).
        #
        #   2. SHAPE. Damping only the totals left a period-2
        #      cycle in which the total sink barely moved (5.498
        #      vs 5.455 kg/s CO2) while its AXIAL PLACEMENT
        #      flipped between two profiles each sweep. Scaling a
        #      profile by one number preserves its shape, so that
        #      oscillation survived untouched. Calcination is
        #      very sharp in temperature -- it runs to completion
        #      wherever the bed is hot enough -- so the cell it
        #      lands in is what oscillates, and the blend has to
        #      act cell by cell to damp it.
        #
        # Mass and heat are relaxed with the SAME weights,
        # because they are the same reaction: damping one and not
        # the other is what produced instability 2's predecessor,
        # a period-3 cycle between 917 K and 1662 K with the mass
        # residual already at 1e-14.
        #
        # The four CLINKERING heats carry the same weight too, for
        # the same reason one step removed: belite is CaO-limited
        # here, so it burns the CaO calcination releases in the
        # same cell, and its exotherm moves with the calcination
        # front. Relaxing the endotherm while the exotherm jumped
        # to the new front put the two in different cell mixes
        # every sweep. Measured 15 Oct 2026, once the clay water
        # left in the preheater and 2.9 kg/s of CO2 reached this
        # zone: an exact period-2 cycle, bed cell 7 at 1352 <->
        # 1330 K, for 250 sweeps. With the whole reaction heat
        # relaxed it converges in 115 sweeps, and w = 0.45 and
        # 0.6 land on the same fixed point to 1e-10.
        # ======================================================

        w = self.calcination_relaxation

        dm_new = np.asarray(
            state.m_dot_CO2_generated_burning_cells,
            dtype=float,
        )

        Q_calc_new = np.asarray(
            state.Calcination_Q_burning_cells,
            dtype=float,
        )

        dm_relaxed = w * dm_new + (1.0 - w) * dm_previous

        Q_calc_relaxed = (
            w * Q_calc_new
            + (1.0 - w) * Q_calc_previous
        )

        # The whole per-cell reaction heat, calcination and the
        # four clinkering reactions alike, at the same weight.
        Q_total_new = np.asarray(
            state.Burning_Q_sink_cells,
            dtype=float,
        )

        state.Burning_Q_sink_cells = (
            w * Q_total_new
            + (1.0 - w) * Q_total_previous
        )

        state.Burning_Q_sink = float(
            np.sum(state.Burning_Q_sink_cells)
        )

        state.Calcination_Q_burning_cells = Q_calc_relaxed
        state.Calcination_Q_burning = float(np.sum(Q_calc_relaxed))

        # The slope has to carry the SAME weight as the heat it is
        # the slope of. The blend is
        #
        #   Q_blend = w Q_new(Ts) + (1 - w) Q_prev
        #
        # and Q_prev is last sweep's array, a constant here, so
        # d(Q_blend)/dTs = w dQ_new/dTs. Scaling by anything else
        # would hand the solid row a slope that does not belong to
        # the sink in b, and the pair would stop reconstructing
        # Q_blend at Ts == Ts*.
        #
        # Scaled through a LOCAL and assigned once, not multiplied
        # in place on the state attribute: in place, a second
        # apply() without a fresh chemistry pass would scale the
        # same array by w twice.
        Q_calc_slope_new = np.asarray(
            state.Calcination_Q_burning_slope_cells,
            dtype=float,
        )

        state.Calcination_Q_burning_slope_cells = (
            w * Q_calc_slope_new
        )

        state.m_dot_CO2_generated_burning_cells = dm_relaxed
        state.m_dot_CO2_generated_burning = float(np.sum(dm_relaxed))

        # ======================================================
        # STEADY-STATE THERMAL SOLUTION
        # ======================================================

        (
            Tg_new,
            Ts_new,
            Tw_new,
            Q_petcoke,
            Q_burning,
            _,
            _,
            total_energy_balance,
            Q_wall_loss,
        ) = self.thermal_step(
            state.Tg_burning,
            state.Ts_burning,
            state.Tw_burning,
            state,
            inputs,
            u_g,
            u_s,
        )

        # ======================================================
        # UPDATE TEMPERATURE STATES
        # ======================================================

        state.Tg_burning = Tg_new
        state.Ts_burning = Ts_new
        state.Tw_burning = Tw_new



        # ======================================================
        # ENTHALPY STATES
        # ======================================================
        # Per-cell flow: the meal finishes calcining here, so the
        # bed loses CO2 and the gas gains it along the zone and a
        # single scalar would be the true flow in at most one
        # cell. thermal_step publishes the profiles it solved on.
        state.Hg_burning = state.m_dot_g_burning_cells * np.array(
            [
                GasMixture(s).h(float(T), self.T_ref)
                for s, T in zip(
                    state.Burning_gas_species_cells,
                    state.Tg_burning,
                )
            ]
        )

        state.Hs_burning = (
            state.m_dot_s_burning_cells
            * h_solid(state.Ts_burning, self.T_ref)
        )

        # ======================================================
        # FUEL HEAT RELEASE STATES
        # ======================================================
        state.Q_petcoke = Q_petcoke
        state.Q_burning = Q_burning

        # ======================================================
        # WALL LOSS
        # ======================================================
        state.Wall_loss_burning = float(Q_wall_loss)

        # ======================================================
        # ENTHALPY OUT
        #
        # Hgas_burning_out / Hsolid_burning_out are set by
        # thermal_step, which multiplies each reconstructed
        # outlet face by the flow that face carries. Re-deriving
        # them here by extrapolating the Hg/Hs arrays would give
        # a different number, because extrapolating a product of
        # two varying profiles is not the product of their
        # extrapolations -- and it is the flux thermal_step
        # booked in its own energy balance that the cooler must
        # receive.
        # ======================================================

        # ======================================================
        # STORED ENERGY
        #
        # Rates [W], set by thermal_step: zero in the steady
        # solve, C/dt (T - T_old) summed over the zone in the
        # dynamic one. The gas is quasi-steady -- its transit is
        # seconds against a step of ~10 s -- so it stores none.
        # ======================================================
        state.Burning_gas_stored = 0.0

        state.Burning_stored_energy_change = (
            state.Burning_solid_stored
            + state.Burning_wall_stored
        )

        # ======================================================
        # STEADY-STATE ENERGY BALANCE
        # ======================================================
        state.Burning_energy_balance = total_energy_balance

        return state


    # ======================================================
    # GAS ENTHALPY TO NEXT ZONE
    #
    # Delegates to gas_phase/solid_phase. Kept as bound
    # methods (rather than deleted) so the public interface
    # is unchanged.
    # ======================================================
    def gas_enthalpy_out(self, Hg):
        return gas_phase.gas_enthalpy_out(Hg)

    # ======================================================
    # SOLID ENTHALPY TO NEXT ZONE
    # ======================================================
    def solid_enthalpy_out(self, Hs):

        return solid_phase.solid_enthalpy_out(Hs)
