import math

import numpy as np

from chemistry.thermo_data import T_REF
from chemistry.thermo_data import reaction_enthalpy_per_kg
from chemistry.thermo_data import reaction_state_limit
from physics.physics import h_solid


R_GAS = 8.314


# ======================================================
# CLINKER KINETICS: CALIBRATED, AND SAID SO
#
# The Arrhenius SHAPE (activation energy) of the four
# clinkering reactions is Mastorakos et al. (1999), the set the
# FLS models carry (Ritschel et al. 2024, arXiv:2405.03208,
# Table A.1; Svensen et al. 2025, arXiv:2504.02886, Table 5).
# Its prefactors are NOT taken: those papers call them "guiding
# values for tuning" and scale them by 1e2-1e10 to their plant
# (2504.02886 sec. 4.2), with a concentration basis that does
# not carry over to this model's first-order march.
#
# Instead each prefactor is SOLVED from one anchor, a stated
# conversion after a stated isothermal time at a stated
# temperature, each from a plant-chemistry source
# (cementkilns.co.uk, "Thermochemistry of clinker burning"):
#
#   aluminate, ferrite  form from 650-900 C and are
#       "complete below 1300 C": 99 % in 600 s at 1473 K
#       (600 s, about a third of the kiln transit, is this
#       model's reading of "before 1300 C", not a quote).
#       Belite USED this anchor; since 15 Nov 2026 it follows the
#       measured Jander law of Alonso et al. 2019 (chemistry/belite.py)
#   alite  "only begins to form when liquid is formed", the
#       liquid appearing over 1300-1425 C; the burning zone
#       holds the clinker "perhaps 10-20 minutes": free lime
#       down to 1.25 % of clinker (preferred 1.0-1.5 %,
#       CA 2189804) after 900 s at 1450 C = 1723 K
#
# So a k0 below is a consequence of its anchor, and the anchor
# is what to argue with.
# ======================================================
def anchored_prefactor(
    activation_energy,
    T_anchor,
    t_anchor,
    conversion,
    window=1.0,
):
    """k0 [1/s] of a first-order reaction that reaches
    `conversion` of its limiting reactant after `t_anchor` [s]
    at `T_anchor` [K], where its temperature window is
    `window`."""

    if not (0.0 < conversion < 1.0 and t_anchor > 0.0 and window > 0.0):
        raise ValueError(
            "anchor needs 0 < conversion < 1, t > 0 and window > 0"
        )

    k_anchor = -math.log(1.0 - conversion) / t_anchor

    return (
        k_anchor
        / window
        * math.exp(activation_energy / (R_GAS * T_anchor))
    )


class ReactionBase:

    def __init__(self):

        self.R = 8.314

        # ================= KINETICS =================
        # Must be overridden by each reaction model
        self.prefactor = None
        self.activation_energy = None

        # ================= THERMODYNAMICS =================
        # deltaH: the standard reaction enthalpy at 298.15 K [J/kg of
        # the basis species]. A reaction model sets it with
        # use_thermochemistry(), which derives it from the species
        # data in chemistry.thermo_data rather than a typed constant.
        self.deltaH = None
        self.thermo_reaction = None
        self.T_state_limit = math.inf

        # (gas_thermo.GasMixture, kg of it per kg basis) for a
        # reaction that sends gas out of the bed; see
        # effective_enthalpy. None for the solid-solid reactions.
        self.released_gas = None

        # ================= TEMPERATURE =================
        self.T_start = 300.0
        self.T_end = 2000.0


    # ======================================================
    # THERMOCHEMISTRY FROM SPECIES DATA
    #
    # `name` is a key of chemistry.thermo_data.REACTIONS, whose
    # stoichiometry is written per mole of the species this model
    # meters (the `reacted` of heat_sink). deltaH becomes that
    # reaction's dH(298.15 K) per kg of it; reaction_enthalpy(T)
    # is the same reaction at T by Kirchhoff's law.
    # ======================================================
    def use_thermochemistry(self, name):

        self.thermo_reaction = name
        self.deltaH = reaction_enthalpy_per_kg(name, T_REF)
        self.T_state_limit = reaction_state_limit(name)


    def reaction_enthalpy(self, T):
        """Kirchhoff dH_r(T) [J/kg basis]: products and reactants all
        at T, phase transitions included (chemistry.thermo_data)."""

        if self.thermo_reaction is None:
            raise ValueError(
                f"{self.__class__.__name__}: no thermochemistry bound "
                "(call use_thermochemistry)"
            )

        return reaction_enthalpy_per_kg(self.thermo_reaction, float(T))


    # ======================================================
    # THE HEAT A CELL'S SOLID ROW SINKS [J/kg basis]
    #
    # The twin carries the bed's enthalpy as ONE curve per kg,
    # physics.h_solid, whatever the bed is made of (13 Oct 2026),
    # and the gas a reaction releases leaves the bed at the bed
    # temperature carrying its own gas enthalpy (the
    # dm_gas h_gas(Ts) term of physics.variable_flow_rows; the
    # preheater books the vapour at h_solid and its gas mixture
    # rates it as H2O, the same difference). Per kg of basis
    # reacted at T, a cell's flows therefore already account
    #
    #   nu (h_gas(T) - h_solid(T))
    #
    # of enthalpy change, nu the kg of gas per kg basis: the
    # products' gas is booked at h_gas where the reactant was at
    # h_solid. For the cell to take up exactly the Kirchhoff
    # reaction enthalpy dH_r(T) at T -- reactants and products
    # all at T -- the sink is the rest:
    #
    #   q(T) = dH_r(T) - nu (h_gas(T) - h_solid(T))
    #
    # Summed with the flows that is dH_r(T), so the zone
    # balances close on the real reaction heat at the real
    # temperature -- exactly at the converged state; while a zone
    # iterates, its rows rate the gas at the current iterate and
    # the sink at the chemistry pass's temperature, and the two
    # meet at the fixed point. With the old constant sink at 298.15 K the
    # same sum was dH_r(298) + nu (h_gas - h_solid), which put
    # ~14 kJ/mol too much into calcination at 1100 K (the
    # lumped Cp is wrong for CaCO3 and CaO, and the gas Cp is
    # not the solid's).
    #
    # A REACTANT THAT CANNOT EXIST ABOVE T_lim (drying: liquid
    # water, 373.15 K at ~1 atm) reacts at T_lim, however hot the
    # bed: the water boils there and its vapour is then carried to
    # T as gas. The bed rows, though, price the free water on the
    # lumped h_solid up to the bed's T, which no liquid did; the
    # sink must take that back. Per kg, with the boiling at T_lim
    # and the vapour carried from T_lim to T,
    #
    #   q(T) = [H_g(T) - H_l(T_lim)] - (h_gas(T) - h_solid(T))
    #          - (h_solid(T) - h_solid(T_lim))  =  q(T_lim)
    #
    # since H_g(T) - h_gas(T) is H_g(298.15) for one H2O dataset
    # (thermo_data and gas_thermo both read NIST's). So above T_lim
    # the sink is simply its value at T_lim.
    #
    # The solid-solid reactions release nothing, so q = dH_r(T).
    # What this does NOT fix is the bed's own sensible heat: the
    # lumped Cp still prices CaCO3, CaO and the clinker alike,
    # which is the species-resolved solid enthalpy's job (Faz A
    # of the Kirchhoff plan).
    #
    # Memoised on the exact temperature: the parcel trains and the
    # sub-steps of a cell ask for the same T many times, and one
    # evaluation (several species' H, h_gas, h_solid) costs ~40 us.
    # The cache holds a pure function of T, so it cannot go stale;
    # it is dropped whole when full.
    # ======================================================
    _Q_CACHE_SIZE = 8192

    def effective_enthalpy(self, T):

        T = float(T)

        cache = self.__dict__.setdefault("_q_cache", {})
        q = cache.get(T)
        if q is not None:
            return q

        Tq = min(T, self.T_state_limit)

        q = self.reaction_enthalpy(Tq)

        if self.released_gas is not None:
            gas, nu = self.released_gas
            q -= nu * (gas.h(Tq, T_REF) - h_solid(Tq, T_REF))

        if len(cache) >= self._Q_CACHE_SIZE:
            cache.clear()
        cache[T] = q

        return q


    def _effective_enthalpy_array(self, T):

        T = np.asarray(T, dtype=float)

        if T.ndim == 0:
            return self.effective_enthalpy(float(T))

        return np.vectorize(self.effective_enthalpy, otypes=[float])(T)


    # ======================================================
    # PARAMETER VALIDATION
    # ======================================================
    def validate_parameters(self):

        if self.prefactor is None:
            raise ValueError(
                f"{self.__class__.__name__}: "
                "prefactor is not defined"
            )


        if self.activation_energy is None:
            raise ValueError(
                f"{self.__class__.__name__}: "
                "activation_energy is not defined"
            )


        if self.deltaH is None:
            raise ValueError(
                f"{self.__class__.__name__}: "
                "deltaH is not defined"
            )


        if self.T_end <= self.T_start:
            raise ValueError(
                f"{self.__class__.__name__}: "
                "Invalid temperature window"
            )


    # ======================================================
    # TEMPERATURE WINDOW
    # ======================================================
    def temperature_window(self, T):

        window = (
            (T - self.T_start)
            /
            (self.T_end - self.T_start + 1e-12)
        )


        # A scalar T (np.float64 is a float) takes min/max: the
        # same value without numpy's array dispatch, which cost
        # more than the arithmetic on the per-cell calls.
        if isinstance(window, float):
            return min(max(window, 0.0), 1.0)

        return np.clip(
            window,
            0.0,
            1.0,
        )


    # ======================================================
    # ARRHENIUS RATE
    # ======================================================
    def reaction_rate(self, T):

        self.validate_parameters()


        T_safe = (
            max(T, 1.0)
            if isinstance(T, float)
            else np.maximum(T, 1.0)
        )


        arrhenius = (
            self.prefactor
            *
            np.exp(
                -self.activation_energy
                /
                (self.R * T_safe)
            )
        )


        rate = (
            arrhenius
            *
            self.temperature_window(T_safe)
        )


        finite = (
            math.isfinite(rate)
            if isinstance(rate, float)
            else np.all(np.isfinite(rate))
        )

        if not finite:

            raise FloatingPointError(
                f"{self.__class__.__name__}: "
                "reaction_rate produced NaN/Inf"
            )


        return rate


    # ======================================================
    # ARRHENIUS RATE DERIVATIVE [1/(s K)]
    #
    # d/dT of reaction_rate, for the source-term linearisation
    # in physics.variable_flow_rows.apply_solid_energy_balance.
    # Analytic, because a finite difference of a rate that
    # crosses orders of magnitude within a cell is not worth
    # trusting.
    #
    # With k(T) = A exp(-EA/RT) w(T) and w the clipped window:
    #
    #   dk/dT = A exp(-EA/RT) [ w EA/(R T^2) + w' ]
    #
    # Both terms are >= 0: the Arrhenius factor grows with T and
    # the window is non-decreasing. So dk/dT >= 0 ALWAYS, which
    # is the property the linearisation relies on -- it is what
    # makes the slope join the diagonal with the sign Patankar's
    # rule requires. A subclass that overrides reaction_rate must
    # override this with it and must preserve that sign.
    #
    # Zero wherever the rate is pinned: below T_start the window
    # is clipped to 0 and kills both terms, and at the T_safe
    # floor dT_safe/dT is 0.
    # ======================================================
    def reaction_rate_derivative(self, T):

        self.validate_parameters()

        span = self.T_end - self.T_start + 1e-12

        # Scalar fast path, for the same reason reacted_mass has
        # one: the solid row evaluates this once per cell per
        # Picard iteration.
        if isinstance(T, float):

            if T <= 1.0:
                return 0.0

            window = (T - self.T_start) / span

            if window <= 0.0:
                return 0.0

            # Past T_end the window is clipped, so it no longer
            # contributes a slope -- only the Arrhenius factor does.
            if window >= 1.0:
                window = 1.0
                window_slope = 0.0
            else:
                window_slope = 1.0 / span

            arrhenius = self.prefactor * math.exp(
                -self.activation_energy / (self.R * T)
            )

            derivative = arrhenius * (
                window
                * self.activation_energy
                / (self.R * T * T)
                + window_slope
            )

            if not math.isfinite(derivative):
                raise FloatingPointError(
                    f"{self.__class__.__name__}: "
                    "reaction_rate_derivative produced NaN/Inf"
                )

            return derivative

        T = np.asarray(T, dtype=float)

        T_safe = np.maximum(T, 1.0)

        window = self.temperature_window(T_safe)

        window_slope = np.where(
            (T_safe > self.T_start)
            & (T_safe < self.T_end)
            & (T > 1.0),
            1.0 / span,
            0.0,
        )

        arrhenius = (
            self.prefactor
            * np.exp(
                -self.activation_energy
                / (self.R * T_safe)
            )
        )

        derivative = arrhenius * (
            window
            * self.activation_energy
            / (self.R * T_safe * T_safe)
            + window_slope
        )

        # The T_safe floor freezes the rate, so the derivative
        # through it is zero, not the frozen value's slope.
        derivative = np.where(
            T > 1.0,
            derivative,
            0.0,
        )

        if np.any(~np.isfinite(derivative)):
            raise FloatingPointError(
                f"{self.__class__.__name__}: "
                "reaction_rate_derivative produced NaN/Inf"
            )

        return derivative


    # ======================================================
    # REACTION HEAT DERIVATIVE [W/K]
    #
    # d/dT of the heat this cell's reaction absorbs, given the
    # mass available to it and the time it has. It is the S in
    #
    #   Q(Ts) ~ Q(Ts*) + S (Ts - Ts*)
    #
    # that apply_solid_energy_balance moves to the diagonal.
    #
    # Q = available (1 - exp(-k dt)) q(T), q = effective_enthalpy,
    # and `available` is
    # held FIXED here: it is the flow entering the cell, set by
    # the cells upstream. Differentiating it as well would add
    # the lower-triangular part of the Jacobian, which is not
    # the stiff term and would change the matrix sparsity.
    #
    #   dQ/dT = available dt exp(-k dt) q(T) dk/dT
    #
    # The q'(T) (1 - exp(-k dt)) term -- the Kirchhoff dCp -- is
    # left out: it is ~1e-4 of the Arrhenius term per K, and S
    # only shapes the PATH to the fixed point, never the answer
    # (see reaction_heat_slope).
    #
    # Non-negative whenever available and dt are, since
    # dk/dT >= 0.
    # ======================================================
    def reaction_heat_derivative(
        self,
        available,
        T,
        dt,
        p_CO2=None,
    ):

        # p_CO2: the back-pressure a gas-gated subclass rates
        # against (calcination). None keeps every other reaction's
        # one-argument rate law, which knows nothing of it.
        kw = {} if p_CO2 is None else {"p_CO2": p_CO2}

        if (
            isinstance(available, float)
            and isinstance(dt, float)
            and isinstance(T, float)
        ):

            if available <= 0.0 or dt <= 0.0:
                return 0.0

            rate = float(self.reaction_rate(T, **kw))
            slope = self.reaction_rate_derivative(T, **kw)

            if slope <= 0.0:
                return 0.0

            return (
                available
                * dt
                * math.exp(-rate * dt)
                * self.effective_enthalpy(T)
                * slope
            )

        available = np.asarray(available, dtype=float)
        dt = np.asarray(dt, dtype=float)

        rate = np.asarray(self.reaction_rate(T, **kw), dtype=float)
        slope = np.asarray(
            self.reaction_rate_derivative(T, **kw),
            dtype=float,
        )

        derivative = (
            np.maximum(available, 0.0)
            * np.maximum(dt, 0.0)
            * np.exp(-rate * np.maximum(dt, 0.0))
            * self._effective_enthalpy_array(T)
            # Clamped for the same reason the scalar path returns
            # 0.0 on a non-positive slope: a negative value on the
            # solid row's diagonal would REMOVE diagonal dominance
            # instead of adding it. The scalar path had this guard
            # and the array path did not.
            * np.maximum(slope, 0.0)
        )

        if np.any(~np.isfinite(derivative)):
            raise FloatingPointError(
                f"{self.__class__.__name__}: "
                "reaction_heat_derivative produced NaN/Inf"
            )

        return derivative


    # ======================================================
    # TEMPERATURE AT WHICH THIS REACTION STOPS [K]
    #
    # The temperature below which the rate is EXACTLY zero, so
    # Q(T_vanish) = 0 exactly. For the base window law that is
    # T_start, where temperature_window clips to 0. A subclass
    # whose rate is gated by something else -- calcination, by
    # the CO2 back-pressure -- overrides this with its own.
    #
    # It is the anchor of the chord in reaction_heat_slope
    # below, so it has to be an EXACT zero of Q, not an
    # approximate one, or the chord stops being a secant of the
    # real function.
    # ======================================================
    def rate_vanishing_temperature(self):

        return float(self.T_start)


    # ======================================================
    # SLOPE HANDED TO THE SOLID ROW'S DIAGONAL [W/K]
    #
    # This is the S that apply_solid_energy_balance puts on the
    # diagonal, and reaction_heat_derivative above is only one
    # candidate for it.
    #
    # THE KEY IDENTITY. The linearisation is
    #
    #   Q_eff(Ts) = Q(Ts*) + S (Ts - Ts*)
    #
    # and at the fixed point Ts == Ts*, so Q_eff == Q(Ts*) FOR
    # ANY S WHATSOEVER. The converged answer does not depend on
    # S at all. S is therefore free to be chosen for robustness,
    # and the tangent is a poor choice for a SATURATING source.
    #
    # WHY THE TANGENT FAILS. Q = available (1 - exp(-k dt)) dH
    # saturates at available*dH once k*dt is large, and a
    # saturated sink has no slope. Measured for calcination at
    # the literature rate with dt = 66 s, in W/K per kg/s:
    #
    # (against the representative 0.25 atm; the calciner now
    # rates against its local CO2, which moves the plateau to
    # ~1103 K but not the shape. Measured before the
    # dG(T) equilibrium (7 Dec 2026) puts these plateaus ~10 K colder: 1077.6 K at 0.25 atm.)
    #   1088 K (plateau)  6.8e5
    #   1100 K            2.5e3
    #   1110 K            9.7
    #   1150 K            4e-14
    #   >= 1200 K         ~0
    #
    # So the tangent stabilises the NEIGHBOURHOOD of the
    # solution and gives nothing from a hot start. Solving a
    # single calciner cell that starts at 1223 K, where the
    # kinetics demand 36 MW and the streams carry 5 MW, gives
    # Ts = -704 K -- which is the negative hot face the shell
    # closure used to reject.
    #
    # THE CHORD. Use instead the secant to the temperature where
    # the reaction stops:
    #
    #   S = max( dQ/dTs , Q(Ts*) / (Ts* - T_vanish) )
    #
    # This is not invented damping. It is a secant of the TRUE
    # Q(T) through two EXACT points of it: Q(T_vanish) = 0,
    # because the rate is identically zero there, and Q(Ts*),
    # the value the chemistry just computed. Substituting gives
    #
    #   Q_eff(T) = Q(Ts*) (T - T_vanish) / (Ts* - T_vanish)
    #
    # a sink that vanishes at the equilibrium temperature and
    # equals the computed value at Ts*. That is the physical
    # statement the tangent cannot express -- a cell cannot
    # absorb reaction heat below the temperature at which its
    # own product gas stops the reaction -- and it makes the
    # solve unconditionally bounded, because the energy equation
    # can always find a T >= T_vanish that balances.
    #
    # Same cell as above, with the chord: Ts lands at 1106 K and
    # the sink applied is 4.9 MW, i.e. what the cell actually
    # has. Iterated to its fixed point it reaches 1088.03 K with
    # the energy balance closing exactly. A cell with heat to
    # spare reaches the IDENTICAL fixed point under chord and
    # tangent (2783.1353 K, reaction complete), which is the
    # identity above doing its work: the chord changes the path,
    # never the answer.
    #
    # max() and not the chord alone, so this is never weaker
    # than the tangent. Over-damping only slows convergence;
    # under-damping is what breaks the solve.
    # ======================================================
    def reaction_heat_slope(
        self,
        available,
        T,
        dt,
        p_CO2=None,
    ):

        # The chord and the tangent must see the SAME back-pressure
        # as the rate they linearise, or T_vanish stops being an
        # exact zero of it.
        kw = {} if p_CO2 is None else {"p_CO2": p_CO2}

        tangent = self.reaction_heat_derivative(
            available,
            T,
            dt,
            **kw,
        )

        T = float(T)
        available = float(available)
        dt = float(dt)

        if available <= 0.0 or dt <= 0.0:
            return 0.0

        T_vanish = self.rate_vanishing_temperature(**kw)

        span = T - T_vanish

        # At or below the stopping temperature the reaction is
        # dead and there is no chord to take: Q is zero and so
        # is its secant.
        if span <= 0.0:
            return float(tangent)

        rate = float(self.reaction_rate(T, **kw))

        heat = (
            self.reacted_mass(available, rate, dt)
            * self.effective_enthalpy(T)
        )

        chord = heat / span

        if not math.isfinite(chord):
            raise FloatingPointError(
                f"{self.__class__.__name__}: "
                "reaction_heat_slope produced NaN/Inf"
            )

        return max(float(tangent), chord)


    # ======================================================
    # REACTED MASS
    # ======================================================
    def reacted_mass(
        self,
        available,
        rate,
        dt,
    ):

        # Scalar fast path, taken by the steady-state flow
        # march (react_flow), which evaluates one cell at a
        # time many times per solve. Same formula and the same
        # physical limits as the array path below.
        if (
            isinstance(available, float)
            and isinstance(rate, float)
            and isinstance(dt, float)
        ):

            if not (math.isfinite(rate) and math.isfinite(available)):
                raise FloatingPointError(
                    f"{self.__class__.__name__}: "
                    "invalid reaction rate"
                )

            reacted = available * (1.0 - math.exp(-rate * dt))

            return min(max(reacted, 0.0), max(available, 0.0))


        if np.any(~np.isfinite(rate)):
            raise FloatingPointError(
                f"{self.__class__.__name__}: "
                "invalid reaction rate"
            )


        reacted = (
            available
            *
            (
                1.0
                -
                np.exp(
                    -rate * dt
                )
            )
        )


        # physical limit
        reacted = np.minimum(
            reacted,
            available,
        )


        reacted = np.maximum(
            reacted,
            0.0,
        )


        if np.any(~np.isfinite(reacted)):

            raise FloatingPointError(
                f"{self.__class__.__name__}: "
                "reacted mass produced NaN/Inf"
            )


        return reacted


    # ======================================================
    # REACTION HEAT [W, or J per step for the inventory forms]
    #
    # `T` is the temperature the reaction ran at -- the one its
    # rate was evaluated at -- scalar, or one per element of
    # `reacted`. It is required: the heat of a reaction is a
    # function of where it happens (effective_enthalpy).
    # ======================================================
    def heat_sink(
        self,
        reacted,
        T,
    ):

        self.validate_parameters()

        if isinstance(reacted, float) and np.ndim(T) == 0:
            heat = reacted * self.effective_enthalpy(float(T))
        else:
            heat = (
                np.asarray(reacted, dtype=float)
                * self._effective_enthalpy_array(T)
            )


        # A scalar takes math.isfinite: the same check without
        # numpy's array dispatch (as reaction_rate).
        finite = (
            math.isfinite(heat)
            if isinstance(heat, float)
            else np.all(np.isfinite(heat))
        )

        if not finite:

            raise FloatingPointError(
                f"{self.__class__.__name__}: "
                "heat sink produced NaN/Inf"
            )


        return heat