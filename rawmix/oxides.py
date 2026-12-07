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
