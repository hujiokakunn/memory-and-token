"""Review local attempts. Promote an explicit lesson only after verified recovery."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
from _common import memory_dir, state_dir_path
from prove import digest
import memory


def main():
    p = argparse.ArgumentParser()
    p.add_argument("task")
    p.add_argument("--lesson")
    p.add_argument("--name")
    p.add_argument("--agent")
    a = p.parse_args()
    key = digest([str(Path.cwd().resolve()), a.task])
    path = state_dir_path() / "proofs.sqlite"
    if not path.is_file():
        p.error("no verification history")
    db = sqlite3.connect(path)
    try:
        rows = db.execute("""SELECT result, mode, checks FROM runs LEFT JOIN evidence
                           USING(task,attempt) WHERE task=? ORDER BY attempt""", (key,)).fetchall()
    finally:
        db.close()
    if not rows:
        p.error("unknown task in this directory")
    verified = (len(rows) > 1 and rows[-1][0] == "pass" and
                rows[-1][1] in ("unittest", "json") and rows[-1][2] > 0)
    print(json.dumps(dict(attempts=rows, can_promote=verified)))
    if a.lesson is not None or a.name:
        if not verified or not a.lesson or not a.name:
            p.error("recovery evidence, --lesson and --name required")
        note = argparse.Namespace(name=a.name, description=a.lesson, type="feedback",
                                  body=f"Evidence {key[:12]} / attempts {len(rows)} / checks {rows[-1][2]}",
                                  agent=a.agent, is_global=False)
        memory.add(memory_dir(), note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
