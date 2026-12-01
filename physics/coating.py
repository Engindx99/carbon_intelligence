"""
The rotary kiln's clinker coating as a freeze front (user, 30 Nov 2026).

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

# freeze_front_thickness's per-cell state
NO_MELT = 0
BARE_ABOVE_FREEZE = 1
COATED = 2
AT_MAX = 3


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


def solve_coating(zone, closure, Tg, Ts, V_cell, K_ow=None, To=None):
    """The freeze front for a kiln zone at the current Picard iterate:
    the heat the gas and the bed put into a hot face at T_FREEZE, from
    the iterate's own exchange coefficients (closure K_gw, K_ws, per
    unit volume), then freeze_front_thickness. Returns (delta, state,
    T_brick)."""

    from physics.shell import KILN_COATING as C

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
