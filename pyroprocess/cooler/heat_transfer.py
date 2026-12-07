import numpy as np

from physics.physics import heat_transfer
from physics.physics import outlet_face_value
from physics.shell import shell_closure
# The cooler's gas is ambient air from inlet to hood, so its
# enthalpy is NIST dry air (physics.gas_thermo), not the
# combustion-gas curve physics.h_gas, which runs 5-10 % high on
# air. Same names and signatures, so the rows read unchanged.
from physics.gas_thermo import AIR_MIXTURE

h_gas = AIR_MIXTURE.h
from physics.physics import h_solid
from physics.physics import T_solid_from_h

from chemistry import parcels

from . import gas_phase
from . import solid_phase


# ======================================================
# INSULATION FACTOR -- REMOVED (Faz 6)
#
# This zone used to scale its wall rows by a calibration
# factor of 0.27. It existed because the underlying loss
# model was a single plane layer with a constant external
# film and no outer radiation, which over-predicted the flux
# by roughly the reciprocal of that factor. The loss is now
# a cylindrical layer stack closing on a solved casing
# temperature (physics.shell), so there is nothing left for
# a calibration factor to correct, and both places that
# carried it now read 1/R_total directly.
# ======================================================


# ======================================================
# THERMAL STEP
#
# Moved from Cooler.thermal_step() (pyroprocess/cooler.py).
# Logic is unchanged; `self` was renamed to `cooler` since
# this is now a free function taking the owning Cooler
# instance explicitly. Gas-row and solid-row construction
# (including each side's own Dirichlet inlet row) is
# delegated to gas_phase/solid_phase, but the Picard loop,
# the wall-row assembly, and the final energy balance stay
# here since heat_transfer.py owns the overall gas-solid-wall
# heat transfer network (same split boundary used by
# pyroprocess/transition/heat_transfer.py and
# pyroprocess/burning/heat_transfer.py). Cooler's gas is now
# counter-current to the solid (secondary/tertiary air
# recuperation: cold air enters at the clinker-discharge end
# and exits hottest at the clinker-inlet end), matching the
# gas direction used by the Transition/Burning siblings. Its
# own row-assembly ARCHITECTURE (three separate blocked row
# loops: gas, then solid, then wall, each self-contained) is
# preserved exactly and is NOT converted to the interleaved,
# per-cell-driven formulation used by the Transition/Burning
# siblings -- only the flow direction changed.
# ======================================================
def cooler_dynamic(state):
    """A dynamic step with the clinker bed's train built
    (Twin.advance) and the kiln's discharge for this step."""

    return (
        getattr(state, "transient_dt", None) is not None
        and getattr(state, "cooler_train", None) is not None
        and getattr(state, "kiln_step_burning", None) is not None
    )


def thermal_step(cooler, Tg, Ts, Tw, state):

    # ======================================================
    # MASS FLOW
    # ======================================================

    m_dot_g = state.m_dot_air_cooler
    m_dot_s = state.m_dot_s

    N = cooler.N

    # ======================================================
    # DYNAMIC STEP: THE CLINKER BED AS A PARCEL TRAIN
    #
    # The grate carries the bed at the grate speed, so it is plug
    # flow with no reactions: the cooler's train (chemistry/
    # parcels.py, TransportReactor) takes what the kiln discharged
    # during the step and moves every parcel v dt along the grate.
    # It does not depend on the temperatures, so it is stepped once
    # here. What it gives the rows: the flow through each face, the
    # hold-up of each cell at both ends of the step, and so the
    # bed's dM/dt.
    # ======================================================
    dynamic = cooler_dynamic(state)

    if dynamic:
        # The kiln's discharge plus the kiln burner's ash, which
        # joins the clinker at the handoff (main: FUEL ASH).
        train_step = parcels.advance_train(
            state.cooler_train,
            parcels.with_inflow(
                state.kiln_step_burning.leaving,
                {"Minor": state.m_dot_ash_kiln},
                float(state.transient_dt),
            ),
            np.zeros(N),
            cooler.grate_speed / cooler.dz,
            float(state.transient_dt),
            parcels.TransportReactor,
        )

        state.cooler_step = train_step

        face_flow = train_step.face_flow
    else:
        face_flow = np.full(N + 1, float(m_dot_s))

    # ======================================================
    # BED GEOMETRY
    #
    # The exchanges act over the clinker BED, not over the casing:
    # V_cell is the bed's volume per cell, w h dz, and every area
    # is per unit of it (Cooler.bed_geometry). The bed is as deep
    # as the clinker flow makes it at the grate speed; at steady
    # state that is one depth along the whole grate.
    # ======================================================
    # From the FACE flows, not the parcels' hold-up: a cell holds
    # 8 or 9 parcels depending on where the step lands them, and
    # the depth the plug flow lays down at a point is the flux
    # there over rho w v. The hold-up stays exact in the storage
    # terms below.
    bed_depth_cells = np.array(
        [
            cooler.bed_depth(0.5 * (face_flow[i] + face_flow[i + 1]))
            for i in range(N)
        ]
    )

    V_cell, a_gw = cooler.bed_geometry(bed_depth_cells)
    a_gs = np.full(N, cooler.a_gs)
    a_ws = np.full(N, cooler.a_ws)

    state.Cooler_bed_depth_cells = bed_depth_cells
    state.Cooler_V_bed_cells = V_cell

    # Cross-flow: each grate segment draws its own fresh air
    # from its own fan box. m_dot_g stays as the TOTAL ambient
    # draw, which is what Hg_in below is built from and what the
    # global mass balance books; m_air_cells is how it is
    # distributed along the grate. See gas_phase.cooler_air_cells.
    m_air_cells = gas_phase.cooler_air_cells(cooler, state)

    # ======================================================
    # INLET BOUNDARY CONDITIONS
    # ======================================================

    Tg_in = state.Tg_cooler_in
    Ts_in = state.Ts_cooler_in

    # ======================================================
    # HEAT TRANSFER COEFFICIENTS
    # ======================================================

    # K_gs is rated per cell inside the Picard loop: the air
    # crosses the bed once (gas_phase.through_bed_hv_gs).
    K_gw = cooler.hv_gw * a_gw
    K_ws = cooler.hv_ws * a_ws

    # ======================================================
    # WALL THERMAL RESISTANCE
    # ======================================================

    # Faz 6: per cell, and refreshed inside the Picard loop from
    # the current hot face. This call only seeds the first pass.
    R_total, T_shell, shell_info = shell_closure(
        np.asarray(Tw, dtype=float),
        cooler.shell,
        cooler.T_amb,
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
    # Stored energy, dynamic solve only: the wall, as a lumped
    # lining (stack thickness x rho cp) on the hot-face node, and
    # the clinker bed on its parcel train's hold-up.
    transient_dt = getattr(state, "transient_dt", None)

    M_s_dt = np.zeros(N)
    hs_old = np.zeros(N)
    H_mass_stored = np.zeros(N)

    # The clinker's inlet enthalpy [J/kg]: the kiln's discharge
    # over the flow it discharged (Ts_in is its inverse).
    hs_in = h_solid(Ts_in, cooler.T_ref)

    if transient_dt is None:
        C_w_dt = np.zeros(N)
        Tw_old = np.zeros(N)
    else:
        C_w_dt = np.full(
            N,
            cooler.A_wall_cell
            * cooler.refractory_thickness
            * cooler.rho_wall
            * cooler.Cp_wall
            / transient_dt,
        )
        Tw_old = np.asarray(state.Tw_cooler_old, dtype=float)

    if dynamic:
        Ts_old = np.asarray(state.Ts_cooler_old, dtype=float)
        hs_old = h_solid(Ts_old, cooler.T_ref)

        # The bed's enthalpy on its exact hold-up, and the
        # enthalpy of the mass it gains: d(M h)/dt.
        M_s_dt = train_step.holdup_cells / transient_dt
        H_mass_stored = hs_old * train_step.stored_cells

        # The clinker enters with the flux the kiln discharged,
        # over the train's inlet face flow.
        hs_in = float(state.Hsolid_cooler_in) / float(face_flow[0])
        Ts_in = T_solid_from_h(hs_in, cooler.T_ref)

    max_iter = 100
    tol = max(
        1e-6,
        float(getattr(state, "inner_tolerance_hint", 0.0)),
    )
    relaxation = 0.5

    Tg_iter = np.asarray(
        Tg,
        dtype=float,
    ).copy()

    Ts_iter = np.asarray(
        Ts,
        dtype=float,
    ).copy()

    Tw_iter = np.asarray(
        Tw,
        dtype=float,
    ).copy()

    for iteration in range(max_iter):

        # --------------------------------------------------
        # Shell loss resistance at the current hot face
        # --------------------------------------------------

        R_total, T_shell, shell_info = shell_closure(
            Tw_iter,
            cooler.shell,
            cooler.T_amb,
            T_shell_guess=T_shell,
        )

        # --------------------------------------------------
        # Existing heat-transfer model
        # --------------------------------------------------

        hv_gs = gas_phase.through_bed_hv_gs(
            cooler,
            m_air_cells,
            Tg_iter,
            V_cell,
            a_gs,
        )

        K_gs = hv_gs * a_gs

        q_gs, q_gw, q_ws = heat_transfer(
            Tg=Tg_iter,
            Ts=Ts_iter,
            Tw=Tw_iter,
            hv_gs=hv_gs,
            hv_gw=cooler.hv_gw,
            hv_ws=cooler.hv_ws,
            a_gs=a_gs,
            a_gw=a_gw,
            a_ws=a_ws,
            zone=cooler.zone,
        )

        # ==================================================
        # LINEAR SYSTEM
        # ==================================================

        n_unknowns = 3 * N

        A = np.zeros(
            (n_unknowns, n_unknowns),
            dtype=float,
        )

        b = np.zeros(
            n_unknowns,
            dtype=float,
        )

        row = 0

        # ==================================================
        # GAS
        # ==================================================

        row = gas_phase.apply_gas_energy_balance(
            A,
            b,
            row,
            N,
            Tg_in,
            Tg_iter,
            Ts_iter,
            Tw_iter,
            cooler.T_ref,
            m_air_cells,
            V_cell,
            K_gs,
            K_gw,
            q_gs,
            q_gw,
        )

        # ==================================================
        # SOLID
        # ==================================================

        row = solid_phase.apply_solid_energy_balance(
            A,
            b,
            row,
            N,
            hs_in,
            Tg_iter,
            Ts_iter,
            Tw_iter,
            face_flow[1:] if dynamic else m_dot_s,
            face_flow[:-1] if dynamic else m_dot_s,
            V_cell,
            K_gs,
            K_ws,
            q_gs,
            q_ws,
            cooler.T_ref,
            M_dt=M_s_dt,
            hs_old=hs_old,
            H_mass_stored=H_mass_stored,
        )

        # ==================================================
        # WALL
        # ==================================================

        for i in range(N):

            gas_i = i
            solid_i = N + i
            wall_i = 2 * N + i

            # ----------------------------------------------
            # Q_gw + Q_ws - Q_loss = 0
            # ----------------------------------------------

            A[row, gas_i] += (
                V_cell[i] * K_gw[i]
            )

            A[row, solid_i] += (
                V_cell[i] * K_ws[i]
            )

            A[row, wall_i] += (
                -V_cell[i] * K_gw[i]
                -V_cell[i] * K_ws[i]
                -1.0 / R_total[i]
            )

            q_rad_gw = (
                q_gw[i]
                - K_gw[i] * (
                    Tg_iter[i]
                    - Tw_iter[i]
                )
            )

            q_rad_ws = (
                q_ws[i]
                - K_ws[i] * (
                    Ts_iter[i]
                    - Tw_iter[i]
                )
            )

            b[row] = (
                -V_cell[i] * (
                    q_rad_gw
                    + q_rad_ws
                )
                -cooler.T_amb / R_total[i]
            )

            # Dynamic solve: gains - losses = C/dt (Tw - Tw_old).
            if transient_dt is not None:
                A[row, wall_i] -= C_w_dt[i]
                b[row] -= C_w_dt[i] * Tw_old[i]

            row += 1

        # ==================================================
        # SOLVE
        # ==================================================

        solution = np.linalg.solve(
            A,
            b,
        )

        Tg_new = solution[:N]

        Ts_new = solution[N:2 * N]

        Tw_new = solution[2 * N:3 * N]

        # ==================================================
        # PICARD RELAXATION
        # ==================================================

        Tg_next = (
            relaxation * Tg_new
            + (1.0 - relaxation) * Tg_iter
        )

        Ts_next = (
            relaxation * Ts_new
            + (1.0 - relaxation) * Ts_iter
        )

        Tw_next = (
            relaxation * Tw_new
            + (1.0 - relaxation) * Tw_iter
        )

        error = max(
            np.max(
                np.abs(
                    Tg_next - Tg_iter
                )
            ),
            np.max(
                np.abs(
                    Ts_next - Ts_iter
                )
            ),
            np.max(
                np.abs(
                    Tw_next - Tw_iter
                )
            ),
        )

        Tg_iter = Tg_next
        Ts_iter = Ts_next
        Tw_iter = Tw_next

        if error < tol:
            break

    else:
        raise RuntimeError(
            "Cooler steady-state thermal solution "
            f"did not converge after {max_iter} iterations. "
            f"error={error:.6e} K"
        )

    # ======================================================
    # FINAL STATE
    # ======================================================

    Tg_ss = Tg_iter
    Ts_ss = Ts_iter
    Tw_ss = Tw_iter

    # ======================================================
    # FINAL HEAT TRANSFER
    # ======================================================

    # The coefficient the last assembled matrix used, so the
    # booked Q_gs is the exchange the rows actually carried.
    q_gs, q_gw, q_ws = heat_transfer(
        Tg=Tg_ss,
        Ts=Ts_ss,
        Tw=Tw_ss,
        hv_gs=hv_gs,
        hv_gw=cooler.hv_gw,
        hv_ws=cooler.hv_ws,
        a_gs=a_gs,
        a_gw=a_gw,
        a_ws=a_ws,
        zone=cooler.zone,
    )

    # q_* are volumetric [W/m3]
    Qgs = float(
        np.sum(q_gs * V_cell)
    )

    Qgw = float(
        np.sum(q_gw * V_cell)
    )

    Qws = float(
        np.sum(q_ws * V_cell)
    )

    # ======================================================
    # FINAL WALL LOSS
    #
    # Faz 6: the loss network is re-closed on the CONVERGED hot
    # face and the loss read straight off it, rather than handed
    # to a second implementation (physics.wall_losses) that could
    # drift from the matrix. The wall_mismatch guard further down
    # is what used to police that drift; it now compares the
    # matrix against the same R_total the matrix was built from,
    # so it degenerates to the Picard gap, which is what it was
    # really measuring all along.
    # ======================================================

    # Held before the re-solve overwrites it: this is the
    # resistance the LAST assembled matrix actually dissipated
    # through, and the wall_mismatch guard below needs it to stay
    # a test rather than an identity.
    R_total_matrix = R_total

    R_total, T_shell, shell_info = shell_closure(
        Tw_ss,
        cooler.shell,
        cooler.T_amb,
        T_shell_guess=T_shell,
    )

    Q_loss_cells = (Tw_ss - cooler.T_amb) / R_total

    wall_loss = float(np.sum(Q_loss_cells))

    wall_debug = {
        "R_cond": float(shell_info["R_cond"]),
        "R_ext": float(shell_info["R_ext_mean"]),
        "R_total": float(np.mean(R_total)),
        "h_ext": float(shell_info["h_ext_mean"]),
        "T_shell_mean": float(shell_info["T_shell_mean"]),
        "q_loss_mean": float(np.mean(Q_loss_cells / cooler.A_wall_cell)),
        "wall_loss_total": wall_loss,
        "A_wall": float(cooler.A_wall),
        "A_wall_cell": float(cooler.A_wall_cell),
        "V_bed": float(np.sum(V_cell)),
        "N": int(N),
    }

    state.Cooler_R_total_cells = np.asarray(R_total, dtype=float)
    state.Cooler_R_total = float(np.mean(R_total))

    state.Cooler_T_shell_cells = np.asarray(T_shell, dtype=float)
    state.Cooler_T_shell_max = float(np.max(T_shell))
    state.Cooler_shell_h_ext = float(shell_info["h_ext_mean"])
    state.Cooler_shell_h_conv = float(shell_info["h_conv_mean"])
    state.Cooler_shell_h_rad = float(shell_info["h_rad_mean"])
    state.Cooler_shell_flux = float(shell_info["flux_outer_mean"])
    state.Cooler_shell_R_cond = float(shell_info["R_cond"])

    # ======================================================
    # ENTHALPY
    # ======================================================

    Hg_in = (
        m_dot_g
        * float(
            h_gas(
                Tg_in,
                cooler.T_ref,
            )
        )
    )

    # The SOLID outlet is read at the outlet FACE, not the last
    # cell centre -- the same reconstructed value the
    # second-order flux actually transports out of the end cell,
    # and the same one solid_phase.solid_enthalpy_out() hands to
    # the next unit. Reading the centre would show up as a
    # spurious solid_gap in the decomposition below.
    #
    # The GAS has no outlet face. Under cross-flow each cell's
    # air leaves vertically through the hood at that cell's own
    # temperature, so the cooler has N gas outlets and the cell
    # CENTRES are the outlet states -- there is nothing half a
    # cell downstream to reconstruct towards. Taken through
    # gas_phase.gas_enthalpy_out rather than re-derived here, so
    # this and the three split streams cooler.py publishes
    # cannot drift apart.
    Hg_out = gas_phase.gas_enthalpy_out(
        cooler,
        Tg_ss,
        state,
    )

    Hs_in = (face_flow[0] if dynamic else m_dot_s) * hs_in

    # The clinker leaving the grate: in a dynamic step, the flux
    # through the outlet face, not what the kiln discharged.
    m_dot_s_out = float(face_flow[-1]) if dynamic else m_dot_s

    state.Cooler_m_dot_s_out = m_dot_s_out

    Hs_out = m_dot_s_out * outlet_face_value(
        h_solid(Ts_ss, cooler.T_ref),
        reverse=False,
    )

    # ======================================================
    # ENERGY BALANCE
    # ======================================================

    energy_in = (
        Hg_in
        + Hs_in
    )

    # Rate of change of the stored energy; zero when steady.
    Q_stored_wall = float(np.sum(C_w_dt * (Tw_ss - Tw_old)))
    Q_stored_solid = float(
        np.sum(
            M_s_dt * (h_solid(Ts_ss, cooler.T_ref) - hs_old)
            + H_mass_stored
        )
    )

    state.Cooler_wall_stored = Q_stored_wall
    state.Cooler_solid_stored = Q_stored_solid
    state.Cooler_stored_energy_change = Q_stored_wall + Q_stored_solid

    # The bed's dM/dt [kg/s], for the plant's mass chain.
    state.Cooler_mass_stored = (
        float(np.sum(train_step.stored_cells)) if dynamic else 0.0
    )

    energy_out = (
        Hg_out
        + Hs_out
        + wall_loss
        + Q_stored_wall
        + Q_stored_solid
    )

    total_energy_balance = (
        energy_in
        - energy_out
    )

    # ======================================================
    # RESIDUAL DECOMPOSITION (DIAGNOSTIC)
    #
    # Summing the discrete rows of the linear system accounts
    # for the reported residual exactly:
    #
    #     R = -gas_gap - solid_gap + wall_mismatch
    #
    # Nothing else survives: the K_gs/K_gw/K_ws terms cancel
    # identically between the rows and the fluxes. Every cell
    # i = 0..N-1 now carries a gas row, a solid row and a
    # wall row, so the sums below run over the whole array.
    #
    # gas_gap  Closure gap of the gas rows, evaluated at the
    #          converged state against the final fluxes. Zero
    #          at the exact fixed point. Under cross-flow the
    #          enthalpy-linearized rows (gas_phase.py) do not
    #          telescope -- there is no chain to telescope
    #          along -- they simply ADD to
    #          sum_i m_air[i]*h(Tg_i) - m_total*h(Tg_in), which
    #          is exactly Hg_out - Hg_in above with no
    #          reconstruction in between. Counter-current needed
    #          an outlet-face reconstruction matched to a van
    #          Leer correction to make the same statement true;
    #          this is structurally exact instead. What is left
    #          is the Picard gap, bounded by `tol`.
    #
    # solid_gap  Same for the solid rows, written in h_solid on
    #          per-face flows, so they telescope exactly too;
    #          again only the Picard gap remains.
    #
    # wall_mismatch  The wall rows dissipate through the
    #          R_total of the LAST Picard iterate; the reported
    #          wall_loss re-closes the same network on the
    #          converged hot face. At the fixed point the two
    #          iterates coincide, so this is the Picard gap of
    #          the wall row and nothing else.
    #
    # This block is purely additive: it reads the converged
    # state and changes no equation, boundary condition or
    # returned value.
    # ======================================================

    gas_gap = (
        Hg_out
        - Hg_in
        + float(
            np.sum(
                V_cell
                * (
                    q_gs
                    + q_gw
                )
            )
        )
    )

    solid_gap = (
        Hs_out
        - Hs_in
        + Q_stored_solid
        - float(
            np.sum(
                V_cell
                * (
                    q_gs
                    - q_ws
                )
            )
        )
    )

    wall_loss_matrix = float(
        np.sum(
            (Tw_ss - cooler.T_amb)
            / R_total_matrix
        )
    )

    wall_mismatch = (
        wall_loss_matrix
        - wall_loss
    )

    residual_decomposition_check = (
        -gas_gap
        - solid_gap
        + wall_mismatch
        - total_energy_balance
    )

    cooler.residual_gas_gap = float(
        gas_gap
    )

    cooler.residual_solid_gap = float(
        solid_gap
    )

    cooler.residual_wall_mismatch = float(
        wall_mismatch
    )

    cooler.residual_decomposition_check = float(
        residual_decomposition_check
    )

    # ======================================================
    # STORE DIAGNOSTICS
    # ======================================================

    cooler.energy_in = float(
        energy_in
    )

    cooler.energy_out = float(
        energy_out
    )

    cooler.energy_residual = float(
        total_energy_balance
    )

    # ======================================================
    # RETURN
    # ======================================================

    return (
        Tg_ss,
        Ts_ss,
        Tw_ss,
        wall_loss,
        wall_debug,
        Qgs,
        Qgw,
        Qws,
        energy_in,
        energy_out,
        total_energy_balance,
    )
