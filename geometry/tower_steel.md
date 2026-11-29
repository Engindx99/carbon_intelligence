# Preheater steel tower

Design: `docs/superpowers/specs/2026-11-29-preheater-steel-tower-design.md`. Code: `tools/steel_tower.py`
(loads, frame), `tools/steel_check.py` (check, sizing; `python3 -m tools.steel_check` writes
`geometry/tower_steel.json`), `geometry/macros/steel_tower.bas` (SolidWorks), `tools/acad_run.py` (AutoCAD 2027).

## Chain

`plant_geometry` -> `equipment_loads` / `build_frame` -> `size_frame` -> `tower_steel.json` ->
`python3 tools/gen_geometry.py` (writes `geometry/tower_members.txt` + the macro's N_MEMBERS, V_TOTAL) ->
`python3 tools/sw_run.py steel_tower_solid.main steel_tower_solid.sheet` (SLDPRT, STEP, sheet PDF + DXF) ->
`python3 tools/acad_run.py tower` (3D wireframe DWG) and `sheet` (sheet DWG).

## Frame (user, 29 Nov 2026: like the plant photo, few parts)

One braced steel frame per string (string 2 the x-mirror): corner columns, floors at each cyclone's
support level, an H of beams under each cyclone (two beams wall to wall, the ring's two sides across),
a full X (two diagonals) per storey (<= 15 m) on the two x faces only; the front (plant -y)
and back faces carry none (`OPEN_Y_FACES`, user 29 Nov): they are portal frames, so their columns and beams
take the sway in y (columns grow to box sections), a ladder up one face.
466 members, 8 storeys, top 98.7 m.

## Scope: geometry, not statics (user, 29 Nov 2026)

Structural analysis is not this project's subject. The tower is a geometry model: where the columns, floors,
braces and openings go so that it fits the equipment and its pipes. The sizing below only gave plausible
member sizes; it is indicative, not a structural design, and is not to be developed further (no P-delta,
seismic, code checks). The code review (29 Nov) found the compression buckling reduction in
`tools/steel_check.py` has the wrong sign (`Nc`, line ~167) and ladder nodes take a share of the wind;
both left as they are for this reason, so the utilisations below are not reliable.

## Loads and sizing (indicative; Estimated unless a source is named)

- Equipment: shell + lining + meal hold-up on each cyclone's wetted area and volume
  (`ESTIMATED_SPECIFIC`: shell 20 mm steel, lining 200 mm at 2400 kg/m3, meal 2 % at 1100 kg/m3);
  applied at the support ring's four corners, at the barrel/cone junction.
- Self-weight; wind EN 1991-1-4 principle, v_b 30 m/s, q = 1/2 rho v^2 (z/10)^0.4, c_f 1.3, along x and y.
- ULS: 1.35 G, 1.35 G + 1.5 W_x, 1.35 G + 1.5 W_y. S355, EN 1993-1-1 principle (linear interaction,
  chi from 6.3.1 curve b about the weak axis, system length), partial factors 1.0.
- Result: sizing limit 0.9 (indicative, see above), 0 clashes with the cyclones' barrels, cones, outlet
  pipes, the risers' inclined ducts, the volutes, the calciner vessel, the gooseneck and the meal routes;
  reactions equal the weights (relative 1e-10); cantilever test of the frame element passes (PL^3/3EI,
  both axes). A section that would grow into the equipment is not taken (sizing stops at the last one
  that clears), so two members stay a little over the limit (worst 1.07): their next section, BOX1500,
  does not fit between the floors. The perimeter is pushed out (x_lo to 4.5 m, y_hi to 2.3 m) to clear
  the gooseneck's legs and arms; a ring side or beam a riser duct crosses is left out and the cyclone
  rests on its connected ring corners.

## Not modelled / what that affects

| Excluded | Why acceptable | Output affected |
|---|---|---|
| Connections, welds, bolts, base plates, foundation | outside scope (spec non-goals) | member forces at joints, all joint design |
| Seismic | no site data | utilisation of columns and braces (could govern) |
| Dynamic wind, vortex shedding, fatigue | not part of the first design | slender braces |
| Second-order effects (P-delta) | linear analysis | columns at 15 m storeys |
| Torsion stiffness J (taken 0.1 Iz) | does not govern here | beam torsion check absent |
| Decking, handrails, stairs | no load path role | steel mass (low) |
| TA duct, C5's inlet elbow, C1 twin's volutes and branches as clash bodies | not in `equipment_axes` | SolidWorks interference (`plant_assembly.clash`) is the check for these |
| Pipe openings: braces/spokes a pipe crosses are left out; intermediate levels moved up to 3 m | a pipe cannot pass a beam | local frame stiffness; verify openings with a structural engineer |

Section tables were typed from memory (EN 10365 / manufacturer values; BOX and CHS sections computed
from their dimensions): verify against a table before issue. Clash radii are envelope half-widths.

## Models

SolidWorks and STEP hold one envelope box per member (width x depth x length), SolidWorks frame y up
(plant (x, y, z) -> (x, z, -y)), as `plant_assembly`. The AutoCAD DWG is a 3D wireframe: a LINE per member
on `col`, `beam`, `brace`, `platform`, `ladder`, the equipment's axes on `ref_equipment`, level
elevations on `dim`. Its layer counts are compared with the member list on every run.
