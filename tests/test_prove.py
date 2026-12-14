import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BIN = Path(__file__).resolve().parents[1] / "bin"


class Verification(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.env = dict(os.environ, HARNESS_STATE_DIR=str(self.root / "state"),
                        HARNESS_MEMORY_DIR=str(self.root / "mem"), PYTHONUTF8="1")

    def check_cli(self, expected, script, *args):
        run = subprocess.run([sys.executable, "-B", str(BIN / script), *args],
                             cwd=self.root, env=self.env, capture_output=True)
        self.assertEqual(run.returncode, expected, run)
        return run.stdout

    def prove(self, expected, goal="file exists"):
        return self.check_cli(expected, "prove.py", "a", "--exit-only", "--limit", "2", "--goal", goal,
                              "--", sys.executable, "-c",
                              "import os,sys; sys.exit(int(not os.path.isfile('ok')))")

    def test_retry(self):
        self.prove(1)
        self.prove(2, "changed")
        (self.root / "ok").touch()
        self.assertIn(b"pass", self.prove(0))
        self.prove(2)

    def test_limit(self):
        self.prove(1)
        self.assertIn(b"exhausted", self.prove(2))
        (self.root / "ok").touch()
        self.prove(2)

    def test_bounds(self):
        for query, top in [(" ", "5"), ("x", "-1"), ("x", "21")]:
            self.check_cli(2, "memory.py", "search", query, "--top", top)

    def test_switch_root(self):
        for name in ("alpha", "bravo"):
            root = self.root / name
            root.mkdir()
            self.env["HARNESS_MEMORY_DIR"] = str(root)
            note = root / "sample.md"
            note.write_text("---\nname: sample\ntype: project\ndescription: marker " + name +
                            "\n---\nbody", encoding="utf8")
            os.utime(note, (1000000000, 1000000000))
            self.assertIn(name.encode(), self.check_cli(0, "memory.py", "search", "marker"))
