# ======================================================
# Raw meal composition
#
# Mass fractions of the meal as it enters the preheater, free
# moisture included, by solid species (chemistry.phases.SolidPhases);
# they sum to 1. Users normalise by the sum all the same.
#
# Built by rawmix.to_twin from configs/raw_mix.yaml: the raw mix
# designed from the raw materials' analyses, or the twin's nominal
# meal (configs/raw_materials/nominal_meal.yaml). Up to 7 Dec 2026
# the nominal meal was written out here as species masses [kg]:
# H2O 1000, Bound_H2O 2000, CaCO3 73000, SiO2 13000, Al2O3 4000,
# Fe2O3 3000; rawmix rebuilds the same fractions
# (tests/test_raw_mix.py).
#
# RAW_MEAL_DESIGN says what produced it: materials, proportions,
# moduli, solver status.
# ======================================================
from rawmix.to_twin import design_raw_meal

# The minor oxides and the analysis remainder enter as the inert Minor
# species (SolidPhases.Minor, 7 Dec 2026); before it they were refused.
RAW_MEAL_COMPOSITION, RAW_MEAL_DESIGN = design_raw_meal()
