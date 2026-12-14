"""Bounded verification for an agent working in the current directory."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from _common import state_dir


def digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--goal", required=True)
    parser.add_argument("--limit", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--timeout", type=int, default=120)
    if "--" not in sys.argv:
        parser.error("検証コマンドを -- の後に指定")
    split = sys.argv.index("--")
    args = parser.parse_args(sys.argv[1:split])
    cmd = sys.argv[split+1:]
    if not cmd or not args.task.strip() or not args.goal.strip() or args.timeout <= 0:
        parser.error("タスク・条件・検証コマンド・正の制限秒数が必要")
    key = digest([str(Path.cwd().resolve()), args.task])
    spec = digest([args.goal, cmd, args.limit, args.timeout])
    db = sqlite3.connect(state_dir() / "proofs.sqlite")
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS runs
            (task TEXT, spec TEXT, attempt INTEGER, result TEXT, started REAL,
             PRIMARY KEY(task, attempt))""")
        with db:
            db.execute("BEGIN IMMEDIATE")
            last = db.execute("SELECT spec, attempt, result FROM runs WHERE task=? "
                              "ORDER BY attempt DESC LIMIT 1", (key,)).fetchone()
            attempt = last[1] + 1 if last else 1
            if last and last[0] != spec:
                print("STOP 条件変更を拒否")
                return 2
            if last and (last[2] != "retry" or attempt > args.limit):
                print("STOP", last[2], last[1])
                return 2
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?)",
                       (key, spec, attempt, "running", time.time()))
        try:
            code = subprocess.run(cmd, stdin=subprocess.DEVNULL, timeout=args.timeout).returncode
            result = "pass" if code == 0 else "retry" if attempt < args.limit else "exhausted"
        except (OSError, subprocess.TimeoutExpired) as exc:
            code = None
            result = type(exc).__name__
        with db:
            db.execute("UPDATE runs SET result=? WHERE task=? AND attempt=?", (result, key, attempt))
        print(f"[prove] {attempt}/{args.limit} exit={code} {result}")
        return {"pass": 0, "retry": 1}.get(result, 2)
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
