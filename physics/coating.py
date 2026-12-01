"""
The rotary kiln's clinker coating.

TWO MODELS, cfg kiln_coating.model:

  "shell_target" (the twin's, user 1 Dec 2026): a PRESCRIBED coating.
      Where the bed carries melt, the coating is as thick as it must be
      to hold the steel shell at the temperature a kiln is run at to
      keep its coating, 190-220 C (Goshayeshi & Kerdar Poor 2016,
      Energy Power Eng. 8, citing Bokaian 1994; Ravindran & Krishnan,
      as cited by Qasim 2025, Chalmers): kiln_coating.shell_temperature.
      This is the coating-estimator inversion of Sadighi et al. 2011
      (Can. J. Chem. Eng. 89, 116) run with the operating target in
      place of a scanner reading. It is NOT a prediction: the shell
      temperature becomes an input in those cells, and the coating
      the thickness that delivers it. Why: the freeze front below
      cannot stand anywhere the bed is above T_f. The single wall node
      is near-adiabatic (Tw ~ the K-weighted mean of gas and bed), so
      Tw >= Ts > T_f in every melt cell. A face held at T_f would take
      in 10-37x what brick and shell can pass, about 68 MW summed,
      the whole kiln firing (1 Dec 2026). The 1D gas-side model cannot
      say what keeps real coating up (its loss criterion is open).

  "freeze_front" (30 Nov 2026), kept for comparison; described below.

The freeze front:

The coating is clinker melt frozen onto the brick. Its hot face sits at
the melt's freezing point (the Stefan condition): where the bed carries
melt and the wall under it is colder than that, melt freezes on and the
coating thickens until the conduction out through coating, brick, steel
and the external film carries exactly the heat the gas and the bed put
into a hot face at the freezing point; where the bare wall is already
hotter than the freezing point, no coating can stand.

Per cell, with q_in the heat [W] the gas and the bed put into a wall
whose hot face is at T_f,

    q_in = (T_f - T_amb) / (R_coat(delta) + R_rest)
    R_coat(delta) = ln(r_b / (r_b - delta)) / (2 pi k_c L_cell)

r_b being the brick's hot face and R_rest the brick, the steel and the
external film (physics.shell.shell_closure at the brick's hot face).
The cases are complementary, not clamps:

    no melt in the bed (Ts <= T_f)        delta = 0 (nothing to freeze)
    the bare wall cannot hold T_f         delta = 0, Tw > T_f (reported)
    q_in <= 0 or delta > delta_max        delta = delta_max
    otherwise                             delta from the balance, Tw = T_f

T_f is the twin's own melt onset, physics.physics.MELT_T_ONSET, so the
coating freezes where the bed's melt model starts. delta_max is the
thickest coating that stands on a turning kiln (yaml
kiln.coating_max_t).

Steady solves only: delta follows the balance at once. A dynamic step
holds the coating it starts with (the kiln zones' heat_transfer): a
moving front needs a Stefan growth ODE that books the latent heat of
the melt that freezes or melts back (physics.physics.MELT_LATENT is the
twin's) and the clinker it takes from or gives to the bed; without it
mass and energy would not be conserved. In a steady state both are
zero.

delta_max stands in for mechanical shedding: a cell whose bed carries
melt over a wall still below T_f at delta_max (the burner end, where
the 1D gas is cold) would keep freezing; on a turning kiln the coating
breaks off instead, which is not modelled. The wall loss there depends
on the bound.

The gas and the bed see each zone's MEAN free bore (main.Twin.run),
the wall its own per-cell bore: the exchange areas per cell are those
of the mean bore, ~12 % high in a cell at delta_max (4.20 m against a
4.70 m mean), a few per cent low in a bare one. Affected: the local
delta, Tw and the split of the loss along the zone; energy still
closes.

Excluded too: coating from alkali / sulphate condensation (the
transition zone's), rings, melt infiltration into the brick, a
different thickness under the bed and over the free arc; and the
onset is a switch at Ts = T_f, not scaled by the bed's melt fraction.
"""

import numpy as np

from physics.physics import MELT_T_ONSET
from physics.shell import shell_closure

T_FREEZE = MELT_T_ONSET  # K

# per-cell state (both models). BARE_ABOVE_FREEZE: freeze front, the
# bare wall cannot hold T_f; shell target, the bare wall's shell is
# already at or below the target (the wall too cool to need coating).
NO_MELT = 0
BARE_ABOVE_FREEZE = 1
COATED = 2
AT_MAX = 3


def shell_target_thickness(
    Tw,
    Ts,
    base,
    T_amb,
    delta_max,
    conductivity,
    T_shell_target,
    T_melt=T_FREEZE,
    iterations=80,
):
    """
    The coating [m] per cell that holds the shell at T_shell_target
    under a hot face (the coating's surface) at Tw, where the bed
    carries melt (Ts > T_melt). Returns (delta, state, T_brick).

    The brick's hot face T_b* that puts the BARE stack's shell at the
    target is found by bisection on shell_closure (T_shell rises
    monotonically with the hot face); the flux is then
    q = (T_b* - T_amb) / R_rest(T_b*), and the coating carries it
    from Tw down to T_b*:

        R_coat = (Tw - T_b*) / q
        delta  = r (1 - exp(-2 pi k L R_coat))

    R_coat <= 0 (Tw <= T_b*) leaves the cell bare, delta > delta_max
    puts it at delta_max (shell above the target).
    """

    Tw = np.asarray(Tw, dtype=float)
    Ts = np.asarray(Ts, dtype=float)
    N = Tw.shape[0]

    if not 0.0 < delta_max < base.r_inner:
        raise ValueError(
            f"coating: delta_max must be in (0, {base.r_inner}) m, "
            f"got {delta_max}"
        )
    if not T_shell_target > T_amb:
        raise ValueError("coating: the shell target must be above ambient")

    delta = np.zeros(N)
    state = np.full(N, NO_MELT, dtype=int)
    T_brick = np.full(N, np.nan)

    melt = Ts > T_melt
    if not np.any(melt):
        return delta, state, T_brick

    # bisection for the bare stack's hot face whose shell is the target
    lo = np.full(N, T_shell_target)          # hot face >= shell
    hi = np.full(N, 4000.0)
    T_shell = None
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        _, T_shell, _ = shell_closure(mid, base, T_amb, T_shell_guess=T_shell)
        above = T_shell > T_shell_target
        hi = np.where(above, mid, hi)
        lo = np.where(above, lo, mid)
    T_b = 0.5 * (lo + hi)
    R_rest, _, _ = shell_closure(T_b, base, T_amb, T_shell_guess=T_shell)
    q = (T_b - T_amb) / R_rest

    R_coat = (Tw - T_b) / q
    bare = melt & (R_coat <= 0.0)
    coated = melt & ~bare
    r = base.r_inner
    d = r * (1.0 - np.exp(-2.0 * np.pi * conductivity * base.L_cell
                          * np.where(coated, R_coat, 0.0)))
    over = coated & (d > delta_max)

    delta = np.where(coated, np.minimum(d, delta_max), 0.0)
    state = np.where(bare, BARE_ABOVE_FREEZE, state)
    state = np.where(coated, COATED, state)
    state = np.where(over, AT_MAX, state)
    T_brick = np.where(coated & ~over, T_b, np.nan)
    return delta, state, T_brick


def freeze_front_thickness(
    q_in,
    Ts,
    base,
    T_amb,
    delta_max,
    conductivity,
    T_freeze=T_FREEZE,
    max_iter=60,
    tol=1.0e-9,
):
    """
    The coating thickness per cell [m] and its state.

    q_in       [W] per cell into a hot face at T_freeze (gas and bed)
    Ts         [K] bed temperature per cell (melt where Ts > T_freeze)
    base       physics.shell.ShellGeometry of the bare stack, its
               r_inner the brick's hot face
    T_amb      [K]
    delta_max  [m]
    conductivity  [W/(m K)] the coating's

    Returns (delta, state, T_brick): T_brick the brick's hot face [K]
    where a coating stands (NaN elsewhere).
    """

    q_in = np.asarray(q_in, dtype=float)
    Ts = np.asarray(Ts, dtype=float)
    N = q_in.shape[0]

    if not 0.0 < delta_max < base.r_inner:
        raise ValueError(
            f"coating: delta_max must be in (0, {base.r_inner}) m, "
            f"got {delta_max}"
        )

    delta = np.zeros(N)
    state = np.full(N, NO_MELT, dtype=int)
    T_brick = np.full(N, np.nan)

    melt = Ts > T_freeze
    cold = melt & (q_in <= 0.0)
    delta[cold] = delta_max
    state[cold] = AT_MAX

    hot = melt & (q_in > 0.0)

    if np.any(hot):

        q = q_in[hot]

        # The brick's hot face carrying q to the ambient through the
        # bare stack: T_b = T_amb + q R_rest(T_b). R_rest moves only
        # with the external film, so the fixed point contracts fast.
        T_b = T_amb + q * base.R_cond
        T_shell = None

        for _ in range(max_iter):
            R_rest, T_shell, _ = shell_closure(
                T_b, base, T_amb, T_shell_guess=T_shell
            )
            T_b_new = T_amb + q * R_rest
            step = float(np.max(np.abs(T_b_new - T_b)))
            T_b = T_b_new
            if step < tol:
                break
        else:
            raise RuntimeError(
                "coating: the brick hot face did not converge "
                f"(last step {step:.3e} K)"
            )

        bare = T_b >= T_freeze
        R_coat = np.where(bare, 0.0, (T_freeze - T_b) / q)
        r = base.r_inner
        d = r * (1.0 - np.exp(-2.0 * np.pi * conductivity * base.L_cell * R_coat))

        st = np.where(bare, BARE_ABOVE_FREEZE, COATED)
        over = d > delta_max
        d = np.where(over, delta_max, d)
        st = np.where(over, AT_MAX, st)

        delta[hot] = d
        state[hot] = st
        T_brick[hot] = np.where(bare, np.nan, T_b)

    return delta, state, T_brick


def coated_wall(zone, delta):
    """zone.shell (the bare stack at the brick bore) with a coating of
    delta [m] per cell (physics.shell.ShellGeometry.with_coating)."""

    from physics.shell import KILN_COATING as C

    return zone.shell.with_coating(
        delta, C["conductivity"], C["density"] * C["specific_heat"]
    )


def solve_coating(zone, closure, Tg, Ts, V_cell, K_ow=None, To=None, Tw=None):
    """The kiln zone's coating at the current Picard iterate, by the
    zone's model (zone.coating_model). shell_target: from the wall's
    hot face Tw (shell_target_thickness). freeze_front:
    the heat the gas and the bed put into a hot face at T_FREEZE, from
    the iterate's own exchange coefficients (closure K_gw, K_ws, per
    unit volume), then freeze_front_thickness. Returns (delta, state,
    T_brick)."""

    from physics.shell import KILN_COATING as C

    if zone.coating_model == "shell_target":
        return shell_target_thickness(
            Tw, Ts, zone.shell, zone.T_amb, zone.coating_max_t,
            C["conductivity"], zone.coating_shell_T,
        )
    if zone.coating_model != "freeze_front":
        raise ValueError(f"unknown kiln_coating.model {zone.coating_model!r}")

    q_in = V_cell * (
        np.asarray(closure["K_gw"]) * (np.asarray(Tg) - T_FREEZE)
        + np.asarray(closure["K_ws"]) * (np.asarray(Ts) - T_FREEZE)
    )
    # the burner's outer air stream, where the flame has one
    # (physics/flame.py): its convection to the wall at To
    if K_ow is not None:
        q_in = q_in + V_cell * np.asarray(K_ow) * (np.asarray(To) - T_FREEZE)
    return freeze_front_thickness(
        q_in, Ts, zone.shell, zone.T_amb, zone.coating_max_t,
        C["conductivity"],
    )


def initial_delta(state, zone_name, N):
    """The previous solve's coating (warm start), or none."""

    d = getattr(state, f"Coating_delta_{zone_name}", None)
    if d is None or np.shape(d) != (N,):
        return np.zeros(N)
    return np.asarray(d, dtype=float).copy()


def effective_flow_bore(D_brick, delta):
    """The zone's mean free bore [m] inside the coating: the diameter
    of the cylinder of the same volume, 2 sqrt(mean((D_brick/2 -
    delta)^2))."""

    r = 0.5 * D_brick - np.asarray(delta, dtype=float)
    return 2.0 * float(np.sqrt(np.mean(r * r)))
