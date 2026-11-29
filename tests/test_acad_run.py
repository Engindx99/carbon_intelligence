"""AutoCAD 2027 integration: script from the member list, headless run, layer counts."""
import json
import os
import unittest

from tools import acad_run as ac
from tools import steel_tower as st


class ScriptTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.frame = st.load_frame()
        cls.script = ac.tower_script(cls.frame, [], "C:/x/counts.txt", "C:/x/out.dwg")

    def test_missing_accoreconsole_raises(self):
        old = ac.ACAD_EXE
        ac.ACAD_EXE = "/nonexistent/accoreconsole.exe"
        try:
            with self.assertRaises(ac.AcadError):
                ac.run_core("QUIT\n")
        finally:
            ac.ACAD_EXE = old

    def test_one_line_per_member_on_its_role_layer(self):
        roles = [m["role"] for m in self.frame["members"]]
        for role in set(roles):
            block = self.script.split(f"-LAYER\nS\n{ac.LAYER[role]}\n\n", 1)[1].split("-LAYER\n", 1)[0]
            self.assertEqual(block.count("LINE\n"), roles.count(role), role)

    def test_script_paths_are_forward_slash_windows_paths(self):
        self.assertIn("C:/x/out.dwg", self.script)
        self.assertNotIn("\\\\wsl", self.script)

    def test_every_layer_is_made(self):
        for layer in ("col", "beam", "brace", "platform", "ladder", "ref_equipment", "dim"):
            self.assertIn(f"-LAYER\nM\n{layer}\n", self.script)


@unittest.skipUnless(os.path.exists(ac.ACAD_EXE), "AutoCAD 2027 not installed")
class RoundTripTest(unittest.TestCase):

    def test_dwg_has_every_member_on_its_layer(self):
        path = ac.build_tower_dwg()
        self.assertTrue(os.path.exists(path))
        counts = ac.read_counts()
        frame = st.load_frame()
        for role in ("column", "beam", "brace", "platform", "ladder"):
            n = sum(1 for m in frame["members"] if m["role"] == role)
            self.assertEqual(counts[ac.LAYER[role]], n, role)
        self.assertGreater(counts["ref_equipment"], 0)


if __name__ == "__main__":
    unittest.main()
