# Preheater Steel Tower Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate the steel support tower of the preheater: member list, SolidWorks model, AutoCAD DWG, checked members.

**Architecture:** `tools/steel_tower.py` derives equipment positions/loads from `geometry/plant_geometry.py` and writes `geometry/tower_steel.json` (single source). A SolidWorks macro builds the 3D frame from it, exports DXF/STEP; `tools/acad_run.py` opens those with `accoreconsole`, normalises layers and verifies counts. `tools/steel_check.py` checks members and clashes.

**Tech Stack:** Python 3 (repo), VBA macros via `tools/sw_run.py`, AutoCAD 2027 `accoreconsole.exe` (`C:\Program Files\Autodesk\AutoCAD 2027\`), pytest.

**Spec:** `docs/superpowers/specs/2026-11-29-preheater-steel-tower-design.md`

## Global Constraints

- SI units only. Dimensions only in `geometry/plant_geometry.yaml`; macro Const blocks written by `tools/gen_geometry.py`, never by hand; `python3 tools/gen_geometry.py --check` must stay clean.
- Equipment geometry is read-only reference; the calciner ILC work is uncommitted, so the tower must re-read `tower_layout(g)` on every run (no cached coordinates).
- Steel S355, EN 1993-1-1 / EN 1991 principles; every value without a source is marked `Estimated`.
- Tests: `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 pytest tests/`.
- Do not broad `find/grep` under `geometry/`; never read `.dxf`.
- WSL paths to AutoCAD via `wslpath -w`; `loader_modules.txt` stays CRLF.

## Review Focus

- Equipment moves (yaml edit): member list changes, columns still under every cyclone load path.
- Two strings: string 2 is the x-mirror of string 1; members must not cross x = 0 clash-free.
- A member axis passing through a riser, meal pipe or gooseneck leg is reported as a clash, not silently shifted.
- `accoreconsole` missing/failing: `acad_run.py` raises with the log tail, no empty DWG written.
- Load balance: sum of column reactions equals sum of equipment weights within 1e-6 relative.

---

### Task 1: Equipment loads and levels

**Files:**
- Create: `tools/steel_tower.py`
- Test: `tests/test_steel_tower.py`

**Interfaces:**
- Produces: `equipment_loads(g) -> list[dict]` with keys `name` (str), `string` (1|2), `xyz` (tuple[float,float,float], m, support-flange centre), `mass` (kg, refractory + meal filled, `Estimated`), `D` (m, outer), `H` (m). Covers C1 twin, C2, C3, C4, C5, calciner stub, gooseneck legs, per string.

- [ ] **Step 1: Write failing tests** `test_loads_cover_every_cyclone` (names C1a, C1b, C2..C5 present for string 1 and mirrored for string 2, x of string 2 = -x of string 1) and `test_mass_is_positive_and_estimated` (all `mass > 0`).
- [ ] **Step 2: Run** `pytest tests/test_steel_tower.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `equipment_loads`.** Positions from `tower_layout(g)["cols"]` plus `layout(g)` levels and `cyclone(g, name)` dimensions; mass = steel shell + refractory + meal hold-up from stated `Estimated` densities and thicknesses held in a module-level dict `ESTIMATED_SPECIFIC` (each with a comment naming its basis).
- [ ] **Step 4: Run tests.** Expected: PASS.
- [ ] **Step 5: Commit** `git add tools/steel_tower.py tests/test_steel_tower.py && git commit -m "Steel tower: equipment loads"`.

### Task 2: Frame generator and member list

**Files:**
- Modify: `tools/steel_tower.py`
- Create output: `geometry/tower_steel.json`
- Test: `tests/test_steel_tower.py`

**Interfaces:**
- Consumes: `equipment_loads(g)`.
- Produces: `build_frame(g) -> dict` with `nodes` (id -> [x,y,z]), `members` (list of `{id, n1, n2, section, role}`; role in `column|beam|brace|platform|ladder`), `levels` (list of z), `sections` (name -> A, Iy, Iz, Wel, source); `write_frame(path)`; deterministic output (sorted ids).

- [ ] **Step 1: Write failing tests**: `test_frame_is_deterministic` (two builds equal), `test_every_load_has_a_column_within_gap` (each load xy within one bay of a column), `test_string2_mirrors_string1` (member endpoints x -> -x).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `build_frame` / `write_frame`.** Column grid from load xy, floors at each support-flange z, X-bracing per bay between floors, platforms and ladders per cyclone; sections HEA/IPE/UPN from a small table with real section properties (value source cited in `sections`). Decision left to you: bay layout; document it in the function docstring.
- [ ] **Step 4: Run tests; run `python3 -m tools.steel_tower` to write `geometry/tower_steel.json`.** Expected: PASS, file written.
- [ ] **Step 5: Commit.**

### Task 3: Structural and clash check

**Files:**
- Create: `tools/steel_check.py`
- Test: `tests/test_steel_check.py`

**Interfaces:**
- Consumes: frame dict from `build_frame`.
- Produces: `check(frame, loads) -> dict` with `utilisation` (member id -> float), `reactions_sum` (N), `weight_sum` (N), `clashes` (list of `(member_id, equipment_name, distance_m)`).

- [ ] **Step 1: Write failing tests**: `test_reactions_equal_weights` (relative error < 1e-6), `test_all_utilisation_below_one`, `test_no_clashes_with_pipes_or_risers`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `check`.** Linear static 3D beam model (numpy) with gravity + equipment loads + wind (EN 1991-1-4, `Estimated` bz, stated Cd); utilisation = EN 1993-1-1 axial+bending interaction (6.3.3 principle); clash = min distance of member axis segments to equipment axes (riser, gooseneck, meal routes from `meal_routes(g)`) minus member and equipment half-widths.
- [ ] **Step 4: Run tests; undersized sections found are resized in Task 2 table, not by relaxing limits.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 4: SolidWorks macro

**Files:**
- Create: `geometry/macros/steel_tower.bas`
- Modify: `tools/gen_geometry.py` (add `steel_tower_bas(g)` emitting the Const block with the member count and level list, register in the generated-block runner), `geometry/macros/loader_modules.txt` (add line `steel_tower steel_tower_solid`, keep CRLF), `geometry/macros/README.md` (row)
- Test: `tests/test_geometry_single_source.py` already covers blocks; add `test_steel_tower_block_current`.

**Interfaces:**
- Consumes: `geometry/tower_steel.json`.
- Produces: macro procedure `main` writing `geometry/output/steel_tower.SLDPRT`, `steel_tower.STEP`, `steel_tower_build.log`, and the drawing procedure `drawings` writing `geometry/drawings/steel_tower/steel_tower.dxf` (plan, 2 sections, floor plans, ISO frame).

- [ ] **Step 1: Write the failing block test, run, expect FAIL.**
- [ ] **Step 2: Implement `steel_tower_bas` + macro.** Build one weldment body per member (profile sweep along the line), name `m_<id>`, verify body count = JSON count and volume = sum A*L within 0.5 %, then export. Follow `kiln_rotax.bas` structure (naming, verification, log).
- [ ] **Step 3: Run `python3 tools/gen_geometry.py` then `--check`.** Expected: clean.
- [ ] **Step 4: Run `python3 tools/sw_run.py steel_tower.main steel_tower.drawings` (SolidWorks open).** Expected: log first line `OK`, files exist.
- [ ] **Step 5: Commit.**

### Task 5: AutoCAD integration

**Files:**
- Create: `tools/acad_run.py`, `geometry/macros/acad/tower_layers.scr`
- Test: `tests/test_acad_run.py`

**Interfaces:**
- Consumes: `steel_tower.dxf` / `steel_tower.STEP` from Task 4, `tower_steel.json`.
- Produces: `run_core(script: str, dwg_in: str|None, timeout=600) -> str` (log text; raises `AcadError` with log tail on non-zero exit or missing output) and `build_tower_dwg() -> str` (writes `geometry/drawings/steel_tower/steel_tower.dwg`, returns path). CLI `python3 tools/acad_run.py tower`. Optional `--com` runs the same script in open `acad.exe` via PowerShell `AutoCAD.Application`.

- [ ] **Step 1: Write failing tests**: `test_missing_accoreconsole_raises` (patched path), `test_script_paths_are_windows_paths`, and a skippable (`@unittest.skipUnless(exe exists)`) `test_roundtrip_layers` that builds a DWG and asserts layers {ref_equipment, col, beam, brace, platform, ladder, dim}.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** `accoreconsole.exe /i <dwg> /s <scr> /l en-US` via `wslpath -w`; template DWG made from a one-line script on first use; the output encoding is UTF-16, decode accordingly; verify by a second pass that lists entity counts per layer to a text file and compare with the JSON member count.
- [ ] **Step 4: Run `python3 tools/acad_run.py tower`.** Expected: DWG written, layer entity counts match JSON.
- [ ] **Step 5: Commit.**

### Task 6: End-to-end and docs

**Files:**
- Create: `geometry/tower_steel.md` (assumptions, sources, `Estimated` list), `tools/steel_tower_run.sh` or a `main` in `steel_tower.py` chaining 2-5
- Modify: `CLAUDE.md` commands section (one line), memory note

- [ ] **Step 1: Run full chain once** (`python3 tools/gen_geometry.py`, steel_tower, sw_run, acad_run) and `pytest tests/ -q`. Expected: all pass, `check` clashes empty.
- [ ] **Step 2: Write `tower_steel.md`** with every simplification, excluded phenomena (connections, foundation, full seismic), what outputs they affect, and the validation evidence (load balance, utilisation table).
- [ ] **Step 3: Commit.**

## Self-review

Spec coverage: member list (T2), SW build (T4), AutoCAD transfer/DWG (T5), checks and clash (T3), tests and docs (T1-T6), non-goals unlisted. Types: `equipment_loads`, `build_frame`, `check`, `run_core`, `build_tower_dwg` used with the same names throughout. Open choices left to implementer are named in the steps (bay layout, section table).
