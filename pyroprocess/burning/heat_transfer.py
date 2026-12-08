import numpy as np

from physics.physics import bed_segment_geometry
from physics.kiln_closures import fuel_combustion_products
from physics.kiln_closures import kiln_transfer_coefficients
from physics.kiln_closures import radiating_partial_pressure
from physics.physics import cp_gas, h_gas
from physics.physics import cp_solid, h_solid, T_solid_from_h
from physics.physics import fill_fraction_from_holdup
from physics.physics import outlet_face_value
from physics.physics import second_order_upwind_correction
from physics.physics import second_order_upwind_face_corrections
from physics.variable_flow_rows import apply_gas_energy_balance
from physics.variable_flow_rows import apply_solid_energy_balance
from physics.physics import T_gas_from_h
from physics.physics import FUEL_COMPOSITION
from physics.physics import FUEL_ANALYSIS
from chemistry.fuel import fuel_particle_density, moisture_share, volatile_share
from physics.gas_thermo import CO2_GAS
from physics.gas_thermo import GasMixture
from physics.gas_equilibrium import EquilibriumGasMixture
from physics.gas_thermo import cell_species
from pyroprocess.burning.gas_phase import kiln_inlet_species
from physics.shell import shell_closure
from physics.coating import coated_wall, initial_delta, solve_coating
from physics.flame import FlameSpec, core_emissivity, core_exchange, march
from physics.gas_thermo import AIR, SPECIES, add, air
from physics.kiln_closures import gas_emissivity, radiating_partial_pressure as _p_rad

from . import combustion
from . import gas_phase
from . import solid_phase


# ======================================================
# THERMAL STEP
#
# Moved from Burning.thermal_step() (pyroprocess/burning.py).
# Logic is unchanged; `self` was renamed to `burning` since
# this is now a free function taking the owning Burning
# instance explicitly. Gas-side and solid-side row
# construction is delegated to gas_phase/solid_phase, and
# fuel/reaction heat source terms to combustion, but the
# Picard loop, wall/radiation network and per-cell wall
# balance stay here since heat_transfer.py owns the overall
# gas-solid-wall heat transfer network.
# ======================================================
def kiln_dynamic(state):
    """A dynamic step with the kiln's parcel trains built
    (chemistry/parcels.py, Twin.advance)."""

    return (
        getattr(state, "transient_dt", None) is not None
        and getattr(state, "kiln_train_burning", None) is not None
        and getattr(state, "kiln_step_transition", None) is not None
    )


def thermal_step(burning, Tg, Ts, Tw, state, inputs, u_g, u_s):

    # ======================================================
    # INPUTS
    # ======================================================

    T_ref = burning.T_ref

    # ======================================================
    # MASS FLOW / THERMAL CAPACITY
    # ======================================================

    # m_dot_g is calculated centrally in main.py. It is the gas
    # ENTERING the kiln -- burner air plus fuel -- and the stream
    # grows along the zone, because the meal arrives still partly
    # carbonated and finishes calcining here.
    m_dot_g_in = state.m_dot_g

    # The bed ENTERS with what the transition discharged. It is
    # not state.m_dot_s: that is the clinker, i.e. the outlet.
    m_dot_s_in = float(
        getattr(
            state,
            "m_dot_s_burning_in",
            state.m_dot_s,
        )
    )

    # The bed's inlet enthalpy [J/kg], as the transition handed
    # it over: the inlet face of the solid row.
    hs_in = float(state.Hsolid_burning_in) / m_dot_s_in

    # ======================================================
    # GEOMETRY
    # ======================================================

    N = len(Tg)
    V_cell = burning.V_cell

    # ======================================================
    # PER-CELL STREAM FLOWS
    #
    # Same treatment the transition (Faz 1b) and the calciner
    # (Faz 1c) already carry, for the same reason: a stream that
    # loses mass as it goes has no single flow, and using one --
    # at the outlet, the INLET value -- conserves J/s while
    # rescaling K across the handoff.
    # ======================================================

    dm_gas_cells = np.asarray(
        getattr(
            state,
            "m_dot_CO2_generated_burning_cells",
            np.zeros(N),
        ),
        dtype=float,
    )

    if dm_gas_cells.size != N:
        dm_gas_cells = np.zeros(N)

    m_s_out_cells = (
        m_dot_s_in
        - np.cumsum(dm_gas_cells)
    )

    m_s_in_cells = np.concatenate(
        (
            [m_dot_s_in],
            m_s_out_cells[:-1],
        )
    )

    # Dynamic step with the parcel train: the bed's flows are what
    # crossed each face during the step, and in - out - CO2 is the
    # cell's dM/dt rather than zero.
    dynamic = kiln_dynamic(state)

    if dynamic:
        train_step = state.kiln_step_burning
        m_s_in_cells = train_step.face_flow[:-1].copy()
        m_s_out_cells = train_step.face_flow[1:].copy()

    # Suffix sum: cell i's outgoing gas carries the CO2 of every
    # cell from i to N-1 inclusive.
    m_g_out_cells = (
        m_dot_g_in
        + np.cumsum(dm_gas_cells[::-1])[::-1]
    )

    m_g_in_cells = (
        m_g_out_cells
        - dm_gas_cells
    )

    # The gas's COMPOSITION along the zone (physics.gas_thermo):
    # burned burner air at the inlet face, plus each cell's
    # calcination CO2 in the flow direction. Fixed for this
    # thermal step -- it moves only with dm_gas_cells -- so the
    # mixtures are built once here, not per Picard pass.
    species_in = kiln_inlet_species(state)
    species_cells = cell_species(
        species_in,
        [{"CO2": float(dm)} for dm in dm_gas_cells],
        reverse=True,
    )
    gas_in = EquilibriumGasMixture(species_in)
    gas_cells = [EquilibriumGasMixture(s) for s in species_cells]

    def h_gas_cells(Tg_cells):
        return np.array(
            [g.h(float(T), T_ref) for g, T in zip(gas_cells, Tg_cells)]
        )

    # ======================================================
    # HEAT TRANSFER PARAMETERS
    # ======================================================

    # ======================================================
    # INTERFACIAL AREAS FROM THE BED CROSS-SECTION
    #
    # The bed occupies a circular segment of the kiln bore, so
    # the three exchange areas follow from how much material is
    # actually in the kiln: the gas sees the bed across its top
    # chord, the covered arc carries wall->bed contact, and the
    # remaining exposed arc carries gas->wall. The fill fraction
    # itself comes from steady-state mass continuity,
    # m_dot_s = rho_bulk * u_s * A_bed.
    #
    # This replaces burning.a_gs / a_ws / a_gw, which came from
    # interfacial_areas() -- the packed-bed specific-surface
    # correlation 6(1-eps)/d_p with the 4.2 m kiln bore
    # substituted for the particle diameter. That form never saw
    # the fill fraction, so it was a constant fixed at __init__
    # and the heat transfer could not respond to kiln loading.
    # It also double-counted the wall: a_gw was the full
    # perimeter 4/D while a_ws was charged on top of it, for
    # 1.51 m2/m3 against a physical ceiling of 4/D = 0.95.
    # bed_segment_geometry splits the perimeter exactly, so
    # a_ws + a_gw == 4/D holds by construction.
    #
    # Computed once per thermal_step, outside the Picard loop:
    # m_dot_s and u_s are set by the outer loop and are constant
    # within one Picard sweep, so re-deriving them per iteration
    # would only add cost and a path to oscillation.
    #
    # D_e (gas-side hydraulic diameter) is returned but not used
    # yet -- it is the length scale for the Reynolds number once
    # hv_gs stops being a constant.
    # ======================================================

    # Same quantity solid_phase.resolve_solid_motion already solved
    # alongside the transit time, recomputed here from the u_s it
    # handed down rather than read back off state, so the areas follow
    # whatever u_s this call is actually given. Both go through the
    # identical continuity expression, so they agree to machine
    # precision.
    bed_fill_fraction = fill_fraction_from_holdup(
        # The bed at the DISCHARGE end (not state.m_dot_s, the
        # clinker, which also carries the kiln burner's ash).
        # The bed is heavier at the feed end now that it calcines
        # along the zone, so a single fill fraction is an
        # approximation -- but it is the same one this closure
        # always made, kept unchanged here so Faz 4 does not
        # silently move the area closure as well. Making the
        # areas follow the per-cell holdup belongs with Faz 3.
        m_dot_s=state.m_dot_s_burning_out,
        rho_bulk=burning.rho_s,
        u_s=u_s,
        A_cross=burning.A_cross,
    )

    # The geometry is still resolved here, outside the Picard loop,
    # because it depends only on the fill fraction. Faz 5 keeps the
    # split areas and adds D_e, which is no longer "returned but not
    # used": it is the length scale of both Reynolds numbers and,
    # through L_m = 0.9 D_e, of the gas emissivity.
    (
        bed_angle,
        a_gs,
        a_ws,
        a_gw,
        D_e,
    ) = bed_segment_geometry(
        burning.D,
        bed_fill_fraction,
    )

    # ======================================================
    # RADIATING GAS COMPOSITION
    #
    # Only CO2 and H2O radiate. In this zone the gas enters at the
    # burner as combustion products and picks up the bed's
    # calcination CO2 on the way to the kiln inlet, so the radiating
    # mass is per-cell even though the fuel term is not.
    #
    # m_g_out_cells was already built as a suffix sum of dm_gas_cells
    # on top of m_dot_g_in, and every kilogram of that suffix sum is
    # calcination CO2 -- so the CO2 a cell's gas carries is the
    # fuel's CO2 plus exactly that increment. No new bookkeeping.
    # ======================================================
    m_dot_fuel_kiln = (
        burning.kiln_fuel_fraction
        * inputs.get("Fuel_rate_total", 0.0)
    )

    (
        m_CO2_fuel,
        m_H2O_fuel,
    ) = fuel_combustion_products(m_dot_fuel_kiln)

    m_CO2_gas_cells = (
        m_CO2_fuel
        + (m_g_out_cells - m_dot_g_in)
    )

    p_rad_cells = radiating_partial_pressure(
        m_CO2_gas_cells,
        np.full(N, float(m_H2O_fuel)),
        m_g_out_cells,
    )

    # ======================================================
    # FAZ 5 CLOSURE, EVALUATED PER PICARD ITERATE
    #
    # K_gs / K_gw / K_ws used to be three scalars formed once from
    # three literal constants. They are now per-cell arrays rebuilt
    # inside the loop from the current temperatures, because every
    # term in them moves with temperature: the Nusselt numbers
    # through the gas properties, the gas emissivity through T, and
    # the radiation coefficients through T^3.
    #
    # Radiation is now INSIDE K rather than an explicit source in b.
    # That is deliberate. It is ~80x larger than the k_eff = 0.005
    # version it replaces, and an explicit source of that size
    # oscillates; linearised into the matrix it is unconditionally
    # stable, keeps A an M-matrix (every h_rad >= 0), and is exact at
    # the fixed point because h_rad (T1 - T2) == eps sigma
    # (T1^4 - T2^4) identically.
    # ======================================================
    def closure_at(Tg_at, Ts_at, Tw_at):

        return kiln_transfer_coefficients(
            Tg=Tg_at,
            Ts=Ts_at,
            Tw=Tw_at,
            D=burning.D,
            fill_fraction=bed_fill_fraction,
            rpm=burning.rpm_default,
            m_dot_gas=m_g_out_cells,
            p_rad=p_rad_cells,
            eps_bed=burning.closure.bed_emissivity,
            eps_wall=burning.closure.wall_emissivity,
            bed_conductivity=burning.closure.bed_conductivity,
            bed_density=burning.rho_s,
            bed_cp=cp_solid(Ts_at),
            particle_diameter=burning.closure.particle_diameter,
            contact_chi=burning.closure.contact_chi,
        )

    # ======================================================
    # FUEL HEAT RELEASE
    # ======================================================

    (
        Q_petcoke,
        Q_burning
    ) = combustion.fuel_heat_release_for(
        burning,
        inputs,
    )

    # ======================================================
    # BURNING REACTION ENERGY SINK
    #
    # The clinkering reactions (C2S/C3S/C3A/C4AF) run in the
    # bed, so their enthalpy is drawn from the solid phase --
    # the same way the calciner and the transition zone draw
    # calcination heat from their solid rows. It used to be
    # subtracted from the gas row here, which left the bed
    # temperature unaffected by the reactions consuming its
    # energy.
    #
    # The per-cell profile is the kinetic one built by
    # ChemistryModel.apply_burning (cell by cell, from the
    # local Ts), not the flame shape. Its sum equals the
    # scalar Burning_Q_sink to machine precision, because
    # both accumulate the identical per-reaction terms.
    # ======================================================

    reaction_q_cell = np.asarray(
        state.Burning_Q_sink_cells,
        dtype=float,
    )

    if reaction_q_cell.size != N:

        raise ValueError(
            "state.Burning_Q_sink_cells has length "
            f"{reaction_q_cell.size}, expected N={N}"
        )

    # ======================================================
    # REACTION SINK SLOPE
    #
    # dQ/dTs of the CALCINATION part of the sink only, already
    # scaled by calcination_relaxation in Burning.apply so it
    # matches the blended heat above. The four clinkering terms
    # are left un-linearised and stay wholly in b, exactly as
    # they were: Patankar's rule applies term by term, and the
    # stiff one here is calcination.
    #
    # The linearisation point is state.Ts_burning -- the field
    # the chemistry was evaluated at, one level up in
    # Burning.apply, which has not been overwritten yet when
    # this runs. Same anchoring as the calciner, and for the
    # same reason: it is what makes the slope damp the coupling
    # between sweeps rather than cancel inside this loop.
    # ======================================================

    reaction_slope_cell = np.asarray(
        getattr(
            state,
            "Calcination_Q_burning_slope_cells",
            np.zeros(N),
        ),
        dtype=float,
    )

    if reaction_slope_cell.size != N:
        reaction_slope_cell = np.zeros(N)

    if np.any(reaction_slope_cell < 0.0):

        raise ValueError(
            "Calcination_Q_burning_slope_cells cannot contain "
            "negative values: a negative slope would remove "
            "diagonal dominance instead of adding it."
        )

    Ts_reaction = np.asarray(state.Ts_burning, dtype=float)

    # ======================================================
    # THE BURNER FLAME (physics/flame.py; user, 30 Nov 2026)
    #
    # The heat release is no longer a prescribed axial profile: the
    # gas runs as two streams over the flame's mixing length, the
    # burner jet (core: primary air + fuel, growing by entrainment)
    # and the secondary air + seal leak around it (outer), and the
    # fuel burns in the core at its own kinetics. The core's unknown
    # is the zone's Tg column; the outer stream's is a fourth block,
    # To, tied to Tc where the two have merged. The fuel's heat is
    # Q_burning, released as it burns (the LHV it implies is
    # Q_burning / m_fuel, so the burner's efficiency stays the
    # combustion module's).
    # ======================================================
    m_primary = float(state.m_dot_primary_air)
    m_outer_in = float(state.m_dot_secondary_air) + float(
        getattr(state, "m_dot_seal_air", 0.0))
    if abs(m_primary + m_outer_in + m_dot_fuel_kiln - m_dot_g_in) > 1e-9 * m_dot_g_in:
        raise ValueError(
            "burning flame: primary + secondary + seal air + fuel "
            f"({m_primary + m_outer_in + m_dot_fuel_kiln:.9g} kg/s) is not the "
            f"kiln gas ({m_dot_g_in:.9g} kg/s)"
        )
    fc = burning.flame_cfg
    flame_spec = FlameSpec(
        J0=burning.burner_momentum_per_MW * Q_burning / 1.0e6,
        m_primary_air=m_primary,
        m_fuel=m_dot_fuel_kiln,
        LHV=Q_burning / m_dot_fuel_kiln,
        fuel_composition=FUEL_COMPOSITION,
        volatile_share=volatile_share(FUEL_ANALYSIS),
        moisture_share=moisture_share(FUEL_ANALYSIS),
        rho_p=fuel_particle_density(FUEL_ANALYSIS),
        d_classes=burning.fuel_d_classes,
        w_classes=burning.fuel_w_classes,
        devol_A=float(fc["devol_A"]),
        devol_E=float(fc["devol_E"]),
        char_C1=float(fc["char_C1"]),
        char_A=float(fc["char_A"]),
        char_E=float(fc["char_E"]),
        char_Q=float(fc["char_Q"]),
        m_outer_in=m_outer_in,
        dust_flow=float(fc["dust_per_clinker"]) * float(state.m_dot_s_burning_out),
        dust_d=float(fc["dust_diameter"]),
        dust_rho=float(fc["dust_density"]),
        dust_Q=float(fc["dust_Q"]),
    )
    A_gas = (1.0 - bed_fill_fraction) * burning.A_cross
    R_free = float(np.sqrt(A_gas / np.pi))

    # Inlet faces: the jet enters at ambient (primary air and fuel,
    # the dry fuel's mass rated as CO2 until it burns, its moisture as
    # H2O, physics/flame.py);
    # the outer stream at the cooler's secondary air mixed with the
    # cold seal leak (gas_phase.resolve_gas_inlet).
    m_water_kiln = m_dot_fuel_kiln * flame_spec.moisture_share
    core_in_species = add(air(m_primary), {
        "CO2": m_dot_fuel_kiln - m_water_kiln, "H2O": m_water_kiln})
    gas_core_in = EquilibriumGasMixture(core_in_species)
    # the jet carries the primary air's enthalpy (the plant books the
    # fuel's heat as its LHV only, no sensible part): its inlet
    # temperature is that enthalpy over the jet's mass
    Tc_in = gas_core_in.T_from_h(
        float(state.Hgas_burning_primary_in)
        / (m_primary + m_dot_fuel_kiln),
        T_ref, 200.0, 4000.0)
    gas_outer = GasMixture(AIR)
    To_in = (
        gas_outer.T_from_h(
            float(state.Hgas_burning_outer_in) / m_outer_in,
            T_ref, 200.0, 4000.0)
        if m_outer_in > 0.0 else Tc_in
    )

    # calcination CO2 joins the core (the stream the zone's gas row
    # carries); suffix sums in the gas's flow direction
    calc_out = np.cumsum(dm_gas_cells[::-1])[::-1]
    calc_in = calc_out - dm_gas_cells

    def flame_state(Tc_at, To_at):
        """The flame at the iterate and the core's mixtures."""
        fl = march(flame_spec, Tc_at, To_at, A_gas, burning.dz)
        species = [
            add(fl["core_species"][i], {"CO2": float(calc_out[i])})
            for i in range(N)
        ]
        fl["species"] = species
        # the burnt gas at its chemical equilibrium (CO, H2, OH
        # dissociated; physics/gas_equilibrium.py, user 1 Dec 2026)
        fl["gas_cells"] = [EquilibriumGasMixture(sp) for sp in species]
        fl["mg_out"] = fl["m_c_out"] + calc_out
        fl["mg_in"] = fl["m_c_in"] + calc_in
        fl["flame"] = fl["m_o_in"] > 0.0
        # radiating CO2/H2O of the core: its CO2 less the unburnt fuel
        # it carries as "CO2" mass
        m_CO2 = np.array([sp["CO2"] for sp in species]) - fl["fuel_unburnt"]
        m_H2O = np.array([sp["H2O"] for sp in species])
        fl["p_rad"] = _p_rad(np.maximum(m_CO2, 0.0), m_H2O, fl["mg_out"])
        fl["kappa_p"] = fl["kappa_char"] + fl["kappa_dust"]
        return fl

    def exchange_at(Tc_at, To_at, Ts_at, Tw_at, fl):
        """
        The zone's conductances with the flame. Merged cells: the
        single-gas closure at the core's temperature with its particle
        cloud. Flame cells: the core radiates to the bed and the wall
        (physics.flame.core_exchange), the outer air convects to them
        (the zone's Nusselt numbers at To, the outer flow), and the
        core shades the wall-bed radiation by eps_c R_c / R.
        """
        single = kiln_transfer_coefficients(
            Tg=Tc_at, Ts=Ts_at, Tw=Tw_at, D=burning.D,
            fill_fraction=bed_fill_fraction, rpm=burning.rpm_default,
            m_dot_gas=fl["mg_out"], p_rad=fl["p_rad"],
            eps_bed=burning.closure.bed_emissivity,
            eps_wall=burning.closure.wall_emissivity,
            bed_conductivity=burning.closure.bed_conductivity,
            bed_density=burning.rho_s, bed_cp=cp_solid(Ts_at),
            particle_diameter=burning.closure.particle_diameter,
            contact_chi=burning.closure.contact_chi,
            kappa_particles=fl["kappa_p"],
        )
        f = fl["flame"]
        out = dict(single)
        if not np.any(f):
            out["K_os"] = np.zeros(N)
            out["K_ow"] = np.zeros(N)
            out["eps_core"] = single["eps_gas"]
            return out
        m_o_mid = np.maximum(0.5 * (fl["m_o_in"] + fl["m_o_out"]), 1e-6)
        outer = kiln_transfer_coefficients(
            Tg=To_at, Ts=Ts_at, Tw=Tw_at, D=burning.D,
            fill_fraction=bed_fill_fraction, rpm=burning.rpm_default,
            m_dot_gas=m_o_mid, p_rad=np.zeros(N),
            eps_bed=burning.closure.bed_emissivity,
            eps_wall=burning.closure.wall_emissivity,
            bed_conductivity=burning.closure.bed_conductivity,
            bed_density=burning.rho_s, bed_cp=cp_solid(Ts_at),
            particle_diameter=burning.closure.particle_diameter,
            contact_chi=burning.closure.contact_chi,
        )
        eps_c = core_emissivity(gas_emissivity, Tc_at, fl["p_rad"],
                                fl["R_c"], fl["kappa_p"])
        A_bed = a_gs * V_cell
        A_wall = a_gw * V_cell
        K_cs = core_exchange(Tc_at, Ts_at, fl["R_c"], eps_c, A_bed, A_wall,
                             burning.closure.bed_emissivity, burning.dz, V_cell)
        K_cw = core_exchange(Tc_at, Tw_at, fl["R_c"], eps_c, A_wall, A_bed,
                             burning.closure.wall_emissivity, burning.dz, V_cell)
        shade = 1.0 - eps_c * np.minimum(fl["R_c"] / R_free, 1.0)
        K_ws_flame = (outer["h_cont_ws"] * a_ws
                      + outer["h_rad_sw"] * shade * a_gs)

        def pick(a, b_):
            return np.where(f, a, b_)

        out["K_gs"] = pick(K_cs, single["K_gs"])
        out["K_gw"] = pick(K_cw, single["K_gw"])
        out["K_ws"] = pick(K_ws_flame, single["K_ws"])
        out["K_gs_rad"] = pick(K_cs, single["K_gs_rad"])
        out["K_gw_rad"] = pick(K_cw, single["K_gw_rad"])
        out["K_gs_conv"] = pick(0.0, single["K_gs_conv"])
        out["K_gw_conv"] = pick(0.0, single["K_gw_conv"])
        out["K_ws_cont"] = pick(outer["h_cont_ws"] * a_ws, single["K_ws_cont"])
        out["K_ws_rad"] = pick(outer["h_rad_sw"] * shade * a_gs, single["K_ws_rad"])
        out["K_os"] = pick(outer["K_gs_conv"], 0.0)
        out["K_ow"] = pick(outer["K_gw_conv"], 0.0)
        out["eps_core"] = pick(eps_c, single["eps_gas"])
        for k in ("h_conv_gs", "h_conv_gw", "h_cont_ws", "h_rad_sw"):
            out[k] = pick(outer[k], single[k])
        return out

    # ======================================================
    # WALL THERMAL RESISTANCE
    #
    # Faz 6: no longer a constant. R_total now closes on the
    # SHELL temperature -- cylindrical series conduction through
    # the layer stack, then natural convection plus radiation off
    # the steel skin -- so it is solved inside the Picard loop
    # from the current hot-face iterate, exactly like the K_gw /
    # K_ws coefficients above. The array below is only the
    # starting value for the first pass; it is overwritten every
    # iteration and is exact at the fixed point.
    # ======================================================

    # The clinker coating (physics/coating.py): a freeze front per
    # cell, solved inside the Picard loop below from the iterate's
    # own exchange coefficients; warm-started from the last solve.
    delta_iter = initial_delta(state, "burning", N)
    wall = coated_wall(burning, delta_iter)

    R_total, T_shell, shell_info = shell_closure(
        np.asarray(Tw, dtype=float),
        wall,
        burning.T_amb,
    )

    # ======================================================
    # PICARD ITERATION
    # ======================================================

    # Inexact while the plant is far from its fixed point: Twin.run
    # publishes a tolerance hint (a hundredth of the last sweep's
    # thermal residual) and refining this zone below it buys
    # nothing the next sweep keeps. The hint is zero on the sweep
    # that may declare convergence, so the converged state is
    # solved to the floor below exactly as before.
    # ======================================================
    # STORED ENERGY (dynamic solve only)
    #
    # The bed's hold-up per cell is the solid flow through it
    # times its residence dz/u_s; the wall's is the refractory
    # volume times rho*cp. Zero arrays in the steady solve, so
    # the rows below are untouched there.
    # ======================================================
    transient_dt = getattr(state, "transient_dt", None)

    H_mass_stored = np.zeros(N)

    if transient_dt is None:

        M_s_dt = np.zeros(N)
        hs_old = np.zeros(N)
        C_w_dt = np.zeros(N)
        Ts_old = np.zeros(N)
        Tw_old = np.zeros(N)

    else:

        solid_holdup_cells = (
            0.5 * (m_s_in_cells + m_s_out_cells)
            * burning.dz / u_s
        )

        M_s_dt = solid_holdup_cells / transient_dt
        # the bare stack's plus the coating's, per cell (quasi-
        # static coating: its own growth and latent heat are not
        # booked, physics/coating.py)
        C_w_dt = wall.C_cell / transient_dt
        Ts_old = np.asarray(state.Ts_burning_old, dtype=float)
        Tw_old = np.asarray(state.Tw_burning_old, dtype=float)
        hs_old = h_solid(Ts_old, T_ref)

        if dynamic:
            # The train's own hold-up, and the enthalpy of the mass
            # it gains: d(M h)/dt (physics.variable_flow_rows).
            M_s_dt = train_step.holdup_cells / transient_dt
            H_mass_stored = hs_old * train_step.stored_cells

    max_iter = 100
    tol = max(
        1e-9,
        float(getattr(state, "inner_tolerance_hint", 0.0)),
    )
    relaxation = 0.5

    # Inlet face enthalpy of the incoming gas stream. It is a
    # known handoff, not a reconstruction, so it is the one
    # face that carries no second-order correction.
    h_gas_in = gas_in.h(
        float(state.Tg_burning_in),
        T_ref,
    )

    Tg_iter = np.asarray(
        getattr(state, "Burning_Tcore_cells", None)
        if np.shape(getattr(state, "Burning_Tcore_cells", None)) == (N,)
        else Tg, dtype=float).copy()
    Ts_iter = np.asarray(Ts, dtype=float).copy()
    Tw_iter = np.asarray(Tw, dtype=float).copy()
    To_prev = getattr(state, "Burning_Touter_cells", None)
    To_iter = (
        np.asarray(To_prev, dtype=float).copy()
        if np.shape(To_prev) == (N,) else np.full(N, To_in)
    )

    converged = False
    error = np.inf
    iterations_to_tol = None

    for iteration in range(max_iter):

        # ==================================================
        # GAS PROPERTIES AT CURRENT ITERATE
        # ==================================================

        Cp_g_iter = cp_gas(Tg_iter)

        # ==================================================
        # RADIATION
        # ==================================================

        fl = flame_state(Tg_iter, To_iter)
        gas_cells = fl["gas_cells"]
        q_cell = fl["q"]
        closure = exchange_at(Tg_iter, To_iter, Ts_iter, Tw_iter, fl)

        K_gs = closure["K_gs"]
        K_gw = closure["K_gw"]
        K_ws = closure["K_ws"]
        K_os = closure["K_os"]
        K_ow = closure["K_ow"]

        # ==================================================
        # CLINKER COATING: the freeze front at this iterate,
        # relaxed like the temperatures; the wall it leaves
        # carries the loss network and the wall's heat capacity.
        # ==================================================
        # A dynamic step holds the coating it starts with: a moving
        # front would create or remove coating mass and its latent
        # heat with no bed exchange booked (no Stefan growth ODE yet),
        # and C (Tw - Tw_old) would no longer be the wall's stored
        # energy. Steady solves move it (physics/coating.py).
        if transient_dt is None:
            delta_new, coating_state, T_brick = solve_coating(
                burning, closure, Tg_iter, Ts_iter, V_cell,
                K_ow=K_ow, To=To_iter, Tw=Tw_iter,
            )
            delta_error = float(np.max(np.abs(delta_new - delta_iter)))
            delta_iter = (
                relaxation * delta_new
                + (1.0 - relaxation) * delta_iter
            )
            wall = coated_wall(burning, delta_iter)
        else:
            delta_error = 0.0
            coating_state = getattr(
                state, "Coating_state_burning", np.zeros(N, dtype=int)
            )
            T_brick = getattr(
                state, "Coating_T_brick_burning", np.full(N, np.nan)
            )

        # ==================================================
        # SHELL LOSS RESISTANCE AT THE CURRENT HOT FACE
        #
        # Seeded with the previous pass's shell field, so the
        # inner solve converges in two or three passes instead
        # of eight.
        # ==================================================

        R_total, T_shell, shell_info = shell_closure(
            Tw_iter,
            wall,
            burning.T_amb,
            T_shell_guess=T_shell,
        )

        # ==================================================
        # SECOND-ORDER ADVECTION CORRECTION
        #
        # van Leer limited reconstruction of the axial face
        # values, applied by deferred correction: A stays the
        # first-order upwind operator and these per-cell terms
        # enter b only, frozen at the current iterate. At the
        # fixed point the iterate equals the solution, so the
        # converged answer satisfies the second-order
        # equation. See physics.second_order_upwind_correction.
        #
        # Both phases are reconstructed in ENTHALPY, since each
        # flux is a mass flow times h, and h is nonlinear in T.
        # ==================================================

        # Per FACE, not pre-differenced: each face of a cell
        # carries a different mass flow once the bed calcines,
        # so the two corrections cannot be collapsed into one
        # per-cell term. Both arrays are in FLOW order with N+1
        # entries.
        Dg_face = second_order_upwind_face_corrections(
            h_gas_cells(Tg_iter),
            gas_core_in.h(Tc_in, T_ref),
            reverse=True,
        )
        # first-order upwind over the flame cells (the core gains the
        # entrained air there, so its profile is not a smooth advected
        # field), from the burner face to the last flame cell's outflow
        n_flame = int(np.sum(fl["flame"]))
        Dg_face[: n_flame + 1] = 0.0

        Ds_face = second_order_upwind_face_corrections(
            h_solid(Ts_iter, T_ref),
            hs_in,
            reverse=False,
        )

        # h_gas(Ts) for the CO2 leaving the bed, linearised at
        # the current iterate exactly as the gas row linearises
        # its own enthalpy. Both phases carry this term with
        # opposite signs, so it cancels over the zone.
        # The released gas is CO2, rated as CO2.
        cp_gas_s_cells = CO2_GAS.cp(Ts_iter)

        h_const_s_cells = (
            CO2_GAS.h(Ts_iter, T_ref)
            - cp_gas_s_cells * Ts_iter
        )

        # ==================================================
        # LINEAR SYSTEM
        # ==================================================

        n_unknowns = 4 * N

        A = np.zeros((n_unknowns, n_unknowns))
        b = np.zeros(n_unknowns)

        row = 0

        # ==================================================
        # CELL LOOP
        # ==================================================

        for i in range(N):

            Tg_i = i
            Ts_i = N + i
            Tw_i = 2 * N + i

            # ==================================================
            # GAS ENERGY BALANCE
            # ==================================================

            # Faz 5: radiation is carried implicitly inside
            # K_gs / K_gw, so there is no explicit radiative
            # source left on any row. The parameter stays in the
            # shared builder because the calciner -- which is not
            # a rotating cylinder and keeps the old closure --
            # still uses it.
            radiation_gas_sink = 0.0

            # Gas cell i sits at flow position p = N-1-i, so
            # its inflow face is Dg_face[p] and its outflow
            # face Dg_face[p+1].
            p_gas = N - 1 - i

            row = apply_gas_energy_balance(
                A,
                b,
                row,
                i,
                N,
                Tg_iter,
                T_ref,
                fl["mg_out"][i],
                fl["mg_in"][i],
                dm_gas_cells[i],
                cp_gas_s_cells[i],
                h_const_s_cells[i],
                V_cell,
                K_gs[i],
                K_gw[i],
                radiation_gas_sink,
                Tc_in,
                Dg_face[p_gas],
                Dg_face[p_gas + 1],
                gas_i=gas_cells[i],
                gas_up=gas_cells[i + 1] if i < N - 1 else None,
                gas_in=gas_core_in,
            )

            # The burner's heat is a source on the gas row. The
            # shared builder is used by zones that do not fire,
            # so the term is added here rather than passed in.
            b[row - 1] += q_cell[i]

            # The air the jet entrains this cell arrives at the outer
            # stream's temperature (physics/flame.py).
            To_i = 3 * N + i
            E_i = float(fl["E"][i])
            if E_i > 0.0:
                cp_o = gas_outer.cp(To_iter[i])
                h_o = gas_outer.h(To_iter[i], T_ref)
                A[row - 1, To_i] -= E_i * cp_o
                b[row - 1] += E_i * (h_o - cp_o * To_iter[i])

            # ==================================================
            # SOLID ENERGY BALANCE
            # ==================================================

            radiation_solid_source = 0.0

            row = apply_solid_energy_balance(
                A,
                b,
                row,
                i,
                N,
                Ts_iter,
                T_ref,
                m_s_out_cells[i],
                m_s_in_cells[i],
                dm_gas_cells[i],
                cp_gas_s_cells[i],
                h_const_s_cells[i],
                V_cell,
                K_gs[i],
                K_ws[i],
                radiation_solid_source,
                reaction_q_cell[i],
                hs_in,
                Ds_face[i],
                Ds_face[i + 1],
                reaction_slope_cell[i],
                Ts_reaction[i],
                M_s_dt[i],
                hs_old[i],
                H_mass_stored[i],
            )

            # the outer air's convection to the bed (flame cells)
            if K_os[i] > 0.0:
                A[row - 1, Ts_i] += V_cell * K_os[i]
                A[row - 1, 3 * N + i] -= V_cell * K_os[i]

            # ==================================================
            # WALL ENERGY BALANCE
            # ==================================================

            A[row, Tg_i] += (
                V_cell * K_gw[i]
            )

            A[row, Ts_i] += (
                V_cell * K_ws[i]
            )

            A[row, Tw_i] += (
                -V_cell * K_gw[i]
                -V_cell * K_ws[i]
                -1.0 / R_total[i]
            )

            # Faz 5: the wall's radiative gains are inside
            # K_gw and K_ws now, so the only explicit term left
            # on this row is the ambient loss.
            b[row] = -burning.T_amb / R_total[i]

            # the outer air's convection to the wall (flame cells)
            if K_ow[i] > 0.0:
                A[row, 3 * N + i] += V_cell * K_ow[i]
                A[row, Tw_i] -= V_cell * K_ow[i]

            # Dynamic solve: gains - losses = C/dt (Tw - Tw_old).
            if transient_dt is not None:
                A[row, Tw_i] -= C_w_dt[i]
                b[row] -= C_w_dt[i] * Tw_old[i]

            row += 1

        # ==================================================
        # OUTER STREAM (physics/flame.py): the secondary air and
        # the seal leak around the jet,
        #   m_o,out h_o(To_i) + E h_o(To_i) - m_o,in h_o(To_up)
        #     + V K_os (To - Ts) + V K_ow (To - Tw) = 0;
        # once merged, To_i = Tc_i (no stream left).
        # ==================================================
        for i in range(N):
            r = 3 * N + i
            if not fl["flame"][i]:
                A[r, r] = 1.0
                A[r, i] = -1.0
                b[r] = 0.0
                continue
            cp_o = gas_outer.cp(To_iter[i])
            hc_o = gas_outer.h(To_iter[i], T_ref) - cp_o * To_iter[i]
            m_in_o = float(fl["m_o_in"][i])
            A[r, r] += m_in_o * cp_o + V_cell * (K_os[i] + K_ow[i])
            A[r, N + i] -= V_cell * K_os[i]
            A[r, 2 * N + i] -= V_cell * K_ow[i]
            b[r] -= m_in_o * hc_o
            if i == N - 1:
                b[r] += m_in_o * gas_outer.h(To_in, T_ref)
            else:
                cp_up = gas_outer.cp(To_iter[i + 1])
                A[r, 3 * N + i + 1] -= m_in_o * cp_up
                b[r] += m_in_o * (gas_outer.h(To_iter[i + 1], T_ref) - cp_up * To_iter[i + 1])

        # ==================================================
        # SOLVE LINEAR SYSTEM
        # ==================================================

        x_solution = np.linalg.solve(
            A,
            b
        )

        Tg_new = x_solution[:N]

        Ts_new = x_solution[
            N:2 * N
        ]

        Tw_new = x_solution[
            2 * N:3 * N
        ]

        To_new = x_solution[3 * N:4 * N]


        # ==================================================
        # CONVERGENCE MEASUREMENT
        #
        # tol/converged/error were assigned here and never
        # read, so the loop always ran all max_iter passes and
        # no convergence was ever verified. They were made
        # measurable first, deliberately without a break, so
        # that increment could stay bit-identical.
        #
        # This is the separate, later change that comment
        # promised: the break is now wired, matching the
        # calciner and the cooler, which have both stopped on
        # this test all along. It moves the answer at the 1e-7
        # level -- well under the 1e-3 K the plant loop itself
        # converges to -- and buys back the iterations spent
        # refining a field that had already stopped moving.
        # ==================================================

        # [K] and, for the coating, [m]: the freeze front must
        # have stopped moving too
        error = max(
            float(np.max(np.abs(Tg_new - Tg_iter))),
            float(np.max(np.abs(Ts_new - Ts_iter))),
            float(np.max(np.abs(Tw_new - Tw_iter))),
            float(np.max(np.abs(To_new - To_iter))),
            delta_error,
        )

        if not converged and error < tol:

            converged = True
            iterations_to_tol = iteration + 1

        # ==================================================
        # RELAXATION
        # ==================================================

        Tg_iter = (
            relaxation * Tg_new
            + (1.0 - relaxation) * Tg_iter
        )

        Ts_iter = (
            relaxation * Ts_new
            + (1.0 - relaxation) * Ts_iter
        )

        Tw_iter = (
            relaxation * Tw_new
            + (1.0 - relaxation) * Tw_iter
        )

        To_iter = (
            relaxation * To_new
            + (1.0 - relaxation) * To_iter
        )

        # ==================================================
        # CONVERGENCE
        # ==================================================

        if error < tol:

            break


    # ======================================================
    # STEADY-STATE TEMPERATURES
    # ======================================================

    Tg_ss = Tg_iter
    Ts_ss = Ts_iter
    Tw_ss = Tw_iter
    To_ss = To_iter

    # The flame at the converged state: the gas leaves through cell 0
    # as one stream (the jet must have taken up all the outer air).
    fl = flame_state(Tg_ss, To_ss)
    gas_cells = fl["gas_cells"]
    q_cell = fl["q"]
    if fl["m_outer_out"] > 0.0:
        raise RuntimeError(
            f"burning flame: {fl['m_outer_out']:.4g} kg/s of secondary air "
            "is still unmixed at the zone's gas outlet (L_mix > zone)"
        )
    Q_burning_nominal = Q_burning
    Q_burning = float(np.sum(q_cell))

    # ======================================================
    # OUTLET TEMPERATURES
    #
    # Gas flows from N-1 -> 0
    # Solid flows from 0 -> N-1
    # ======================================================

    Tg_in = state.Tg_burning_in
    Ts_in = state.Ts_burning_in

    # Outlet values are taken at the outlet FACE, not at the
    # last cell CENTRE. The face sits half a cell downstream
    # of that centre, so reading the centre biased every
    # handoff by O(dz) no matter how well the interior was
    # resolved. These are the same reconstructed values the
    # second-order flux actually transports out of the end
    # cells, so using them here keeps this energy balance
    # consistent with gas_phase.gas_enthalpy_out() and
    # solid_phase.solid_enthalpy_out(); reading the centres
    # instead would leak exactly that difference.
    #
    # The gas is reconstructed in enthalpy (its flux is
    # m_dot_g * h), so Hg_out comes straight from the face
    # enthalpy below and Tg_out is its inverse -- reporting
    # the outlet temperature the next zone actually sees.
    h_gas_out_face = outlet_face_value(
        h_gas_cells(Tg_ss),
        reverse=True,
    )

    # The gas leaves through cell 0's outflow face.
    Tg_out = gas_cells[0].T_from_h(
        h_gas_out_face,
        T_ref,
        T_ref,
        4000.0,
    )

    # The solid likewise, in enthalpy: the face enthalpy is what
    # the scheme transported, and Ts_out its inverse.
    hs_out_face = outlet_face_value(
        h_solid(Ts_ss, T_ref),
        reverse=False,
    )

    Ts_out = T_solid_from_h(hs_out_face, T_ref)

    # The wall does not advect, so it has no outlet face.
    Tw_out = Tw_ss[-1]

    # ======================================================
    # FINAL RADIATION
    # ======================================================

    # ======================================================
    # MECHANISM SPLIT AT THE SOLUTION
    #
    # Re-evaluated at the converged temperatures rather than
    # reusing the last iterate, and split with the SAME
    # conductances the matrix was assembled from, so D4 reports
    # the model's own numbers instead of a parallel calculation.
    #
    # Note which area each piece is charged on: the solid <-> wall
    # path is contact over the covered arc a_ws PLUS radiation
    # across the bed surface a_gs. Those are different areas, which
    # is precisely why they cannot share one lumped hv_ws.
    # ======================================================
    closure_ss = exchange_at(Tg_ss, To_ss, Ts_ss, Tw_ss, fl)

    K_gs = closure_ss["K_gs"]
    K_gw = closure_ss["K_gw"]
    K_ws = closure_ss["K_ws"]
    K_os = closure_ss["K_os"]
    K_ow = closure_ss["K_ow"]

    # Same re-evaluation for the loss network: the shell closes
    # on the CONVERGED hot face, not on the last iterate that
    # built the matrix. At the fixed point the two agree; making
    # the reported loss read the converged state is what keeps
    # the energy balance below from carrying the Picard gap.
    R_total, T_shell, shell_info = shell_closure(
        Tw_ss,
        wall,
        burning.T_amb,
        T_shell_guess=T_shell,
    )

    dT_gs = Tg_ss - Ts_ss
    dT_gw = Tg_ss - Tw_ss
    dT_ws = Ts_ss - Tw_ss

    # convection from the gas that touches the surfaces: the outer
    # air in the flame cells, the (merged) core elsewhere
    Qgs_conv = V_cell * (closure_ss["K_gs_conv"] * dT_gs
                         + K_os * (To_ss - Ts_ss))
    Qgs_rad = V_cell * closure_ss["K_gs_rad"] * dT_gs

    Qgw_conv = V_cell * (closure_ss["K_gw_conv"] * dT_gw
                         + K_ow * (To_ss - Tw_ss))
    Qgw_rad = V_cell * closure_ss["K_gw_rad"] * dT_gw

    # "conv" on this pair is CONTACT, not convection: the covered
    # wall touches the bed, it does not blow past it.
    Qws_conv = V_cell * closure_ss["K_ws_cont"] * dT_ws
    Qws_rad = V_cell * closure_ss["K_ws_rad"] * dT_ws

    Qgs = np.sum(Qgs_conv + Qgs_rad)
    Qgw = np.sum(Qgw_conv + Qgw_rad)
    Qws = np.sum(Qws_conv + Qws_rad)

    # ======================================================
    # WALL LOSS
    # ======================================================

    Q_wall_loss = np.sum(
        (
            Tw_ss - burning.T_amb
        ) / R_total
    )

    # ======================================================
    # GAS ENTHALPY BALANCE
    # ======================================================

    # Each end carries the flow that end actually has: the kiln
    # gas arrives as burner air plus fuel and leaves with the
    # calcination CO2 on top.
    # The two inlet streams: the jet (primary air + fuel, at ambient)
    # and the outer air (secondary + seal).
    Hg_in = (
        (m_primary + m_dot_fuel_kiln) * gas_core_in.h(Tc_in, T_ref)
        + m_outer_in * gas_outer.h(To_in, T_ref)
    )

    m_g_out_face = (
        m_dot_g_in
        + float(np.sum(dm_gas_cells))
    )

    # Taken from the reconstructed face enthalpy directly
    # rather than from h_gas(Tg_out): the two agree only to
    # the inversion tolerance of T_gas_from_h, and this is the
    # quantity the flux and the handoff both use.
    Hg_out = (
        m_g_out_face
        * h_gas_out_face
    )

    gas_energy_change = (
        Hg_out
        - Hg_in
    )

    # Energy carried across the phase boundary by the CO2, at
    # the bed temperature it left. A SOURCE for the gas and a
    # SINK of the same size for the solid, so it cancels in the
    # zone total and appears only in these two per-phase checks.
    H_phase_change = float(
        np.sum(
            dm_gas_cells
            * CO2_GAS.h(
                Ts_ss,
                T_ref,
            )
        )
    )

    gas_expected = (
        Q_burning
        - Qgs
        - Qgw
        + H_phase_change
    )

    gas_energy_balance = (
        gas_energy_change
        - gas_expected
    )

    # ======================================================
    # SOLID ENTHALPY BALANCE
    # ======================================================

    Hs_in = m_dot_s_in * hs_in

    # The bed discharges what is left after every cell has
    # finished calcining.
    m_s_out_face = (
        float(m_s_out_cells[-1])
        if dynamic
        else m_dot_s_in
        - float(np.sum(dm_gas_cells))
    )

    Hs_out = m_s_out_face * hs_out_face

    solid_energy_change = (
        Hs_out
        - Hs_in
    )

    solid_expected = (
        Qgs
        - Qws
        - H_phase_change
    )

    solid_energy_balance = (
        solid_energy_change
        - solid_expected
    )

    # ======================================================
    # TOTAL ENERGY BALANCE
    # ======================================================

    Burning_Q_sink = combustion.reaction_heat_sink(state)

    energy_in = (
        Hg_in
        + Hs_in
        + Q_burning
    )

    # Rate of change of the stored energy; zero in the steady
    # solve. Booked as an outflow so the zone balance still reads
    # in == out while the zone is heating or cooling.
    Q_stored_solid = float(
        np.sum(M_s_dt * (h_solid(Ts_ss, T_ref) - hs_old) + H_mass_stored)
    )
    Q_stored_wall = float(np.sum(C_w_dt * (Tw_ss - Tw_old)))

    state.Burning_mass_stored = (
        float(np.sum(train_step.stored_cells)) if dynamic else 0.0
    )

    state.Burning_solid_stored = Q_stored_solid
    state.Burning_wall_stored = Q_stored_wall

    energy_out = (
        Hg_out
        + Hs_out
        + Q_wall_loss
        + Burning_Q_sink
        + Q_stored_solid
        + Q_stored_wall
    )

    total_energy_balance = (
        energy_in
        - energy_out
    )

    burning.energy_in = float(energy_in)
    burning.energy_out = float(energy_out)
    burning.energy_residual = float(total_energy_balance)


    # ======================================================
    # PER-CELL MECHANISM SPLIT (DIAGNOSTIC)
    #
    # These six per-cell arrays were already being computed
    # here, one cell at a time, and then thrown away. They are
    # now published on state so the mechanism split can be
    # read without re-deriving it outside the solver.
    #
    # This block is pure bookkeeping: every term is built from
    # the already-converged Tg_ss/Ts_ss/Tw_ss and the same
    # K_* / q_*_rad_final used by the balance above, so it
    # cannot change the solution. The loop it replaces is the
    # vectorised form of the identical arithmetic.
    #
    # Sign convention, per cell, in W:
    #   Qgs_cells > 0  gas   -> solid
    #   Qgw_cells > 0  gas   -> wall
    #   Qws_cells > 0  solid -> wall
    #   Qloss_cells    wall  -> ambient (always >= 0 here)
    # ======================================================

    Qgs_rad_cells = Qgs_rad
    Qgw_rad_cells = Qgw_rad
    Qws_rad_cells = Qws_rad

    state.Burning_Qgs_conv_cells = Qgs_conv
    state.Burning_Qgw_conv_cells = Qgw_conv
    state.Burning_Qws_conv_cells = Qws_conv

    state.Burning_Qgs_rad_cells = Qgs_rad_cells
    state.Burning_Qgw_rad_cells = Qgw_rad_cells
    state.Burning_Qws_rad_cells = Qws_rad_cells

    state.Burning_Qgs_cells = Qgs_conv + Qgs_rad_cells
    state.Burning_Qgw_cells = Qgw_conv + Qgw_rad_cells
    state.Burning_Qws_cells = Qws_conv + Qws_rad_cells

    state.Burning_Qloss_cells = (
        Tw_ss - burning.T_amb
    ) / R_total

    state.Burning_q_fuel_cells = q_cell
    state.Burning_q_reaction_cells = reaction_q_cell

    # Energy the CO2 carries from the bed into the gas, at the
    # bed temperature it left. Published because the gas balance
    # is no longer closed by the fuel and the two transfer terms
    # alone: anything reconstructing it from the per-cell arrays
    # needs this term, and must read the SAME number the balance
    # used rather than recompute it.
    state.Burning_H_phase_change = H_phase_change

    # ======================================================
    # CLOSURE STATE (DIAGNOSTIC)
    #
    # The volumetric conductances and the interfacial area
    # densities that produced the split above. Published so
    # NTU and the wall-area identity a_ws + a_gw == 4/D can be
    # checked against the values the solver actually used,
    # rather than recomputed from config and assumed equal.
    # ======================================================

    # Per-cell now: Faz 5 made every conductance a function of the
    # local temperature, so a single float would be a zone average
    # masquerading as a coefficient. Diagnostics that want one number
    # take the mean explicitly.
    state.Burning_K_gs_cells = K_gs
    state.Burning_K_gw_cells = K_gw
    state.Burning_K_ws_cells = K_ws

    state.Burning_K_gs = float(np.mean(K_gs))
    state.Burning_K_gw = float(np.mean(K_gw))
    state.Burning_K_ws = float(np.mean(K_ws))

    state.Burning_a_gs = float(a_gs)
    state.Burning_a_gw = float(a_gw)
    state.Burning_a_ws = float(a_ws)

    # Faz 5 closure detail, for D4 and for the report.
    state.Burning_D_e = float(D_e)
    state.Burning_bed_angle = float(bed_angle)
    state.Burning_mean_beam_length = float(closure_ss["L_m"])
    state.Burning_eps_gas_cells = closure_ss["eps_gas"]
    state.Burning_p_rad_cells = p_rad_cells

    # Radiating species handed on to the transition zone. The gas
    # leaves at cell 0 (it flows N-1 -> 0), so that cell's outgoing
    # gas is what crosses the boundary. Published rather than
    # re-derived downstream so the two zones cannot disagree about
    # what is in the same stream.
    state.Burning_m_dot_CO2_gas_out = float(m_CO2_gas_cells[0])
    state.Burning_m_dot_H2O_gas_out = float(m_H2O_fuel)
    state.Burning_h_conv_gs_cells = closure_ss["h_conv_gs"]
    state.Burning_h_rad_gs_cells = closure_ss["h_rad_gs"]
    state.Burning_h_conv_gw_cells = closure_ss["h_conv_gw"]
    state.Burning_h_rad_gw_cells = closure_ss["h_rad_gw"]
    state.Burning_h_cont_ws_cells = closure_ss["h_cont_ws"]
    state.Burning_h_rad_sw_cells = closure_ss["h_rad_sw"]

    state.Burning_V_cell = float(V_cell)

    # ======================================================
    # SHELL STATE (Faz 6)
    #
    # The shell temperature is PUBLISHED, not left for a reader
    # to rebuild. D2 used to reconstruct it from a plane-wall
    # resistance ratio of its own making, which is how it came to
    # report 868 K for a wall the solver was running at 550 K.
    # R_total is per cell now, so the scalar below is an explicit
    # mean rather than a coefficient pretending to be one.
    # ======================================================
    state.Burning_R_total_cells = np.asarray(R_total, dtype=float)
    state.Burning_R_total = float(np.mean(R_total))

    state.Burning_T_shell_cells = np.asarray(T_shell, dtype=float)
    state.Burning_T_shell_max = float(np.max(T_shell))
    state.Burning_shell_h_ext = float(shell_info["h_ext_mean"])
    state.Burning_shell_h_conv = float(shell_info["h_conv_mean"])
    state.Burning_shell_h_rad = float(shell_info["h_rad_mean"])
    state.Burning_shell_flux = float(shell_info["flux_outer_mean"])
    state.Burning_shell_R_cond = float(np.mean(shell_info["R_cond"]))

    # The clinker coating (physics/coating.py): thickness [m], the
    # cell's case (0 no melt, 1 bare wall above the freezing point,
    # 2 coated, 3 at the bound) and the brick's hot face [K].
    state.Coating_delta_burning = np.asarray(delta_iter, dtype=float)
    state.Coating_state_burning = np.asarray(coating_state, dtype=int)
    state.Coating_T_brick_burning = np.asarray(T_brick, dtype=float)

    # Picard convergence, measured not enforced (see the loop).
    state.Burning_picard_max_iter = int(max_iter)
    state.Burning_picard_tol = float(tol)
    state.Burning_picard_error = float(error)
    state.Burning_picard_converged = bool(converged)
    state.Burning_picard_iterations_to_tol = iterations_to_tol

    # Capacity rates, for NTU. The gas side is evaluated at the
    # converged profile rather than at a single temperature,
    # since cp_gas varies by ~25% across this zone.
    state.Burning_C_solid = float(m_s_out_face * cp_solid(Ts_out))
    state.Burning_C_gas_cells = fl["mg_out"] * np.array(
        [g.cp(float(T)) for g, T in zip(gas_cells, Tg_ss)]
    )

    # The gas's composition, per cell and as it leaves through
    # cell 0: the transition takes the latter as its inlet.
    # mixed (core + outer) composition per cell; the gas leaves as one
    # stream through cell 0
    species_mixed = [
        add(fl["species"][i],
            {s_: AIR[s_] * float(fl["m_o_out"][i]) for s_ in SPECIES})
        for i in range(N)
    ]
    state.Burning_gas_species_cells = species_mixed
    state.Burning_gas_species_out = fl["species"][0]

    # The flame (physics/flame.py), for the report and the next solve.
    state.Burning_Tcore_cells = np.asarray(Tg_ss, dtype=float).copy()
    state.Burning_Touter_cells = np.asarray(To_ss, dtype=float).copy()
    state.Burning_m_core_cells = np.asarray(fl["mg_out"], dtype=float)
    state.Burning_m_outer_cells = np.asarray(fl["m_o_out"], dtype=float)
    state.Burning_entrained_cells = np.asarray(fl["E"], dtype=float)
    state.Burning_fuel_burnt_cells = np.asarray(fl["fuel_burnt_cum"], dtype=float)
    state.Burning_R_core_cells = np.asarray(fl["R_c"], dtype=float)
    state.Burning_eps_core_cells = np.asarray(closure_ss["eps_core"], dtype=float)
    state.Burning_kappa_particles_cells = np.asarray(fl["kappa_p"], dtype=float)
    state.Burning_x_O2_core_cells = np.asarray(fl["x_O2"], dtype=float)
    state.Burning_L_mix = (
        float(fl["L_mix"]) if fl["L_mix"] is not None else float("nan"))
    state.Burning_fuel_unburnt_out = float(fl["fuel_unburnt_out"])
    state.Burning_Q_burning_nominal = float(Q_burning_nominal)
    # The fuel's chemical energy that leaves the zone unburnt (its
    # mass leaves lumped as CO2, physics/flame.py): not released
    # anywhere downstream, so it is published as a loss, not hidden.
    state.Burning_Q_unburnt = float(Q_burning_nominal - Q_burning)
    state.Burning_To_in = float(To_in)
    state.Burning_Tc_in = float(Tc_in)

    # The temperature the rest of the twin reads per cell: the two
    # streams mixed at constant enthalpy (where the flame has two).
    Tg_mixed = np.array(Tg_ss, dtype=float)
    for i in range(N):
        m_o = float(fl["m_o_out"][i])
        if m_o > 0.0:
            m_c = float(fl["mg_out"][i])
            H = (m_c * gas_cells[i].h(float(Tg_ss[i]), T_ref)
                 + m_o * gas_outer.h(float(To_ss[i]), T_ref))
            Tg_mixed[i] = EquilibriumGasMixture(species_mixed[i]).T_from_h(
                H / (m_c + m_o), T_ref, 200.0, 4000.0)
    state.Burning_Tmixed_cells = Tg_mixed

    # ======================================================
    # HANDOFF FLUXES AND PER-CELL FLOWS
    #
    # Published here so Burning.apply() hands the cooler
    # exactly the flux this balance booked. Extrapolating the
    # product of two varying profiles is not the product of
    # their extrapolations, so re-deriving it from a cell-centre
    # array and a scalar flow would give a different number.
    # ======================================================

    state.Hgas_burning_out = float(Hg_out)
    state.Hsolid_burning_out = float(Hs_out)

    state.m_dot_s_burning_out = float(m_s_out_face)
    state.m_dot_g_burning_out = float(m_g_out_face)

    state.m_dot_s_burning_cells = m_s_out_cells.copy()
    state.m_dot_g_burning_cells = fl["mg_out"] + fl["m_o_out"]

    # ======================================================
    # RETURN
    # ======================================================

    return (
        Tg_mixed,
        Ts_ss,
        Tw_ss,
        Q_petcoke,
        Q_burning,
        energy_in,
        energy_out,
        total_energy_balance,
        Q_wall_loss,
    )
