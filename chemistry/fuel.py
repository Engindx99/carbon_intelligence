"""
Solid fuel characterisation: a laboratory analysis on its reporting
bases, checked and converted to what the twin burns.

BASES (ASTM D3180-15; ISO 1170:2020)

  ar   as received: with the total moisture M_ar (ASTM D4931 for green
       petcoke, D3302 / ISO 589 for coal and coke)
  ad   air dried / as determined: with the analysis sample's moisture
       M_ad (D3173 / ISO 11722), the basis an instrument reports on
  d    dry
  daf  dry ash-free

  X_d = X_b * f_b,  f_ar = 1/(1 - M_ar),  f_ad = 1/(1 - M_ad),
                    f_d = 1,             f_daf = 1 - A_d

for every component except the moisture itself (mass fractions here,
not %). The analysis is held on the DRY basis and M_ar.

HYDROGEN CONVENTION (ASTM D3176). Older reports state H and O with
the hydrogen and oxygen of the sample's moisture included. With
hydrogen_convention: incl_moisture those are removed on the reported
basis (H -= 2 M_H/M_H2O * M_b, O -= M_O/M_H2O * M_b) before anything
else, so the moisture is never counted twice.

HEATING VALUE. Either the gross (GCV) or the net (NCV) value, J/kg.
The twin uses the net value at constant pressure, 25 C, water as
vapour:

  NCV_d  = GCV_d - h_fg * (M_H2O / (2 M_H)) * H_d          (from a GCV)
  NCV_ar = NCV_d * (1 - M_ar) - h_fg * M_ar                (moisture
           leaves as vapour; the ash releases no heat)

h_fg = 2.442 MJ/kg, the latent heat of water at 25 C. A bomb measures
the GCV at constant VOLUME (ISO 1928, ASTM D5865); the pV term that
takes it to constant pressure (ISO 1928's O and N terms, ~0.1 % for a
petcoke) is not applied. When the source gives the NCV, as the twin's
default does, the term does not arise.

CHECKS (no value is clipped):
  - every fraction in [0, 1], moistures below 1          -> ValueError
  - C + H + N + S + O + A = 1 (dry) within 0.005          -> ValueError
  - VM + FC + A = 1 (dry) within 0.005, FC given          -> ValueError
  - outside the typical range of a petcoke (TYPICAL_PETCOKE_DRY)
                                                          -> warning
  - the heating value against Boie's correlation, beyond 3 %
                                                          -> warning

WHAT THE PHYSICS USES: C, H, N, O, S, the moisture (evaporating apart
from the volatiles and the char in the kiln flame), the ash (a solid
stream, ash_per_kg_ash_free), the NCV, the volatile share, and the
fuel as fired (`physical`): its Rosin-Rammler fineness and particle
density (physics/flame.py; the flame CFD's coal inlet). HGI, trace
metals, chlorine and the ash's composition are read and kept
(FuelAnalysis.optional) but drive nothing yet: the twin has no mill
and no metal balance.
"""
from dataclasses import dataclass, field
from pathlib import Path
import warnings

import yaml

# Latent heat of water at 25 C: 2441.7 kJ/kg (IAPWS-IF97 steam tables,
# h_g - h_f at 25 C), rounded as the twin has always used it.
LATENT_HEAT_WATER_25C = 2.442e6     # J/kg

M_H, M_O, M_H2O = 0.001008, 0.015999, 0.018015      # kg/mol

REPO_ROOT = Path(__file__).resolve().parents[1]
TWIN_CFG = REPO_ROOT / "configs" / "twin_cfg.yaml"
DEFAULT_FUEL_ANALYSIS = REPO_ROOT / "configs" / "fuels" / "petcoke_ecos2023.yaml"

BASES = ("ar", "ad", "d", "daf")
ULTIMATE = ("C", "H", "N", "S", "O")

# Units accepted per kind of quantity: factor to SI / mass fraction.
_FRACTION_UNITS = {"%": 1.0e-2, "kg/kg": 1.0, "mg/kg": 1.0e-6}
_ENERGY_UNITS = {"J/kg": 1.0}

CLOSURE_TOLERANCE = 0.005           # mass fraction
BOIE_TOLERANCE = 0.03               # relative

# Typical fuel-grade (delayed, green) petcoke, dry basis, mass fraction.
# Flags a sample that is unlike a petcoke; not a limit. Sources: the
# fuel-characterisation research report (7 Dec 2026): ASTM D6374's
# precision data cover 8-16 % volatile matter; ASTM D5600 and D4422
# describe ash below 1-1.5 %; sulfur 3-7.5 % (cement-industry
# experience, Turkish petcoke 4.5->7 %).
TYPICAL_PETCOKE_DRY = {
    "VM": (0.08, 0.16),
    "A": (0.002, 0.015),
    "S": (0.03, 0.075),
    "C": (0.80, 0.92),
    "H": (0.030, 0.045),
    "N": (0.005, 0.025),
}


class FuelAnalysisWarning(UserWarning):
    """A fuel analysis that is consistent but unlike the fuel it claims to be."""


@dataclass(frozen=True)
class FuelAnalysis:
    name: str
    fuel_type: str
    source: str
    M_ar: float                     # kg/kg, as received
    M_ad: float | None              # kg/kg, analysis sample
    dry: dict                       # C H N S O A VM FC, kg/kg dry
    NCV_d: float                    # J/kg dry, constant pressure
    methods: dict = field(default_factory=dict)
    optional: dict = field(default_factory=dict)
    # the fuel as fired: Rosin-Rammler fineness {d_mean [m], n [-],
    # d_min [m], d_max [m]} and the particle (apparent) density [kg/m3];
    # None when the file gives none
    fineness: dict | None = None
    particle_density: float | None = None


def _to_dry_factor(basis, M_ar, M_ad, A_d):
    if basis == "ar":
        return 1.0 / (1.0 - M_ar)
    if basis == "ad":
        if M_ad is None:
            raise ValueError("fuel analysis: an 'ad' value needs moisture.M_ad")
        return 1.0 / (1.0 - M_ad)
    if basis == "d":
        return 1.0
    if basis == "daf":
        if A_d is None:
            raise ValueError("fuel analysis: a 'daf' value needs the ash")
        return 1.0 - A_d
    raise ValueError(f"fuel analysis: unknown basis {basis!r} (one of {BASES})")


def to_basis(x, from_basis, to_basis, M_ar, M_ad=None, A_d=None):
    """Convert a component's mass fraction between bases (ASTM D3180,
    ISO 1170). Not for the moisture or a heating value."""
    return (
        x
        * _to_dry_factor(from_basis, M_ar, M_ad, A_d)
        / _to_dry_factor(to_basis, M_ar, M_ad, A_d)
    )


def _value(entry, units, what):
    unit = entry.get("unit")
    if unit not in units:
        raise ValueError(f"fuel analysis: {what} unit {unit!r} not in {sorted(units)}")
    return float(entry["value"]) * units[unit]


def _moisture_of(basis, M_ar, M_ad):
    """The moisture a value on `basis` carries [kg/kg]."""
    if basis == "ar":
        return M_ar
    if basis == "ad":
        if M_ad is None:
            raise ValueError("fuel analysis: an 'ad' value needs moisture.M_ad")
        return M_ad
    if basis in ("d", "daf"):
        return 0.0
    raise ValueError(f"fuel analysis: unknown basis {basis!r} (one of {BASES})")


def boie_hhv(w):
    """Boie's gross calorific value [J/kg] of a composition given as mass
    fractions C, H, N, O, S (any one basis). Boie, Energietechnik 3
    (1953) 309, as listed by Channiwala & Parikh, Fuel 81 (2002) 1051
    (there in MJ/kg per mass %: 0.3516 C + 1.16225 H - 0.1109 O
    + 0.0628 N + 0.10465 S)."""
    return (
        35.160e6 * w["C"] + 116.225e6 * w["H"] - 11.090e6 * w["O"]
        + 6.280e6 * w["N"] + 10.465e6 * w["S"]
    )


def _check_bounds(what, x, upper_open=False):
    if not (0.0 <= x < 1.0 if upper_open else 0.0 <= x <= 1.0):
        raise ValueError(f"fuel analysis: {what} = {x:.6g} outside [0, 1{')' if upper_open else ']'}")


def build_fuel_analysis(data):
    """FuelAnalysis from the parsed YAML mapping (see
    configs/fuels/petcoke_ecos2023.yaml for the layout)."""
    methods = {}

    m = data["moisture"]
    M_ar = _value(m["M_ar"], _FRACTION_UNITS, "M_ar")
    _check_bounds("M_ar", M_ar, upper_open=True)
    methods["M_ar"] = m["M_ar"].get("method")
    M_ad = None
    if m.get("M_ad") is not None:
        M_ad = _value(m["M_ad"], _FRACTION_UNITS, "M_ad")
        _check_bounds("M_ad", M_ad, upper_open=True)
        methods["M_ad"] = m["M_ad"].get("method")

    prox = data["proximate"]
    a = prox["A"]
    if a["basis"] == "daf":
        raise ValueError("fuel analysis: the ash cannot be on a daf basis")
    A_d = _value(a, _FRACTION_UNITS, "A") * _to_dry_factor(a["basis"], M_ar, M_ad, None)
    _check_bounds("A (dry)", A_d, upper_open=True)
    methods["A"] = a.get("method")

    def dry(name, entry):
        x = _value(entry, _FRACTION_UNITS, name)
        _check_bounds(f"{name} ({entry['basis']})", x)
        methods[name] = entry.get("method")
        return x, entry["basis"]

    # ultimate analysis, moisture H and O removed where they are included
    convention = data.get("hydrogen_convention", "excl_moisture")
    if convention not in ("excl_moisture", "incl_moisture"):
        raise ValueError(f"fuel analysis: hydrogen_convention {convention!r}")
    O_by_difference = bool(data.get("O_by_difference", False))
    ult = data["ultimate"]
    w_d = {}
    for k in ULTIMATE:
        if k == "O" and O_by_difference:
            continue
        x, basis = dry(k, ult[k])
        if convention == "incl_moisture" and k in ("H", "O"):
            M_b = _moisture_of(basis, M_ar, M_ad)
            x -= (2.0 * M_H if k == "H" else M_O) / M_H2O * M_b
            if x < 0.0:
                raise ValueError(f"fuel analysis: {k} less than its moisture's share")
        w_d[k] = x * _to_dry_factor(basis, M_ar, M_ad, A_d)
    if O_by_difference:
        w_d["O"] = 1.0 - A_d - sum(w_d.values())
        _check_bounds("O by difference (dry)", w_d["O"])
    closure = sum(w_d.values()) + A_d
    if abs(closure - 1.0) > CLOSURE_TOLERANCE:
        raise ValueError(
            f"fuel analysis: C+H+N+S+O+A = {closure:.4f} on the dry basis, not 1"
        )

    VM, basis = dry("VM", prox["VM"])
    VM_d = VM * _to_dry_factor(basis, M_ar, M_ad, A_d)
    if prox.get("FC") is not None:
        FC, basis = dry("FC", prox["FC"])
        FC_d = FC * _to_dry_factor(basis, M_ar, M_ad, A_d)
        if abs(VM_d + FC_d + A_d - 1.0) > CLOSURE_TOLERANCE:
            raise ValueError(
                f"fuel analysis: VM+FC+A = {VM_d + FC_d + A_d:.4f} on the dry basis, not 1"
            )
    else:
        FC_d = 1.0 - VM_d - A_d
        _check_bounds("FC by difference (dry)", FC_d)

    # heating value, to the net value on the dry basis
    hv = data["heating_value"]
    if ("NCV" in hv) == ("GCV" in hv):
        raise ValueError("fuel analysis: give exactly one of heating_value.NCV / GCV")
    kind = "NCV" if "NCV" in hv else "GCV"
    q = _value(hv[kind], _ENERGY_UNITS, kind)
    basis = hv[kind]["basis"]
    methods[kind] = hv[kind].get("method")
    if kind == "NCV":
        if basis in ("ar", "ad"):
            M_b = _moisture_of(basis, M_ar, M_ad)
            NCV_d = (q + LATENT_HEAT_WATER_25C * M_b) / (1.0 - M_b)
        else:
            NCV_d = q * _to_dry_factor(basis, M_ar, M_ad, A_d)
    else:
        NCV_d = (
            q * _to_dry_factor(basis, M_ar, M_ad, A_d)
            - LATENT_HEAT_WATER_25C * M_H2O / (2.0 * M_H) * w_d["H"]
        )
    if NCV_d <= 0.0:
        raise ValueError(f"fuel analysis: NCV (dry) {NCV_d:.6g} J/kg not positive")

    fineness, rho_p = _physical(data.get("physical") or {}, methods)

    analysis = FuelAnalysis(
        name=str(data.get("name", "")),
        fuel_type=str(data.get("fuel_type", "")),
        source=str(data.get("source", "")),
        M_ar=M_ar,
        M_ad=M_ad,
        dry={**w_d, "A": A_d, "VM": VM_d, "FC": FC_d},
        NCV_d=NCV_d,
        methods=methods,
        optional=dict(data.get("optional") or {}),
        fineness=fineness,
        particle_density=rho_p,
    )
    _warn_if_atypical(analysis)
    return analysis


def _physical(phys, methods):
    """The fuel as fired: (fineness, particle_density) from the file's
    `physical` section, each None when not given. A size distribution
    must be a Rosin-Rammler with 0 < d_min < d_mean < d_max and n > 0; a
    density must be positive."""
    fineness = None
    f = phys.get("fineness")
    if f is not None:
        if f.get("distribution") != "rosin_rammler":
            raise ValueError(
                f"fuel analysis: fineness distribution {f.get('distribution')!r} "
                "(only rosin_rammler)")
        fineness = {k: _value(f[k], {"m": 1.0, "um": 1.0e-6}, k) for k in ("d_mean", "d_min", "d_max")}
        fineness["n"] = _value(f["n"], {"-": 1.0}, "n")
        for k in ("d_mean", "n", "d_min", "d_max"):
            methods[f"fineness.{k}"] = f[k].get("method")
        if not 0.0 < fineness["d_min"] < fineness["d_mean"] < fineness["d_max"]:
            raise ValueError(
                "fuel analysis: fineness needs 0 < d_min < d_mean < d_max, got "
                f"{fineness['d_min']:.4g}, {fineness['d_mean']:.4g}, {fineness['d_max']:.4g} m")
        if fineness["n"] <= 0.0:
            raise ValueError(f"fuel analysis: Rosin-Rammler n {fineness['n']:.4g} not positive")
    rho_p = None
    if phys.get("particle_density") is not None:
        rho_p = _value(phys["particle_density"], {"kg/m3": 1.0}, "particle_density")
        methods["particle_density"] = phys["particle_density"].get("method")
        if rho_p <= 0.0:
            raise ValueError(f"fuel analysis: particle density {rho_p:.4g} kg/m3 not positive")
    return fineness, rho_p


def _warn_if_atypical(analysis):
    if analysis.fuel_type == "petroleum_coke":
        for k, (lo, hi) in TYPICAL_PETCOKE_DRY.items():
            x = analysis.dry[k]
            if not lo <= x <= hi:
                warnings.warn(
                    f"{analysis.name}: {k} {100 * x:.2f} % (dry) outside the typical "
                    f"petcoke {100 * lo:g}-{100 * hi:g} %",
                    FuelAnalysisWarning, stacklevel=3,
                )
    daf = composition(analysis, "daf")
    ncv_boie = boie_hhv(daf) - LATENT_HEAT_WATER_25C * M_H2O / (2.0 * M_H) * daf["H"]
    ncv_daf = ncv(analysis, "daf")
    if abs(ncv_daf / ncv_boie - 1.0) > BOIE_TOLERANCE:
        warnings.warn(
            f"{analysis.name}: NCV_daf {ncv_daf / 1e6:.3f} MJ/kg is "
            f"{100 * (ncv_daf / ncv_boie - 1.0):+.1f} % from Boie's "
            f"{ncv_boie / 1e6:.3f} MJ/kg",
            FuelAnalysisWarning, stacklevel=3,
        )


def load_fuel_analysis(path=DEFAULT_FUEL_ANALYSIS):
    with open(path, encoding="utf-8") as f:
        return build_fuel_analysis(yaml.safe_load(f))


def fuel_analysis_path(cfg):
    """The analysis file a twin config selects (fuel.analysis, relative
    to the repository root or absolute), resolved; DEFAULT_FUEL_ANALYSIS
    when the config names none."""
    rel = (cfg.get("fuel") or {}).get("analysis")
    if rel is None:
        return DEFAULT_FUEL_ANALYSIS
    p = Path(rel)
    p = p if p.is_absolute() else REPO_ROOT / p
    if not p.is_file():
        raise ValueError(f"fuel.analysis: no such file {p}")
    return p.resolve()


def configured_fuel_analysis_path(cfg_path=TWIN_CFG):
    """fuel_analysis_path of the twin config file (configs/twin_cfg.yaml)."""
    with open(cfg_path, encoding="utf-8") as f:
        return fuel_analysis_path(yaml.safe_load(f) or {})


def composition(analysis, basis):
    """C, H, N, S, O, A, VM, FC as mass fractions on `basis` (for 'daf'
    the ash is left out)."""
    keys = [k for k in analysis.dry if not (basis == "daf" and k == "A")]
    return {
        k: to_basis(analysis.dry[k], "d", basis, analysis.M_ar, analysis.M_ad, analysis.dry["A"])
        for k in keys
    }


def ncv(analysis, basis):
    """Net calorific value [J/kg] at constant pressure, 25 C, on `basis`;
    on a moist basis the moisture's latent heat is charged."""
    if basis == "d":
        return analysis.NCV_d
    if basis == "daf":
        return analysis.NCV_d / (1.0 - analysis.dry["A"])
    M_b = _moisture_of(basis, analysis.M_ar, analysis.M_ad)
    return analysis.NCV_d * (1.0 - M_b) - LATENT_HEAT_WATER_25C * M_b


def ash_free_composition(analysis):
    """The fuel the twin burns: the as-received fuel less its ash, as
    mass fractions C, H, N, O, S and H2O (the moisture) summing to 1.

    The ash does not burn: it is a separate solid stream
    (ash_per_kg_ash_free) that joins the meal as the inert Minor."""
    M = analysis.M_ar
    A_ar = analysis.dry["A"] * (1.0 - M)
    out = {k: analysis.dry[k] * (1.0 - M) / (1.0 - A_ar) for k in ("C", "H", "N", "O", "S")}
    out["H2O"] = M / (1.0 - A_ar)
    return out


def lhv_ash_free(analysis):
    """NCV [J/kg] per kg of ash_free_composition's fuel: the as-received
    fuel's heat, so m_dot x this is the heat of the fuel fired."""
    return ncv(analysis, "ar") / (1.0 - analysis.dry["A"] * (1.0 - analysis.M_ar))


def ash_per_kg_ash_free(analysis):
    """Ash [kg] fired with each kg of ash_free_composition's fuel,
    A_ar / (1 - A_ar): m_dot x this is the ash stream of the fuel fired."""
    A_ar = analysis.dry["A"] * (1.0 - analysis.M_ar)
    return A_ar / (1.0 - A_ar)


def volatile_share(analysis):
    """Volatile matter of the dry ash-free fuel, VM / (VM + FC) [-]."""
    return analysis.dry["VM"] / (analysis.dry["VM"] + analysis.dry["FC"])


def moisture_share(analysis):
    """Moisture [kg] in each kg of ash_free_composition's fuel: the part
    that evaporates instead of devolatilising or burning."""
    return ash_free_composition(analysis)["H2O"]


def fuel_fineness(analysis):
    """The Rosin-Rammler fineness the analysis gives; an error if none."""
    if analysis.fineness is None:
        raise ValueError(f"fuel analysis {analysis.name}: no physical.fineness")
    return dict(analysis.fineness)


def fuel_particle_density(analysis):
    """The particle density [kg/m3] the analysis gives; an error if none."""
    if analysis.particle_density is None:
        raise ValueError(f"fuel analysis {analysis.name}: no physical.particle_density")
    return analysis.particle_density


# ======================================================
# CO2 EMISSION FACTOR
#
# The fuel's own, from its carbon (complete oxidation, every C to
# CO2), set against the published defaults for petroleum coke. Both
# defaults are per unit of heat, each on its own heating value:
#
#  - IPCC 2006 Guidelines, Vol. 2 (Energy), ch. 1, Table 1.4:
#    97.5 t CO2/TJ on the NET value (95 % interval 82.9-115).
#    The EU ETS (Regulation (EU) 2018/2066, Annex VI) uses the same.
#  - US EPA, 40 CFR Part 98 Subpart C, Table C-1: 102.41 kg
#    CO2/mmBtu on the GROSS value.
#
# Reporting only: nothing in the twin reads these back.
# ======================================================
M_C, M_CO2 = 0.012011, 0.0440095      # kg/mol
MMBTU = 1.055056e9                    # J (10^6 International Table Btu)

DEFAULT_CO2_FACTORS_PETCOKE = {       # kg CO2 per J, heating value basis
    "IPCC 2006 Vol.2 Table 1.4": (97.5e3 / 1.0e12, "NCV"),
    "EPA 40 CFR 98 Table C-1": (102.41 / MMBTU, "GCV"),
}


def gcv(analysis, basis):
    """Gross calorific value [J/kg] on `basis`: the NCV with the latent
    heat of the water from the fuel's hydrogen added back (the inverse
    of the NCV relation above). The moisture neither adds nor takes
    heat on a gross basis."""
    gcv_d = analysis.NCV_d + LATENT_HEAT_WATER_25C * (M_H2O / (2.0 * M_H)) * analysis.dry["H"]
    return to_basis(gcv_d, "d", basis, analysis.M_ar, analysis.M_ad, analysis.dry["A"])


def co2_per_kg(analysis, basis="ar"):
    """kg CO2 per kg of fuel on `basis`, every carbon oxidised."""
    return composition(analysis, basis)["C"] * M_CO2 / M_C


def co2_emission_factor(analysis, heating_value="NCV"):
    """kg CO2 per J of the as-received fuel's heat, on its net ("NCV")
    or gross ("GCV") heating value. (The GCV ratio is the same on every
    basis; the NCV one is not, the moisture's latent heat being charged
    as received, as the defaults are stated.)"""
    heat = {"NCV": ncv, "GCV": gcv}[heating_value](analysis, "ar")
    return co2_per_kg(analysis, "ar") / heat
