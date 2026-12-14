"""Offline end-to-end smoke tests with isolated home, state and project."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FreshAgent(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.project = self.home / "test project"
        self.project.mkdir()
        self.harness = self.home / "test harness"
        self.harness.mkdir()
        for name in ("bin", "hooks"):
            dest = self.harness/name
            dest.mkdir()
            for source in (ROOT/name).glob("*.py"):
                shutil.copyfile(source, dest/source.name)
        for name in ("ENTRY.md", "harness.config.json", "capabilities.json"):
            shutil.copyfile(ROOT/name, self.harness/name)
        self.mem = self.home/"mem"
        self.env = dict(os.environ, HOME=temp.name, USERPROFILE=temp.name,
                        HARNESS_MEMORY_DIR=str(self.mem), HARNESS_STATE_DIR=str(self.home/"state"),
                        PYTHONUTF8="1")

    def cli(self, command, *args, status=0):
        folder = "hooks" if command == "session_start" else "bin"
        run = subprocess.run([sys.executable, "-B", str(self.harness/folder/(command+".py")), *args],
                             cwd=self.project, env=self.env, input=b"{}", capture_output=True, timeout=30)
        self.assertEqual(run.returncode, status, run)
        return run.stdout.decode("utf8")

    def test_adapters(self):
        for agent, filename in (("claude", "CLAUDE.md"), ("codex", "AGENTS.md"),
                                ("gemini", "GEMINI.md"), ("cursor", ".cursor/rules/memory-and-token.mdc")):
            with self.subTest(agent=agent):
                args = ["--agent", agent]
                path = (self.home/".claude" if agent == "claude" else self.project)/filename
                self.cli("bootstrap", *args)
                self.assertFalse(path.exists())
                self.cli("bootstrap", *args, "--apply")
                first = path.read_bytes()
                self.cli("bootstrap", *args, "--apply")
                self.assertEqual(first, path.read_bytes())
                self.assertTrue(json.loads(self.cli("doctor", *args))["ok"])
                self.cli("bootstrap", *args, "--rollback", "--apply")
                self.assertNotIn(b"ENTRY.md", path.read_bytes() if path.exists() else b"")
                self.assertTrue((self.mem/"MEMORY.md").exists())
                self.cli("bootstrap", *args, "--apply")
                self.assertTrue(json.loads(self.cli("doctor", *args))["ok"])
                self.cli("bootstrap", *args, "--rollback", "--apply")

    def test_budget_and_preservation(self):
        (self.project/"CLAUDE.md").write_bytes(b"c")
        for agent, filename in (("codex", "AGENTS.md"), ("gemini", "GEMINI.md")):
            path = self.project/filename
            before = b"a"*40000
            path.write_bytes(before)
            self.cli("bootstrap", "--agent", agent, "--apply")
            self.assertIn("40,", self.cli("token_budget", "--agent", agent))
            path.write_bytes(path.read_bytes()+b"\nuser change")
            self.cli("bootstrap", "--agent", agent, "--rollback", "--apply")
            self.assertEqual(before+b"\nuser change", path.read_bytes())

    def test_conflicts(self):
        agent = ["--agent", "codex", "--apply"]
        self.cli("bootstrap", *agent)
        path = self.project/"AGENTS.md"
        edited = path.read_bytes().replace(b"ENTRY.md", b"custom.md")
        path.write_bytes(edited)
        self.cli("bootstrap", *agent, "--rollback", status=1)
        self.assertEqual(path.read_bytes(), edited)
        (self.project/"AGENTS.override.md").write_text("custom", encoding="utf8")
        self.cli("bootstrap", *agent, status=2)
        self.assertEqual(path.read_bytes(), edited)
        self.cli("doctor", "--agent", "codex", status=1)

    def test_recall(self):
        for name, opts in (("shared", ["--global"]), ("alice", ["--agent","alice"])):
            self.cli("memory","add",name,"--type","project","--description","oldvalue",
                     "--body","before",*opts)
        self.assertNotIn("alice.md", self.cli("memory","search","oldvalue"))
        self.assertIn("alice.md", self.cli("memory","search","oldvalue","--agent","alice"))
        path = self.mem/"shared.md"
        stat = path.stat()
        path.write_bytes(path.read_bytes().replace(b"before", b"edited").replace(b"oldvalue", b"newvalue"))
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self.assertIn("shared.md", self.cli("memory","search","edited"))
        self.assertIn("newvalue", self.cli("session_start"))
        self.cli("memory","lint",status=1)
        self.cli("memory","sync")
        self.cli("memory","lint")
        self.assertIn("newvalue", (self.mem/"MEMORY.md").read_text(encoding="utf8"))

    def test_evidence(self):
        args = ["repair","--goal","2 checks","--min-checks","2","--",sys.executable,"-c",
                "print(open('report').read())"]
        path = self.project/"report"
        for text in ('FAIL', '{"ok":true,"checks":1}', '{"ok":false,"checks":2}'):
            path.write_text(text,encoding="ascii")
            self.cli("prove", *args, status=1)
        self.cli("improve","repair","--lesson","lesson","--name","example", status=2)
        path.write_text('{"ok":true,"checks":2}',encoding="ascii")
        self.cli("prove",*args)
        self.cli("improve","repair","--lesson","lesson","--name","example")
        self.assertIn("example.md", self.cli("memory","search","lesson"))
        self.assertNotIn("example", (self.mem/"MEMORY.md").read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
