"""
Read-only physics diagnostics for the converged twin.

This module measures; it never changes the solution. Every function
takes an already-converged Twin and reports what the solver actually
did, so that the effect of a later physics change can be attributed
to that change rather than inferred.

It exists because the 14 mass/energy balances are arithmetic
self-consistency checks: reaction heats enter the OUT side of every
balance, so a wrong reaction enthalpy closes perfectly, and nothing
anywhere bounds a temperature. The checks below are the part that
can fail when the bookkeeping is right but the physics is not.

Nothing here is a tuning target. Bounds are physical limits
(clinker liquidus, adiabatic flame temperature), not desired values.
"""

import numpy as np

from chemistry.calcination import CalcinationModel
from pyroprocess.burning.gas_phase import kiln_inlet_gas
from physics.physics import h_gas
from physics.physics import T_gas_from_h
from physics.physics import cp_solid
from physics.physics import h_solid
from physics.physics import T_solid_from_h


# Solid-path zone order. Gas travels the reverse.
SOLID_ZONE_ORDER = (
    "preheater",
    "calciner",
    "transition",
    "burning",
    "cooler",
)


# The state attribute each zone uses BOTH to build its enthalpy
# array and to invert an incoming enthalpy back to a temperature.
# A handoff is only temperature-consistent when the upstream zone's
# flow equals the downstream zone's flow -- see zone_boundary_continuity.
ZONE_SOLID_FLOW_ATTR = {
    "preheater": "m_dot_s_preheater",
    "calciner": "m_dot_s_calciner",
    "transition": "m_dot_s_transition",
    "burning": "m_dot_s_burning_out",
    # The cooler inverts Hsolid_cooler_in with state.m_dot_s, the
    # kiln's outlet plus the kiln burner's ash (HANDOFF_SIDE_STREAM).
    "cooler": "m_dot_s",
}


# Atomic masses [g/mol], for the elemental closure.
A_Ca, A_Si, A_Al, A_Fe = 40.078, 28.085, 26.982, 55.845
A_C, A_O, A_H = 12.011, 15.999, 1.008

# Molar mass [g/mol] and atom count per formula unit for every
# solid species the model tracks. Built from the atomic masses
# above rather than hardcoded fractions so the stoichiometry is
# auditable in place.
SOLID_SPECIES = {
    #                     M                          Ca Si Al Fe
    "CaCO3": (A_Ca + A_C + 3 * A_O, 1, 0, 0, 0),
    "CaO": (A_Ca + A_O, 1, 0, 0, 0),
    "SiO2": (A_Si + 2 * A_O, 0, 1, 0, 0),
    "Al2O3": (2 * A_Al + 3 * A_O, 0, 0, 2, 0),
    "Fe2O3": (2 * A_Fe + 3 * A_O, 0, 0, 0, 2),
    "C2S": (2 * (A_Ca + A_O) + A_Si + 2 * A_O, 2, 1, 0, 0),
    "C3S": (3 * (A_Ca + A_O) + A_Si + 2 * A_O, 3, 1, 0, 0),
    "C3A": (3 * (A_Ca + A_O) + 2 * A_Al + 3 * A_O, 3, 0, 2, 0),
    "C4AF": (
        4 * (A_Ca + A_O) + 2 * A_Al + 3 * A_O + 2 * A_Fe + 3 * A_O,
        4,
        0,
        2,
        2,
    ),
    "CaSO4": (A_Ca + 32.06 + 4 * A_O, 1, 0, 0, 0),
    # H2O and Bound_H2O carry none of the four tracked elements.
    "H2O": (2 * A_H + A_O, 0, 0, 0, 0),
    "Bound_H2O": (2 * A_H + A_O, 0, 0, 0, 0),
    # The inert minor oxides (chemistry.phases.SolidPhases.Minor): no
    # one formula, so no molar mass; none of the four elements is
    # counted in them (their Ca, Si, Al, Fe in the analysis remainder
    # are not resolved).
    "Minor": (float("nan"), 0, 0, 0, 0),
}

ELEMENTS = ("Ca", "Si", "Al", "Fe")
ELEMENT_MASS = {"Ca": A_Ca, "Si": A_Si, "Al": A_Al, "Fe": A_Fe}


# ======================================================
# PHYSICAL BOUNDS
#
# These are limits, not targets. Sources:
#   - clinker is fully liquid well below 1773 K; a cement kiln
#     that reaches it is making slag, not clinker
#   - the gas cannot exceed the adiabatic flame temperature of
#     its own fuel and air (computed per run, not tabulated)
#   - a kiln shell above ~670 K destroys the refractory anchors
#   - clinker leaves a real kiln at 1600-1780 K and a real
#     grate cooler at 340-480 K
#   - secondary air off a grate cooler runs 1050-1350 K
# ======================================================
# Calcination enthalpy, read from the reaction that owns it rather
# than restated here, so D11 can never drift from the chemistry.
# The calcination heat per kg CaCO3 at the plateau temperature for the
# representative 0.25 atm of CO2 (~1078 K), where the meal calcines:
# the Kirchhoff value the solid rows sink there, not the 298.15 K one.
# Like for like with the zones' sinks it compares to; real cells
# calcine somewhat hotter (~1103 K in the calciner, more in the kiln),
# where q is ~250 J/kg/K lower, so a fully calcined plant still shows
# a floor of ~0.1-0.2 MW here.
_CALCINATION = CalcinationModel()
DH_CALCINATION = _CALCINATION.effective_enthalpy(
    _CALCINATION.equilibrium_temperature(_CALCINATION.co2_partial_pressure)
)

# Petcoke LHV as pyroprocess/{burning,precalciner}/combustion.py fire it.
from physics.physics import FUEL_LHV  # noqa: E402  (ECOS 2023 petcoke, ash-free)
from physics.physics import FUEL_ANALYSIS, FUEL_COMPOSITION  # noqa: E402
from chemistry.fuel import (  # noqa: E402
    DEFAULT_CO2_FACTORS_PETCOKE,
    M_C as M_C_FUEL,
    M_CO2 as M_CO2_FUEL,
    co2_emission_factor,
)

# Specific heat consumption of a modern ILC preheater/precalciner
# plant [J/kg clinker]. This is a BAND, not a target: it says what
# a plant of this configuration is built to achieve, and is used
# only to report how far the fixed fuel input sits from it.
SHC_BAND = (2900.0e3, 3300.0e3)

BOUNDS = {
    "Ts_any_zone_max": (None, 1773.0, "clinker liquidus"),
    "Tw_burning_max": (None, 1900.0, "refractory hot-face limit"),
    "shell_T": (350.0, 670.0, "kiln shell"),
    "casing_T": (310.0, 420.0, "lagged casing"),
    "clinker_kiln_outlet": (1600.0, 1780.0, "clinker discharge"),
    "clinker_cooler_outlet": (340.0, 480.0, "cooler discharge"),
    "secondary_air": (1050.0, 1350.0, "secondary air"),
}


def _zone_arrays(state, zone):
    return (
        np.asarray(getattr(state, f"Tg_{zone}"), dtype=float),
        np.asarray(getattr(state, f"Ts_{zone}"), dtype=float),
        np.asarray(getattr(state, f"Tw_{zone}"), dtype=float),
    )


def _solid_build_flow(twin, zone):
    """The mass flow a zone actually multiplies into the solid enthalpy
    it hands downstream, with the attribute it came from.

    Three patterns exist in the plant, in decreasing order of fidelity,
    and this must follow whichever one the zone genuinely solved on --
    reporting a flow the solver did not use would invent a mismatch
    that is not there, which is exactly the error this diagnostic is
    meant to catch in the model.

      1. `state.m_dot_s_<zone>_cells`: the zone carries a per-cell flow
         profile because mass leaves the solid as it goes. The enthalpy
         handed downstream crosses the OUTLET face, so the flow that
         built it is the profile's last entry, not its first.
      2. `zone.m_dot_s_out`: a single, correct outlet scalar. The
         preheater has always done this
         (pyroprocess/preheater/solid_phase.py:12-20).
      3. the inlet-side state scalar: no outlet notion at all. This is
         what makes a handoff temperature-inconsistent, and reading it
         here is the symptom, not the cause.
    """

    # The calciner hands the kiln only C5's underflow: C5 splits
    # its outlet face by mass and lets the rest up into C4
    # (pyroprocess/precalciner/c5_cyclone).
    if zone == "calciner":
        m_C5 = getattr(twin.state, "m_dot_s_C5_underflow", 0.0)

        if m_C5 > 0.0:
            return float(m_C5), "state.m_dot_s_C5_underflow"

    cells = getattr(twin.state, f"m_dot_s_{zone}_cells", None)

    if cells is not None:
        cells = np.asarray(cells, dtype=float)

        if cells.size:
            return (
                float(cells[-1]),
                f"state.m_dot_s_{zone}_cells[-1]",
            )

    z = _zone_object(twin, zone)

    m_out = getattr(z, "m_dot_s_out", None)

    if m_out is not None:
        return float(m_out), "zone.m_dot_s_out"

    attr = ZONE_SOLID_FLOW_ATTR[zone]

    return float(getattr(twin.state, attr)), f"state.{attr}"


def _solid_invert_flow(twin, zone):
    """The mass flow a zone divides an INCOMING enthalpy by.

    The mirror of _solid_build_flow, and it needs its own
    resolution for the same reason: a zone that loses mass has an
    inlet flow distinct from its outlet, and the map below holds
    whichever single scalar each zone historically used. The
    burning zone is the case that forced this -- `m_dot_s` there
    is the CLINKER, i.e. its outlet, so reading the map would
    report a 24% mismatch on a handoff that is exact.

    This is the third time a zone changing its flow handling has
    silently invalidated D1's resolution. Preferring an explicit
    `m_dot_s_<zone>_in` means a zone declares its inlet rather
    than this table guessing it.
    """

    m_in = getattr(twin.state, f"m_dot_s_{zone}_in", None)

    if m_in is not None:
        return float(m_in), f"state.m_dot_s_{zone}_in"

    attr = ZONE_SOLID_FLOW_ATTR[zone]

    return float(getattr(twin.state, attr)), f"state.{attr}"


def _zone_object(twin, zone):
    return {
        "preheater": twin.preheater,
        "calciner": twin.calciner,
        "transition": twin.transition,
        "burning": twin.burning,
        "cooler": twin.cooler,
    }[zone]


# ======================================================
# D1. ZONE BOUNDARY CONTINUITY
#
# Each zone builds its solid enthalpy array as
#   H = m_dot_s_<zone> * h_solid(Ts)
# and inverts an incoming enthalpy with its own m_dot_s_<zone>.
# So a handoff preserves temperature only when the two zones
# carry the same flow. Where they differ -- and they must
# differ wherever CO2 or H2O leaves the solid -- the handoff
# conserves J/s exactly while scaling Kelvin by the flow ratio.
#
# No energy residual can see this, which is why it is checked
# here and not in validators/energy.py.
#
# Two handoffs also take in a side stream: the fuel ash (main:
# FUEL ASH), fired at T_ref with zero enthalpy, joins the
# calciner's meal and the kiln's clinker. There the downstream
# flow is the upstream one plus the ash, and the temperature it
# must invert to is the MIXED one, H / (m_up + m_side); the
# upstream discharge's own temperature is reported beside it.
# ======================================================
HANDOFF_SIDE_STREAM = {
    "preheater -> calciner": "m_dot_ash_calciner",
    "burning -> cooler": "m_dot_ash_kiln",
}


def zone_boundary_continuity(twin):

    state = twin.state
    rows = []

    for upstream, downstream in zip(
        SOLID_ZONE_ORDER[:-1],
        SOLID_ZONE_ORDER[1:],
    ):

        H = getattr(state, f"Hsolid_{downstream}_in", None)

        if H is None:
            continue

        handoff = f"{upstream} -> {downstream}"

        m_up, src_up = _solid_build_flow(twin, upstream)
        m_down, src_down = _solid_invert_flow(twin, downstream)

        side = HANDOFF_SIDE_STREAM.get(handoff)
        m_side = float(getattr(state, side, 0.0)) if side else 0.0

        T_ref = _zone_object(twin, downstream).T_ref

        T_discharge = T_solid_from_h(float(H) / m_up, T_ref)
        T_up = T_solid_from_h(float(H) / (m_up + m_side), T_ref)
        T_down = T_solid_from_h(float(H) / m_down, T_ref)

        rows.append(
            {
                "phase": "solid",
                "handoff": handoff,
                "H_W": float(H),
                "m_dot_up": m_up,
                "m_dot_up_source": src_up,
                "m_dot_side": m_side,
                "m_dot_down": m_down,
                "ratio": (m_up + m_side) / m_down,
                "T_discharge": T_discharge,
                "T_upstream_face": T_up,
                "T_downstream_in": T_down,
                "delta_T": T_down - T_up,
                "spurious_W": m_down * (
                    h_solid(T_down, T_ref) - h_solid(T_up, T_ref)
                ),
            }
        )

    return rows


# ======================================================
# D2. PHYSICAL PLAUSIBILITY BOUNDS
#
# The adiabatic flame temperature is computed from this run's
# own fuel heat release, gas mass flow and gas inlet enthalpy,
# so it moves with the operating point instead of being a
# tabulated number that silently goes stale.
# ======================================================
def adiabatic_flame_temperature(twin):

    state = twin.state
    T_ref = twin.burning.T_ref

    m_dot_g = float(state.m_dot_g)
    Q = float(state.Q_burning)

    # The kiln's inlet gas mixture (physics.gas_thermo), the one
    # Tg_burning_in was inverted with.
    gas = kiln_inlet_gas(state)

    h_in = float(gas.h(float(state.Tg_burning_in), T_ref))

    return float(
        gas.T_from_h(
            h_in + Q / m_dot_g,
            T_ref,
            T_ref,
            4000.0,
        )
    )


def burning_enthalpy_ceiling(twin):
    """Highest gas temperature the zone's own energy input allows.

    Every joule in the zone crossed its boundary as gas enthalpy,
    solid enthalpy or fuel. Putting all of it into the gas stream
    alone gives a temperature nothing inside can exceed.
    """

    state = twin.state
    T_ref = twin.burning.T_ref

    # The fluxes the zone booked at its faces. Rebuilding them
    # from a temperature and a flow went wrong for the solid:
    # state.m_dot_s is the CLINKER flow, not the meal entering.
    Hg_in = float(state.Hgas_burning_in)

    Hs_in = float(state.Hsolid_burning_in)

    h_ceiling = (Hg_in + Hs_in + float(state.Q_burning)) / float(
        state.m_dot_g
    )

    # Past the gas table's window the ceiling is no bound at all
    # on any gas the zone can hold, so report it as unbounded
    # rather than raise from a diagnostic.
    gas = kiln_inlet_gas(state)

    if h_ceiling > float(gas.h(4000.0, T_ref)):
        return float("inf")

    return float(gas.T_from_h(h_ceiling, T_ref, T_ref, 4000.0))


def plausibility_bounds(twin):

    state = twin.state
    checks = []

    def add(name, value, lo, hi, note):
        ok = True
        if lo is not None and value < lo:
            ok = False
        if hi is not None and value > hi:
            ok = False
        checks.append(
            {
                "check": name,
                "value": float(value),
                "lo": lo,
                "hi": hi,
                "note": note,
                "ok": ok,
            }
        )

    # Solid temperature anywhere in the plant.
    for zone in SOLID_ZONE_ORDER:
        _, Ts, Tw = _zone_arrays(state, zone)
        lo, hi, note = BOUNDS["Ts_any_zone_max"]
        add(f"max Ts [{zone}]", float(np.max(Ts)), lo, hi, note)

    # Wall hot face in the kiln.
    _, _, Tw_b = _zone_arrays(state, "burning")
    lo, hi, note = BOUNDS["Tw_burning_max"]
    add("max Tw [burning]", float(np.max(Tw_b)), lo, hi, note)

    # Gas against the total enthalpy that entered the zone.
    #
    # NOT the adiabatic flame temperature: in counter-current the
    # gas enters at the burner end against the hottest solid it
    # will ever meet, picks up sensible heat from it, and only
    # then receives the fuel. So exceeding the adiabatic figure
    # computed from the INLET state is legitimate regenerative
    # pickup, not a thermodynamic violation, and asserting on it
    # would fail a correct kiln.
    #
    # What cannot be exceeded is the enthalpy that crossed the
    # boundary: gas in, solid in, fuel. That is a true ceiling,
    # if a loose one. The adiabatic figure is reported next to
    # it as a reference, because a gas peak far above it means
    # the bed is returning large heat to the gas -- the flow
    # inversion -- rather than that thermodynamics broke.
    Tg_b, _, _ = _zone_arrays(state, "burning")
    T_ad = adiabatic_flame_temperature(twin)
    add(
        "max Tg [burning] vs enthalpy ceiling",
        float(np.max(Tg_b)),
        None,
        burning_enthalpy_ceiling(twin),
        f"adiabatic-from-inlet is {T_ad:.0f} K (reference, not a bound)",
    )

    # Shell temperature, READ from the zone that solved it.
    #
    # Faz 6: this used to rebuild the skin temperature from a
    # plane-wall ratio R_conv/R_total with a constant h_ext of its
    # own, a second loss model living in the reporter. It
    # disagreed with the solver by ~300 K. Every zone now
    # publishes T_shell from physics.shell, so the check reads
    # the number the model actually ran on.
    # The two BARE zones are the rotary kiln itself: its shell is
    # uninsulated by design and the bound on it is the temperature
    # at which the refractory anchors let go. The other three are
    # LAGGED vessels behind mineral wool and a thin casing, where
    # the governing limit is a touchable surface, not anchor
    # failure -- so they are checked against their own band
    # rather than told a 550 K casing is acceptable.
    for zone in SOLID_ZONE_ORDER:
        T_shell_max = getattr(
            state,
            f"{zone.capitalize()}_T_shell_max",
            None,
        )

        if T_shell_max is None:
            continue

        key = (
            "shell_T"
            if zone in ("burning", "transition")
            else "casing_T"
        )

        lo, hi, note = BOUNDS[key]

        add(
            f"shell T [{zone}] (hottest cell)",
            float(T_shell_max),
            lo,
            hi,
            note,
        )

    # Stream boundary temperatures.
    lo, hi, note = BOUNDS["clinker_kiln_outlet"]
    add(
        "clinker at kiln discharge",
        _solid_outlet_face(twin, "burning"),
        lo,
        hi,
        note,
    )

    lo, hi, note = BOUNDS["clinker_cooler_outlet"]
    add(
        "clinker at cooler discharge",
        _solid_outlet_face(twin, "cooler"),
        lo,
        hi,
        note,
    )

    # BOUNDS["secondary_air"] is a band on secondary air off the
    # cooler, so it is checked against secondary air off the
    # cooler. It used to be checked against Tg_burning_in, which
    # is the BURNER MIXTURE -- secondary air plus ambient primary
    # air plus the fuel's mass -- and is therefore always colder.
    # MEASURED: secondary air at 1050 K, the band's own floor,
    # reported as 933.92 K and FAILED; at 1150 K it reported
    # 1018.90 K and failed. The check was unsatisfiable at the
    # bottom of its own band no matter how well the cooler ran.
    sec = getattr(state, "Tg_secondary_air", None)

    if sec is not None:
        lo, hi, note = BOUNDS["secondary_air"]
        add("secondary air off the cooler", float(sec), lo, hi, note)

    # Kept, and deliberately UNBOUNDED. It is the temperature the
    # kiln's gas rows actually start from, so it is worth seeing;
    # there is simply no published band for a burner mixture, and
    # inventing one by reusing the secondary-air band is what this
    # replaced.
    mixed = getattr(state, "Tg_burning_in", None)

    if mixed is not None:
        add(
            "gas into kiln (sec + prim air + fuel)",
            float(mixed),
            None,
            None,
            "burner mixture, no published band",
        )

    return checks


def _solid_outlet_face(twin, zone):
    """Outlet FACE, not the last cell centre -- the value the next
    zone actually receives."""

    _, Ts, _ = _zone_arrays(twin.state, zone)

    return float(Ts[-1] + 0.5 * (Ts[-1] - Ts[-2]))


# ======================================================
# D3. ELEMENTAL CLOSURE ON THE SOLID
#
# The 14 balances check total mass and CO2, both of which are
# built from the same scalars on either side. Nothing checks
# that Ca, Si, Al and Fe are conserved through the reaction
# network, so a stoichiometry error or an unreacted species
# counted as product passes silently.
# ======================================================
def _element_flows(solids, cell):

    out = {e: 0.0 for e in ELEMENTS}

    for name, (M, n_ca, n_si, n_al, n_fe) in SOLID_SPECIES.items():

        flow = getattr(solids, name, None)

        if flow is None:
            continue

        m = float(np.asarray(flow, dtype=float)[cell])

        for element, n in zip(ELEMENTS, (n_ca, n_si, n_al, n_fe)):

            if n:
                out[element] += m * n * ELEMENT_MASS[element] / M

    return out


def elemental_closure(twin):
    """Element flows at the raw-meal feed and at the cooler discharge."""

    state = twin.state

    # The preheater is indexed against the solid flow, so the feed
    # is its LAST cell; every other zone runs 0 -> N-1.
    feed = _element_flows(
        state.material_flows["preheater"].solids,
        -1,
    )

    product = _element_flows(
        state.material_flows["cooler"].solids,
        -1,
    )

    rows = []

    for e in ELEMENTS:

        a, b = feed[e], product[e]
        rows.append(
            {
                "element": e,
                "feed_kg_s": a,
                "product_kg_s": b,
                "residual_kg_s": b - a,
                "rel": (b - a) / a if a else float("nan"),
            }
        )

    return rows


def clinker_quality(twin):
    """What the product actually is, by species."""

    solids = twin.state.material_flows["cooler"].solids
    total = 0.0
    parts = {}

    for name in SOLID_SPECIES:

        flow = getattr(solids, name, None)

        if flow is None:
            continue

        m = float(np.asarray(flow, dtype=float)[-1])
        parts[name] = m
        total += m

    return {
        "total_kg_s": total,
        "parts": parts,
        "pct": {
            k: (100.0 * v / total if total else float("nan"))
            for k, v in parts.items()
        },
    }


# ======================================================
# D14. FREE LIME
#
# Unbound CaO left in the product. This is the variable a
# real kiln is actually trimmed against -- see the note in
# thermal_demand_vs_supply, which says fuel is a fixed input
# here "so nothing in the model can push back on a wrong
# value". Free lime is that push-back, measured.
#
# It is a KINETIC residual, not a stoichiometric one: the raw
# meal's lime saturation factor is 0.95, so CaO supply is
# SHORT of what full C3S formation demands and complete
# reaction leaves zero free lime. Whatever this reads is
# therefore a statement about the clinkering rates and the
# time at temperature, which is exactly what makes it a
# specification rather than a bookkeeping identity.
#
# No new state attribute -- the species arrays are already
# published and diagnostics already owns read-only access.
#
# The denominator is NOT clinker_quality's total. SOLID_SPECIES
# carries H2O and Bound_H2O as well, and water is not clinker;
# reusing that total would let a wet stream silently dilute a
# specification. The cooler stream happens to be dry today, so
# nothing is wrong in the converged plant -- but a percentage
# used as a setpoint has to state its own basis.
# ======================================================
# The nine species that ARE clinker. Water is tracked in the same
# phase record but is not part of the product.
NON_CLINKER_SPECIES = ("H2O", "Bound_H2O")

CLINKER_SPECIES = tuple(
    name
    for name in SOLID_SPECIES
    if name not in NON_CLINKER_SPECIES
)

# Mass percent of unbound CaO in clinker. Plants specify 0.5-2.0%:
# above the band the clinker is under-burnt and strength suffers;
# below it the kiln has been over-fired to buy a margin nobody
# needs. A BAND, not a target.
FREE_LIME_BAND = (0.5, 2.0)


def free_lime(twin):
    """
    D14. Unbound CaO as a mass percent of the clinker stream.
    """

    solids = twin.state.material_flows["cooler"].solids

    cao = 0.0
    total = 0.0

    for name in CLINKER_SPECIES:

        flow = getattr(solids, name, None)

        if flow is None:
            continue

        # Cell arrays hold each cell's OUTLET, so the zone's
        # outlet is the LAST entry.
        m = float(np.asarray(flow, dtype=float)[-1])
        total += m

        if name == "CaO":
            cao = m

    pct = 100.0 * cao / total if total else float("nan")

    lo, hi = FREE_LIME_BAND

    return {
        "free_lime_pct": pct,
        "CaO_kg_s": cao,
        "clinker_kg_s": total,
        "band": FREE_LIME_BAND,
        "ok": bool(lo <= pct <= hi),
    }


# ======================================================
# D4. BURNING MECHANISM SPLIT
#
# Published by pyroprocess/burning/heat_transfer.py. This is
# the direct measurement of the convection/radiation ratio,
# which is the quantity any change to hv_gs or k_eff has to
# move. Without it the split can only be inferred.
# ======================================================
# Zones that publish a per-mechanism split. Faz 5 gave transition the
# same publication contract the burning zone already had, so D4 reads
# both through one path.
MECHANISM_SPLIT_ZONES = ("burning", "transition")


def zone_mechanism_split(state, zone="burning"):
    """
    D4 for one zone. The convective column is CONTACT on the
    solid->wall pair (the covered wall touches the bed), not
    convection -- see physics.kiln_closures.
    """

    prefix = zone.capitalize()

    def arr(name):
        v = getattr(state, name, None)
        return None if v is None else np.asarray(v, dtype=float)

    conv = {
        "gas->solid": arr(f"{prefix}_Qgs_conv_cells"),
        "gas->wall": arr(f"{prefix}_Qgw_conv_cells"),
        "solid->wall": arr(f"{prefix}_Qws_conv_cells"),
    }

    rad = {
        "gas->solid": arr(f"{prefix}_Qgs_rad_cells"),
        "gas->wall": arr(f"{prefix}_Qgw_rad_cells"),
        "solid->wall": arr(f"{prefix}_Qws_rad_cells"),
    }

    if conv["gas->solid"] is None:
        return None

    rows = []

    for pair in conv:

        c_cells = conv[pair]
        r_cells = rad[pair]

        c = float(np.sum(c_cells))
        r = float(np.sum(r_cells))
        tot = c + r

        # The share has to be built per cell and then summed in
        # MAGNITUDE. Taking abs() of the two zone sums instead lets a
        # pair that changes sign along the zone cancel itself down to
        # a near-zero convective total and report ~97% radiation where
        # the per-cell truth is ~85%. The burning zone does change
        # sign -- the solid stops receiving heat partway down -- so
        # this is not a hypothetical.
        mag_c = float(np.sum(np.abs(c_cells)))
        mag_r = float(np.sum(np.abs(r_cells)))

        rows.append(
            {
                "pair": pair,
                "convection_W": c,
                "radiation_W": r,
                "total_W": tot,
                "radiation_pct": (
                    100.0 * mag_r / (mag_c + mag_r)
                    if (mag_c + mag_r)
                    else float("nan")
                ),
                # Kept so a caller can see how much cancellation the
                # signed totals hide.
                "convection_abs_W": mag_c,
                "radiation_abs_W": mag_r,
            }
        )

    def total(name):
        v = arr(name)
        return float(np.sum(v)) if v is not None else float("nan")

    return {
        "zone": zone,
        "rows": rows,
        "fuel_W": total(f"{prefix}_q_fuel_cells"),
        "reaction_W": total(f"{prefix}_q_reaction_cells"),
        "wall_loss_W": total(f"{prefix}_Qloss_cells"),
        # Net heat INTO the solid per cell: what it gains from the
        # gas minus what it loses to the wall. Qws is signed
        # solid -> wall, so it subtracts.
        "sign_flip_cell": _sign_flip_cell(
            (conv["gas->solid"] + rad["gas->solid"])
            - (conv["solid->wall"] + rad["solid->wall"])
        ),
        # Faz 5 closure detail; None for a zone still on constants.
        "eps_gas_mean": (
            float(np.mean(arr(f"{prefix}_eps_gas_cells")))
            if arr(f"{prefix}_eps_gas_cells") is not None
            else None
        ),
        "mean_beam_length_m": getattr(
            state, f"{prefix}_mean_beam_length", None
        ),
    }


def burning_mechanism_split(state):
    """Back-compatible alias; D4 covers more than one zone now."""

    return zone_mechanism_split(state, "burning")


def _sign_flip_cell(q):
    """First cell at which the solid stops receiving net heat."""

    for i, v in enumerate(q):
        if v < 0.0:
            return i

    return None


# ======================================================
# D10. SOLID MASS FLOW: SCALAR CHAIN vs SPECIES NETWORK
#
# The model carries the solid mass flow twice:
#
#   1. state.m_dot_s_<zone>, a single scalar per zone, built
#      by main._update_steady_state_mass_flow by subtracting
#      generated CO2/H2O. The thermal solvers use this one.
#   2. material_flows[<zone>].solids, a per-cell species
#      vector advanced by the chemistry. The reactions use
#      this one.
#
# Nothing reconciles them, and they disagree. That matters
# because the scalar is a single number for a stream whose
# mass changes along the zone, so it can only ever equal the
# inlet or the outlet, never both -- which is the mechanism
# behind the D1 handoff mismatch.
# ======================================================
def solid_mass_flow_consistency(twin):

    state = twin.state
    rows = []

    for zone in SOLID_ZONE_ORDER:

        solids = state.material_flows[zone].solids

        per_cell = None

        for name in SOLID_SPECIES:

            flow = getattr(solids, name, None)

            if flow is None:
                continue

            v = np.asarray(flow, dtype=float)
            per_cell = v.copy() if per_cell is None else per_cell + v

        # Compared end for end: the zone's own inlet scalar
        # against the species inlet, its outlet scalar against
        # the species outlet. Using one scalar for both ends
        # would report the zone's real mass loss as a
        # discrepancy, which is the opposite of what this
        # diagnostic is for.
        scalar_in, _ = _solid_invert_flow(twin, zone)
        scalar_out, _ = _solid_build_flow(twin, zone)

        # The preheater is indexed against the solid flow.
        first, last = (
            (per_cell[-1], per_cell[0])
            if zone == "preheater"
            else (per_cell[0], per_cell[-1])
        )

        rows.append(
            {
                "zone": zone,
                "species_in": float(first),
                "species_out": float(last),
                "scalar": scalar_out,
                "scalar_minus_species_in": scalar_in - float(first),
                "scalar_minus_species_out": scalar_out - float(last),
            }
        )

    return rows


# ======================================================
# D8. NTU PER ZONE
#
# NTU = K_gs * V_total / C_min, with C from the stream the
# zone actually carries. It is the single number that says
# how hard a zone is pulling the two streams together, and it
# is what makes the transition/burning comparison legible.
#
# hv_gs and a_gs are read off each zone object, i.e. the same
# attributes the zone's own solver multiplies together -- not
# recomputed from config.
# ======================================================
def zone_ntu(twin):

    state = twin.state
    rows = []

    for zone in SOLID_ZONE_ORDER:

        z = _zone_object(twin, zone)

        # The two Faz 5 zones (burning, transition) resolve their
        # areas AND their coefficients per cell from the local state,
        # so neither an a_gs attribute nor an hv_gs attribute exists
        # on them. The published arrays are the only correct source,
        # and UA has to be built from the conductance the solver
        # actually used rather than from hv_gs * a_gs, which no
        # longer exists as a product anywhere.
        #
        # This is the THIRD time a zone changed how it resolves a
        # quantity and this diagnostic kept reporting the old path as
        # if it were still true. It reported a 42.50 K handoff
        # mismatch that did not exist once transition moved to
        # per-cell flow. Whenever a zone changes what it publishes,
        # re-check here.
        prefix = zone.capitalize()

        K_gs_cells = getattr(state, f"{prefix}_K_gs_cells", None)

        a_gs = getattr(state, f"{prefix}_a_gs", None)
        a_ws = getattr(state, f"{prefix}_a_ws", None)
        a_gw = getattr(state, f"{prefix}_a_gw", None)

        if a_gs is None:
            a_gs = getattr(z, "a_gs", None)
            a_ws = getattr(z, "a_ws", None)
            a_gw = getattr(z, "a_gw", None)

        if a_gs is None:
            continue

        a_gs = float(a_gs)

        # The grate cooler exchanges over its clinker BED, whose
        # volume follows the clinker flow, and publishes it per
        # cell; the tube zones have a fixed V_cell.
        V_bed_cells = getattr(state, f"{prefix}_V_bed_cells", None)

        # The preheater's stages each carry their own volume, an
        # array; the tube zones a scalar per cell.
        V_total = (
            float(np.sum(V_bed_cells))
            if V_bed_cells is not None
            else float(np.sum(np.broadcast_to(z.V_cell, (int(z.N),))))
        )

        if K_gs_cells is not None:
            # Per-cell conductance: the zone-average is the honest
            # single number, and hv_gs is reported as the coefficient
            # that average implies, not as a stored constant.
            K_gs_mean = float(np.mean(np.asarray(K_gs_cells, dtype=float)))
            UA = K_gs_mean * V_total
            hv_gs = K_gs_mean / a_gs
        else:
            hv_gs = getattr(z, "hv_gs", None)

            if hv_gs is None:
                continue

            UA = float(hv_gs) * a_gs * V_total

        m_s = float(getattr(state, ZONE_SOLID_FLOW_ATTR[zone]))
        # Cp at the zone's mean bed temperature.
        Ts_zone = np.asarray(getattr(state, f"Ts_{zone}"), dtype=float)
        C_s = m_s * float(cp_solid(float(np.mean(Ts_zone))))

        rows.append(
            {
                "zone": zone,
                "L_m": float(z.L),
                "a_gs": a_gs,
                "hv_gs": float(hv_gs),
                "UA_kW_K": UA / 1e3,
                "C_solid_kW_K": C_s / 1e3,
                "NTU_solid": UA / C_s if C_s else float("nan"),
                "wall_area_identity": (
                    (float(a_ws) + float(np.mean(a_gw))) * float(z.D) / 4.0
                    if (
                        a_ws is not None
                        and a_gw is not None
                        and hasattr(z, "D")
                    )
                    else float("nan")
                ),
            }
        )

    return rows


# ======================================================
# D9. PICARD CONVERGENCE
# ======================================================
def picard_convergence(state):

    if not hasattr(state, "Burning_picard_error"):
        return None

    return {
        "converged": state.Burning_picard_converged,
        "error": state.Burning_picard_error,
        "tol": state.Burning_picard_tol,
        "iterations_to_tol": state.Burning_picard_iterations_to_tol,
        "max_iter": state.Burning_picard_max_iter,
    }


# ======================================================
# D11. THERMAL DEMAND vs FUEL SUPPLY
#
# Every other diagnostic here asks whether the plant is
# self-consistent. This one asks a question no balance can:
# whether the fuel rate is the right SIZE for the meal being
# fed. It is an input, fixed in the config, while a real kiln
# modulates it against burning-zone temperature and free lime
# -- so nothing in the model can push back on a wrong value,
# and a surplus has nowhere to go except temperature.
#
# The two figures are deliberately independent:
#
#   demand  - what the feed's chemistry must absorb, from the
#             raw meal composition alone. Does not look at the
#             fuel, the temperatures, or any closure.
#   supply  - the fuel's heat release.
#
# A gap between them is not an imbalance -- the balances all
# close, because the surplus leaves as sensible heat and wall
# loss. It is a sizing error, and it reads as temperature.
#
# "Potential clinker" is what the feed would yield at complete
# calcination, NOT the model's clinker stream: the latter still
# carries uncalcined CaCO3, so dividing by it would flatter the
# specific consumption by counting raw meal as product.
# ======================================================
def thermal_demand_vs_supply(twin):

    state = twin.state
    mf = twin.mass_flow

    feed = _solid_feed_species(twin)

    CaCO3_feed = float(feed.get("CaCO3", 0.0))

    M_CaCO3 = SOLID_SPECIES["CaCO3"][0]
    M_CO2 = A_C + 2 * A_O

    CO2_full = CaCO3_feed * M_CO2 / M_CaCO3

    # The preheater's water to the gas is free moisture plus
    # the clay water it dehydroxylates; the clay part is already
    # in H2O_bound below, so only the free part counts here.
    H2O_free = float(
        getattr(state, "m_dot_H2O_evaporated_preheater", 0.0)
    ) - float(
        getattr(state, "m_dot_BoundH2O_reacted_preheater", 0.0)
    )
    H2O_bound = float(feed.get("Bound_H2O", 0.0))

    meal = float(mf.m_dot_s_preheater)

    clinker_potential = meal - CO2_full - H2O_free - H2O_bound

    if clinker_potential <= 0.0:
        return None

    # The four clinkering reactions ONLY. state.Burning_Q_sink
    # cannot be used here: since calcination started running in
    # the kiln too (Faz 4b) that scalar carries the kiln's
    # calcination as well, and adding it to a calcination term
    # would count the same reaction twice -- once at the feed's
    # full extent and once again at the kiln's.
    # Summed over every zone they run in: both kiln zones
    # (Transition_<reaction>_Q_sink) and, for belite, the
    # calciner (Calciner_belite_Q_sink).
    clinkering = sum(
        float(getattr(state, f"{zone}_Q_sink", 0.0))
        for zone in (
            "Belite", "Alite", "C3A", "C4AF",
            "Transition_belite", "Transition_alite",
            "Transition_c3a", "Transition_c4af",
            "Calciner_belite",
        )
    )

    fixed_terms = (
        float(getattr(state, "Dehydroxylation_Q_sink", 0.0))
        + float(getattr(state, "Dehydroxylation_Q_sink_preheater", 0.0))
        + float(getattr(state, "Drying_Q_sink", 0.0))
        + clinkering
        # The fuel sulphur's capture, exothermic (chemistry.sulfation).
        + float(getattr(state, "Calciner_sulfation_Q_sink", 0.0))
    )

    # Chemistry the feed REQUIRES, independent of how hot the
    # model happens to run.
    demand_full = (
        CaCO3_feed * DH_CALCINATION
        + fixed_terms
    )

    # Chemistry the model ACTUALLY runs, summed over every zone
    # calcination is active in.
    demand_modelled = (
        float(getattr(state, "Calcination_Q_sink", 0.0))
        + float(getattr(state, "Calcination_Q_transition", 0.0))
        + float(getattr(state, "Calcination_Q_burning", 0.0))
        + fixed_terms
    )

    supply = float(mf.m_dot_fuel) * FUEL_LHV

    shc = supply / clinker_potential

    return {
        "meal": meal,
        "clinker_potential": clinker_potential,
        "meal_to_clinker": meal / clinker_potential,
        "fuel": float(mf.m_dot_fuel),
        "supply_W": supply,
        "shc_J_per_kg": shc,
        "shc_band": SHC_BAND,
        "demand_modelled_W": demand_modelled,
        "demand_full_W": demand_full,
        "missing_sink_W": demand_full - demand_modelled,
        "fuel_at_band_mid": (
            clinker_potential
            * (SHC_BAND[0] + SHC_BAND[1])
            / 2.0
            / FUEL_LHV
        ),
    }


# ======================================================
# D12. PLANT THERMAL LEDGER
#
# D11 asks whether the fuel is the right SIZE. D12 asks where
# it GOES. The two together are what makes the fuel question
# answerable, because the honest answer to "what fuel does this
# process need" depends entirely on which loss structure you
# assume -- and this plant's losses are not a real plant's.
#
# Every term is read from the SAME attributes the global energy
# balance uses (main._validate_global_energy_balance), not
# recomputed, so this cannot drift into a parallel accounting
# that agrees with nothing. The reaction total in particular
# must come from the disjoint set
#
#   Preheater_Q_sink + Calciner_Q_sink
#     + Transition_Q_sink + Burning_Q_sink
#
# because several of the published reaction scalars OVERLAP:
# Calciner_Q_sink already contains Dehydroxylation_Q_sink, and
# Burning_Q_sink already contains Calcination_Q_burning. Summing
# the individual reactions instead would double-count them --
# a mistake this diagnostic's neighbour D11 actually made.
#
# Bands are what a modern ILC preheater/precalciner plant
# achieves, per kg of clinker. They are context, not targets:
# nothing here feeds back into the solution.
# ======================================================

# [J/kg clinker], for the ledger's context column.
LEDGER_BANDS = {
    "reactions": (1700.0e3, 1800.0e3, "theoretical heat of formation"),
    "exhaust": (600.0e3, 750.0e3, "preheater exit"),
    "wall": (200.0e3, 300.0e3, "shell + casing"),
}


def plant_thermal_ledger(twin):

    state = twin.state
    mf = twin.mass_flow

    demand = thermal_demand_vs_supply(twin)

    if demand is None:
        return None

    clinker = demand["clinker_potential"]

    def g(name):
        return float(getattr(state, name, 0.0))

    # ---------- IN ----------
    fuel_kiln = g("Q_burning")
    fuel_calciner = g("Q_calciner")

    # ---------- OUT ----------
    exhaust = g("Hgas_preheater_out")
    clinker_sensible = g("Hsolid_cooler_out")
    vent = g("Hgas_cooler_vent")

    wall = sum(
        g(f"Wall_loss_{z}")
        for z in SOLID_ZONE_ORDER
    ) + g("Wall_loss_tertiary_duct")

    # C1 dust leaves hot with the exhaust and returns cold with
    # the feed; its mass recirculates, this is the heat it takes.
    dust = g("Q_dust_loss_preheater")

    # The disjoint set -- see the note above.
    reactions = (
        g("Preheater_Q_sink")
        + g("Calciner_Q_sink")
        + g("Transition_Q_sink")
        + g("Burning_Q_sink")
    )

    # Ambient-temperature streams the plant is also fed. Small,
    # but they belong on the IN side or the ledger will not close
    # against the fuel alone.
    raw_meal_in = g("Hsolid_preheater_in")
    air_in = g("Hgas_cooler_in")
    primary_in = (
        g("Hgas_burning_in")
        - g("Hgas_cooler_secondary")
        # The kiln inlet seal and riser leak, ambient too.
        + g("Hgas_riser_seal_air")
    )

    total_in = (
        fuel_kiln
        + fuel_calciner
        + raw_meal_in
        + air_in
        + primary_in
    )

    total_out = (
        exhaust
        + clinker_sensible
        + vent
        + wall
        + reactions
        + dust
    )

    items = [
        ("fuel, kiln burner", fuel_kiln, "in", None),
        ("fuel, precalciner", fuel_calciner, "in", None),
        ("raw meal + air (ambient)", raw_meal_in + air_in + primary_in, "in", None),
        ("reactions (net)", reactions, "out", "reactions"),
        ("exhaust gas", exhaust, "out", "exhaust"),
        ("wall losses", wall, "out", "wall"),
        ("C1 dust (returned)", dust, "out", None),
        ("cooler vent air", vent, "out", None),
        ("clinker sensible", clinker_sensible, "out", None),
    ]

    rows = []

    for label, value, side, band_key in items:

        band = LEDGER_BANDS.get(band_key)

        rows.append(
            {
                "label": label,
                "side": side,
                "W": value,
                "J_per_kg": value / clinker,
                "share": value / (fuel_kiln + fuel_calciner),
                "band": band,
            }
        )

    return {
        "rows": rows,
        "clinker_potential": clinker,
        "fuel_W": fuel_kiln + fuel_calciner,
        "total_in_W": total_in,
        "total_out_W": total_out,
        "closure_W": total_in - total_out,
    }


def shell_loss_split(twin):
    """
    Per-zone wall loss as the shell closure resolves it.

    D12 reports the wall total per kg of clinker against a band,
    which conflates two independent things: how much a square
    metre of that wall loses, and how many square metres there
    are per kg of product. The first is what physics/shell.py
    determines; the second is a consequence of the plant's
    geometry and its throughput. Reporting the FLUX next to the
    specific loss separates them, so a [HIGH] wall row can be
    read as either "the lining model is wrong" or "this kiln is
    oversized for what is being fed through it".

    Everything here is READ from the state the zones published,
    not recomputed: the shell temperature and the outer area come
    from the same solve that removed the energy.
    """

    state = twin.state

    demand = thermal_demand_vs_supply(twin)

    if demand is None:
        return None

    # The SAME denominator D12 divides by, so the two tables can
    # be read against each other without a unit conversion in the
    # reader's head.
    clinker = demand["clinker_potential"]

    rows = []

    for zone in SOLID_ZONE_ORDER:

        obj = _zone_object(twin, zone)

        # The preheater carries one shell per stage, each on its own
        # riser + cyclone; the other zones one shell for every cell.
        shells = getattr(obj, "stage_shells", None)

        if shells is None:
            shell = getattr(obj, "shell", None)

            if shell is None:
                continue

            shells = [shell] * int(obj.N)

        shell = shells[0]

        loss = float(getattr(state, f"Wall_loss_{zone}", 0.0))

        # Outer area of the whole zone, summed over its stages or
        # cells (the preheater marches sub-volumes of a stage, so
        # its node count is not its stage count).
        area = float(sum(sh.A_outer_cell for sh in shells))

        # The calciner zone's cells each carry their own wall
        # (vessel, gooseneck, C5) on one equivalent bore shell.
        scale = getattr(obj, "wall_scale_cells", None)

        if scale is not None and getattr(obj, "stage_shells", None) is None:
            area = float(shell.A_outer_cell * np.sum(scale))

        # Area-specific, referenced to the OUTER face: shell.R_cond
        # is per CELL, and the cells differ in length across zones
        # and across the preheater's stages, so the raw K/W figures
        # are not comparable and this area-weighted one is.
        R_area = float(
            sum(sh.R_cond * sh.A_outer_cell ** 2 for sh in shells) / area
        )

        rows.append(
            {
                "zone": zone,
                "loss_W": loss,
                "J_per_kg": loss / clinker,
                "area_m2": area,
                "flux_W_per_m2": loss / area,
                "T_shell": float(
                    getattr(state, f"{zone.capitalize()}_T_shell_max", 0.0)
                ),
                "R_cond_m2K_W": R_area,
                "stack": " + ".join(
                    f"{layer.name} {layer.thickness * 1e3:.0f} mm"
                    for layer in shell.stack.layers
                ),
            }
        )

    # The tertiary air duct: a wall of its own between the cooler and the
    # calciner (pyroprocess/tertiary_duct.py), not a zone object.
    duct = getattr(_zone_object(twin, "calciner"), "_tertiary_duct", None)
    loss_tad = float(getattr(state, "Wall_loss_tertiary_duct", 0.0))
    if duct is not None and loss_tad > 0.0:
        rows.append(
            {
                "zone": "tertiary_duct",
                "loss_W": loss_tad,
                "J_per_kg": loss_tad / clinker,
                "area_m2": duct.area_outer,
                "flux_W_per_m2": loss_tad / duct.area_outer,
                "T_shell": float(getattr(state, "Tertiary_duct_T_shell_max", 0.0)),
                "R_cond_m2K_W": duct.R_cond_area,
                "stack": duct.stack_text,
            }
        )

    total = sum(r["loss_W"] for r in rows)

    return {
        "rows": rows,
        "total_W": total,
        "total_J_per_kg": total / clinker,
        "clinker": clinker,
    }


def _solid_feed_species(twin):
    """Raw-meal species flows as fed.

    Same source and same index as elemental_closure()'s feed side:
    the preheater is indexed against the solid flow, so the meal
    enters at its LAST cell.
    """

    solids = twin.state.material_flows["preheater"].solids

    feed = {}

    for sp in SOLID_SPECIES:
        arr = getattr(solids, sp, None)

        if arr is None:
            continue

        arr = np.asarray(arr, dtype=float)

        if arr.size:
            feed[sp] = float(arr[-1])

    return feed


# ======================================================
# REPORT
# ======================================================

# ======================================================
# D15  GAS PRESSURE LOSSES (gas-only, from the CFDs)
# ======================================================

def gas_pressure_losses(twin):
    """
    Each section's gas-only pressure loss at the twin's flow and
    temperature, from its CFD's Euler number (configs `pressure`):
    dP = Eu * 1/2 rho v^2 at the CFD's reference velocity, the
    vessel's superficial velocity for the calciner and the inlet
    duct's for a cyclone. Per unit; the hydraulic power is dP times
    the section's volume flow over every string, the work the fan
    must make good for these losses alone.

    Read-only, a report: pressure enters no balance of the twin.
    NOT a fan duty: the kiln, the risers, the ducts, the filter and
    the stack draft are not here, and the meal's load changes a
    cyclone's dP and adds the risers' hold-up (configs `pressure`).
    """

    from geometry import plant_geometry as pg
    from physics.kiln_closures import gas_density

    cfg = twin.cfg.get("pressure")

    if not cfg:
        return None

    g = pg.load()
    state = twin.state
    strings = int(twin.cfg["preheater"]["strings"])

    rows = []

    def row(name, units, m_unit, T, area, eu, kind):
        rho = float(gas_density(T))
        v = m_unit / (rho * area)
        q = 0.5 * rho * v * v
        dp = eu * q
        rows.append({
            "section": name, "units": units, "m_dot": m_unit, "T": T,
            "v": v, "q": q, "euler": eu, "dP": dp, "kind": kind,
            "power_W": dp * units * m_unit / rho,
        })

    # The calciner zone is vessel -> gooseneck -> C5 in equal-volume
    # cells (zone_segments): the gas at the vessel's and the
    # gooseneck's ends.
    cal = twin.calciner
    Tg = np.asarray(state.Tg_calciner, dtype=float)
    edges = np.cumsum(cal.segment_volumes) / np.sum(cal.segment_volumes)
    cell = lambda f: Tg[min(len(Tg) - 1, max(0, int(round(f * len(Tg))) - 1))]
    m_cal = float(state.m_dot_g_calciner)

    row("calciner", 1, m_cal, float(cell(edges[0])),
        np.pi * pg.calciner(g)["R"] ** 2,
        float(cfg["calciner_euler"]), "total")

    def inlet(name):
        c = pg.cyclone(g, name)
        return c["W_inlet"] * c["H_inlet"], int(c["per_string"])

    a5, n5 = inlet("C5")
    row("C5", strings * n5, m_cal / (strings * n5), float(cell(edges[1])),
        a5, float(cfg["c4_euler"]), "static")

    # Stage 1..4 = C4..C1 (plant_geometry.twin_sections).
    m_ph = float(state.m_dot_g_preheater)
    for stage, name in zip(twin.preheater.stages, ("C4", "C3", "C2", "C1")):
        a, n = inlet(name)
        eu = cfg["c1_euler"] if name == "C1" else cfg["c4_euler"]
        row(name, strings * n, m_ph / (strings * n),
            float(stage.gas_inlet_temperature), a, float(eu), "static")

    return {
        "rows": rows,
        "total_dP": sum(r["dP"] for r in rows),
        "total_power_W": sum(r["power_W"] for r in rows),
    }



# ======================================================
# D16  CALCINER ENERGY BUDGET
# ======================================================

# What an ILC runs at (calciner.md): apparent calcination of the
# meal entering the kiln and the riser's gas outlet temperature.
ILC_CALCINATION_BAND = (0.90, 0.95)
ILC_OUTLET_T_BAND = (1123.0, 1173.0)


def calciner_energy_budget(twin):
    """
    The calciner zone's energy terms as the solver booked them
    (pyroprocess/precalciner/energy_diagnostics.py), with the two
    inlet gases apart, and what decides the zone's calcination:
    the outlet's CO2 back-pressure and its equilibrium temperature.

    `extra_heat_W` is the reaction heat alone that would lift the
    meal entering the kiln to the low end of the ILC band, at the
    calciner fuel's own released heat per kg: a LOWER bound, since
    the gas and meal leaving would also have to be hotter.

    Read-only, a report.
    """

    state = twin.state

    def g(name):
        return float(getattr(state, name, 0.0))

    if not hasattr(state, "Hgas_transition_out"):
        return None

    terms_in = [
        ("kiln gas", g("Hgas_transition_out")),
        ("tertiary air (after the duct)", g("Hgas_cooler_tertiary") - g("Wall_loss_tertiary_duct")),
        ("seal leak (ambient)", g("Hgas_riser_seal_air")),
        ("fuel", g("Q_calciner")),
        ("meal in", g("Hsolid_calciner_in")),
    ]
    terms_out = [
        ("calcination", g("Calcination_Q_sink")),
        ("dehydroxylation", g("Dehydroxylation_Q_sink")),
        # Exothermic, so a negative sink (ChemistryModel.
        # react_calciner_belite).
        ("belite", g("Calciner_belite_Q_sink")),
        # Exothermic as well (chemistry.sulfation).
        ("SO2 capture", g("Calciner_sulfation_Q_sink")),
        ("wall loss", g("Wall_loss_calciner")),
        ("gas out", g("Hgas_calciner_out")),
        ("meal out", g("Hsolid_calciner_out")),
        ("stored", g("Calciner_stored_energy_change")),
    ]
    residual = (
        sum(v for _, v in terms_in) - sum(v for _, v in terms_out)
    )

    model = CalcinationModel()
    p_cells = getattr(state, "Calciner_p_CO2_cells", None)
    p_out = (
        float(np.asarray(p_cells, dtype=float)[-1])
        if p_cells is not None
        else float(model.co2_partial_pressure)
    )
    T_eq = model.equilibrium_temperature(p_out)
    Tg_out = float(np.asarray(state.Tg_calciner, dtype=float)[-1])

    solids = state.material_flows["calciner"].solids
    CaCO3 = float(solids.CaCO3[-1])
    CaCO3_eq = CaCO3 + float(solids.CaO[-1]) / model.CaO_ratio
    calcination = 1.0 - CaCO3 / CaCO3_eq if CaCO3_eq > 0.0 else 0.0

    target = ILC_CALCINATION_BAND[0]
    extra_CaCO3 = max(0.0, CaCO3 - (1.0 - target) * CaCO3_eq)
    # The whole reaction heat the extra calcination costs: the
    # Kirchhoff dH_r, i.e. the solid row's sink AND the
    # nu (h_gas - h_solid) its flows carry.
    extra_heat = extra_CaCO3 * model.reaction_enthalpy(T_eq)

    m_fuel = g("m_dot_fuel_calciner")
    heat_per_kg = g("Q_calciner") / m_fuel if m_fuel > 0.0 else 0.0
    m_fuel_total = m_fuel + g("m_dot_fuel_kiln")

    return {
        "terms_in": terms_in,
        "terms_out": terms_out,
        "residual_W": residual,
        "p_CO2_out": p_out,
        "T_eq_out": T_eq,
        "Tg_out": Tg_out,
        "calcination": calcination,
        "target": target,
        "extra_heat_W": extra_heat,
        "extra_fuel": extra_heat / heat_per_kg if heat_per_kg > 0.0 else 0.0,
        "T_kiln_gas": float(np.asarray(state.Tg_transition, dtype=float)[0]),
        "T_tertiary": g("Tg_tertiary_air"),
        "fuel_share": m_fuel / m_fuel_total if m_fuel_total > 0.0 else 0.0,
    }


# ======================================================
# D17  CO2 EMISSIONS
#
# The plant's CO2 by source, per kg of clinker:
#   - fuel: every carbon of the fuel fired (the twin burns completely);
#   - process: the CaCO3 the solid lost between the meal fed and the
#     clinker leaving the cooler (all the meal's CaO is calcite in the
#     twin; no dolomite, organic carbon, CKD or bypass).
# The fuel's own emission factor is set against the published
# petcoke defaults (chemistry.fuel.DEFAULT_CO2_FACTORS_PETCOKE), and
# the process CO2 against the IPCC 2006 Tier 1 clinker default,
# 0.52 t CO2/t clinker (Vol. 3, ch. 2, sec. 2.2.1.1: 65 % CaO, all
# from CaCO3, with a 2 % CKD correction). Context, not targets.
#
# Cross-check on the gas side: the CO2 the calciner's outlet gas
# carries. It holds the fuel's and the kiln's and calciner's
# calcination CO2 plus the air's own, but not what the preheater
# calcines, so it is shown with its gap, not asserted.
#
# The SO2 is what the fuel's sulphur makes; the calciner's lime takes
# it to CaSO4 (chemistry.sulfation), the rest leaves at the stack.
# The capture is the equilibrium bound, so the stack SO2 is a lower
# bound and the clinker SO3 an upper one.
#
# Reporting only: nothing reads these back.
# ======================================================
IPCC_CLINKER_CO2 = 0.52          # kg CO2 / kg clinker, Tier 1 default


def co2_emissions(twin):
    """D17. CO2 by source [kg/s, kg/kg clinker] and the fuel's emission
    factor [kg CO2/J] against the published defaults."""

    state = twin.state
    m_fuel = float(twin.mass_flow.m_dot_fuel)

    fuel_CO2 = m_fuel * FUEL_COMPOSITION["C"] * M_CO2_FUEL / M_C_FUEL
    SO2 = m_fuel * FUEL_COMPOSITION["S"] * (0.032065 + 2 * 0.015999) / 0.032065

    feed = _solid_feed_species(twin)
    q = free_lime(twin)
    clinker = q["clinker_kg_s"]
    CaCO3_out = float(
        np.asarray(state.material_flows["cooler"].solids.CaCO3, dtype=float)[-1]
    )
    M_CaCO3 = SOLID_SPECIES["CaCO3"][0]
    M_CO2 = A_C + 2 * A_O
    process_CO2 = (float(feed.get("CaCO3", 0.0)) - CaCO3_out) * M_CO2 / M_CaCO3

    gas = getattr(state, "Calciner_gas_species_out", None)
    gas_CO2 = float(gas.get("CO2", 0.0)) if gas is not None else None
    # Past the calciner's lime (chemistry.sulfation); the preheater
    # takes no SO2, so this is the stack's.
    gas_SO2 = float(gas.get("SO2", 0.0)) if gas is not None else None
    SO2_captured = float(getattr(state, "Calciner_SO2_captured", 0.0))
    CaSO4_out = float(
        np.asarray(state.material_flows["cooler"].solids.CaSO4, dtype=float)[-1]
    )
    M_SO3 = 32.06 + 3 * A_O

    per = (lambda x: x / clinker) if clinker > 0.0 else (lambda x: float("nan"))

    factors = {
        name: {
            "default": value,
            "basis": basis,
            "fuel": co2_emission_factor(FUEL_ANALYSIS, basis),
        }
        for name, (value, basis) in DEFAULT_CO2_FACTORS_PETCOKE.items()
    }

    return {
        "clinker_kg_s": clinker,
        "fuel_CO2_kg_s": fuel_CO2,
        "process_CO2_kg_s": process_CO2,
        "total_CO2_kg_s": fuel_CO2 + process_CO2,
        "fuel_CO2_per_clinker": per(fuel_CO2),
        "process_CO2_per_clinker": per(process_CO2),
        "total_CO2_per_clinker": per(fuel_CO2 + process_CO2),
        "ipcc_process_CO2_per_clinker": IPCC_CLINKER_CO2,
        "calciner_gas_CO2_kg_s": gas_CO2,
        "SO2_kg_s": SO2,
        "SO2_captured_kg_s": SO2_captured,
        "SO2_stack_kg_s": gas_SO2,
        "clinker_SO3": (
            CaSO4_out * M_SO3 / SOLID_SPECIES["CaSO4"][0] / clinker
            if clinker > 0.0 else float("nan")
        ),
        "factors": factors,
    }


def report(twin):

    out = []
    w = out.append

    w("\n================ PHYSICS DIAGNOSTICS (read-only) ================")

    # ---------- D1 ----------
    w("\n-- D1  zone boundary continuity (solid) --")
    w(
        f"           {'handoff':24s} {'m_up':>9s} {'m_down':>9s} {'ratio':>8s} "
        f"{'T_up_face':>10s} {'T_down_in':>10s} {'dT':>9s}   upstream flow from"
    )

    for r in zone_boundary_continuity(twin):
        flag = "MISMATCH" if abs(r["ratio"] - 1.0) > 1e-9 else "        "
        w(
            f"  {flag} {r['handoff']:24s} {r['m_dot_up']:9.4f} "
            f"{r['m_dot_down']:9.4f} {r['ratio']:8.5f} "
            f"{r['T_upstream_face']:10.2f} {r['T_downstream_in']:10.2f} "
            f"{r['delta_T']:+9.2f}   {r['m_dot_up_source']}"
        )

    w(
        "  A ratio != 1 scales Kelvin while conserving J/s, so no"
        " energy residual can detect it."
    )

    # ---------- D10 ----------
    w("\n-- D10  solid mass flow: scalar chain vs species network --")
    w(
        f"  {'zone':12s} {'species in':>11s} {'species out':>12s} "
        f"{'scalar':>9s} {'scalar-in':>10s} {'scalar-out':>11s}"
    )

    for r in solid_mass_flow_consistency(twin):
        w(
            f"  {r['zone']:12s} {r['species_in']:11.4f} "
            f"{r['species_out']:12.4f} {r['scalar']:9.4f} "
            f"{r['scalar_minus_species_in']:+10.4f} "
            f"{r['scalar_minus_species_out']:+11.4f}"
        )

    w(
        "  One scalar cannot equal both ends of a stream that loses"
        " mass; that is the D1 mechanism."
    )

    # ---------- D2 ----------
    w("\n-- D2  physical plausibility bounds --")

    for c in plausibility_bounds(twin):
        lo = "  -  " if c["lo"] is None else f"{c['lo']:.0f}"
        hi = "  -  " if c["hi"] is None else f"{c['hi']:.0f}"
        verdict = "ok" if c["ok"] else "VIOLATED"
        w(
            f"  [{verdict:>8s}] "
            f"{c['check']:34s} {c['value']:9.1f} K  "
            f"(bound {lo} .. {hi}, {c['note']})"
        )

    # ---------- D3 ----------
    w("\n-- D3  elemental closure, raw meal -> clinker --")
    w(f"  {'element':8s} {'feed kg/s':>11s} {'product kg/s':>13s} {'rel':>11s}")

    for r in elemental_closure(twin):
        w(
            f"  {r['element']:8s} {r['feed_kg_s']:11.5f} "
            f"{r['product_kg_s']:13.5f} {r['rel']:+11.3e}"
        )

    q = clinker_quality(twin)
    w(f"\n  product stream {q['total_kg_s']:.4f} kg/s:")

    for k, v in sorted(q["pct"].items(), key=lambda kv: -kv[1]):
        if v > 0.01:
            w(f"    {k:12s} {q['parts'][k]:8.4f} kg/s  {v:6.2f} %")

    # ---------- D14 ----------
    fl = free_lime(twin)
    w("\n-- D14  free lime --")
    w(
        f"  {fl['free_lime_pct']:.3f} %  "
        f"({fl['CaO_kg_s']:.4f} of {fl['clinker_kg_s']:.4f} kg/s)  "
        f"band {fl['band'][0]}-{fl['band'][1]} %  "
        f"{'ok' if fl['ok'] else 'OUT OF BAND'}"
    )

    # ---------- D4 ----------
    for zone in MECHANISM_SPLIT_ZONES:

        w(f"\n-- D4  {zone} mechanism split --")
        split = zone_mechanism_split(twin.state, zone)

        if split is None:
            w("  (not published)")
            continue

        w(
            f"  {'pair':14s} {'convection MW':>15s} {'radiation MW':>14s} "
            f"{'radiation %':>13s}"
        )
        for r in split["rows"]:
            w(
                f"  {r['pair']:14s} {r['convection_W']/1e6:15.3f} "
                f"{r['radiation_W']/1e6:14.4f} {r['radiation_pct']:13.2f}"
            )

        w(
            "  radiation % is magnitude-weighted PER CELL. The signed"
        )
        w(
            "  totals to its left cancel where a pair changes sign"
        )
        w(
            "  along the zone, which would read ~97% on a pair whose"
        )
        w(
            "  per-cell truth is ~85%."
        )

        w(
            f"\n  fuel {split['fuel_W']/1e6:.3f} MW | "
            f"reaction sink {split['reaction_W']/1e6:.3f} MW | "
            f"wall loss {split['wall_loss_W']/1e6:.3f} MW"
        )

        if split["eps_gas_mean"] is not None:
            w(
                f"  mean gas emissivity {split['eps_gas_mean']:.3f} | "
                f"mean beam length {split['mean_beam_length_m']:.2f} m"
            )

        cell = split["sign_flip_cell"]
        w(
            "  net heat to the solid turns negative at cell "
            + (str(cell) if cell is not None else "never")
        )

    # ---------- D8 ----------
    w("\n-- D8  NTU per zone --")
    w(
        f"  {'zone':12s} {'L m':>6s} {'a_gs':>8s} {'hv_gs':>7s} "
        f"{'UA kW/K':>9s} {'NTU':>7s} {'(a_ws+a_gw)D/4':>15s}"
    )

    for r in zone_ntu(twin):
        w(
            f"  {r['zone']:12s} {r['L_m']:6.1f} {r['a_gs']:8.4f} "
            f"{r['hv_gs']:7.1f} {r['UA_kW_K']:9.1f} {r['NTU_solid']:7.2f} "
            f"{r['wall_area_identity']:15.4f}"
        )

    w("  last column must be 1.0000; anything else double-counts wall area.")
    w("  hv_gs for burning/transition is the ZONE MEAN implied by the")
    w("  per-cell conductance, not a stored constant -- Faz 5 removed")
    w("  the constants from those two zones.")

    # ---------- D9 ----------
    w("\n-- D9  burning Picard convergence (last call) --")
    p = picard_convergence(twin.state)

    if p is None:
        w("  (not published)")
    else:
        w(
            f"  converged={p['converged']}  error={p['error']:.3e}  "
            f"tol={p['tol']:.0e}  reached tol at iteration="
            f"{p['iterations_to_tol']}  of max_iter={p['max_iter']}"
        )
        w("  (the loop has no break: it always runs max_iter passes)")

    # ---------- D11 ----------
    w("\n-- D11  thermal demand vs fuel supply --")
    t = thermal_demand_vs_supply(twin)

    if t is None:
        w("  (not available)")
    else:
        w(
            f"  raw meal fed            {t['meal']:9.3f} kg/s"
        )
        w(
            f"  potential clinker       {t['clinker_potential']:9.3f} kg/s"
            f"   ({t['clinker_potential'] * 86.4:.0f} t/d,"
            f" meal/clinker {t['meal_to_clinker']:.3f})"
        )
        w(
            f"  fuel supplied           {t['fuel']:9.3f} kg/s"
            f"   -> {t['supply_W'] / 1e6:6.2f} MW"
        )

        lo, hi = t["shc_band"]
        shc = t["shc_J_per_kg"]
        verdict = "OVER-FIRED" if shc > hi else (
            "under-fired" if shc < lo else "ok"
        )

        w(
            f"  [{verdict:>10s}] specific heat consumption "
            f"{shc / 1e3:7.0f} kJ/kg clinker"
            f"   (modern ILC {lo / 1e3:.0f}-{hi / 1e3:.0f})"
        )
        w(
            f"               fuel at band midpoint would be "
            f"{t['fuel_at_band_mid']:.3f} kg/s"
            f"  ({t['fuel'] / t['fuel_at_band_mid']:.2f}x)"
        )
        w(
            f"  chemistry demand, as modelled   "
            f"{t['demand_modelled_W'] / 1e6:6.2f} MW"
        )
        w(
            f"  chemistry demand, full calcination "
            f"{t['demand_full_W'] / 1e6:6.2f} MW"
        )
        w(
            f"  MISSING SINK                    "
            f"{t['missing_sink_W'] / 1e6:6.2f} MW"
        )
        w(
            "  Fuel is a fixed config input, so nothing in the model can"
            " reject a surplus."
        )
        w(
            "  Heat the chemistry does not absorb leaves as temperature,"
            " wall loss and exhaust."
        )

    # ---------- D12 ----------
    w("\n-- D12  plant thermal ledger --")
    led = plant_thermal_ledger(twin)

    if led is None:
        w("  (not available)")
    else:
        w(
            f"  per kg of potential clinker"
            f" ({led['clinker_potential']:.3f} kg/s)"
        )
        w(
            f"  {'':26s} {'MW':>8s} {'kJ/kg':>9s} {'% fuel':>8s}"
            f"   modern ILC"
        )

        for r in led["rows"]:

            if r["band"] is None:
                context = ""
            else:
                lo, hi, what = r["band"]
                verdict = (
                    "HIGH" if r["J_per_kg"] > hi
                    else ("low" if r["J_per_kg"] < lo else "ok")
                )
                context = (
                    f"   {lo / 1e3:.0f}-{hi / 1e3:.0f}"
                    f"  [{verdict}]  {what}"
                )

            sign = "+" if r["side"] == "in" else "-"

            w(
                f"  {sign} {r['label']:24s} {r['W'] / 1e6:8.2f}"
                f" {r['J_per_kg'] / 1e3:9.0f} {100 * r['share']:7.1f}%"
                f"{context}"
            )

        w(
            f"    {'closure (in - out)':26s}"
            f" {led['closure_W'] / 1e6:8.3f} MW"
        )
        w(
            "  Reads the same attributes as the global energy balance,"
            " from the disjoint"
        )
        w(
            "  reaction set -- Calciner_Q_sink already holds"
            " dehydroxylation, Burning_Q_sink"
        )
        w("  already holds the kiln's calcination.")

    # ---------- D13 ----------
    shells = shell_loss_split(twin)

    if shells is not None:

        w("\n-- D13  shell loss per zone (Faz 6 closure) --")
        w(
            f"  {'zone':11s} {'MW':>6s} {'kJ/kg':>7s} {'A_out m2':>9s} "
            f"{'kW/m2':>7s} {'T_shell K':>10s} {'R_cond m2K/W':>13s}   "
            f"layer stack"
        )

        for r in shells["rows"]:
            w(
                f"  {r['zone']:11s} {r['loss_W'] / 1e6:6.3f} "
                f"{r['J_per_kg'] / 1e3:7.1f} {r['area_m2']:9.1f} "
                f"{r['flux_W_per_m2'] / 1e3:7.2f} {r['T_shell']:10.1f} "
                f"{r['R_cond_m2K_W']:13.3f}   {r['stack']}"
            )

        w(
            f"  {'TOTAL':11s} {shells['total_W'] / 1e6:6.3f} "
            f"{shells['total_J_per_kg'] / 1e3:7.1f}"
        )
        w(
            "  kW/m2 is what the LINING model determines; kJ/kg is that"
            " flux times the"
        )
        w(
            "  wall area this plant carries per kg of clinker. A bare"
            " rotary shell runs"
        )
        w(
            "  3-8 kW/m2 and a lagged casing well under 2, so a wall"
            " row that D12 calls"
        )
        w(
            "  HIGH while every flux here is in range is a"
            " geometry-to-throughput"
        )
        w("  mismatch, not a lining error. See D11 for the same signal.")

    # ---------- D15 ----------
    losses = gas_pressure_losses(twin)

    if losses is not None:
        w("\n-- D15  gas-only pressure losses (CFD Euler numbers; a report) --")
        w(
            f"  {'section':9s} {'units':>5s} {'kg/s each':>10s} {'T K':>8s} "
            f"{'v m/s':>7s} {'q Pa':>7s} {'Eu':>6s} {'dP Pa':>8s} {'kW':>8s}"
        )
        for r in losses["rows"]:
            w(
                f"  {r['section']:9s} {r['units']:5d} {r['m_dot']:10.2f} "
                f"{r['T']:8.1f} {r['v']:7.2f} {r['q']:7.2f} "
                f"{r['euler']:6.2f} {r['dP']:8.1f} {r['power_W'] / 1e3:8.1f}"
                f"   {r['kind']}"
            )
        w(
            f"  {'SUM':9s} {'':5s} {'':10s} {'':8s} {'':7s} {'':7s} {'':6s} "
            f"{losses['total_dP']:8.1f} {losses['total_power_W'] / 1e3:8.1f}"
        )
        w(
            "  Gas only, in series along one string. Loading lowers a"
            " cyclone's dP and adds"
        )
        w(
            "  the risers' hold-up; the kiln, ducts, filter and stack are"
            " not here, so the"
        )
        w("  power is these losses' share of the fan's work, not its duty.")

    # ---------- D16 ----------
    budget = calciner_energy_budget(twin)

    if budget is not None:
        w("\n-- D16  calciner energy budget (a report) --")
        for side, terms in (("IN ", budget["terms_in"]), ("OUT", budget["terms_out"])):
            for name, value in terms:
                w(f"  {side} {name:16s} {value / 1e6:9.2f} MW")
        w(f"      {'residual':16s} {budget['residual_W']:9.2e} W")
        lo, hi = ILC_CALCINATION_BAND
        tlo, thi = ILC_OUTLET_T_BAND
        w(
            f"  calcination of the meal to the kiln {budget['calcination'] * 100:5.1f} %"
            f"   (ILC {lo * 100:.0f}-{hi * 100:.0f} %)"
        )
        w(
            f"  gas outlet {budget['Tg_out']:7.1f} K   (ILC {tlo:.0f}-{thi:.0f} K);"
            f" p_CO2 {budget['p_CO2_out']:.3f} atm -> T_eq {budget['T_eq_out']:7.1f} K,"
            f" margin {budget['Tg_out'] - budget['T_eq_out']:+.1f} K"
        )
        w(
            f"  to {budget['target'] * 100:.0f} %: >= {budget['extra_heat_W'] / 1e6:.1f} MW"
            f" of reaction heat, {budget['extra_fuel']:.2f} kg/s of calciner fuel"
            " (the hotter outlet not included)"
        )
        w(
            f"  kiln gas in {budget['T_kiln_gas']:7.1f} K, tertiary air"
            f" {budget['T_tertiary']:7.1f} K, calciner fuel share"
            f" {budget['fuel_share'] * 100:.0f} %"
        )

    # ---------- D17 ----------
    e = co2_emissions(twin)
    w("\n-- D17  CO2 emissions (a report) --")
    w(
        f"  fuel     {e['fuel_CO2_kg_s']:7.3f} kg/s   "
        f"{e['fuel_CO2_per_clinker']:6.3f} kg/kg clinker"
    )
    w(
        f"  process  {e['process_CO2_kg_s']:7.3f} kg/s   "
        f"{e['process_CO2_per_clinker']:6.3f} kg/kg clinker"
        f"   (IPCC Tier 1 {e['ipcc_process_CO2_per_clinker']:.2f})"
    )
    w(
        f"  total    {e['total_CO2_kg_s']:7.3f} kg/s   "
        f"{e['total_CO2_per_clinker']:6.3f} kg/kg clinker"
        f"   on {e['clinker_kg_s']:.2f} kg/s clinker"
    )
    if e["calciner_gas_CO2_kg_s"] is not None:
        w(
            f"  calciner outlet gas CO2 {e['calciner_gas_CO2_kg_s']:7.3f} kg/s"
            f"   (gap {e['total_CO2_kg_s'] - e['calciner_gas_CO2_kg_s']:+.3f}:"
            " preheater calcination less the air's CO2)"
        )
    for name, f in e["factors"].items():
        w(
            f"  fuel EF {f['fuel'] * 1e9:6.2f} t CO2/TJ ({f['basis']})"
            f"   {name} {f['default'] * 1e9:6.2f}"
            f"   {100 * (f['fuel'] / f['default'] - 1):+.1f} %"
        )
    w(
        f"  SO2 from the fuel {e['SO2_kg_s']:.3f} kg/s: captured as CaSO4 "
        f"{e['SO2_captured_kg_s']:.3f} kg/s, to the stack "
        f"{e['SO2_stack_kg_s'] if e['SO2_stack_kg_s'] is not None else float('nan'):.3g} kg/s "
        f"(equilibrium capture); clinker SO3 {100 * e['clinker_SO3']:.2f} %"
    )

    w("\n================================================================\n")

    return "\n".join(out)
