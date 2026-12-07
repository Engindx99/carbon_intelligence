"""
Oxides of a cement raw material's chemical analysis, and the reporting
bases its mass fractions are given on.

OXIDES. The analysis is reported as oxides (XRF) plus the loss on
ignition (LOI), as cement chemistry has always written it. Chlorine is
reported as the element. Every value here is a mass fraction [kg/kg],
never a percent.

BASES
  ar   as received: the material with its free moisture M_ar [kg/kg]
  d    dry: free moisture removed (the basis LOI is reported on)
  ign  ignited: dry and less the loss on ignition, i.e. what the
       material leaves in the clinker

  x_d   = x_ar / (1 - M_ar)
  x_ign = x_d  / (1 - LOI_d)

for every oxide; the moisture and the LOI are not converted with them
(they are what the bases remove).
"""

# The major oxides a cement XRF reports, then the minor ones, then
# chlorine as the element.
MAJOR_OXIDES = ("SiO2", "Al2O3", "Fe2O3", "CaO")
MINOR_OXIDES = ("MgO", "SO3", "K2O", "Na2O", "TiO2", "Mn2O3", "P2O5", "Cl")
OXIDES = MAJOR_OXIDES + MINOR_OXIDES

BASES = ("ar", "d", "ign")

# Standard atomic weights [g/mol], IUPAC abridged values (CIAAW 2021):
# the same numbers reporter/diagnostics.py builds its species from,
# kept here so rawmix imports nothing of the twin.
# tests/test_raw_mix.py checks the molar masses below against
# chemistry.thermo_data's to 1e-4.
_A = {
    "Ca": 40.078, "Si": 28.085, "Al": 26.982, "Fe": 55.845,
    "C": 12.011, "O": 15.999, "H": 1.008,
}

# Molar masses [kg/mol] of the oxides and phases the moduli and the
# Bogue calculation use.
MOLAR_MASS = {
    "CaO": (_A["Ca"] + _A["O"]) * 1e-3,
    "SiO2": (_A["Si"] + 2 * _A["O"]) * 1e-3,
    "Al2O3": (2 * _A["Al"] + 3 * _A["O"]) * 1e-3,
    "Fe2O3": (2 * _A["Fe"] + 3 * _A["O"]) * 1e-3,
    "CO2": (_A["C"] + 2 * _A["O"]) * 1e-3,
    "H2O": (2 * _A["H"] + _A["O"]) * 1e-3,
}
MOLAR_MASS["CaCO3"] = MOLAR_MASS["CaO"] + MOLAR_MASS["CO2"]
MOLAR_MASS["C2S"] = 2 * MOLAR_MASS["CaO"] + MOLAR_MASS["SiO2"]
MOLAR_MASS["C3S"] = 3 * MOLAR_MASS["CaO"] + MOLAR_MASS["SiO2"]
MOLAR_MASS["C3A"] = 3 * MOLAR_MASS["CaO"] + MOLAR_MASS["Al2O3"]
MOLAR_MASS["C4AF"] = 4 * MOLAR_MASS["CaO"] + MOLAR_MASS["Al2O3"] + MOLAR_MASS["Fe2O3"]

# Units accepted for a fraction: factor to kg/kg.
FRACTION_UNITS = {"%": 1.0e-2, "kg/kg": 1.0, "mg/kg": 1.0e-6}


def _to_dry_factor(basis, M_ar, LOI_d):
    if basis == "ar":
        if M_ar is None:
            raise ValueError("raw material: an 'ar' value needs the moisture M_ar")
        return 1.0 / (1.0 - M_ar)
    if basis == "d":
        return 1.0
    if basis == "ign":
        if LOI_d is None:
            raise ValueError("raw material: an 'ign' value needs the LOI")
        return 1.0 - LOI_d
    raise ValueError(f"raw material: unknown basis {basis!r} (one of {BASES})")


def to_basis(x, from_basis, to_basis, M_ar=None, LOI_d=None):
    """Convert an oxide's mass fraction between bases. Not for the
    moisture or the LOI themselves."""
    return (
        x
        * _to_dry_factor(from_basis, M_ar, LOI_d)
        / _to_dry_factor(to_basis, M_ar, LOI_d)
    )
