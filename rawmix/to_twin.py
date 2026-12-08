"""
The raw meal handed to the twin: the designed (or nominal) meal's
oxides and LOI turned into the solid species the twin tracks
(chemistry.phases.SolidPhases), as mass fractions of the meal as it
enters the preheater (with its free moisture), summing to 1.

MAPPING, per kg of dry meal (oxides_d, LOI_d from rawmix.moduli.mix_composition):

  CaCO3      = CaO M_CaCO3 / M_CaO       all CaO taken as calcite
  Bound_H2O  = LOI - CaO M_CO2 / M_CaO   the rest of the LOI
  SiO2, Al2O3, Fe2O3                      as analysed
  Minor      = the minor oxides + the analysis's unanalysed remainder
  CaO, C2S, C3S, C3A, C4AF = 0           nothing burned yet
  CaSO4      = 0                          formed from the fuel's SO2;
                                          the meal's SO3 is in Minor

then the dry part scaled by (1 - w) and H2O = w, the free moisture.
Mass closes by construction: (1 - w)(sum oxides + LOI + unanalysed) + w = 1.

SIMPLIFICATIONS (documented, not hidden):
  - All CaO is calcite. CaO held in clays or silicates (Smith's clay
    0.22 %) is counted as carbonate: its CO2 is taken from the LOI, so
    the bound water is that much lower.
  - The LOI less the calcite's CO2 is all clay water. CO2 from
    dolomite or magnesite, organic carbon and sulfide go in with it:
    the twin releases them as water in dehydroxylation (right mass,
    wrong gas and enthalpy). Warned above 2 % MgO in the dry meal.
    A LOI below the calcite's CO2 (CaO not carbonate, or an LOI
    error) is refused, not clipped.
  - The minor oxides are inert (MgO, alkalis, SO3, ...): no reactions,
    no volatile cycle, their sensible heat carried with the bulk solid.

The Minor mass enters the twin as the inert SolidPhases.Minor (7 Dec
2026) and leaves in the clinker.
"""
from pathlib import Path
import warnings

import yaml

from rawmix.analysis import RAW_MATERIALS_DIR, FRACTION_UNITS, load_raw_materials
from rawmix.moduli import mix_composition, moduli
from rawmix.oxides import MAJOR_OXIDES, MINOR_OXIDES, MOLAR_MASS
from rawmix.solve import solve_exact, solve_lp, solve_nearest

RAW_MIX_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "raw_mix.yaml"

# The twin's solid species, in chemistry.phases.SolidPhases order.
TWIN_SPECIES = (
    "H2O", "Bound_H2O", "CaCO3", "CaO", "SiO2", "Al2O3", "Fe2O3",
    "C2S", "C3S", "C3A", "C4AF", "CaSO4", "Minor",
)

MgO_WARNING = 0.02     # kg/kg dry meal

# A closed analysis leaves a remainder of a few 1e-16 from the sum's
# round-off; below this it is zero, not a Minor mass.
ROUNDOFF = 1e-12       # kg/kg


class RawMealWarning(UserWarning):
    """A meal the mapping accepts but represents with a known error."""


def meal_species(oxides_d, LOI_d, unanalysed, moisture):
    """{species: kg/kg of meal as fed} for a dry meal (oxides_d, LOI_d,
    unanalysed: kg/kg dry) with free moisture `moisture` (kg/kg as fed)."""
    if not 0.0 <= moisture < 1.0:
        raise ValueError(f"raw meal: moisture {moisture:.6g} outside [0, 1)")
    M = MOLAR_MASS
    CaO = oxides_d["CaO"]
    CO2 = CaO * M["CO2"] / M["CaO"]
    bound = LOI_d - CO2
    if bound < 0.0:
        raise ValueError(
            f"raw meal: LOI {LOI_d:.6f} below the calcite's CO2 {CO2:.6f}; "
            "some CaO is not carbonate or the LOI is short"
        )
    if oxides_d["MgO"] > MgO_WARNING:
        warnings.warn(
            f"raw meal: MgO {100 * oxides_d['MgO']:.2f} % (dry); any MgCO3's CO2 "
            "is released as clay water", RawMealWarning, stacklevel=2,
        )
    dry = 1.0 - moisture
    species = {k: 0.0 for k in TWIN_SPECIES}
    species["H2O"] = moisture
    species["Bound_H2O"] = dry * bound
    species["CaCO3"] = dry * CaO * M["CaCO3"] / M["CaO"]
    for ox in MAJOR_OXIDES:
        if ox != "CaO":
            species[ox] = dry * oxides_d[ox]
    species["Minor"] = dry * (sum(oxides_d[ox] for ox in MINOR_OXIDES) + unanalysed)
    if species["Minor"] < -ROUNDOFF:
        raise ValueError(
            f"raw meal: the analyses over-close (minor oxides + remainder "
            f"{species['Minor']:.6g}); a negative mass cannot enter the twin"
        )
    if abs(species["Minor"]) <= ROUNDOFF:
        species["Minor"] = 0.0
    return species


def _solve(analyses, design):
    method = design["method"]
    if method == "exact":
        return solve_exact(analyses, design["targets"])
    if method == "lp":
        return solve_lp(
            analyses,
            {m: tuple(v) for m, v in design["bands"].items()},
            cost=design.get("cost"),
            bounds=design.get("bounds"),
            clinker_max=design.get("clinker_max"),
        )
    if method == "nearest":
        return solve_nearest(analyses, design["targets"], cost=design.get("cost"),
                             bounds=design.get("bounds"))
    raise ValueError(f"raw mix: unknown method {method!r} (exact | lp | nearest)")


def design_raw_meal(config=RAW_MIX_CONFIG, directory=RAW_MATERIALS_DIR):
    """(species, report) for configs/raw_mix.yaml: the twin's meal as
    mass fractions summing to 1, and what produced it (materials,
    proportions, moduli, solver status)."""
    with open(config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    m = cfg["moisture"]
    if m["unit"] not in FRACTION_UNITS:
        raise ValueError(f"raw mix: moisture unit {m['unit']!r}")
    moisture = float(m["value"]) * FRACTION_UNITS[m["unit"]]

    mode = cfg["mode"]
    if mode == "nominal":
        names = [cfg["nominal"]["material"]]
    elif mode == "designed":
        names = list(cfg["designed"]["materials"])
    else:
        raise ValueError(f"raw mix: unknown mode {mode!r} (nominal | designed)")
    analyses = list(load_raw_materials(names, directory).values())

    if mode == "nominal":
        x, status = [1.0], "nominal"
    else:
        result = _solve(analyses, cfg["designed"])
        if not (result.ok or result.status == "nearest"):
            raise ValueError(f"raw mix: the design is {result.status}: {result.message}")
        x, status = [float(v) for v in result.x], result.status

    oxides_d, LOI_d, unanalysed = mix_composition(x, analyses)
    species = meal_species(oxides_d, LOI_d, unanalysed, moisture)
    report = {
        "mode": mode,
        "status": status,
        "materials": dict(zip(names, x)),
        "moduli": moduli(oxides_d),
        "oxides_d": oxides_d,
        "LOI_d": LOI_d,
        "unanalysed": unanalysed,
        "moisture": moisture,
    }
    return species, report
