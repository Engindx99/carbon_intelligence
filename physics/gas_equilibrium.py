"""
Thermal dissociation of the kiln gas: a GasMixture whose enthalpy is
that of its chemical-equilibrium state (user, 1 Dec 2026).

The twin carries the burnt gas as N2, O2, Ar, CO2, H2O and SO2, complete
combustion products. Above ~2000 K part of the CO2 and H2O is
dissociated, and the heat that takes is not available as sensible
heat. An equilibrium check of the burning zone's flame core (Cantera
3.2, NASA data, 1 Dec 2026) put the core's peak 133 K below the
frozen-products temperature (2415 -> 2282 K), and 10 K below it at
13 m from the burner.

WHAT IS MODELLED. At temperature T and pressure p the frozen mixture
relaxes to equilibrium over three reactions,

    R1  CO2         = CO  + 1/2 O2
    R2  H2O         = H2  + 1/2 O2
    R3  H2O + 1/2 O2 = 2 OH

with K_p(T) = exp(-dG(T) / (R T)) from the NIST-JANAF Shomate fits
(Chase 1998, NIST WebBook, read 1 Dec 2026), including the entropy
coefficient G. The mixture's enthalpy is the frozen one plus the
reactions' enthalpy at T,

    h_eq(T) = h_frozen(T) + [a dH1(T) + b dH2(T) + c/2 dH3(T)] / 1 kg

where a, b, c are the moles of CO, H2 and OH per kg. The species
that are CARRIED (mass balances, the handoff, emissivity) stay the
frozen six. The dissociation only sets how temperature and enthalpy
relate. When the gas cools it recombines and returns the heat, which
the same function does automatically. Every energy balance closes
exactly on h_eq, because every row reads h from the same mixture
object.

EXCLUDED, with the effect measured against Cantera with the O and H
atoms included:
  - O and H atoms: NIST lists no Shomate fit for O. Together they
    change the equilibrium temperature by <= 4 K at the core's
    2415 K peak.
  - NO: thermal NO forms kinetically, far slower than the gas's
    residence time near equilibrium. Its effect on T is < 10 K.
  - SO2 is carried but inert here (it dilutes, n_0 counts it); its
    dissociation to SO + O is negligible below ~2500 K.
  - The CO, H2 and OH are not radiating species here; the gas
    emissivity reads the frozen CO2 and H2O.

Pressure: atmospheric (the kiln runs a few hundred Pa below it).
"""

import math

import numpy as np

from physics.gas_thermo import MOLAR_MASS, SPECIES, GasMixture

R_GAS = 8.314462618        # J/(mol K)
P_KILN = 101325.0          # Pa
P_STANDARD = 1.0e5         # Pa, the Shomate S's 1 bar

# NIST Shomate, full: (T_upper, (A, B, C, D, E, F, G, H)). H_abs(T)
# [kJ/mol] = A t + B t^2/2 + C t^3/3 + D t^4/4 - E/t + F (formation
# enthalpy included); S [J/(mol K)] = A ln t + B t + C t^2/2
# + D t^3/3 - E/(2 t^2) + G, with t = T / 1000.
_SHOMATE_FULL = {
    "CO2": [
        (1200.0, (24.99735, 55.18696, -33.69137, 7.948387, -0.136638,
                  -403.6075, 228.2431, -393.5224)),
        (math.inf, (58.16639, 2.720074, -0.492289, 0.038844, -6.447293,
                    -425.9186, 263.6125, -393.5224)),
    ],
    "H2O": [
        (1700.0, (30.09200, 6.832514, 6.793435, -2.534480, 0.082139,
                  -250.8810, 223.3967, -241.8264)),
        (math.inf, (41.96426, 8.622053, -1.499780, 0.098119, -11.15764,
                    -272.1797, 219.7809, -241.8264)),
    ],
    "O2": [
        (700.0, (31.32234, -20.23531, 57.86644, -36.50624, -0.007374,
                 -8.903471, 246.7945, 0.0)),
        (2000.0, (30.03235, 8.772972, -3.988133, 0.788313, -0.741599,
                  -11.32468, 236.1663, 0.0)),
        (math.inf, (20.91111, 10.72071, -2.020498, 0.146449, 9.245722,
                    5.337651, 237.6185, 0.0)),
    ],
    # Inert in the dissociation below; its H and S here serve the
    # sulfation equilibrium (chemistry.thermo_data). NIST WebBook
    # C7446095 (Chase 1998); G checked against S(298.15) = 248.21.
    "SO2": [
        (1200.0, (21.43049, 74.35094, -57.75217, 16.35534, 0.086731,
                  -305.7688, 254.8872, -296.8422)),
        (math.inf, (57.48188, 1.009328, -0.076290, 0.005174, -4.045401,
                    -324.4140, 302.7798, -296.8422)),
    ],
    "CO": [
        (1300.0, (25.56759, 6.096130, 4.054656, -2.671301, 0.131021,
                  -118.0089, 227.3665, -110.5271)),
        (math.inf, (35.15070, 1.300095, -0.205921, 0.013550, -3.282780,
                    -127.8375, 231.7120, -110.5271)),
    ],
    "H2": [
        (1000.0, (33.066178, -11.363417, 11.432816, -2.772874, -0.158558,
                  -9.980797, 172.707974, 0.0)),
        (2500.0, (18.563083, 12.257357, -2.859786, 0.268238, 1.977990,
                  -1.147438, 156.288133, 0.0)),
        (math.inf, (43.413560, -4.293079, 1.272428, -0.096876, -20.533862,
                    -38.515158, 162.081354, 0.0)),
    ],
    "OH": [
        (1300.0, (32.27768, -11.36291, 13.60545, -3.846486, -0.001335,
                  29.75113, 225.5783, 38.98706)),
        (math.inf, (28.74701, 4.714489, -0.814725, 0.054748, -2.747829,
                    26.41439, 214.1166, 38.98706)),
    ],
}


def _coeffs(name, T):
    for upper, c in _SHOMATE_FULL[name]:
        if T < upper:
            return c
    return _SHOMATE_FULL[name][-1][1]


def species_h(name, T):
    """Absolute molar enthalpy [J/mol], formation included."""
    A, B, C, D, E, F, _, _ = _coeffs(name, T)
    t = T * 1e-3
    return 1000.0 * (A * t + B * t * t / 2.0 + C * t ** 3 / 3.0
                     + D * t ** 4 / 4.0 - E / t + F)


def species_s(name, T):
    """Standard molar entropy at 1 bar [J/(mol K)]."""
    A, B, C, D, E, _, G, _ = _coeffs(name, T)
    t = T * 1e-3
    return (A * math.log(t) + B * t + C * t * t / 2.0 + D * t ** 3 / 3.0
            - E / (2.0 * t * t) + G)


# (stoichiometry, mole change) of R1..R3
_REACTIONS = (
    ({"CO2": -1.0, "CO": 1.0, "O2": 0.5}, 0.5),
    ({"H2O": -1.0, "H2": 1.0, "O2": 0.5}, 0.5),
    ({"H2O": -1.0, "O2": -0.5, "OH": 2.0}, 0.5),
)


def reaction_enthalpies(T):
    """dH of R1..R3 at T [J/mol of reaction]."""
    return tuple(
        sum(nu * species_h(s, T) for s, nu in r.items())
        for r, _ in _REACTIONS
    )


def ln_Kp(T):
    """ln K_p of R1..R3 at T (standard state 1 bar)."""
    out = []
    for r, _ in _REACTIONS:
        dG = sum(nu * (species_h(s, T) - T * species_s(s, T))
                 for s, nu in r.items())
        out.append(-dG / (R_GAS * T))
    return tuple(out)


def equilibrium_moles(n, T, p=P_KILN):
    """Moles [per the basis of n] of CO, H2 and OH in equilibrium.

    n : frozen moles {N2, O2, Ar, CO2, H2O}
    Returns (a, b, c): CO formed by R1, H2 by R2, OH by R3.

    Solved by Newton on (ln a, ln b, ln c), the three ln K_p
    conditions written in moles:

      ln a + 1/2 ln O2 - ln CO2  + 1/2 ln(P/n_t) = ln K1
      ln b + 1/2 ln O2 - ln H2O  + 1/2 ln(P/n_t) = ln K2
      2 ln c - 1/2 ln O2 - ln H2O + 1/2 ln(P/n_t) = ln K3

    with CO2 = n_CO2 - a, H2O = n_H2O - b - c/2,
    O2 = n_O2 + a/2 + b/2 - c/4, n_t = n_0 + a/2 + b/2 + c/4,
    P = p / 1 bar. A reaction whose reactant is absent is skipped
    (its product stays exactly 0)."""

    nC, nH, nO = n.get("CO2", 0.0), n.get("H2O", 0.0), n.get("O2", 0.0)
    n0 = sum(n.values())
    P = p / P_STANDARD
    lnK = ln_Kp(T)

    active = [nC > 0.0, nH > 0.0, nH > 0.0]
    if not any(active):
        return 0.0, 0.0, 0.0

    # Start from the small-dissociation limit at a floor of O2 taken
    # from the dissociation itself (rich or stoichiometric gas).
    K = [math.exp(v) for v in lnK]
    O2_0 = max(nO, 1e-3 * (nC + nH))
    x = [
        math.log(max(K[0] * nC * math.sqrt(n0 / (P * O2_0)), 1e-300)) if active[0] else 0.0,
        math.log(max(K[1] * nH * math.sqrt(n0 / (P * O2_0)), 1e-300)) if active[1] else 0.0,
        math.log(max(math.sqrt(K[2] * nH * math.sqrt(O2_0 * n0 / P)), 1e-300)) if active[2] else 0.0,
    ]
    # never start beyond the reactant
    if active[0]:
        x[0] = min(x[0], math.log(0.5 * nC))
    if active[1]:
        x[1] = min(x[1], math.log(0.3 * nH))
        x[2] = min(x[2], math.log(0.3 * nH))

    def state(x):
        a = math.exp(x[0]) if active[0] else 0.0
        b = math.exp(x[1]) if active[1] else 0.0
        c = math.exp(x[2]) if active[2] else 0.0
        CO2 = nC - a
        H2O = nH - b - 0.5 * c
        O2 = nO + 0.5 * a + 0.5 * b - 0.25 * c
        nt = n0 + 0.5 * a + 0.5 * b + 0.25 * c
        return a, b, c, CO2, H2O, O2, nt

    def residual(x):
        a, b, c, CO2, H2O, O2, nt = state(x)
        if CO2 <= 0.0 and active[0] or H2O <= 0.0 and active[1] or O2 <= 0.0:
            return None
        lp = 0.5 * math.log(P / nt)
        lO2 = math.log(O2)
        r = [0.0, 0.0, 0.0]
        if active[0]:
            r[0] = x[0] + 0.5 * lO2 - math.log(CO2) + lp - lnK[0]
        if active[1]:
            lH2O = math.log(H2O)
            r[1] = x[1] + 0.5 * lO2 - lH2O + lp - lnK[1]
            r[2] = 2.0 * x[2] - 0.5 * lO2 - lH2O + lp - lnK[2]
        return r

    r = residual(x)
    if r is None:
        raise RuntimeError("gas_equilibrium: infeasible start")

    for _ in range(100):
        if max(abs(v) for v in r) < 1e-12:
            break
        J = np.zeros((3, 3))
        h = 1e-7
        for j in range(3):
            if not active[j]:
                J[j, j] = 1.0
                continue
            xp = list(x)
            xp[j] += h
            rp = residual(xp)
            if rp is None:
                xp[j] -= 2.0 * h
                rp = residual(xp)
                J[:, j] = (np.array(r) - np.array(rp)) / h
            else:
                J[:, j] = (np.array(rp) - np.array(r)) / h
        for j in range(3):
            if not active[j]:
                J[j, :] = 0.0
                J[j, j] = 1.0
        dx = np.linalg.solve(J, -np.array(r))
        # step limit in ln space, then back off into the feasible set
        scale = min(1.0, 2.0 / max(1e-300, float(np.max(np.abs(dx)))))
        lam = scale
        for _ in range(60):
            xn = [x[k] + lam * dx[k] for k in range(3)]
            rn = residual(xn)
            if rn is not None and max(abs(v) for v in rn) < max(abs(v) for v in r) * (1.0 - 1e-4 * lam) + 1e-14:
                break
            lam *= 0.5
        else:
            raise RuntimeError(f"gas_equilibrium: no descent at T = {T:.1f} K")
        x, r = xn, rn
    else:
        raise RuntimeError(f"gas_equilibrium: Newton did not converge at T = {T:.1f} K")

    a, b, c = state(x)[:3]
    return a, b, c


class EquilibriumGasMixture(GasMixture):
    """GasMixture whose h, cp and T_from_h are those of the mixture's
    equilibrium state (CO, H2, OH dissociated from the frozen CO2,
    H2O, O2). The mass fractions it reports stay the frozen ones."""

    # Below this the correction is not computed: for a flame-core gas
    # (22 % CO2, 4 % H2O by mass) it is 7e-7 J/kg at 600 K against a
    # sensible enthalpy of ~3e5 J/kg (1e-12 relative), so the step it
    # leaves is below the inversions' tolerance. It rises to 0.3 J/kg
    # at 1000 K and 660 J/kg at 1600 K.
    T_NEGLIGIBLE = 600.0

    def __init__(self, mass_fractions):
        total = sum(float(mass_fractions.get(s, 0.0)) for s in SPECIES)
        self._n = {
            s: float(mass_fractions.get(s, 0.0)) / total / MOLAR_MASS[s]
            for s in SPECIES
        }
        super().__init__(mass_fractions)

    def dissociation_enthalpy(self, T):
        """h_eq - h_frozen [J/kg] at T."""
        if T < self.T_NEGLIGIBLE:
            return 0.0
        a, b, c = equilibrium_moles(self._n, T)
        dH = reaction_enthalpies(T)
        return a * dH[0] + b * dH[1] + 0.5 * c * dH[2]

    def _H(self, T):
        return GasMixture._H(self, T) + self.dissociation_enthalpy(T)

    def _cp(self, T):
        cp = GasMixture._cp(self, T)
        if T < self.T_NEGLIGIBLE:
            return cp
        dT = 1e-3 * T
        return cp + (self.dissociation_enthalpy(T + dT)
                     - self.dissociation_enthalpy(T - dT)) / (2.0 * dT)
