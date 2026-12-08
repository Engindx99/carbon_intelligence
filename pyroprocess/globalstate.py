from dataclasses import dataclass, field, fields
import numpy as np
from typing import Dict
from chemistry.phases import SolidPhases, GasPhases
from physics.zone_material import build_zone_material
from chemistry.composition import RAW_MEAL_COMPOSITION


@dataclass
class GlobalState:

    # ======================================================
    # SIMULATION
    # ======================================================
    t: float = 0.0
    dt: float = 0.05

    # Time step of the DYNAMIC solve [s]; None is the steady
    # solve. Kept apart from `dt` above, which the legacy
    # held-inventory chemistry still reads. When set, the zones
    # add the stored-energy terms C/dt (T - T_old) of the solid
    # bed (rotary zones) and of every wall, with T_old the
    # <field>_<zone>_old arrays, the state at the start of the
    # step. See main.Twin.advance.
    transient_dt: float = None

    # ======================================================
    # DISCRETIZATION
    #
    # N: shared axial cell count for the continuous kiln
    # zones (Precalciner, Transition, Burning, Cooler).
    #
    # N_preheater: number of preheater cyclone stages. This
    # is a physical equipment count (4 real stages, C1-C4, each
    # with its own operating temperature band — see
    # pyroprocess/preheater/preheater.py; C5 is the calciner's
    # outlet cyclone), not a numerical mesh resolution, so it
    # is kept independent of N.
    # ======================================================
    N: int = 5
    N_preheater: int = 4

    # ======================================================
    # OPERATION
    # ======================================================
    Feed_temperature: float = 300.0  # K
    Feed_rate: float = 40.0 # kg/s
    Inventory_kg: float = 0.0 # kg/s
    Residence_time_target: float = 0.0 #min
    Fuel_rate_total: float = 2.0 # kg/s
    rpm: float = 0.0
    # SECONDS, and over the BURNING ZONE only -- it is what
    # physics.rotary_bed_motion returns for burning.L. The whole
    # tube's transit is kiln.length / solid_velocity. The comment
    # here said "min" while every consumer read it as seconds;
    # the correlation's minutes are now converted at the source.
    residence_time: float = 0.0 # s
    solid_velocity: float = 0.0 #m/s

    # The calciner is a vertical riser, so its meal moves with the
    # gas, not with the kiln. These three come from
    # physics.suspension_transport and are the calciner's OWN
    # transport -- nothing here follows state.rpm, which belongs
    # to the one piece of equipment that rotates.
    u_s_calciner: float = 0.0               # m/s
    residence_time_calciner: float = 0.0    # s
    solids_volume_fraction_calciner: float = 0.0   # -

    # The preheater's meal rides the gas too: each stage holds it
    # for V / Q_g (Preheater.stage_residence_time), index order.
    residence_time_preheater_cells: np.ndarray = field(
        default_factory=lambda: np.zeros(4)
    )   # s

    # Bed cross-section fraction, an OUTPUT of the transit time
    # through mass continuity (physics.rotary_bed_motion).
    # Distinct from operational.kiln_load, which is a capacity figure.
    bed_fill_fraction: float = 0.0 # -

    # ======================================================
    # FUEL ENERGY (W)
    # ======================================================
    Q_petcoke: float = 0.0
    Q_burning: float = 0.0
    
    
    # ======================================================
    # GLOBAL MASS BALANCE
    # ======================================================

    Initial_total_mass: float = 0.0

    Cumulative_feed_mass: float = 0.0
    Cumulative_clinker_mass: float = 0.0

    Total_solid_inventory: float = 0.0
    Total_gas_inventory: float = 0.0

    Global_mass_balance: float = 0.0
    Global_mass_balance_relative: float = 0.0

    feed_mass_in_step: float = 0.0
    feed_mass_in_rate: float = 0.0

    clinker_mass_out_step: float = 0.0
    clinker_mass_out_rate: float = 0.0

    # ======================================================
    # GAS / MASS FLOW STATE
    # ======================================================
    m_dot_g: float = 0.0
    m_dot_g_transition: float = 0.0
    m_dot_g_calciner: float = 0.0
    m_dot_g_preheater: float = 0.0
    rho_g: float = 1.2

    # ================= SECONDARY / TERTIARY AIR =================
    m_dot_air: float = 0.0
    m_dot_air_cooler: float = 0.0
    m_dot_primary_air: float = 0.0
    m_dot_seal_air: float = 0.0   # kiln outlet seal leak [kg/s], ambient T
    m_dot_riser_seal_air: float = 0.0   # kiln inlet seal + riser leak [kg/s], ambient T
    m_dot_secondary_air: float = 0.0
    m_dot_tertiary_air: float = 0.0
    m_dot_vent_air: float = 0.0

    Hgas_cooler_secondary: float = 0.0
    Hgas_cooler_tertiary: float = 0.0
    Hgas_cooler_vent: float = 0.0

    Hgas_burning_in: float = 0.0
    Hgas_burning_out: float = 0.0

    Hgas_transition_in: float = 0.0
    Hgas_transition_out: float = 0.0

    Hgas_calciner_in: float = 0.0
    Hgas_calciner_out: float = 0.0

    Hgas_preheater_in: float = 0.0
    Hgas_preheater_out: float = 0.0

    Hgas_cooler_in: float = 0.0
    Hgas_cooler_out: float = 0.0
    
    # ======================================================
    # SOLID ENERGY FLOW (W)
    # ======================================================

    Hsolid_burning_in: float = 0.0
    Hsolid_burning_out: float = 0.0

    Hsolid_transition_in: float = 0.0
    Hsolid_transition_out: float = 0.0

    Hsolid_calciner_in: float = 0.0
    Hsolid_calciner_out: float = 0.0

    # C5, the calciner's outlet cyclone (precalciner/c5_cyclone):
    # its underflow into the kiln and the dust it lets up into C4.
    C5_separation_efficiency: float = 1.0
    Hsolid_C5_underflow: float = 0.0
    m_dot_s_C5_underflow: float = 0.0
    Hsolid_C5_dust: float = 0.0
    m_dot_s_C5_dust: float = 0.0

    Hsolid_preheater_in: float = 0.0
    Hsolid_preheater_out: float = 0.0

    Hsolid_cooler_in: float = 0.0
    Hsolid_cooler_out: float = 0.0

    
    # ================= BURNING STORED ENERGY =================
    Burning_gas_stored: float = 0.0
    Burning_solid_stored: float = 0.0
    Burning_wall_stored: float = 0.0
    Burning_stored_energy_change: float = 0.0

    # ================= TRANSITION STORED ENERGY =================
    Transition_gas_stored: float = 0.0
    Transition_solid_stored: float = 0.0
    Transition_wall_stored: float = 0.0
    Transition_stored_energy_change: float = 0.0

    # ================= CALCINER STORED ENERGY =================
    Calciner_gas_stored: float = 0.0
    Calciner_solid_stored: float = 0.0
    Calciner_wall_stored: float = 0.0
    Calciner_stored_energy_change: float = 0.0

    # ================= PREHEATER STORED ENERGY =================
    Preheater_gas_stored: float = 0.0
    Preheater_solid_stored: float = 0.0
    Preheater_wall_stored: float = 0.0
    Preheater_stored_energy_change: float = 0.0

    # ================= COOLER STORED ENERGY =================
    Cooler_gas_stored: float = 0.0
    Cooler_solid_stored: float = 0.0
    Cooler_wall_stored: float = 0.0
    Cooler_stored_energy_change: float = 0.0

    # ================= KILN BED HOLD-UP (dynamic only) =================
    # chemistry/parcels.py. The trains are the parcels inside each
    # kiln zone at the start of the step (None until the first
    # dynamic step builds them from the steady state); the steps
    # are each zone's latest step of this time step, which the
    # next zone reads its inflow from and advance() commits.
    # The mass rates [kg/s] are each bed's dM/dt over the step.
    kiln_train_transition: list = None
    kiln_train_burning: list = None
    kiln_step_transition: object = None
    kiln_step_burning: object = None
    Transition_mass_stored: float = 0.0
    Burning_mass_stored: float = 0.0

    # The grate cooler's clinker bed, the same way (pure transport,
    # pyroprocess/cooler/heat_transfer.py), and the clinker leaving
    # its outlet face [kg/s].
    cooler_train: list = None
    cooler_step: object = None
    Cooler_mass_stored: float = 0.0
    

    # ======================================================
    # ZONE ENERGY BALANCE (W)
    # ======================================================
    Burning_energy_balance: float = 0.0
    Transition_energy_balance: float = 0.0
    Calciner_energy_balance: float = 0.0
    Preheater_energy_balance: float = 0.0
    Cooler_energy_balance: float = 0.0

    # ======================================================
    # WALL HEAT LOSSES (W)
    # ======================================================

    Wall_loss_burning: float = 0.0
    Wall_loss_transition: float = 0.0
    Wall_loss_calciner: float = 0.0
    Wall_loss_preheater: float = 0.0
    Wall_loss_cooler: float = 0.0
    Wall_loss_tertiary_duct: float = 0.0   # [W] the tertiary air duct's wall loss (pyroprocess/tertiary_duct.py)
    Tg_tertiary_calciner_in: float = 0.0   # [K] tertiary air at the calciner, after the duct
    Tertiary_duct_T_shell_max: float = 0.0   # [K] the duct's hottest outer skin

    # C1 dust that leaves with the exhaust at the C1 solid outlet
    # temperature and comes back with the feed at the feed
    # temperature (pyroprocess/preheater/heat_transfer.py). Its
    # mass recirculates; this is the heat it takes out (W).
    Q_dust_loss_preheater: float = 0.0

    Total_wall_loss: float = 0.0
    
    # ================= WALL LOSS DEBUG =================
    q_loss_mean_burning: float = 0.0
    A_wall_burning: float = 0.0
    V_cell_burning: float = 0.0
    N_burning: int = 0

    q_loss_mean_transition: float = 0.0
    A_wall_transition: float = 0.0
    V_cell_transition: float = 0.0
    N_transition: int = 0
    

    # ======================================================
    # GLOBAL MASS & ENERGY
    # ======================================================

    Total_mass: float = 0.0
    Total_enthalpy: float = 0.0

    Total_heat_input: float = 0.0
    Total_heat_output: float = 0.0

    Reaction_heat_total: float = 0.0
    Stored_energy_total: float = 0.0

    Mass_balance_error: float = 0.0
    Energy_balance_error: float = 0.0

    Global_energy_residual: float = 0.0

    
    # ======================================================
    # GAS PHASE
    # ======================================================
    O2: float = 3.5  # %
    N2: float = 0.0
    

    # ======================================================
    # SOLID PHASE
    # ======================================================
    m_dot_s: float = 0.0              # clinker: kiln outlet + kiln ash
    m_dot_s_burning_out: float = 0.0  # the kiln bed's outlet
    m_dot_ash_kiln: float = 0.0       # fuel ash [kg/s], kiln burner
    m_dot_ash_calciner: float = 0.0   # fuel ash [kg/s], calciner
    m_dot_s_preheater: float = 0.0
    m_dot_s_calciner: float = 0.0
    m_dot_s_transition: float = 0.0

    
    # ======================================================
    # OLD PREHEATER STATES
    # ======================================================

    Tg_preheater_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 573.15
    )

    Ts_preheater_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 573.15
    )

    Tw_preheater_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 523.15
    )

    
    # ======================================================
    # PREHEATER INITIAL GUESSES (5 CELL) (K)
    # ======================================================
    Tg_preheater: np.ndarray = field(default_factory=lambda: np.ones(5) * 573.15)

    Ts_preheater: np.ndarray = field(default_factory=lambda: np.ones(5) * 573.15)

    Tw_preheater: np.ndarray = field(default_factory=lambda: np.ones(5) * 523.15)
    
    # ======================================================
    # TRANSITION INITIAL GUESSES (5 CELL) (K)
    # ------------------------------------------------------
    # Numerical initial guesses only.
    # ======================================================
    Tg_transition: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1650.0
    )

    Ts_transition: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1400.0
    )

    Tw_transition: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 800.0
    )
    

    # ======================================================
    # OLD TEMPERATURE STATES (5 CELL) (K)
    # ======================================================

    Tg_transition_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1650.0
    )

    Ts_transition_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1400.0
    )

    Tw_transition_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 800.0
    )

    Tg_calciner_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1473.15
    )

    Ts_calciner_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1223.15
    )

    Tw_calciner_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 773.15
    )


    # ======================================================
    # CALCINER INITIAL GUESSES (5 CELL) (K)
    # ======================================================

    Tg_calciner: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1473.15
    )

    Ts_calciner: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1223.15
    )

    Tw_calciner: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 773.15
    )

    # ======================================================
    # BURNING ZONE INLET TEMPERATURES (K)
    # ======================================================

    Tg_burning_in: float = 300.0
    Ts_burning_in: float = 300.0
    
    # ======================================================
    # BURNING INITIAL GUESSES (5 CELL) (K)
    # ------------------------------------------------------
    # These values are numerical initial guesses only.
    # They are NOT external energy inputs.
    # ======================================================

    Tg_burning_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1773.15
    )

    Ts_burning_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1673.15
    )

    Tw_burning_old: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 873.15
    )

    Tg_burning: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1773.15
    )

    Ts_burning: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 1673.15
    )

    Tw_burning: np.ndarray = field(
        default_factory=lambda: np.ones(5) * 873.15
    )




    # ======================================================
    # COOLER INITIAL GUESSES (5 CELL) (K)
    # ======================================================

    Tg_cooler_old: np.ndarray = field(default_factory=lambda: np.ones(5) * 423.15)
    Ts_cooler_old: np.ndarray = field(default_factory=lambda: np.ones(5) * 393.15)
    Tw_cooler_old: np.ndarray = field(default_factory=lambda: np.ones(5) * 353.15)


    Tg_cooler: np.ndarray = field(default_factory=lambda: np.ones(5) * (423.15))

    Ts_cooler: np.ndarray = field(default_factory=lambda: np.ones(5) * (393.15))

    Tw_cooler: np.ndarray = field(default_factory=lambda: np.ones(5) * (353.15))
    
    
    # ======================================================
    # SOLID - GASES
    # ======================================================

    def __post_init__(self):

        # ======================================================
        # RESIZE PER-CELL ARRAYS TO N / N_preheater
        #
        # Field defaults above are declared at a reference
        # length of 5 purely to document each array's initial
        # value; the arrays are resized here to their actual
        # zone cell count while preserving that same initial
        # value (arr[0] is uniform across the default array).
        # ======================================================

        def _resize(name, n):
            arr = getattr(self, name)
            setattr(self, name, np.full(n, arr[0]))

        for name in (
            "Tg_burning", "Ts_burning", "Tw_burning",
            "Tg_burning_old", "Ts_burning_old", "Tw_burning_old",
            "Hg_burning", "Hs_burning",
            "Hg_burning_old", "Hs_burning_old",

            "Tg_transition", "Ts_transition", "Tw_transition",
            "Tg_transition_old", "Ts_transition_old", "Tw_transition_old",
            "Hg_transition", "Hs_transition",
            "Hg_transition_old", "Hs_transition_old",

            "Tg_calciner", "Ts_calciner", "Tw_calciner",
            "Tg_calciner_old", "Ts_calciner_old", "Tw_calciner_old",
            "Hg_calciner", "Hs_calciner",
            "Hg_calciner_old", "Hs_calciner_old",

            "Tg_cooler", "Ts_cooler", "Tw_cooler",
            "Tg_cooler_old", "Ts_cooler_old", "Tw_cooler_old",
            "Hg_cooler", "Hs_cooler",
            "Hg_cooler_old", "Hs_cooler_old",

            "Burning_Q_sink_cells",
        ):
            _resize(name, self.N)

        for name in (
            "Tg_preheater", "Ts_preheater", "Tw_preheater",
            "Tg_preheater_old", "Ts_preheater_old", "Tw_preheater_old",
            "Hg_preheater", "Hs_preheater",
            "Hg_preheater_old", "Hs_preheater_old",
            "Drying_Q_sink_cells",
            "Preheater_Q_sink_cells",
        ):
            _resize(name, self.N_preheater)

        N = self.N

        # ======================================================
        # TOTAL PYROPROCESS SOLID INVENTORY
        # ======================================================
        total_solid_inventory = 100_000.0  # kg

        n_zones = 5

        zone_inventory = (
            total_solid_inventory / n_zones
        )

        # ======================================================
        # INITIALIZE MATERIALS
        # ======================================================
        def make_cell(key):

            component_mass = (
                zone_inventory
                * RAW_MEAL_COMPOSITION[key]
                / sum(RAW_MEAL_COMPOSITION.values())
            )

            return np.full(
                self.N_preheater,
                component_mass / self.N_preheater,
                dtype=float,
            )

        # ======================================================
        # ZONE MATERIAL STATES
        # ------------------------------------------------------
        # Only the Preheater receives fresh raw meal.
        # Downstream zones receive solid-phase state through
        # upstream -> downstream handoff.
        # ======================================================

        empty_cell = lambda key: np.zeros(N, dtype=float)

        self.materials = {
            "preheater": build_zone_material(self.N_preheater, make_cell),

            "calciner": build_zone_material(N, empty_cell),

            "transition": build_zone_material(N, empty_cell),

            "burning": build_zone_material(N, empty_cell),

            "cooler": build_zone_material(N, empty_cell),
        }

        # ======================================================
        # STEADY-STATE SPECIES MASS FLOWS [kg/s]
        # ------------------------------------------------------
        # Same SolidPhases/GasPhases layout as `materials`, but
        # each entry is the species mass FLOW leaving that cell
        # (or cyclone stage), not a held-up mass. This is the
        # track the clinkering chemistry runs on: its reacted
        # amounts are kg/s and its heats W, which is what the
        # steady-state energy balances consume.
        #
        # `materials` above is a held-up inventory advanced by
        # state.dt. Feeding it into the steady-state balances
        # made the clinkering heat scale with dt (a J-per-step
        # figure read as W) and with 1/N (a per-cell local
        # conversion applied to an inventory spread over N
        # cells), so it did not converge under mesh refinement.
        # It is kept unchanged for its existing diagnostics.
        #
        # Solids: flow leaving the cell. Gases: flow GENERATED in
        # the cell. Populated by the zones during a step; zeros
        # until the first pass through each zone.
        # ======================================================

        empty_flow = lambda key: np.zeros(N, dtype=float)

        empty_stage_flow = lambda key: np.zeros(
            self.N_preheater,
            dtype=float,
        )

        self.material_flows = {
            "preheater": build_zone_material(self.N_preheater, empty_stage_flow),

            "calciner": build_zone_material(N, empty_flow),

            "transition": build_zone_material(N, empty_flow),

            "burning": build_zone_material(N, empty_flow),

            "cooler": build_zone_material(N, empty_flow),
        }

        
        
        # ======================================================
        # INITIAL GLOBAL MASS
        # ======================================================

        initial_solid_mass = 0.0

        for material in self.materials.values():

            for f in fields(SolidPhases):

                values = getattr(
                    material.solids,
                    f.name,
                )

                initial_solid_mass += np.sum(
                    np.maximum(values, 0.0)
                )

        initial_gas_mass = 0.0

        for material in self.materials.values():

            for f in fields(GasPhases):

                values = getattr(
                    material.gases,
                    f.name,
                )

                initial_gas_mass += np.sum(
                    np.maximum(values, 0.0)
                )

        self.Initial_total_mass = (
            initial_solid_mass
            + initial_gas_mass
        )

        self.Total_solid_inventory = (
            initial_solid_mass
        )

        self.Total_gas_inventory = (
            initial_gas_mass
        )


    # ======================================================
    # ENTHALPY STATE VARIABLES
    # ======================================================

    Hg_burning: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_burning: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_transition: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_transition: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_calciner: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_calciner: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_preheater: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_preheater: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_cooler: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_cooler: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    # ======================================================
    # OLD ENTHALPY STATES
    # ======================================================

    Hg_burning_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_burning_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_transition_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_transition_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_calciner_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_calciner_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_preheater_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_preheater_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    Hg_cooler_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Hs_cooler_old: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )


    # ======================================================
    # REACTION HEAT SINKS
    # ======================================================

    Drying_Q_sink: float = 0.0

    # Water the preheater hands the gas [kg/s]: free moisture
    # AND clay water; leaves the solid stream and joins the
    # exhaust gas. The clay part is
    # m_dot_BoundH2O_reacted_preheater.
    m_dot_H2O_evaporated_preheater: float = 0.0

    Drying_Q_sink_cells: np.ndarray = field(
    default_factory=lambda: np.zeros(5)
    )

    # Clay dehydroxylation in the preheater stages: its heat [W]
    # and the water it releases [kg/s]. Apart from the
    # calciner's Dehydroxylation_Q_sink, which its own pass
    # writes.
    Dehydroxylation_Q_sink_preheater: float = 0.0
    m_dot_BoundH2O_reacted_preheater: float = 0.0

    # Drying + dehydroxylation per stage [W], what the stage
    # balances draw (Preheater_Q_sink is its sum).
    Preheater_Q_sink_cells: np.ndarray = field(
    default_factory=lambda: np.zeros(5)
    )

    Dehydroxylation_Q_sink: float = 0.0

    Calcination_Q_sink: float = 0.0

    Belite_Q_sink: float = 0.0

    Alite_Q_sink: float = 0.0

    C3A_Q_sink: float = 0.0

    C4AF_Q_sink: float = 0.0

    # Clinkering heat absorbed in each burning cell [W]
    # (sum of the four reactions above, per cell).
    Burning_Q_sink_cells: np.ndarray = field(
        default_factory=lambda: np.zeros(5)
    )

    Reaction_Q_sink: float = 0.0
    
    # ======================================================
    # ZONE HEAT SINKS
    # ======================================================
    
    Calciner_Q_sink: float = 0.0
    Calciner_belite_Q_sink: float = 0.0
    Calciner_sulfation_Q_sink: float = 0.0   # W, < 0 (exothermic)
    Calciner_SO2_captured: float = 0.0       # kg/s SO2 -> CaSO4


    # ======================================================
    # API
    # ======================================================
    Inputs: Dict = field(default_factory=dict)
    Outputs: Dict = field(default_factory=dict)
    
    

