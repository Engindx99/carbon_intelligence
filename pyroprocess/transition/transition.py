import numpy as np

from physics.physics import h_gas
from physics.gas_thermo import GasMixture
from physics.physics import h_solid
from physics.closure_config import closure_settings
from physics.shell import wall_stack

from chemistry.phases import copy_solid_phases
from chemistry.phases import set_cell_solid_flow
from chemistry.calcination import CalcinationModel
from chemistry.reactions import ChemistryModel
from pyroprocess.precalciner import c5_cyclone

from . import gas_phase
from . import solid_phase
from . import calcination
from . import heat_transfer


class Transition:

    def __init__(self, N=5, L=25.0, cfg=None):

        if cfg is None:
            # the config with the plant's geometry put in (one source)
            from geometry import plant_geometry

            cfg = plant_geometry.load_config("configs/twin_cfg.yaml")

        self.N = N
        self.L = L
        self.dz = L / N

        self.chemistry = CalcinationModel()

        # The clinkering reactions run here too (15 Nov 2026). With
        # the measured belite kinetics (chemistry/belite.py, Alonso
        # et al. 2019) most of the silica combines at this zone's
        # 1090-1350 K, as the VDZ reference kiln shows (CEMCAP D3.2
        # Fig. 3.4: free SiO2 gone by ~40 % of the kiln length);
        # running calcination alone here deferred all of it, and
        # its heat, to one burning-zone cell. Same march as the
        # burning zone (ChemistryModel.react_burning), sharing THIS
        # zone's calcination model so the two cannot diverge.
        self.clinker_chemistry = ChemistryModel()
        self.clinker_chemistry.calcination = self.chemistry

        # ================= ZONE =================
        self.zone = "transition"

        self.energy_in = 0.0
        self.energy_out = 0.0
        self.energy_residual = 0.0

        # ================= GEOMETRY =================
        # The same tube as the burning zone: one brick bore D_brick
        # (cfg kiln.diameter). The gas and the bed see the free bore
        # inside this zone's clinker coating, a freeze front solved per
        # cell (physics/coating.py); main.Twin.run sets the zone's mean
        # free bore between sweeps (set_flow_bore). The solid's axial
        # speed state.u_s is the burning zone's Sullivan speed (below,
        # thermal_step), not re-solved on this zone's bore (Sullivan's
        # u_s goes as D); mass is held, the holdup being m_dot / u_s,
        # and this bore sets only the fill and the bed's arcs.
        self.D_brick = float(cfg["kiln"]["diameter"])
        self.coating_max_t = float(cfg["kiln"]["coating_max_t"])
        # physics/coating.py: shell_target (prescribed, user 1 Dec
        # 2026) or freeze_front
        self.coating_model = str(cfg["kiln_coating"]["model"])
        self.coating_shell_T = float(cfg["kiln_coating"]["shell_temperature"])
        self.set_flow_bore(self.D_brick)

        # ================= INTERFACIAL AREA =================
        #
        # Faz 5 / Faz 3. The three area densities are no longer set
        # here. They came from an INLINED copy of the packed-bed
        # correlation 6(1 - eps)/d_p with the 4.2 m kiln bore
        # substituted for the particle diameter, plus a_ws = 0.6 a_gs
        # and a_gw taken as the FULL perimeter on top of it. That
        # charged the wall twice: (a_ws + a_gw) D/4 came to 1.585
        # against a physical ceiling of 1, a 58.5% over-count, and it
        # gave this 25 m zone a larger gas -> solid exchange capacity
        # (144.7 kW/K) than the 60 m kiln itself (121.0 kW/K).
        #
        # They now come per thermal_step from bed_segment_geometry,
        # which splits the perimeter exactly, so a_ws + a_gw == 4/D
        # holds by construction and the areas follow the actual bed
        # loading instead of being frozen at construction.

        # ================= REFRACTORY / SHELL =================
        #
        # Faz 6. The 0.05 m / 1.8 W/(m K) plane wall this zone
        # carried is not a rotary kiln lining -- no kiln runs on a
        # 50 mm lining, and the transition zone shares the shell
        # of the burning zone it is welded to. It is replaced by
        # a kiln stack of its own: alumina brick and the same steel
        # shell, its hot face the brick bore; the coating inside it is
        # the freeze front's (ShellGeometry.with_coating per cell).
        self.wall_stack = wall_stack(cfg, self.zone)

        self.refractory_thickness = self.wall_stack.thickness

        self.shell = self.wall_stack.geometry(
            r_inner=0.5 * self.D_brick,
            L_cell=self.dz,
            L_char=self.D_brick + 2.0 * self.wall_stack.thickness,
        )

        # ================= EXTERNAL WALL =================
        self.T_ref = 298.15
        self.T_amb = 300.0

        # ================= PROPERTIES =================
        self.rho_g = 0.30
        self.rho_s = 1100.0

        self.Cp_g = 1150.0
        # Solid Cp and enthalpy: physics.cp_solid / h_solid, one
        # definition for every solid stream in the plant.
        # The wall's heat capacity is the layer stack's own
        # (rho_j cp_j over each annulus, physics.shell).

        # ================= BED =================
        # fill_fraction used to be pinned here at 0.10 and nothing
        # solved for it. It now comes from mass continuity per
        # thermal_step, so there is nothing to set.

        # ================= FLOW =================
        self.u_g = 0.0
        self.u_s = 0.0

        # ================= MOTION =================
        # The same kiln tube as the burning zone, so the same
        # rotation. Read from the same config block rather than
        # copied, so the two cannot drift apart.
        motion = cfg.get("motion", {})

        self.rpm_default = motion.get("rpm_default", 1.5)
        # No slope here. The transition zone is the back end of the
        # same tube, so it shares the kiln's inclination -- but it
        # never used this value: it reads state.u_s, which the
        # burning zone solves once for the whole tube. Keeping a
        # second, unread copy of a geometric property is how the two
        # halves of `kiln.length` came to disagree, and the same
        # trap is not being reopened for the slope.

        # ================= HEAT TRANSFER =================
        # Faz 5: hv_gs / hv_gw / hv_ws are gone from this zone, the
        # same way they are gone from burning. ZONE_HT_CONFIG no
        # longer carries a "transition" entry.
        self.closure = closure_settings(cfg)

        # ================= NUMERICAL =================
        self.eps = 1e-9

        # ================= BUFFERS =================
        self._dTg_dz = np.zeros(N)
        self._dTs_dz = np.zeros(N)

        # ================= CACHE =================
        self._rho_g_Vcell_Cp_g = self.rho_g * self.V_cell * self.Cp_g
        # the bare stack's; the coating's is added per cell in the solve
        self._rho_wall_Vwall_cell_Cp = self.shell.C_cell
        if self._rho_wall_Vwall_cell_Cp is None:
            raise ValueError(
                f"wall_stack.{self.zone}: every layer needs rho and "
                "cp -- the kiln's wall mass is the stack's own"
            )


    # ======================================================
    # THERMAL STEP
    #
    # Delegates to heat_transfer.thermal_step(). Kept as a
    # bound method (rather than deleted) so the public
    # interface Transition.thermal_step(...) is unchanged,
    # matching the pattern used by the other zone classes
    # (burning.py, cooler.py, preheater.py, precalciner).
    # ======================================================
    def set_flow_bore(self, D):
        """The gas and the bed's free bore [m] inside the coating (the
        zone's mean, main.Twin.run): the cross-section, the volumes and
        the gas hold-up follow it; the wall (self.shell) does not."""

        # round-off of the mean bore of a bare wall stays the brick's
        if abs(D - self.D_brick) <= 1e-12 * self.D_brick:
            D = self.D_brick
        if not 0.0 < D <= self.D_brick:
            raise ValueError(
                f"transition: flow bore must be in (0, {self.D_brick}] m, got {D}"
            )
        self.D = float(D)
        self.A_cross = np.pi * self.D**2 / 4.0
        self.V_total = self.A_cross * self.L
        self.V_cell = self.V_total / self.N
        # the gas-side wall (diagnostics only)
        self.wall_perimeter = np.pi * self.D
        self.A_wall = self.wall_perimeter * self.L
        self.A_wall_cell = self.A_wall / self.N
        if hasattr(self, "_rho_g_Vcell_Cp_g"):
            self._rho_g_Vcell_Cp_g = self.rho_g * self.V_cell * self.Cp_g

    def thermal_step(self, Tg, Ts, Tw, state):

        return heat_transfer.thermal_step(
            self,
            Tg,
            Ts,
            Tw,
            state,
        )


    # ======================================================
    # STATE UPDATE
    # ======================================================
    def apply(self, state):

        # ======================================================
        # STATE INTEGRITY CHECK
        # ======================================================
        if not isinstance(state.Tg_transition, np.ndarray):
            raise TypeError("Tg_transition must be np.ndarray")

        if state.Tg_transition.shape != (self.N,):
            raise ValueError(
                f"Transition shape corrupted: {state.Tg_transition.shape}"
            )

        # ======================================================
        # FLOW VARIABLES
        # ======================================================
        state.u_g = getattr(
            state,
            "u_g",
            self.u_g,
        )

        state.u_s = getattr(
            state,
            "u_s",
            self.u_s,
        )

        state.m_dot_g_transition = getattr(
            state,
            "m_dot_g_transition",
            0.0,
        )

        state.m_dot_s_transition = getattr(
            state,
            "m_dot_s_transition",
            0.0,
        )

        # ======================================================
        # INLET ENTHALPY
        #
        # GAS:
        # Burning -> Transition
        #
        # SOLID:
        # ILC -> Transition
        # ======================================================

        state.Hgas_transition_in = (
            state.Hgas_burning_out
        )

        # C5's underflow (precalciner/c5_cyclone): the calciner's
        # outlet less the dust C5 lets up into C4.
        state.Hsolid_transition_in = (
            state.Hsolid_C5_underflow
        )

        # ======================================================
        # STEADY-STATE THERMAL STEP
        # ======================================================
        (
            Tg,
            Ts,
            Tw,
            wall_loss,
            wall_debug,
        ) = self.thermal_step(
            state.Tg_transition,
            state.Ts_transition,
            state.Tw_transition,
            state
        )

        # ======================================================
        # UPDATE TEMPERATURE STATES
        # ======================================================
        state.Tg_transition = Tg
        state.Ts_transition = Ts
        state.Tw_transition = Tw

        # ======================================================
        # TRANSITION CHEMISTRY
        # ======================================================



        # ======================================================
        # UPDATE ENTHALPY STATES
        # ======================================================

        state.Hg_transition = state.m_dot_g_transition_cells * np.array(
            [
                GasMixture(s).h(float(T), self.T_ref)
                for s, T in zip(
                    state.Transition_gas_species_cells,
                    state.Tg_transition,
                )
            ]
        )

        # Per-cell flow: the bed calcines along this zone, so a
        # single scalar would be the true flow in at most one
        # cell. thermal_step publishes the profile it solved on.
        state.Hs_transition = (
            state.m_dot_s_transition_cells
            * h_solid(state.Ts_transition, self.T_ref)
        )

        # ======================================================
        # WALL LOSS
        # ======================================================
        state.Wall_loss_transition = float(
            wall_loss
        )

        # ======================================================
        # WALL DEBUG
        # ======================================================
        if wall_debug is None:
            wall_debug = {}

        state.wall_debug_transition = {
            "q_loss_mean": wall_debug.get(
                "q_loss_mean",
                0.0,
            ),
            "q_loss_total": wall_debug.get(
                "wall_loss_total",
                0.0,
            ),
            "A_wall": wall_debug.get(
                "A_wall",
                0.0,
            ),
            "V_cell": wall_debug.get(
                "V_cell",
                0.0,
            ),
            "N": wall_debug.get(
                "N",
                0,
            ),
        }

        state.q_loss_mean_transition = (
            state.wall_debug_transition[
                "q_loss_mean"
            ]
        )

        state.A_wall_transition = (
            state.wall_debug_transition[
                "A_wall"
            ]
        )

        state.V_cell_transition = (
            state.wall_debug_transition[
                "V_cell"
            ]
        )

        state.N_transition = (
            state.wall_debug_transition[
                "N"
            ]
        )

        # ======================================================
        # ENERGY OUT
        # ======================================================
        # Hgas_transition_out / Hsolid_transition_out are set by
        # thermal_step, which multiplies each reconstructed
        # outlet face by the flow that face carries. Re-deriving
        # them here by extrapolating the Hg/Hs arrays would give
        # a different number, because extrapolating a product of
        # two varying profiles is not the product of their
        # extrapolations -- and it is the flux thermal_step
        # booked in its own energy balance that the next zone
        # must receive.

        # ======================================================
        # STEADY-STATE SOLID SPECIES FLOWS [kg/s]
        #
        # Inlet: C5's underflow of the last calciner cell. The
        # species leaving each cell come from the transition's
        # reaction march (calcination.march_transition: residual
        # calcination plus the clinkering reactions); the flow
        # leaving the last cell is what Burning receives.
        # ======================================================

        if calcination.kiln_dynamic(state):
            # Dynamic step: what crossed each cell's outlet face
            # during the step, and the CO2 each cell released.
            step = state.kiln_step_transition

            for i, face in enumerate(step.face_species[1:]):
                set_cell_solid_flow(
                    state.material_flows["transition"].solids,
                    i,
                    face,
                )

            state.material_flows["transition"].gases.CO2[:] = (
                step.dm_CO2_cells
            )
        else:
            # Steady: the species leaving each cell of the same
            # march the converged rows used (calcination plus the
            # clinkering reactions, heat_transfer publishes it).
            for i, face in enumerate(state.Transition_face_species):
                set_cell_solid_flow(
                    state.material_flows["transition"].solids,
                    i,
                    face,
                )

            state.material_flows["transition"].gases.CO2[:] = (
                state.Transition_dm_CO2_cells
            )

        # ======================================================
        # SOLID PHASE HANDOFF
        # Transition -> Burning
        # ======================================================

        copy_solid_phases(
            state.materials["transition"].solids,
            state.materials["burning"].solids,
        )

        # ======================================================
        # STORED ENERGY
        # ======================================================
        state.Transition_gas_stored = 0.0

        # Solid and wall rates are set by thermal_step (zero in
        # the steady solve); the gas is quasi-steady.
        state.Transition_stored_energy_change = (
            state.Transition_solid_stored
            + state.Transition_wall_stored
        )

        # ======================================================
        # STEADY-STATE ENERGY BALANCE
        # ======================================================
        state.Transition_energy_balance = (
            state.Hgas_transition_in
            + state.Hsolid_transition_in
            - state.Hgas_transition_out
            - state.Hsolid_transition_out
            - state.Wall_loss_transition
            - state.Transition_Q_sink
        )

        return state


    # ======================================================
    # GAS ENTHALPY TO NEXT ZONE
    # ======================================================
    def gas_enthalpy_out(self, Hg):
        return gas_phase.gas_enthalpy_out(Hg)

    # ======================================================
    # SOLID ENTHALPY TO NEXT ZONE
    # ======================================================
    def solid_enthalpy_out(self, Hs):
        return solid_phase.solid_enthalpy_out(Hs)
