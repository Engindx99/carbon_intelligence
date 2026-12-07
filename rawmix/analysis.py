"""
A raw material's chemical analysis (XRF oxides and loss on ignition),
read from configs/raw_materials/*.yaml, checked and held on the DRY
basis.

LAYOUT (see configs/raw_materials/limestone_smith2026.yaml)

  name, material_type, source, sample_id, sample_date
  basis        the oxides' basis: ar | d | ign (rawmix.oxides)
  unit         the oxides' unit: % | kg/kg | mg/kg
  method       free-form: instrument, standard (null: not stated)
  moisture     null (not stated) or {value, unit, method}: M_ar
  loi          {value, unit, basis: ar | d, method}
  oxides       {oxide: value}; null = below the detection limit (BDL)

An oxide the source does not list is NOT REPORTED, which is not the
same as below detection: both count as zero, and both are recorded so
a reader can tell them apart.

CHECKS (no value is clipped):
  - every fraction in [0, 1], the moisture and the LOI below 1  -> ValueError
  - an unknown oxide name (a typo would silently become a zero) -> ValueError
  - closure: sum of the dry oxides + LOI_d within 1 +- 0.01     -> ValueError
                                              beyond 1 +- 0.005  -> warning

The closure's remainder, 1 - closure, is kept as `unanalysed`: the
elements the analysis did not report plus its error. It is not spread
over the reported oxides. An XRF analysis lists a subset of the
elements, so a remainder of a few tenths of a percent is expected; the
tolerances are those chemistry/fuel.py applies to a fuel's closure
(0.005), widened to 0.01 for the error, because the oxides are fewer
and the remainder is reported, not hidden.
"""
from dataclasses import dataclass, field
from pathlib import Path
import warnings

import yaml

from rawmix.oxides import FRACTION_UNITS, OXIDES, to_basis

RAW_MATERIALS_DIR = Path(__file__).resolve().parents[1] / "configs" / "raw_materials"

CLOSURE_ERROR = 0.01      # kg/kg, |1 - closure| beyond this is refused
CLOSURE_WARNING = 0.005   # kg/kg, beyond this a warning


class RawMaterialAnalysisWarning(UserWarning):
    """An analysis that is accepted but deserves a look."""


@dataclass(frozen=True)
class RawMaterialAnalysis:
    name: str
    material_type: str
    source: str
    M_ar: float | None              # kg/kg as received; None: not stated
    LOI_d: float                    # kg/kg dry
    dry: dict                       # oxide -> kg/kg dry, every OXIDES key
    below_detection: tuple = ()
    not_reported: tuple = ()
    methods: dict = field(default_factory=dict)
    sample_id: str | None = None

    @property
    def closure(self):
        """Sum of the dry oxides and the LOI [kg/kg]."""
        return sum(self.dry.values()) + self.LOI_d

    @property
    def unanalysed(self):
        """1 - closure [kg/kg]: unreported elements plus error."""
        return 1.0 - self.closure


def _fraction(value, unit, what):
    if unit not in FRACTION_UNITS:
        raise ValueError(f"raw material: {what} unit {unit!r} not in {sorted(FRACTION_UNITS)}")
    return float(value) * FRACTION_UNITS[unit]


def _check_bounds(name, what, x, upper_open=False):
    ok = 0.0 <= x < 1.0 if upper_open else 0.0 <= x <= 1.0
    if not ok:
        raise ValueError(
            f"raw material {name}: {what} = {x:.6g} outside [0, 1{')' if upper_open else ']'}"
        )


def build_raw_material(data):
    """RawMaterialAnalysis from the parsed YAML mapping."""
    name = str(data.get("name", ""))
    methods = {"oxides": data.get("method")}

    M_ar = None
    m = data.get("moisture")
    if m is not None:
        M_ar = _fraction(m["value"], m["unit"], "moisture")
        _check_bounds(name, "moisture", M_ar, upper_open=True)
        methods["moisture"] = m.get("method")

    loi = data["loi"]
    LOI = _fraction(loi["value"], loi["unit"], "LOI")
    if loi["basis"] == "ar":
        if M_ar is None:
            raise ValueError(f"raw material {name}: an 'ar' LOI needs the moisture")
        LOI_d = LOI / (1.0 - M_ar)
    elif loi["basis"] == "d":
        LOI_d = LOI
    else:
        raise ValueError(f"raw material {name}: the LOI basis must be 'ar' or 'd'")
    _check_bounds(name, "LOI (dry)", LOI_d, upper_open=True)
    methods["loi"] = loi.get("method")

    basis = data["basis"]
    unit = data["unit"]
    reported = data["oxides"] or {}
    unknown = sorted(set(reported) - set(OXIDES))
    if unknown:
        raise ValueError(f"raw material {name}: unknown oxide(s) {unknown} (one of {OXIDES})")

    dry = {}
    bdl = []
    for ox in OXIDES:
        if ox not in reported:
            dry[ox] = 0.0
            continue
        if reported[ox] is None:
            dry[ox] = 0.0
            bdl.append(ox)
            continue
        x = _fraction(reported[ox], unit, ox)
        _check_bounds(name, f"{ox} ({basis})", x)
        dry[ox] = to_basis(x, basis, "d", M_ar, LOI_d)
        _check_bounds(name, f"{ox} (dry)", dry[ox])

    analysis = RawMaterialAnalysis(
        name=name,
        material_type=str(data.get("material_type", "")),
        source=str(data.get("source", "")),
        M_ar=M_ar,
        LOI_d=LOI_d,
        dry=dry,
        below_detection=tuple(bdl),
        not_reported=tuple(ox for ox in OXIDES if ox not in reported),
        methods=methods,
        sample_id=data.get("sample_id"),
    )

    gap = abs(1.0 - analysis.closure)
    if gap > CLOSURE_ERROR:
        raise ValueError(
            f"raw material {name}: oxides + LOI = {analysis.closure:.4f} on the dry "
            f"basis, more than {CLOSURE_ERROR} from 1"
        )
    if gap > CLOSURE_WARNING:
        warnings.warn(
            f"{name}: oxides + LOI = {100 * analysis.closure:.2f} % (dry); "
            f"{100 * analysis.unanalysed:+.2f} % unanalysed",
            RawMaterialAnalysisWarning, stacklevel=2,
        )
    return analysis


def load_raw_material(path):
    with open(path, encoding="utf-8") as f:
        return build_raw_material(yaml.safe_load(f))


def load_raw_materials(names, directory=RAW_MATERIALS_DIR):
    """{name: RawMaterialAnalysis} for configs/raw_materials/<name>.yaml."""
    return {n: load_raw_material(Path(directory) / f"{n}.yaml") for n in names}


def composition(analysis, basis):
    """The oxides as mass fractions on `basis` [kg/kg]."""
    return {
        ox: to_basis(x, "d", basis, analysis.M_ar, analysis.LOI_d)
        for ox, x in analysis.dry.items()
    }
