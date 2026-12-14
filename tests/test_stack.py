import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Stack(unittest.TestCase):
    def test_sources(self):
        stack = ROOT / "pstack"
        self.assertEqual(len(list(stack.glob("skills/*/SKILL.md"))), 60)
        self.assertEqual(len(list(stack.glob("skills/poteto-mode/playbooks/*.md"))), 22)
        self.assertEqual(len(list(stack.glob("agents/*.md"))), 2)
        self.assertEqual(len(list(stack.glob("automations/benny/skills/*/SKILL.md"))), 3)
        self.assertTrue((stack / "docs/harness/claude-code.md").is_file())

    def bench(self, args, expected=0):
        code = ("import sys,pathlib; x=sys.argv[1]; pathlib.Path('lock').touch(exist_ok=False); "
                "print('nan' if x=='bad' else (int(x)-7)**2)")
        result = subprocess.run([sys.executable, "-B", str(ROOT / "bin/experiment.py"),
                                 "--repeat", "1", *args, "--", sys.executable, "-c", code],
                                capture_output=True)
        self.assertEqual(result.returncode, expected, result)
        return json.loads(result.stdout.splitlines()[-1])

    def test_arena(self):
        row = self.bench(["--arena", "0", "bad", "7", "--jobs", "3"])
        self.assertEqual((row["best"], row["rejected"]), ("7", 1))
        self.assertEqual(self.bench(["--arena", "7", "1", "--maximize"])["best"], "1")

    def test_tune(self):
        row = self.bench(["--tune", "0", "0", "12", "--target", "0"])
        self.assertEqual((row["best"], row["score"]), ("7", 0))
        self.assertFalse(self.bench(["--tune", "0", "0", "2", "--target", "0"], 1)["target_met"])

    def test_budget(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, HARNESS_MEMORY_DIR=d, HARNESS_STATE_DIR=str(Path(d)/"state"))
            for i in range(20):
                (Path(d)/f"n{i}.md").write_text("---\nname: note\ntype: project\ndescription: "
                    + "x"*200 + "\n---\nneedle hidden\n", encoding="utf8")
            def search(*args):
                return subprocess.check_output([sys.executable, "-B", str(ROOT/"bin/memory.py"),
                    "search", "needle", *args], env=env).decode("utf8")
            self.assertIn("hidden", search())
            self.assertNotIn("hidden", search("--brief"))
            output = search("--top", "20")
            self.assertLess(len(output), 4150)
            self.assertIn("出力上限", output)
