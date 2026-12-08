"""
The kiln burner's flame as a confined, entraining jet (user, 30 Nov 2026).

The burning zone's gas is two streams over the flame's mixing length:

  core   the burner jet: primary air and the fuel at the burner (cell
         N-1), growing by the secondary air it entrains; the fuel burns
         in it;
  outer  the secondary air and the seal leak, not yet entrained; it
         shrinks to nothing at the mixing length L_mix, after which the
         core is the whole kiln gas (the zone's single-gas model).

ENTRAINMENT. Ricou & Spalding (1961, J. Fluid Mech. 11, 21-32): a round
turbulent jet entrains m(x)/m0 = 0.32 (x/d0) (rho_a/rho0)^0.5. With the
jet's momentum J = rho0 u0^2 pi d0^2/4 that is, with no nozzle size,

    dm/dx = K sqrt(rho_a J),   K = 0.32 sqrt(pi)/2 = 0.2836.

J is the momentum in excess of the co-flowing secondary air's,
J0 - m0 u_o. The kiln confines the jet (Thring & Newby 1953): it
entrains until the outer stream is used up, which ends the flame's
mixing; that, not a chosen flame length, sets L_mix. The jet's excess
momentum over the secondary air's (J_ex) is reported per cell; the
Craya-Curtet recirculation criterion is not evaluated.

FUEL. Petcoke (Alcaide-Moreno, Castan-Lascorz & Tavares, ECOS 2023,
doi 10.52202/069564-0041; configs/fuels/petcoke_ecos2023.yaml, read
by chemistry/fuel.py): volatile share VM / (VM + FC), Rosin-Rammler
fineness and particle density 1423.5 kg/m3 from the analysis;
single-rate devolatilisation A 9.59e4 1/s, E 8.26e7 J/kmol (Table 12);
kinetics/diffusion-limited char oxidation C1 5e-12 s/K^0.75, A 0.01
kg/(m2 s Pa), E 1.05e8 J/kmol (Fluent's model: D0 = C1 Tm^0.75 / d,
R = A e^(-E/RT), dm/dt = -pi d^2 p_O2 D0 R / (D0 + R)).

MOISTURE (2c, 8 Dec 2026). The fuel (ash-free, as fired) is its
moisture plus the dry fuel. The moisture evaporates in the burner's
cell: it is H2O vapour in the core from the burner on, and that cell's
heat bears its latent heat, h_fg m_w. The dry fuel splits between
volatiles and char in the daf ratio, burns at the dry composition's
stoichiometry and releases LHV_dry = (LHV m_fuel + h_fg m_w) / m_dry per
kg, so the whole fuel's heat is the as-fired LHV (the analysis's NCV_ar,
which already charges the moisture's latent heat). Why the burner's
cell: a 35 um particle heats up in rho_p cp d^2 / (12 k_g) ~ 2 ms
(1423.5 kg/m3, 1300 J/(kg K), k_g 0.1 W/(m K), Nu 2), against tens of
milliseconds of the jet's residence in one cell (dz / u_c). Volatiles released into the core burn as fast
as the core's O2 allows (mixed is burnt); char burns at the particle
rate, the particle at the core temperature. Burnt fuel products follow
physics.gas_thermo.burn_in's stoichiometry.

The dry fuel is a Rosin-Rammler distribution, split into equal-mass
classes, each shrinking at constant density.

RADIATION OF THE CORE. Hottel's particle cloud (Modest, Radiative Heat
Transfer, ch. 12): kappa = 1.5 Q C_m / (rho_p d); char Q 1 (CEMCAP
D7.3 Table 4.2, coal particle emissivity 1); the kiln's clinker dust
(CEMCAP D7.3 Table 4.3: 0.28 kg/s on 3000 t/d, 150 um, 1400 kg/m3,
emissivity 0.9, with the secondary air) rides in the gas the outer
stream hands the core. eps = eps_gas + eps_p - eps_gas eps_p.

EXCLUDED (and what they move): the swirl's internal recirculation (the
flame's anchoring distance), buoyancy and the radial temperature
structure (the core is one temperature), CO kinetics and NOx, soot,
the outer stream's own dust radiation, the fuel's ash in the flame
(it joins the clinker at the kiln->cooler handoff), the drying's own
time, a particle temperature apart from the gas's, swelling. Gas hold-up: none
(quasi-steady, as the zone).
"""

import math
from dataclasses import dataclass

import numpy as np

from chemistry.fuel import LATENT_HEAT_WATER_25C as LATENT_HEAT_WATER
from physics.gas_thermo import AIR, MOLAR_MASS, SPECIES, burn_in

K_ENTRAIN = 0.32 * math.sqrt(math.pi) / 2.0     # Ricou & Spalding 1961
R_KMOL = 8314.462618                            # J/(kmol K)
P_ATM = 101325.0                                # Pa


@dataclass(frozen=True)
class FlameSpec:
    """Everything the flame needs that does not move in a solve."""

    J0: float                 # [N] burner momentum
    m_primary_air: float      # [kg/s]
    m_fuel: float             # [kg/s]
    LHV: float                # [J/kg] as fired
    fuel_composition: dict    # C, H, O, S mass fractions
    volatile_share: float     # [-] of the dry fuel mass
    moisture_share: float     # [-] of the fuel mass, evaporating
    rho_p: float              # [kg/m3]
    d_classes: tuple          # [m] class diameters
    w_classes: tuple          # [-] class mass shares, sum 1
    devol_A: float            # [1/s]
    devol_E: float            # [J/kmol]
    char_C1: float            # [s/K^0.75]
    char_A: float             # [kg/(m2 s Pa)]
    char_E: float             # [J/kmol]
    char_Q: float             # [-] absorption efficiency
    m_outer_in: float         # [kg/s] secondary + seal air
    dust_flow: float          # [kg/s]
    dust_d: float             # [m]
    dust_rho: float           # [kg/m3]
    dust_Q: float             # [-]
    n_sub: int = 40           # sub-steps per cell


def rosin_rammler_classes(d_mean, n, d_min, d_max, n_classes):
    """Equal-mass classes of a Rosin-Rammler distribution (retained
    mass exp(-(d/d_mean)^n)), truncated to [d_min, d_max]: each class's
    diameter is its mass median."""

    def passing(d):
        return 1.0 - math.exp(-((d / d_mean) ** n))

    lo, hi = passing(d_min), passing(d_max)
    ds = []
    for k in range(n_classes):
        F = lo + (hi - lo) * (k + 0.5) / n_classes
        ds.append(d_mean * (-math.log(1.0 - F)) ** (1.0 / n))
    return tuple(ds), tuple([1.0 / n_classes] * n_classes)


def _per_kg_burnt(fuel_composition):
    """O2 taken and CO2 / H2O / N2 / SO2 made per kg of fuel burnt
    (burn_in's stoichiometry, so the products match the rest of the
    twin; the fuel's moisture is in the H2O, its nitrogen in the N2)."""

    big = {s: 0.0 for s in SPECIES}
    big["O2"] = 1.0e6
    out = burn_in(big, 1.0, fuel_composition)
    return {
        "O2": 1.0e6 - out["O2"],
        "CO2": out["CO2"],
        "H2O": out["H2O"],
        "N2": out["N2"],
        "SO2": out["SO2"],
    }


def _molar_mass(flows):
    n = sum(flows[s] / MOLAR_MASS[s] for s in SPECIES)
    return sum(flows.values()) / n, n


def particle_kappa(C_m, rho_p, d, Q):
    """Absorption coefficient [1/m] of a cloud of large grey spheres,
    mass concentration C_m [kg/m3] (Hottel; Modest ch. 12)."""

    return 1.5 * Q * C_m / (rho_p * d)


def march(spec, Tc, To, A_gas, dz, p=P_ATM):
    """
    The flame along the zone at the given stream temperatures. Cells are
    indexed as the zone's (gas flows N-1 -> 0; the burner is cell N-1);
    every array is per cell, faces where named.

    Returns a dict of per-cell arrays and scalars; mass is conserved
    exactly: m_c_out + m_o_out == m_c_in + m_o_in per cell.
    """

    Tc = np.asarray(Tc, dtype=float)
    To = np.asarray(To, dtype=float)
    N = Tc.shape[0]

    # the fuel's moisture evaporates; the dry fuel devolatilises and
    # burns, at the dry composition's stoichiometry and heat
    w_H2O = spec.moisture_share
    if not 0.0 <= w_H2O < 1.0:
        raise ValueError(f"flame: moisture_share {w_H2O} outside [0, 1)")
    if abs(spec.fuel_composition.get("H2O", 0.0) - w_H2O) > 1e-12:
        raise ValueError(
            "flame: moisture_share is not the fuel composition's H2O "
            f"({w_H2O} vs {spec.fuel_composition.get('H2O', 0.0)})")
    m_water = spec.m_fuel * w_H2O
    m_dry = spec.m_fuel - m_water
    dry_composition = {
        k: x / (1.0 - w_H2O) for k, x in spec.fuel_composition.items() if k != "H2O"}
    per_kg = _per_kg_burnt(dry_composition)
    LHV_dry = (spec.LHV * spec.m_fuel + LATENT_HEAT_WATER * m_water) / m_dry

    d0 = np.asarray(spec.d_classes, dtype=float)
    w = np.asarray(spec.w_classes, dtype=float)
    m_p0 = spec.rho_p * np.pi * d0 ** 3 / 6.0          # per particle
    n_dot = m_dry * w / m_p0                             # particles/s

    # per class [kg/s]: volatiles not yet released, char left
    vol_left = m_dry * spec.volatile_share * w
    char_left = m_dry * (1.0 - spec.volatile_share) * w
    vol_pool = 0.0          # released, not yet burnt [kg/s]

    # core species flows; the unburnt fuel rides as "CO2" mass so the
    # stream's mass is right (its heat capacity is a CO2's: the fuel is
    # under 8 % of the core at the burner, under 2 % after mixing); the
    # moisture is H2O from the burner on (it evaporates in the burner's
    # cell, whose heat bears its latent heat)
    core = {s: spec.m_primary_air * AIR[s] for s in SPECIES}
    core["CO2"] += m_dry
    core["H2O"] += m_water
    m_c = spec.m_primary_air + spec.m_fuel
    m0 = m_c
    m_o = spec.m_outer_in

    out = {k: np.zeros(N) for k in (
        "E", "m_c_in", "m_c_out", "m_o_in", "m_o_out", "burnt", "q",
        "R_c", "u_c", "rho_c", "x_O2", "kappa_char", "kappa_dust",
        "C_char", "fuel_burnt_cum", "J_ex", "fuel_unburnt",
    )}
    out["core_species"] = [None] * N
    merged = np.zeros(N, dtype=bool)
    L_mix = None
    burnt_cum = 0.0
    entrained_cum = 0.0

    for p_flow in range(N):
        i = N - 1 - p_flow
        out["m_c_in"][i] = m_c
        out["m_o_in"][i] = m_o
        merged[i] = m_o <= 0.0

        # ---- entrainment over the cell (outer stream at To_i) ----
        E = 0.0
        if m_o > 0.0:
            rho_o = p * 0.028965 / (8.314462618 * To[i])
            M_c, _ = _molar_mass(core)
            rho_c = p * M_c / (8.314462618 * Tc[i])
            A_c = min(m_c * m_c / (rho_c * spec.J0), A_gas)
            A_ann = max(A_gas - A_c, 1e-6 * A_gas)
            u_o = m_o / (rho_o * A_ann)
            J_ex = spec.J0 - m0 * u_o
            if J_ex <= 0.0:
                raise ValueError(
                    f"flame: the burner jet ({spec.J0:.4g} N) carries no "
                    f"momentum over the secondary air's ({m0 * u_o:.4g} N)"
                )
            out["J_ex"][i] = J_ex
            E = min(K_ENTRAIN * math.sqrt(rho_o * J_ex) * dz, m_o)
            if E >= m_o and L_mix is None:
                L_mix = (p_flow + m_o / (K_ENTRAIN * math.sqrt(rho_o * J_ex) * dz)) * dz
        # a round-off remainder of the outer stream goes into the
        # core with the rest, so the mass stays exact
        if m_o - E < 1e-12 * spec.m_outer_in:
            E = m_o
        for s in SPECIES:
            core[s] += E * AIR[s]
        m_c += E
        m_o -= E
        entrained_cum += E
        out["E"][i] = E
        out["m_c_out"][i] = m_c
        out["m_o_out"][i] = m_o

        # ---- the core's state in this cell ----
        M_c, n_c = _molar_mass(core)
        rho_c = p * M_c / (8.314462618 * Tc[i])
        if m_o > 0.0:
            u_c = max(spec.J0 / m_c, m_c / (rho_c * A_gas))
            A_c = min(m_c / (rho_c * u_c), A_gas)
        else:
            u_c = m_c / (rho_c * A_gas)
            A_c = A_gas
        out["u_c"][i] = u_c
        out["rho_c"][i] = rho_c
        out["R_c"][i] = math.sqrt(A_c / math.pi)

        # ---- devolatilisation and burning over the cell's residence ----
        dt = dz / u_c / spec.n_sub
        T = Tc[i]
        k_v = spec.devol_A * math.exp(-spec.devol_E / (R_KMOL * T))
        R_ox = spec.char_A * math.exp(-spec.char_E / (R_KMOL * T))
        burnt_cell = 0.0
        for _ in range(spec.n_sub):
            # devolatilisation, exact over dt
            released = vol_left * (1.0 - math.exp(-k_v * dt))
            vol_left = vol_left - released
            vol_pool += float(released.sum())

            # char oxidation at the core's O2 partial pressure
            x_O2 = (core["O2"] / MOLAR_MASS["O2"]) / max(
                sum(core[s] / MOLAR_MASS[s] for s in SPECIES), 1e-30)
            p_O2 = max(x_O2, 0.0) * p
            frac = (vol_left + char_left) / (m_dry * w)
            d = d0 * np.cbrt(np.clip(frac, 0.0, 1.0))
            safe_d = np.where(d > 0.0, d, 1.0)
            D0 = spec.char_C1 * T ** 0.75 / safe_d
            rate_p = np.pi * d * d * p_O2 * D0 * R_ox / (D0 + R_ox)
            # char burns once its particle has devolatilised
            devol_done = np.where(
                spec.volatile_share > 0.0,
                1.0 - vol_left / (m_dry * spec.volatile_share * w),
                1.0,
            )
            char_burn = np.minimum(char_left, n_dot * rate_p * devol_done * dt)

            # the core's O2 bounds what burns this sub-step
            demand = vol_pool + float(char_burn.sum())
            O2_need = demand * per_kg["O2"]
            scale = 1.0 if O2_need <= core["O2"] else core["O2"] / O2_need
            b_vol = vol_pool * scale
            char_burn = char_burn * scale
            b = b_vol + float(char_burn.sum())
            vol_pool -= b_vol
            char_left = char_left - char_burn
            core["O2"] -= b * per_kg["O2"]
            core["CO2"] += b * per_kg["CO2"] - b
            core["H2O"] += b * per_kg["H2O"]
            core["N2"] += b * per_kg["N2"]
            core["SO2"] += b * per_kg["SO2"]
            burnt_cell += b

        burnt_cum += burnt_cell
        out["burnt"][i] = burnt_cell
        out["q"][i] = burnt_cell * LHV_dry - (
            LATENT_HEAT_WATER * m_water if p_flow == 0 else 0.0)
        out["fuel_burnt_cum"][i] = burnt_cum / m_dry
        # the unburnt fuel the core carries as "CO2" mass (not radiating)
        out["fuel_unburnt"][i] = float(vol_left.sum() + char_left.sum()) + vol_pool
        out["x_O2"][i] = (core["O2"] / MOLAR_MASS["O2"]) / sum(
            core[s] / MOLAR_MASS[s] for s in SPECIES)
        out["core_species"][i] = dict(core)

        # ---- the core's particle cloud ----
        frac = (vol_left + char_left) / (m_dry * w)
        d = d0 * np.cbrt(np.clip(frac, 1e-30, 1.0))
        C_k = (vol_left + char_left) * rho_c / m_c
        out["C_char"][i] = float(C_k.sum())
        out["kappa_char"][i] = float(np.sum(
            particle_kappa(C_k, spec.rho_p, d, spec.char_Q)
            * (frac > 1e-12)))
        dust_in_core = spec.dust_flow * (
            entrained_cum / spec.m_outer_in if spec.m_outer_in > 0.0 else 1.0)
        out["kappa_dust"][i] = particle_kappa(
            dust_in_core * rho_c / m_c, spec.dust_rho, spec.dust_d, spec.dust_Q)

    out["merged"] = merged
    out["L_mix"] = L_mix
    out["fuel_unburnt_out"] = 1.0 - burnt_cum / m_dry
    out["m_water"] = m_water
    out["LHV_dry"] = LHV_dry
    out["vol_pool_out"] = vol_pool
    out["m_outer_out"] = m_o
    return out


SIGMA = 5.670374419e-8          # W/(m2 K4)
CORE_BEAM_FACTOR = 0.95          # L_m = 0.95 D, a long cylinder (Hottel)


def core_emissivity(eps_gas_fn, Tc, p_rad, R_c, kappa_p):
    """The core's grey emissivity: its CO2/H2O over the cylinder's mean
    beam length 0.95 D (Hottel's long cylinder), combined with its
    particle cloud, eps = eps_g + eps_p - eps_g eps_p."""

    L = CORE_BEAM_FACTOR * 2.0 * np.asarray(R_c, dtype=float)
    eps_g = eps_gas_fn(np.asarray(Tc, dtype=float), np.asarray(p_rad) * L)
    eps_p = 1.0 - np.exp(-np.asarray(kappa_p, dtype=float) * L)
    return eps_g + eps_p - eps_g * eps_p


def core_exchange(Tc, T_surf, R_c, eps_core, A_surf, A_other, eps_surf, dz, V_cell):
    """Volumetric radiative conductance [W/(m3 K)] between the flame
    core and one enclosing surface, linearised exactly
    (h (Tc - Ts) == q at the iterate). The core is a grey cylinder of
    lateral area 2 pi R_c dz inside the enclosure of the bed's surface
    and the exposed wall; its view is shared between the two by area,
    and each pair is the two-grey-surface enclosure
    q = sigma (Tc^4 - Ts^4) / (1/(eps_c A_c,j) + (1 - eps_s)/(eps_s A_s))."""

    Tc = np.asarray(Tc, dtype=float)
    Ts = np.asarray(T_surf, dtype=float)
    A_c = 2.0 * np.pi * np.asarray(R_c, dtype=float) * dz
    share = A_surf / (A_surf + A_other)
    R_rad = 1.0 / (np.maximum(eps_core, 1e-12) * A_c * share) + (
        (1.0 - eps_surf) / (eps_surf * A_surf))
    return SIGMA * (Tc * Tc + Ts * Ts) * (Tc + Ts) / R_rad / V_cell
