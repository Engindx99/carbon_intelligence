"""
Condensed-phase thermochemistry of the twin's solid and liquid species,
and the reaction enthalpies built from it by Kirchhoff's law.

    H(T)  = dfH(298.15 K) + int_298.15^T Cp dT + sum of transitions crossed
    dH_r(T) = sum_i nu_i H_i(T)                  (Kirchhoff, exactly)
    dG_r(T) = sum_i nu_i [H_i(T) - T S_i(T)]

H is ABSOLUTE (formation enthalpy included), J/mol, on the same datum
as physics.gas_equilibrium.species_h (NIST-JANAF: the elements in their
standard states at 298.15 K, 1 bar). CO2 and H2O(g) are taken from
there, not copied, so a reaction that releases gas closes on the same
numbers the gas side uses.

DATA, one primary source per species, chosen so that the species that
react with each other come from one simultaneous regression where one
exists (Haas, Robinson & Hemingway fitted lime, quartz, corundum, the
Ca2SiO4 polymorphs and Ca3SiO5 together, constrained by the reaction
calorimetry and the phase equilibria between them):

  species       dfH298     S298     Cp form, range [K]          source
                kJ/mol   J/(mol K)
  CaO lime     -635.094   38.100   HRH, 200-1800                 [1]
  SiO2 alpha   -910.699   41.460   HRH, 200-844                  [1]
       beta    at 844 K, dH_trs 0.764 kJ/mol; HRH, 844-1800      [1]
  Al2O3        -1675.711  50.917   HRH, 200-1800                 [1]
  Ca2SiO4 beta -2306.697  126.719  HRH, fit 200-1000 (larnite)   [1]
       alpha'  at 970 K,  dH_trs 1.528 kJ/mol; HRH, fit 950-1750 [1]
       alpha   at 1710 K, dH_trs 14.390 kJ/mol; HRH, fit 1650-1800
       (stable: beta to 970 K, alpha' 970-1710 K, alpha above)   [1]
  Ca3SiO5      -2933.130  168.600  HRH, 200-1800, polymorphs     [1]
                                   averaged by the source
  kaolinite    -4119.8    205.0    HRH, 200-1000                 [1]
  CaCO3 calcite -1207.4   91.71    RH,  298-1200                 [2]
  Fe2O3 hematite -825.503 87.400   JANAF table (Cp linear between [3]
                                   nodes), 298-2500; transitions
                                   950 K (0.669 kJ/mol), 1050 K (0)
  Ca3Al2O6     -3587.8    205.9    RH form, 298-1800             [4]
  Ca4Al2Fe2O10 -5076.016  427.28   RH form, 298-1863             [4]
  H2O liquid   -285.830   69.95    NIST Shomate, 298-500         [5]
  CaSO4 anhydrite -1434.4 107.4    RH,  298-1000                 [6]

  [1] Haas, Robinson & Hemingway, J. Phys. Chem. Ref. Data 10 (1981)
      575, doi:10.1063/1.555645 (NIST reprint srd.nist.gov/jpcrdreprint/
      1.555645.pdf), read 7 Dec 2026. Their eq (1):
        Cp = a1/T^2 + a3/T^0.5 + a5 + 2 a6 T + a7 T^2
        H - H298 = -a1/T + a2 + 2 a3 T^0.5 + a5 T + a6 T^2 + a7 T^3/3
        S = -a1/(2T^2) - 2 a3/T^0.5 + a4 + a5 ln T + 2 a6 T + a7 T^2/2
      a2 and a4 are the source's integration constants; here only the
      Cp part is used and each phase is anchored to dfH298 / S298 (the
      first phase) or to the phase below plus dH_trs (the others), so
      a2 and a4 are not needed. The anchors this produces reproduce the
      dfH of the high phases in Hanein et al. 2020's tables (alpha'
      -2309.710, alpha -2317.614, beta quartz -911.268 kJ/mol), which
      tests/test_thermo_data.py checks.
  [2] Robie & Hemingway, USGS Bulletin 2131 (1995), carbonates table:
        Cp = A1 + A2 T + A3/T^2 + A4/T^0.5 + A5 T^2
      calcite A1 99.72, A2 2.692e-2, A3 -2.158e6. dfH and S from the
      same bulletin's 298.15 K table.
  [3] NIST-JANAF Thermochemical Tables, 4th ed. (Chase 1998), table
      Fe-030, janaf.nist.gov/tables/Fe-030.txt.
  [4] Hanein, Glasser & Bannerman, Cement and Concrete Research 132
      (2020) 106043, supplementary file S2 (eprints.whiterose.ac.uk/
      159379). The file's columns are unlabelled; they are
        H - H298 = C1 T + C2 1e-3 T^2 + C3 1e5 / T + C4
      i.e. Cp = C1 + 2 C2 1e-3 T - C3 1e5 / T^2, identified because C4
      makes H(298.15) vanish to 3 J/mol (C3A) and 0.2 J/mol (C4AF), and
      C3A then gives Cp(298) = 209.8 J/(mol K). Neither phase is in [1],
      and no second source was at hand to check their Cp against:
      their dH(T) rests on [4] alone (tests check the form, not the
      data). They enter only C3A/C4AF formation, ~0.1-0.4 MW.
  [5] NIST Chemistry WebBook, water, condensed phase (Chase 1998).
  [6] Robie & Hemingway, USGS Bulletin 2131 (1995): dfH, S and the
      Cp equation (A1 372.8, A2 -0.1574, A3 1.695e6, A4 -4330.8,
      A5 7.99e-5, 298-1000 K; from Robie, Russell-Robinson &
      Hemingway 1989), p. 285 and the sulfate Cp table, read 8 Dec
      2026; they give Cp 101.23 / 160.04 J/(mol K) at 298.15 / 1000 K,
      which the equation reproduces. Held above 1000 K (the calciner
      runs ~1150 K; anhydrite II -> I is near 1470 K, in the kiln).
      JANAF has no CaSO4 table.

The gases CO2, H2O, SO2 and O2 are read from physics.gas_equilibrium
(NIST-JANAF Shomate), so the sulfation CaO + SO2 + 1/2 O2 -> CaSO4
closes on the gas side's own numbers.

LIQUID WATER EXISTS ONLY UP TO ITS BOILING POINT. At the kiln's ~1 atm
the meal's free moisture cannot be liquid above 373.15 K, so the drying
reaction takes its liquid at min(T, 373.15 K) (REACTIONS, third field):
the water evaporates at its boiling point and the vapour is carried to
T as gas. Taking the liquid itself to T instead -- a liquid that does
not exist -- would extrapolate its Cp of ~84 J/(mol K) and turn the
evaporation enthalpy negative near 1400 K.

OUTSIDE A SOURCE'S RANGE Cp is held at its value at the range end.
This is an extrapolation, stated here and not hidden: the reactions
are evaluated wherever their rate is, and a few species meet
temperatures their data do not cover -- calcite above 1200 K (it is
gone by then), kaolinite above 1000 K (dehydroxylated by ~900 K),
Ca2SiO4 and Ca3SiO5 above 1800 K (the flame-side bed). Holding Cp
keeps H continuous and monotone; the polynomials themselves can turn
over outside their fit (the source warns of exactly that for the
clays).

KNOWN SPREAD. [1] puts the CaO + alpha'-Ca2SiO4 = Ca3SiO5 equilibrium
at 1622.76 K "calculated", with 10.834 kJ/mol for FORMING Ca3SiO5
there (endothermic; decomposition is -10.834). Its own coefficients,
as used here, give a formation dH of +10.03 kJ/mol and dG -0.68
kJ/mol at that temperature (dG = 0 near 1520 K, the 1250 C lower stability limit of alite that cement
texts quote). The 0.8 kJ/mol is ~5 % of the small alite enthalpy and
is left as the source's own inconsistency. [1]'s tabulated row for
alpha'->alpha reads a 13.89 kJ/mol jump against the 14.390 kJ/mol and
8.415 J/(mol K) of its summary; 14.390 = 1710 K x 8.415 is used (an
equilibrium transition must satisfy dH = T dS; the row is an OCR or
print slip).

EXCLUDED: the gamma-Ca2SiO4 (Ca olivine) branch -- the bed forms beta /
alpha' / alpha, and gamma only appears when clinker cools slowly below
~770 K; the individual Ca3SiO5 polymorphs (the source averages them);
the melt (taken in physics.h_solid as a lumped latent heat). SI units
throughout: T in K, H in J/mol, S and Cp in J/(mol K).
"""

import bisect
import math

from physics.gas_equilibrium import _SHOMATE_FULL
from physics.gas_equilibrium import R_GAS
from physics.gas_equilibrium import species_h as _gas_h_raw
from physics.gas_equilibrium import species_s as _gas_s_raw


T_REF = 298.15  # K


# ======================================================
# HEAT-CAPACITY FORMS
#
# Each gives cp(T) and the two indefinite integrals the enthalpy and
# entropy need, I_H = int cp dT and I_S = int cp/T dT, with any
# constant: only their differences are used.
# ======================================================
class HRH:
    """Haas, Robinson & Hemingway (1981) eq (1), a1 a3 a5 a6 a7."""

    def __init__(self, a1, a3, a5, a6, a7):
        self.a1, self.a3, self.a5, self.a6, self.a7 = a1, a3, a5, a6, a7

    def cp(self, T):
        return (self.a1 / (T * T) + self.a3 / math.sqrt(T) + self.a5
                + 2.0 * self.a6 * T + self.a7 * T * T)

    def I_H(self, T):
        return (-self.a1 / T + 2.0 * self.a3 * math.sqrt(T) + self.a5 * T
                + self.a6 * T * T + self.a7 * T ** 3 / 3.0)

    def I_S(self, T):
        return (-self.a1 / (2.0 * T * T) - 2.0 * self.a3 / math.sqrt(T)
                + self.a5 * math.log(T) + 2.0 * self.a6 * T
                + 0.5 * self.a7 * T * T)


class RH:
    """Robie & Hemingway (1995): A1 + A2 T + A3/T^2 + A4/T^0.5 + A5 T^2."""

    def __init__(self, A1, A2=0.0, A3=0.0, A4=0.0, A5=0.0):
        self.A1, self.A2, self.A3, self.A4, self.A5 = A1, A2, A3, A4, A5

    def cp(self, T):
        return (self.A1 + self.A2 * T + self.A3 / (T * T)
                + self.A4 / math.sqrt(T) + self.A5 * T * T)

    def I_H(self, T):
        return (self.A1 * T + 0.5 * self.A2 * T * T - self.A3 / T
                + 2.0 * self.A4 * math.sqrt(T) + self.A5 * T ** 3 / 3.0)

    def I_S(self, T):
        return (self.A1 * math.log(T) + self.A2 * T
                - self.A3 / (2.0 * T * T) - 2.0 * self.A4 / math.sqrt(T)
                + 0.5 * self.A5 * T * T)


def hanein_s2(C1, C2, C3):
    """Hanein et al. (2020) file S2 coefficients as an RH form (see [4])."""

    return RH(C1, A2=2.0 * C2 * 1.0e-3, A3=-C3 * 1.0e5)


class Shomate:
    """NIST Shomate, t = T/1000: A + B t + C t^2 + D t^3 + E/t^2."""

    def __init__(self, A, B, C, D, E):
        self.c = (A, B, C, D, E)

    def cp(self, T):
        A, B, C, D, E = self.c
        t = T * 1.0e-3
        return A + t * (B + t * (C + t * D)) + E / (t * t)

    def I_H(self, T):
        A, B, C, D, E = self.c
        t = T * 1.0e-3
        return 1000.0 * (A * t + B * t * t / 2.0 + C * t ** 3 / 3.0
                         + D * t ** 4 / 4.0 - E / t)

    def I_S(self, T):
        A, B, C, D, E = self.c
        t = T * 1.0e-3
        return (A * math.log(t) + B * t + C * t * t / 2.0
                + D * t ** 3 / 3.0 - E / (2.0 * t * t))


class Tabulated:
    """Cp linear in T between tabulated nodes (a JANAF table).

    I_H and I_S are exact for that piecewise-linear Cp."""

    def __init__(self, nodes):
        self.T = [float(T) for T, _ in nodes]
        self.c = [float(c) for _, c in nodes]
        self._H = [0.0]
        self._S = [0.0]
        for k in range(len(self.T) - 1):
            self._H.append(self._H[-1] + self._seg_H(k, self.T[k + 1]))
            self._S.append(self._S[-1] + self._seg_S(k, self.T[k + 1]))

    def _ab(self, k):
        T0, T1 = self.T[k], self.T[k + 1]
        b = (self.c[k + 1] - self.c[k]) / (T1 - T0)
        return self.c[k] - b * T0, b

    def _seg_H(self, k, T):
        a, b = self._ab(k)
        T0 = self.T[k]
        return a * (T - T0) + 0.5 * b * (T * T - T0 * T0)

    def _seg_S(self, k, T):
        a, b = self._ab(k)
        T0 = self.T[k]
        return a * math.log(T / T0) + b * (T - T0)

    def _k(self, T):
        return min(max(bisect.bisect_right(self.T, T) - 1, 0), len(self.T) - 2)

    def cp(self, T):
        a, b = self._ab(self._k(T))
        return a + b * T

    def I_H(self, T):
        k = self._k(T)
        return self._H[k] + self._seg_H(k, T)

    def I_S(self, T):
        k = self._k(T)
        return self._S[k] + self._seg_S(k, T)


# ======================================================
# A PHASE: a Cp form on its source range [T_lo, T_hi]. Outside the
# range Cp is held at its end value (see the module docstring), which
# extends I_H linearly and I_S logarithmically.
# ======================================================
class Phase:

    def __init__(self, form, T_lo, T_hi):
        self.form = form
        self.T_lo = float(T_lo)
        self.T_hi = float(T_hi)

    def cp(self, T):
        return self.form.cp(min(max(T, self.T_lo), self.T_hi))

    def I_H(self, T):
        f = self.form
        if T > self.T_hi:
            return f.I_H(self.T_hi) + f.cp(self.T_hi) * (T - self.T_hi)
        if T < self.T_lo:
            return f.I_H(self.T_lo) + f.cp(self.T_lo) * (T - self.T_lo)
        return f.I_H(T)

    def I_S(self, T):
        f = self.form
        if T > self.T_hi:
            return f.I_S(self.T_hi) + f.cp(self.T_hi) * math.log(T / self.T_hi)
        if T < self.T_lo:
            return f.I_S(self.T_lo) + f.cp(self.T_lo) * math.log(T / self.T_lo)
        return f.I_S(T)


# ======================================================
# A SPECIES: its stable-phase chain. The first phase holds 298.15 K
# and is anchored there to dfH298 and S298; each later phase starts
# at its transition temperature, anchored to the phase below plus
# the transition enthalpy (and dH_trs / T_trs of entropy). H is then
# continuous except for exactly dH_trs at each transition.
# ======================================================
class Species:

    def __init__(self, name, M, dfH, S298, phases, transitions=()):
        """phases: [Phase, ...]; transitions: [(T_trs, dH_trs), ...],
        one fewer than phases, ascending. M in kg/mol."""

        if len(transitions) != len(phases) - 1:
            raise ValueError(f"{name}: one transition between each two phases")

        self.name = name
        self.M = float(M)
        self.phases = list(phases)
        self.T_trs = [float(T) for T, _ in transitions]
        self.dH_trs = [float(h) for _, h in transitions]

        # (T_anchor, H_anchor, S_anchor) of each phase.
        self._anchor = [(T_REF, float(dfH), float(S298))]
        for k, (T, dH) in enumerate(zip(self.T_trs, self.dH_trs)):
            H_below = self._H_on(k, T)
            S_below = self._S_on(k, T)
            self._anchor.append((T, H_below + dH, S_below + dH / T))

    def _phase(self, T):
        return bisect.bisect_right(self.T_trs, T)

    def _H_on(self, k, T):
        T0, H0, _ = self._anchor[k]
        p = self.phases[k]
        return H0 + p.I_H(T) - p.I_H(T0)

    def _S_on(self, k, T):
        T0, _, S0 = self._anchor[k]
        p = self.phases[k]
        return S0 + p.I_S(T) - p.I_S(T0)

    def H(self, T):
        return self._H_on(self._phase(T), T)

    def S(self, T):
        return self._S_on(self._phase(T), T)

    def cp(self, T):
        return self.phases[self._phase(T)].cp(T)

    def phase_dfH(self, k):
        """dfH298 of phase k extrapolated back along its own Cp
        POLYNOMIAL (not the held-Cp extension): the 'hypothetical
        298.15 K' formation enthalpy that sources tabulate for a
        high-temperature phase."""
        T0, H0, _ = self._anchor[k]
        f = self.phases[k].form
        return H0 + f.I_H(T_REF) - f.I_H(T0)


# ======================================================
# DATA (see the module docstring for sources)
# ======================================================
_JANAF_FE2O3 = (
    # (T [K], Cp [J/(mol K)]), JANAF Fe-030; phase I to 950 K
    (298.15, 103.763), (300.0, 104.182), (400.0, 120.123),
    (500.0, 131.796), (600.0, 141.168), (700.0, 149.729),
    (800.0, 158.218), (900.0, 166.490), (950.0, 170.570),
)
_JANAF_FE2O3_III = (
    (1050.0, 140.407), (1100.0, 140.775), (1200.0, 141.511),
    (1300.0, 142.248), (1400.0, 142.984), (1500.0, 143.720),
    (1600.0, 144.566), (1700.0, 145.266), (1800.0, 145.780),
    (1900.0, 146.231), (2000.0, 146.789), (2100.0, 147.277),
    (2200.0, 147.695), (2300.0, 148.044), (2400.0, 148.323),
    (2500.0, 148.532),
)

SPECIES = {
    "CaO": Species(
        "CaO", 0.056079, -635.094e3, 38.100,
        [Phase(HRH(-2.55577e5, -4.31990e2, 7.16851e1,
                   -3.08248e-3, 2.23862e-6), 200.0, 1800.0)],
    ),
    "SiO2": Species(
        "SiO2", 0.060085, -910.699e3, 41.460,
        [Phase(HRH(0.0, -7.77338e2, 8.32101e1, 1.09962e-2, 0.0), 200.0, 844.0),
         Phase(HRH(0.0, 0.0, 5.89107e1, 5.0208e-3, 0.0), 844.0, 1800.0)],
        transitions=[(844.0, 0.764e3)],
    ),
    "Al2O3": Species(
        "Al2O3", 0.101961, -1675.711e3, 50.917,
        [Phase(HRH(0.0, -2.46518e3, 2.33004e2, -1.95913e-2, 9.44410e-6),
               200.0, 1800.0)],
    ),
    "C2S": Species(
        "C2S", 0.172239, -2306.697e3, 126.719,
        [Phase(HRH(0.0, -2.094286e3, 2.496890e2, 0.0, 0.0), 200.0, 1000.0),
         Phase(HRH(0.0, 0.0, 1.616203e2, 0.0, 1.889700e-5), 950.0, 1750.0),
         Phase(HRH(0.0, 0.0, 1.996000e2, 0.0, 0.0), 1650.0, 1800.0)],
        transitions=[(970.0, 1.528e3), (1710.0, 14.390e3)],
    ),
    "C3S": Species(
        "C3S", 0.228317, -2933.130e3, 168.600,
        [Phase(HRH(-6.525972e4, -2.766085e3, 3.339197e2, -2.325287e-3, 0.0),
               200.0, 1800.0)],
    ),
    "kaolinite": Species(
        "kaolinite", 0.258160, -4119.8e3, 205.0,
        [Phase(HRH(1.49195e6, -8.27864e3, 7.49175e2, -6.77102e-2, 0.0),
               200.0, 1000.0)],
    ),
    "CaCO3": Species(
        "CaCO3", 0.100087, -1207.4e3, 91.71,
        [Phase(RH(99.72, 2.692e-2, -2.158e6), 298.15, 1200.0)],
    ),
    "Fe2O3": Species(
        "Fe2O3", 0.159688, -825.503e3, 87.400,
        [Phase(Tabulated(_JANAF_FE2O3), 298.15, 950.0),
         Phase(Tabulated(((950.0, 150.624), (1050.0, 150.624))), 950.0, 1050.0),
         Phase(Tabulated(_JANAF_FE2O3_III), 1050.0, 2500.0)],
        transitions=[(950.0, 0.669e3), (1050.0, 0.0)],
    ),
    "C3A": Species(
        "C3A", 0.270193, -3587.8e3, 205.9,
        [Phase(hanein_s2(260.57952, 9.58136, 50.24984), 298.15, 1800.0)],
    ),
    "C4AF": Species(
        "C4AF", 0.485955, -5076.016e3, 427.28,
        [Phase(hanein_s2(374.42616, 36.4008, 0.0), 298.15, 1863.0)],
    ),
    "CaSO4": Species(
        "CaSO4", 0.136142, -1434.4e3, 107.4,
        [Phase(RH(372.8, -0.1574, 1.695e6, -4330.8, 7.99e-5), 298.15, 1000.0)],
    ),
    "H2O_l": Species(
        "H2O_l", 0.01801528, -285.830e3, 69.95,
        [Phase(Shomate(-203.6060, 1523.290, -3196.413, 2474.455, 3.855326),
               298.15, 500.0)],
    ),
}

# Ideal gases: physics.gas_equilibrium, NIST-JANAF Shomate.
GASES = {"CO2": 0.0440095, "H2O": 0.01801528, "SO2": 0.0640638,
         "O2": 0.0319988}


# ======================================================
# GAS H AND S MADE CONTINUOUS AT THE SHOMATE SEGMENT EDGES
#
# NIST's segment fits do not meet exactly: CO2's H steps by 3.2
# J/mol at 1200 K. Harmless in an enthalpy, but dG(T) inherits the
# step and so does the calcination rate through P_eq, whose slope
# the solid rows linearise -- a central difference across 1200 K
# then reads a step, not a slope. Each upper segment is shifted to
# meet the one below, in H and in S, the device physics.gas_thermo
# already applies to its mixtures (so CO2_GAS and H here agree).
# The shift is below the fits' own uncertainty.
# ======================================================
def _segment_steps(name):
    """[(edge, dH, dS)]: what to add above each edge."""

    segs = _SHOMATE_FULL[name]
    out = []
    for (edge, lower), (_, upper) in zip(segs[:-1], segs[1:]):
        t = edge * 1e-3

        def h(c):
            A, B, C, D, E, F, _, _ = c
            return 1000.0 * (A * t + B * t * t / 2.0 + C * t ** 3 / 3.0
                             + D * t ** 4 / 4.0 - E / t + F)

        def s(c):
            A, B, C, D, E, _, G, _ = c
            return (A * math.log(t) + B * t + C * t * t / 2.0
                    + D * t ** 3 / 3.0 - E / (2.0 * t * t) + G)

        out.append((edge, h(lower) - h(upper), s(lower) - s(upper)))
    return out


_GAS_STEPS = {name: _segment_steps(name) for name in GASES}


def _gas_h(name, T):
    return _gas_h_raw(name, T) + sum(
        dh for edge, dh, _ in _GAS_STEPS[name] if T >= edge
    )


def _gas_s(name, T):
    return _gas_s_raw(name, T) + sum(
        ds for edge, _, ds in _GAS_STEPS[name] if T >= edge
    )


def molar_mass(name):
    """[kg/mol]"""
    return GASES[name] if name in GASES else SPECIES[name].M


def H(name, T):
    """Absolute molar enthalpy [J/mol], formation included."""
    T = float(T)
    if name in GASES:
        return _gas_h(name, T)
    return SPECIES[name].H(T)


def S(name, T):
    """Standard molar entropy at 1 bar [J/(mol K)]."""
    T = float(T)
    if name in GASES:
        return _gas_s(name, T)
    return SPECIES[name].S(T)


# ======================================================
# REACTIONS
#
# stoich: {species: nu}, written per mole of the BASIS species, the
# one the twin's chemistry meters the reaction by (chemistry/base.py
# reacted_mass), negative for reactants. The basis need not be a
# reactant: the dehydroxylation is metered by the water it releases.
# ======================================================
def reaction_enthalpy(stoich, T, T_state=None):
    """Kirchhoff dH_r(T) [J/mol of basis]: sum nu_i H_i(T_i), with
    T_i = min(T, T_state[i]) for a species that cannot exist above
    T_state[i] (liquid water, see the module docstring)."""
    T = float(T)
    cap = T_state or {}
    return sum(nu * H(s, min(T, cap.get(s, T))) for s, nu in stoich.items())


def reaction_gibbs(stoich, T):
    """dG_r(T) [J/mol of basis] at 1 bar, every species at T."""
    T = float(T)
    return sum(nu * (H(s, T) - T * S(s, T)) for s, nu in stoich.items())


T_BOIL_WATER = 373.15  # K, normal boiling point (1 atm)


REACTIONS = {
    # (stoich per mol basis, basis species[, T_state])
    "drying": ({"H2O_l": -1.0, "H2O": 1.0}, "H2O",
               {"H2O_l": T_BOIL_WATER}),
    # Al2Si2O5(OH)4 -> Al2O3 + 2 SiO2 + 2 H2O(g), per mol water
    "dehydroxylation": (
        {"kaolinite": -0.5, "Al2O3": 0.5, "SiO2": 1.0, "H2O": 1.0}, "H2O"),
    "calcination": ({"CaCO3": -1.0, "CaO": 1.0, "CO2": 1.0}, "CaCO3"),
    "belite": ({"CaO": -2.0, "SiO2": -1.0, "C2S": 1.0}, "SiO2"),
    "alite": ({"CaO": -1.0, "C2S": -1.0, "C3S": 1.0}, "C2S"),
    "c3a": ({"CaO": -3.0, "Al2O3": -1.0, "C3A": 1.0}, "Al2O3"),
    "c4af": ({"CaO": -4.0, "Al2O3": -1.0, "Fe2O3": -1.0, "C4AF": 1.0},
             "Al2O3"),
    # CaO + SO2 + 1/2 O2 -> CaSO4, per mol of the SO2 captured
    "sulfation": ({"CaO": -1.0, "SO2": -1.0, "O2": -0.5, "CaSO4": 1.0},
                  "SO2"),
}


def reaction_state_limit(name):
    """The highest temperature [K] all of a reaction's species can
    exist at (its T_state caps), inf when none is capped."""
    _, _, *cap = REACTIONS[name]
    return min(cap[0].values()) if cap else math.inf


def reaction_enthalpy_per_kg(name, T):
    """Kirchhoff dH_r(T) [J per kg of the reaction's basis species]."""
    stoich, basis, *cap = REACTIONS[name]
    return (reaction_enthalpy(stoich, T, cap[0] if cap else None)
            / molar_mass(basis))


__all__ = [
    "R_GAS", "T_REF", "SPECIES", "GASES", "REACTIONS",
    "H", "S", "molar_mass", "reaction_state_limit",
    "reaction_enthalpy", "reaction_gibbs", "reaction_enthalpy_per_kg",
]
