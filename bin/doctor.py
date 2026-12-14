"""Inspect configured files, without claiming host execution."""
import argparse
import json
from pathlib import Path
import sys
import shutil
import sqlite3
from adapters import environment, AGENTS, block, target, CATALOG
from _common import HARNESS_ROOT, memory_dir, state_dir_path, inside_harness
import install
import memory
import token_budget
from _common import load_config


def inspect(agent, project):
    path = target(project, agent)
    result = environment()
    root = memory_dir()
    checks = dict(python=result["compatible"], sqlite=bool(sqlite3.sqlite_version),
                  entry=(HARNESS_ROOT/"ENTRY.md").is_file(),
                  commands=all((HARNESS_ROOT/"bin"/(cmd+".py")).is_file()
                               for cmd in CATALOG["commands"]),
                  private=not any(inside_harness(d) for d in (root, state_dir_path())),
                  index=(root/"MEMORY.md").is_file())
    if agent == "claude":
        folder = Path.home()/".claude"
        path = folder/"CLAUDE.md"
        settings = folder/"settings.json"
        config = json.loads(settings.read_text(encoding="utf-8-sig")) if settings.exists() else {}
        for event, (script, _) in install.HOOKS.items():
            checks[event] = any(h.get("command") == install.hook_command(script)
                                for group in config.get("hooks", {}).get(event, [])
                                for h in group.get("hooks", []))
        expected = install.claude_md_line().strip()
    else:
        expected = block(agent)
        if agent == "codex":
            checks["no_override"] = not path.with_name("AGENTS.override.md").exists()
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    checks["instructions"] = text.count(expected) == 1
    if agent == "cursor":
        from bootstrap import HEADER
        checks["always_apply"] = text.startswith(HEADER)
    checks["lint"] = checks["index"] and not memory.lint(root)
    cfg = load_config()
    files = token_budget.measure(cfg, project.resolve(), agent=agent)
    limit = int(cfg.get("agent_budgets", {}).get(agent, cfg["budget_bytes"]))
    checks["budget"] = files["total_bytes"] <= limit
    result.update(agent=agent, checks=checks, bytes=files["total_bytes"], budget=limit,
                  host_execution="unverified", optional={k:bool(shutil.which(k)) for k in
                  ("git", "node", "bun", "lean", "java", agent)}, ok=all(checks.values()))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--project", type=Path, default=Path.cwd())
    p.add_argument("--agent", choices=AGENTS)
    args = p.parse_args()
    names = environment()["detected"]
    agent = args.agent or (names[0] if len(names) == 1 else None)
    if not agent:
        p.error("specify --agent")
    try:
        report = inspect(agent, args.project)
    except (ValueError, OSError, TypeError, AttributeError, KeyError) as e:
        report = {"ok": False, "error": type(e).__name__}
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
