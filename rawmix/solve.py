"""
Raw mix proportioning: the dry mass proportions x of the raw materials
that give the clinker its moduli.

WHICH METHOD WHEN

  solve_exact    n materials, n - 1 modulus targets (four materials and
                 LSF, SM, AM; three and two of them): the square linear
                 system of rawmix.moduli's rows and sum x = 1. One
                 solution or none.
  solve_lp       any n; modulus BANDS, feeder bounds, oxide limits on
                 the clinker, a cost per kg of dry material to minimise
                 (linear programming, HiGHS). Equal band ends are
                 equality rows, so with four materials and three exact
                 targets it finds solve_exact's mix.
  solve_nearest  the targets cannot be met (a solution with x_i < 0, or
                 fewer materials than targets + 1): the mix with x >= 0
                 that meets the targets in order of priority (LSF, SM,
                 AM), each as closely as the ones before it allow.

NEGATIVE PROPORTIONS ARE NOT CLIPPED. A square system whose solution
has x_i < 0 says the targets lie outside what these materials can make
(outside the cone their compositions span); clipping x_i to zero would
quietly deliver other moduli. solve_exact reports it as 'infeasible'
with the unclipped x, solve_lp as 'infeasible', and solve_nearest gives
the closest reachable moduli with their residuals.

SCALE. The moduli are ratios, homogeneous of degree 0 in x: any
positive multiple of a mix has the same moduli. sum x = 1 only fixes
the scale, and a modulus held at M is the homogeneous row num - M den = 0.

BASIS. x is on the DRY basis of rawmix.analysis (the basis the oxides
and the LOI are held on). MixResult.x_as_received converts it to the
proportions a weigh feeder sees, which needs each material's moisture.
"""
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog

from rawmix.moduli import MODULI, mix_composition, modulus_terms, moduli

# Order of the moduli in rows and results.
MODULUS_ORDER = ("LSF", "SM", "AM")


@dataclass(frozen=True)
class MixResult:
    status: str                     # exact | optimal | nearest | infeasible | singular | failed
    names: tuple                    # material names, the order of x
    x: np.ndarray | None            # dry mass proportions, sum 1 (unclipped)
    moduli: dict | None = None      # the mix's moduli
    residuals: dict | None = None   # achieved - target
    cond: float | None = None       # condition number of the row-scaled system
    sensitivity: dict | None = None # modulus -> dx/dt
    cost: float | None = None       # cost x per kg dry mix
    message: str = ""
    analyses: tuple = field(default=(), repr=False)

    @property
    def ok(self):
        return self.status in ("exact", "optimal")

    def x_as_received(self):
        """Proportions as received (weigh feeders): x_i / (1 - M_ar,i),
        normalised. Needs every material's moisture."""
        if self.x is None:
            raise ValueError("mix: no proportions")
        M = []
        for a in self.analyses:
            if a.M_ar is None:
                raise ValueError(f"mix: {a.name} has no stated moisture")
            M.append(a.M_ar)
        wet = self.x / (1.0 - np.asarray(M))
        return wet / wet.sum()


def _ordered(targets):
    unknown = set(targets) - set(MODULI)
    if unknown:
        raise ValueError(f"mix: unknown modulus {sorted(unknown)} (one of {MODULUS_ORDER})")
    return [m for m in MODULUS_ORDER if m in targets]


def _mix_moduli(x, analyses):
    o, _, _ = mix_composition(x, analyses)
    return moduli(o)


def _residuals(achieved, targets):
    return {m: achieved[m] - float(targets[m]) for m in _ordered(targets)}


def solve_exact(analyses, targets):
    """The mix of len(targets) + 1 materials that meets the modulus
    targets {LSF|SM|AM: value} exactly (status 'exact'), or 'infeasible'
    (some x_i < 0, x returned unclipped), or 'singular'."""
    names = tuple(a.name for a in analyses)
    order = _ordered(targets)
    n = len(analyses)
    if n != len(order) + 1:
        raise ValueError(
            f"mix: {n} materials need {n - 1} modulus targets for a square system, got {len(order)}"
        )
    dry = [a.dry for a in analyses]

    rows, dens = [], []
    for m in order:
        num, den = modulus_terms(m, dry)
        rows.append(num - float(targets[m]) * den)
        dens.append(den)
    A = np.vstack(rows + [np.ones(n)])
    b = np.zeros(n)
    b[-1] = 1.0

    # Row scaling changes neither the solution nor the residual's zero,
    # only the condition number, which is reported on the scaled matrix.
    scale = np.abs(A).max(axis=1)
    scale[scale == 0.0] = 1.0
    As = A / scale[:, None]
    cond = float(np.linalg.cond(As))
    try:
        x = np.linalg.solve(As, b / scale)
    except np.linalg.LinAlgError:
        return MixResult("singular", names, None, cond=cond, analyses=tuple(analyses),
                         message="the materials cannot separate the targets")

    # d/dt_j of A x = b: A dx/dt_j = den_j . x in row j
    Ainv_cols = np.linalg.solve(A, np.eye(n))
    sensitivity = {m: Ainv_cols[:, j] * float(dens[j] @ x) for j, m in enumerate(order)}

    if np.any(x < 0.0):
        return MixResult("infeasible", names, x, cond=cond, sensitivity=sensitivity,
                         analyses=tuple(analyses),
                         message="a negative proportion: the targets are outside what these materials can make")
    achieved = _mix_moduli(x, analyses)
    return MixResult("exact", names, x, achieved, _residuals(achieved, targets), cond,
                     sensitivity, analyses=tuple(analyses))


def solve_lp(analyses, bands, cost=None, bounds=None, clinker_max=None):
    """Least-cost mix (linear programming, HiGHS).

    bands        {LSF|SM|AM: (lo, hi)}; lo == hi is an equality
    cost         per kg of DRY material, one per material (default 0:
                 any feasible mix)
    bounds       per material (lo, hi) dry proportion (default (0, 1))
    clinker_max  {oxide: max mass fraction in the clinker}; linear,
                 because o_k <= c (1 - LOI) is sum_i x_i [a_ik - c (1 - LOI_i)] <= 0
    """
    names = tuple(a.name for a in analyses)
    n = len(analyses)
    dry = [a.dry for a in analyses]
    c = np.zeros(n) if cost is None else np.asarray(cost, dtype=float)
    if c.shape != (n,):
        raise ValueError("mix: one cost per material")

    A_ub, b_ub, A_eq, b_eq = [], [], [np.ones(n)], [1.0]
    for m in _ordered(bands):
        lo, hi = (float(v) for v in bands[m])
        if lo > hi:
            raise ValueError(f"mix: {m} band ({lo}, {hi}) inverted")
        num, den = modulus_terms(m, dry)
        if lo == hi:
            A_eq.append(num - lo * den)
            b_eq.append(0.0)
        else:
            A_ub.append(-(num - lo * den))    # num - lo den >= 0
            b_ub.append(0.0)
            A_ub.append(num - hi * den)       # num - hi den <= 0
            b_ub.append(0.0)
    for ox, cmax in (clinker_max or {}).items():
        A_ub.append(np.array([a.dry[ox] - float(cmax) * (1.0 - a.LOI_d) for a in analyses]))
        b_ub.append(0.0)

    res = linprog(
        c,
        A_ub=np.vstack(A_ub) if A_ub else None,
        b_ub=np.asarray(b_ub) if b_ub else None,
        A_eq=np.vstack(A_eq),
        b_eq=np.asarray(b_eq),
        bounds=bounds if bounds is not None else [(0.0, 1.0)] * n,
        method="highs",
    )
    if res.status == 2:
        return MixResult("infeasible", names, None, analyses=tuple(analyses), message=res.message)
    if res.status != 0:
        return MixResult("failed", names, None, analyses=tuple(analyses), message=res.message)
    x = np.asarray(res.x, dtype=float)
    return MixResult("optimal", names, x, _mix_moduli(x, analyses), cost=float(c @ x),
                     analyses=tuple(analyses), message=res.message)


def _feasible_lp(n, A_eq, b_eq, bounds, cost=None):
    return linprog(
        np.zeros(n) if cost is None else cost,
        A_eq=np.vstack(A_eq), b_eq=np.asarray(b_eq), bounds=bounds, method="highs",
    )


def _modulus_range(num, den, A_hom, bounds):
    """(min, max) of (num @ x) / (den @ x) over sum x = 1, the bounds and
    the homogeneous rows A_hom x = 0: two linear programs after Charnes
    & Cooper (Naval Res. Logist. Q. 9 (1962) 181). With y = s x,
    s = 1 / (den @ x): optimise num @ y on den @ y = 1, A_hom y = 0,
    sum y = s, lo s <= y <= hi s, s >= 0; then the ratio is num @ y."""
    n = len(num)
    lo = np.array([b[0] for b in bounds], dtype=float)
    hi = np.array([b[1] for b in bounds], dtype=float)
    A_eq = [np.append(den, 0.0), np.append(np.ones(n), -1.0)]
    A_eq += [np.append(r, 0.0) for r in A_hom]
    b_eq = [1.0, 0.0] + [0.0] * len(A_hom)
    I = np.eye(n)
    A_ub = np.vstack([np.hstack([-I, lo[:, None]]), np.hstack([I, -hi[:, None]])])
    b_ub = np.zeros(2 * n)
    out = []
    for sign in (1.0, -1.0):
        r = linprog(sign * np.append(num, 0.0), A_ub=A_ub, b_ub=b_ub,
                    A_eq=np.vstack(A_eq), b_eq=np.asarray(b_eq),
                    bounds=[(0.0, None)] * (n + 1), method="highs")
        if r.status != 0:
            raise ValueError(f"mix: modulus range not found ({r.message})")
        out.append(sign * r.fun)
    return out[0], out[1]


def solve_nearest(analyses, targets, priority=MODULUS_ORDER, cost=None, bounds=None):
    """The mix whose moduli come as close to the targets as these
    materials allow, the targets taken in order of `priority` (default
    LSF, then SM, then AM): each is met exactly if it can be with the
    ones before it held; if not, it is held at the nearest value it can
    reach, the end of its attainable range (two linear programs,
    _modulus_range). Any freedom left is spent on the least cost.

    Lexicographic, not weighted least squares: with weights, one
    unreachable target pulls the reachable ones off (Smith's limestone,
    clay and sand with AM 1.6, which needs iron, give LSF 4.2 at equal
    weights), and weights that prevent it are arbitrary. LSF goes first
    because it sets the lime the clinker must combine, SM next.

    Every modulus is held by a homogeneous linear row
    num - M den = 0 (rawmix.moduli), so each stage is a linear program.
    Status 'nearest'; the residuals say how far each modulus is off."""
    names = tuple(a.name for a in analyses)
    order = [m for m in priority if m in targets]
    if set(order) != set(_ordered(targets)):
        raise ValueError(f"mix: priority {priority} does not cover the targets {sorted(targets)}")
    n = len(analyses)
    dry = [a.dry for a in analyses]
    bounds = bounds if bounds is not None else [(0.0, 1.0)] * n

    held = []                                  # rows num - M den
    for m in order:
        num, den = modulus_terms(m, dry)
        t = float(targets[m])
        trial = _feasible_lp(n, [np.ones(n)] + held + [num - t * den], [1.0] + [0.0] * (len(held) + 1), bounds)
        if trial.status == 0:
            held.append(num - t * den)
            continue
        M_min, M_max = _modulus_range(num, den, held, bounds)
        held.append(num - (M_max if t > M_max else M_min) * den)

    res = _feasible_lp(n, [np.ones(n)] + held, [1.0] + [0.0] * len(held), bounds,
                       None if cost is None else np.asarray(cost, dtype=float))
    if res.status != 0:
        return MixResult("failed", names, None, analyses=tuple(analyses), message=res.message)
    x = np.asarray(res.x, dtype=float)
    achieved = _mix_moduli(x, analyses)
    c = None if cost is None else float(np.asarray(cost, dtype=float) @ x)
    return MixResult("nearest", names, x, achieved, _residuals(achieved, targets), cost=c,
                     analyses=tuple(analyses), message=res.message)
