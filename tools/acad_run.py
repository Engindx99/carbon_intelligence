"""AutoCAD 2027 from WSL: headless runs of accoreconsole.exe on scripts we write.

    python3 tools/acad_run.py tower      # geometry/drawings/steel_tower/steel_tower.dwg (3D)
    python3 tools/acad_run.py sheet      # steel_tower_sheet.dwg from SolidWorks' DXF sheet

The model DWG is a 3D wireframe of the member list (geometry/tower_steel.json):
one LINE per member on its role's layer, the equipment's axes on ref_equipment,
level elevations as TEXT on dim; plant frame (z up). A second script counts
the entities per layer into a text file that is compared with the member list,
so a DWG that lost members is an error, not a file. accoreconsole cannot read
a script from a \\wsl.localhost path: everything goes through the repo on C:
(geometry/output/acad, forward-slash paths inside AutoCAD).
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from geometry import plant_geometry as pg  # noqa: E402
from tools import steel_tower as st  # noqa: E402

ACAD_EXE = "/mnt/c/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe"
TEMPLATE = r"C:\Users\engin\AppData\Local\Autodesk\AutoCAD 2027\R26.0\enu\Template\acadiso.dwt"
WIN_ROOT = "C:/Users/engin/carbon_intelligence"
OUT = os.path.join(ROOT, "geometry", "output", "acad")
DRAWINGS = os.path.join(ROOT, "geometry", "drawings", "steel_tower")
TIMEOUT = 900  # [s]

# role -> layer, layer -> AutoCAD colour index
LAYER = {"column": "col", "beam": "beam", "brace": "brace", "platform": "platform", "ladder": "ladder"}
COLOR = {"col": 5, "beam": 8, "brace": 30, "platform": 1, "ladder": 3, "ref_equipment": 9, "dim": 7}


class AcadError(RuntimeError):
    pass


def _win(path):
    """Forward-slash Windows path of a repo file (AutoCAD scripts and LISP)."""
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    return f"{WIN_ROOT}/{rel}"


def run_core(script, dwg_in=None, timeout=TIMEOUT):
    """Run `script` text in accoreconsole on dwg_in (default: the acadiso template).
    Returns the console log; raises AcadError if AutoCAD is missing, times out,
    cannot load the script, or reports a LISP/command error."""
    if not os.path.exists(ACAD_EXE):
        raise AcadError(f"accoreconsole not found: {ACAD_EXE}")
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "run.scr")
    with open(path, "w", newline="\n") as f:
        f.write(script)
    try:
        p = subprocess.run([ACAD_EXE, "/i", dwg_in or TEMPLATE, "/s", _win(path).replace("/", "\\"), "/l", "en-US"],
                           capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise AcadError(f"accoreconsole timed out after {timeout} s") from e
    log = p.stdout.replace(b"\x00", b"").decode("utf-8", "replace")
    tail = "\n".join(log.strip().splitlines()[-15:])
    if "File load canceled" in log or "error:" in log.lower() or "unknown command" in log.lower():
        raise AcadError("accoreconsole reported an error:\n" + tail)
    return log


def tower_script(frame, segs, counts_path, dwg_path):
    """AutoCAD script text: layers, one LINE per member by role, equipment axes
    (segs: (a, b, r) as steel_tower.equipment_axes), level texts, entity counts
    per layer to counts_path, then SAVEAS 2018 to dwg_path (both forward-slash)."""
    nodes = frame["nodes"]
    out = []
    for layer, c in COLOR.items():
        out.append(f"-LAYER\nM\n{layer}\nC\n{c}\n{layer}\n\n")
    for role, layer in LAYER.items():
        out.append(f"-LAYER\nS\n{layer}\n\n")
        for m in frame["members"]:
            if m["role"] == role:
                a, b = nodes[m["n1"]], nodes[m["n2"]]
                out.append("LINE\n%.4f,%.4f,%.4f\n%.4f,%.4f,%.4f\n\n" % (*a, *b))
    out.append("-LAYER\nS\nref_equipment\n\n")
    for a, b, _r in segs:
        out.append("LINE\n%.4f,%.4f,%.4f\n%.4f,%.4f,%.4f\n\n" % (*a, *b))
    out.append("-LAYER\nS\ndim\n\n")
    xmax = max(p[0] for p in nodes.values())
    for z in frame["levels"]:
        out.append("TEXT\n%.3f,%.3f,%.3f\n1.0\n0\nEL +%.2f\n" % (xmax + 3.0, 0.0, z, z))
    layers = list(COLOR)
    lisp = ('(setq f (open "%s" "w"))' % counts_path +
            "".join('(write-line (strcat "%s " (itoa (if (setq s (ssget "X" (list (cons 8 "%s")))) (sslength s) 0))) f)'
                    % (la, la) for la in layers) +
            "(close f)")
    out.append(lisp + "\n")
    out.append(f"SAVEAS\n2018\n{dwg_path}\n")
    return "".join(out)


def read_counts():
    """{layer: entity count} the last tower run wrote."""
    with open(os.path.join(OUT, "counts.txt")) as f:
        return {k: int(v) for k, v in (line.split() for line in f if line.strip())}


def build_tower_dwg():
    """Write geometry/drawings/steel_tower/steel_tower.dwg from the member list;
    raises AcadError if the DWG's layer counts differ from the list."""
    frame = st.load_frame()
    g = pg.load()
    segs = st.equipment_axes(g, st.equipment_loads(g))
    os.makedirs(DRAWINGS, exist_ok=True)
    dwg = os.path.join(DRAWINGS, "steel_tower.dwg")
    counts = os.path.join(OUT, "counts.txt")
    for p in (dwg, counts):
        if os.path.exists(p):
            os.remove(p)
    run_core(tower_script(frame, [(list(a), list(b), r) for a, b, r in segs], _win(counts), _win(dwg)))
    if not (os.path.exists(dwg) and os.path.exists(counts)):
        raise AcadError("AutoCAD finished but the DWG or the counts file is missing")
    got = read_counts()
    for role, layer in LAYER.items():
        want = sum(1 for m in frame["members"] if m["role"] == role)
        if got.get(layer) != want:
            raise AcadError(f"layer {layer}: {got.get(layer)} entities, member list has {want}")
    return dwg


def sheet_to_dwg():
    """steel_tower.dxf (SolidWorks' general arrangement sheet) -> steel_tower_sheet.dwg."""
    dxf = os.path.join(DRAWINGS, "steel_tower.dxf")
    if not os.path.exists(dxf):
        raise AcadError(f"{dxf} missing: run steel_tower_solid.sheet in SolidWorks first")
    dwg = os.path.join(DRAWINGS, "steel_tower_sheet.dwg")
    if os.path.exists(dwg):
        os.remove(dwg)
    run_core(f"SAVEAS\n2018\n{_win(dwg)}\n", dwg_in=_win(dxf).replace("/", "\\"))
    if not os.path.exists(dwg):
        raise AcadError("AutoCAD finished but the sheet DWG is missing")
    return dwg


def main(argv):
    what = argv[0] if argv else "tower"
    print({"tower": build_tower_dwg, "sheet": sheet_to_dwg}[what]())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
