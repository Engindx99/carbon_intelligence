"""
Clinker moduli, the linear constraint rows they become, the oxide
composition of a mix and of its clinker, and the Bogue calculation.

MODULI (Lea & Parker 1935, as used by Taylor, Cement Chemistry, 2nd
ed., 1997; C = CaO, S = SiO2, A = Al2O3, F = Fe2O3, mass fractions)

  LSF = C / (2.8 S + 1.18 A + 0.65 F)
  SM  = S / (A + F)
  AM  = A / F

Each is a ratio of two linear functions of the oxides, num / den. MgO
is not in the LSF: the Lea & Parker form holds for MgO up to ~2 % of
the clinker; the correction above that is not applied.

BASIS INVARIANCE. A ratio of oxides does not change with the basis
(as received, dry, ignited): the basis scales numerator and
denominator alike. The moduli of a raw meal and of its clinker are the
same, as long as nothing joins the clinker that was not in the meal
(fuel ash; see clinker_oxides).

LINEAR ROWS. The oxides of a mix are linear in its proportions x
(rawmix.analysis, dry basis): o_k = sum_i x_i a_ik. A modulus target
t therefore becomes one linear homogeneous equation in x,

  num(o) - t den(o) = sum_i x_i [num(a_i) - t den(a_i)] = 0

exactly, not by linearisation: modulus_row. With sum x_i = 1, three
targets and four materials make a square linear system (rawmix.solve).
A band t_lo <= M <= t_hi becomes two linear inequalities the same way.
The row's residual is den(o) times the modulus error, not the error
itself, so rawmix.solve only ever sets rows to zero, never minimises
their residuals.
"""
import numpy as np

from rawmix.oxides import MOLAR_MASS, OXIDES

# Each modulus as (numerator, denominator): {oxide: coefficient}.
MODULI = {
    "LSF": ({"CaO": 1.0}, {"SiO2": 2.8, "Al2O3": 1.18, "Fe2O3": 0.65}),
    "SM": ({"SiO2": 1.0}, {"Al2O3": 1.0, "Fe2O3": 1.0}),
    "AM": ({"Al2O3": 1.0}, {"Fe2O3": 1.0}),
}


def _linear(o, coeffs):
    return sum(c * o[k] for k, c in coeffs.items())


def modulus(name, o):
    """Modulus `name` (LSF, SM, AM) of oxides `o` (any one basis)."""
    num, den = MODULI[name]
    d = _linear(o, den)
    if d <= 0.0:
        raise ValueError(f"{name}: denominator {d:.6g} not positive")
    return _linear(o, num) / d


def lsf(o):
    return modulus("LSF", o)


def sm(o):
    return modulus("SM", o)


def am(o):
    return modulus("AM", o)


def moduli(o):
    return {name: modulus(name, o) for name in MODULI}


def modulus_terms(name, materials):
    """(num, den): arrays of the modulus's numerator and denominator
    for each material's oxides, so that for a mix x the modulus is
    (num @ x) / (den @ x)."""
    num, den = MODULI[name]
    return (
        np.array([_linear(a, num) for a in materials], dtype=float),
        np.array([_linear(a, den) for a in materials], dtype=float),
    )


def modulus_row(name, target, materials):
    """Row g with g @ x = 0 exactly when the mix x has modulus
    `target`: g_i = num(a_i) - target den(a_i)."""
    num, den = modulus_terms(name, materials)
    return num - float(target) * den


def mix_composition(x, analyses):
    """Dry oxides [kg/kg], LOI_d and unanalysed remainder of the mix of
    RawMaterialAnalysis objects in dry mass proportions x (sum 1)."""
    x = np.asarray(x, dtype=float)
    if x.shape != (len(analyses),):
        raise ValueError("mix: one proportion per material")
    if abs(x.sum() - 1.0) > 1e-9:
        raise ValueError(f"mix: proportions sum to {x.sum():.12g}, not 1")
    oxides = {ox: float(sum(xi * a.dry[ox] for xi, a in zip(x, analyses))) for ox in OXIDES}
    LOI_d = float(sum(xi * a.LOI_d for xi, a in zip(x, analyses)))
    unanalysed = float(sum(xi * a.unanalysed for xi, a in zip(x, analyses)))
    return oxides, LOI_d, unanalysed


def clinker_oxides(oxides_d, LOI_d, ash=None, ash_per_meal=0.0):
    """Oxide mass fractions of the clinker [kg/kg] burned from a dry
    meal with oxides `oxides_d` and loss on ignition LOI_d, plus
    `ash_per_meal` kg of fuel ash (oxides `ash`, mass fractions) taken
    up per kg of dry meal. The twin burns an ash-free fuel, so its
    clinker has ash_per_meal = 0; the term is here so a fuel with ash
    shifts the moduli where it should.

    Fractions of the clinker MASS, (1 - LOI_d) + ash_per_meal per kg of
    dry meal: they sum to less than 1 by the meal's unanalysed
    remainder, which is not spread over the oxides."""
    if not 0.0 <= LOI_d < 1.0:
        raise ValueError(f"clinker: LOI {LOI_d:.6g} outside [0, 1)")
    if ash_per_meal < 0.0:
        raise ValueError("clinker: ash_per_meal negative")
    if ash_per_meal > 0.0 and ash is None:
        raise ValueError("clinker: ash_per_meal given without the ash's oxides")
    ash = ash or {}
    mass = (1.0 - LOI_d) + ash_per_meal
    return {
        ox: (oxides_d.get(ox, 0.0) + ash_per_meal * ash.get(ox, 0.0)) / mass
        for ox in OXIDES
    }


def bogue(clinker, free_CaO=0.0):
    """Potential phase composition [kg/kg of clinker] by Bogue's
    calculation, from the clinker's oxide mass fractions.

    The stoichiometry itself, not the rounded coefficients: all Fe2O3
    in C4AF, the rest of the Al2O3 in C3A, the CaO left (less the free
    lime) shared between C3S and C2S so that all SiO2 is taken:

      C4AF = F M_C4AF / M_F
      C3A  = (A - F M_A / M_F) M_C3A / M_A
      n3 = c - 2 s,  n2 = 3 s - c   (c, s: mol of the remaining CaO, SiO2)

    which is the ASTM C150 form (C3S = 4.071 C - 7.600 S - 6.718 A
    - 1.430 F, C2S = 2.867 S - 0.7544 C3S, C3A = 2.650 A - 1.692 F,
    C4AF = 3.043 F) with exact coefficients, and the same phase order
    as chemistry.alite.lime_budget, so it is the end point of the
    twin's own clinker reactions at complete conversion.

    Assumes ideal, pure phases: no solid solution, no minor oxides in
    them, sulfate ignored (the twin has none). Phases are not clipped:
    a negative C2S means more CaO than the four phases can take (LSF
    above ~1), a negative C3S means less than C2S needs. AM below
    M_A / M_F (0.638) leaves no Al2O3 for C3A and needs the C2F form,
    which is not implemented: ValueError."""
    M = MOLAR_MASS
    C = clinker["CaO"] - free_CaO
    S, A, F = clinker["SiO2"], clinker["Al2O3"], clinker["Fe2O3"]

    A_c3a = A - F * M["Al2O3"] / M["Fe2O3"]
    if A_c3a < 0.0:
        raise ValueError(
            f"bogue: AM {A / F:.4f} below {M['Al2O3'] / M['Fe2O3']:.4f}; the C2F case is not implemented"
        )
    C4AF = F * M["C4AF"] / M["Fe2O3"]
    C3A = A_c3a * M["C3A"] / M["Al2O3"]

    C_left = C - 4.0 * F * M["CaO"] / M["Fe2O3"] - 3.0 * A_c3a * M["CaO"] / M["Al2O3"]
    c = C_left / M["CaO"]
    s = S / M["SiO2"]
    return {
        "C3S": (c - 2.0 * s) * M["C3S"],
        "C2S": (3.0 * s - c) * M["C2S"],
        "C3A": C3A,
        "C4AF": C4AF,
    }
