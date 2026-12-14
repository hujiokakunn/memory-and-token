"""Bounded verification for an agent working in the current directory."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import tempfile
import re

from _common import state_dir


def digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def verify(cmd, args):
    if args.exit_only:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, timeout=args.timeout).returncode, 0
    with tempfile.TemporaryFile() as out:
        code = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=out,
                              stderr=subprocess.STDOUT, timeout=args.timeout).returncode
        size = out.tell()
        out.seek(max(0, size - 65536))
        data = out.read()
    if code:
        print(data[-1200:].decode("utf8", "replace"), file=sys.stderr)
        return code, 0
    if args.unittest:
        text = data.decode("utf8", "replace").replace("\r\n", "\n").strip()
        match = re.search(r"(?m)^Ran (\d+) tests? in [0-9.]+s\s+OK$", text)
        count = int(match[1]) if match else 0
    else:
        try:
            report = json.loads(data) if size <= 65536 else None
            count = report.get("checks") if isinstance(report, dict) and report.get("ok") is True else 0
            if type(count) is not int or not 0 < count <= 100000000:
                count = 0
        except (ValueError, RecursionError):
            count = 0
    return (0 if count >= args.min_checks else 3), count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--exit-only", action="store_true")
    mode.add_argument("--unittest", action="store_true")
    parser.add_argument("--min-checks", type=int, default=1)
    parser.add_argument("--goal", required=True)
    parser.add_argument("--limit", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--timeout", type=int, default=120)
    if "--" not in sys.argv:
        parser.error("検証コマンドを -- の後に指定")
    split = sys.argv.index("--")
    args = parser.parse_args(sys.argv[1:split])
    cmd = sys.argv[split+1:]
    if args.min_checks < 1 or (args.exit_only and args.min_checks != 1):
        parser.error("invalid check threshold")
    if not cmd or not args.task.strip() or not args.goal.strip() or args.timeout <= 0:
        parser.error("タスク・条件・検証コマンド・正の制限秒数が必要")
    key = digest([str(Path.cwd().resolve()), args.task])
    mode = "exit" if args.exit_only else "unittest" if args.unittest else "json"
    spec = digest([args.goal, cmd, args.limit, args.timeout, mode, args.min_checks])
    db = sqlite3.connect(state_dir() / "proofs.sqlite")
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS runs
            (task TEXT, spec TEXT, attempt INTEGER, result TEXT, started REAL,
             PRIMARY KEY(task, attempt))""")
        db.execute("""CREATE TABLE IF NOT EXISTS evidence
            (task TEXT, attempt INTEGER, mode TEXT, checks INTEGER,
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
        checks = 0
        try:
            code, checks = verify(cmd, args)
            result = "pass" if code == 0 else "retry" if attempt < args.limit else "exhausted"
        except (OSError, subprocess.TimeoutExpired) as exc:
            code = None
            result = type(exc).__name__
        with db:
            db.execute("INSERT INTO evidence VALUES (?,?,?,?)", (key, attempt, mode, checks))
            db.execute("UPDATE runs SET result=? WHERE task=? AND attempt=?", (result, key, attempt))
        print(f"[prove] {attempt}/{args.limit} checks={checks} status={code} {result}")
        return {"pass": 0, "retry": 1}.get(result, 2)
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
