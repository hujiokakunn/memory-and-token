"""Preview by default. Rollback removes only the managed section."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from _common import HARNESS_ROOT, memory_dir, state_dir_path, inside_harness
from adapters import AGENTS, START, END, block, environment, target

HEADER = "---\nalwaysApply: true\n---\n"


def update(path, agent, rollback, apply):
    before = path.read_bytes() if path.exists() else b""
    text = before.decode("utf8")
    if text.count(START) != text.count(END) or text.count(START) > 1:
        raise ValueError("ambiguous managed block")
    marker = block(agent)
    if START in text:
        if marker not in text or (agent == "cursor" and not text.startswith(HEADER)):
            raise ValueError("edited or different installation; refusing overwrite")
        if not rollback:
            return "unchanged"
        if text.startswith(marker + "\n"):
            new = text[len(marker) + 1:]
        elif agent == "cursor" and text.startswith(HEADER + marker + "\n"):
            rest = text[len(HEADER + marker) + 1:]
            new = HEADER + rest if rest else ""
        else:
            new = text.replace("\n" + marker + "\n", "", 1)
            if new == text:
                new = text.replace(marker, "", 1)
    elif rollback:
        return "absent"
    else:
        if agent == "cursor" and before:
            raise ValueError("existing cursor rule")
        new = text + ("\n" if text else HEADER if agent == "cursor" else "") + marker + "\n"
    if apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            temp = Path(folder) / "instructions"
            temp.write_bytes(new.encode())
            if (path.read_bytes() if path.exists() else b"") != before:
                raise ValueError("concurrent edit")
            if path.exists():
                temp.chmod(path.stat().st_mode)
            temp.replace(path)
    return "remove" if rollback else "install"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--agent", choices=AGENTS)
    p.add_argument("--project", type=Path, default=Path.cwd())
    p.add_argument("--apply", action="store_true")
    p.add_argument("--rollback", action="store_true")
    args = p.parse_args()
    env = environment()
    print(json.dumps(env), flush=True)
    names = env["detected"]
    agent = args.agent or (names[0] if len(names) == 1 else None)
    if not agent or not env["compatible"]:
        p.error("Python 3.9+ and unambiguous --agent required")
    if not args.rollback and any(inside_harness(d) for d in (memory_dir(), state_dir_path())):
        p.error("private storage inside harness")
    if agent == "claude":
        return subprocess.call([sys.executable, "-B", str(HARNESS_ROOT/"bin/install.py")] +
                               (["--uninstall"] if args.rollback else []) +
                               ([] if args.apply else ["--dry-run"]))
    path = target(args.project, agent)
    if agent == "codex" and path.with_name("AGENTS.override.md").exists() and not args.rollback:
        p.error("AGENTS.override.md present; resolve precedence before installation")
    change = update(path, agent, args.rollback, args.apply)
    print(json.dumps(dict(agent=agent, path=str(path), action=change, applied=args.apply)))
    if args.apply and not args.rollback:
        import memory
        memory.init_quiet(memory_dir())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as e:
        sys.exit(str(e))
