"""Compare independent candidates or tune a bounded integer parameter."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import statistics
import subprocess
import sys
import tempfile


def measure(command, value, timeout):
    # Each invocation gets a clean cwd. The trusted driver validates quality
    # before writing a single finite metric to stdout.
    with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryFile() as out:
        result = subprocess.run([*command, value], cwd=cwd, stdin=subprocess.DEVNULL,
                                stdout=out, stderr=subprocess.DEVNULL, timeout=timeout)
        if result.returncode:
            raise ValueError(f"exit={result.returncode}")
        out.seek(0)
        data = out.read(129)
        if len(data) > 128:
            raise ValueError("metric too long")
        score = float(data)
        if not math.isfinite(score):
            raise ValueError("nonfinite")
        return score


def main(argv):
    p = argparse.ArgumentParser()
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--arena", nargs="+", metavar="VALUE")
    mode.add_argument("--tune", nargs=3, type=int, metavar=("LOW", "START", "HIGH"))
    p.add_argument("--maximize", action="store_true")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--timeout", type=int, default=60)
    p.add_argument("--target", type=float)
    if "--" not in argv:
        p.error("use -- COMMAND")
    split = argv.index("--")
    args = p.parse_args(argv[:split])
    cmd = argv[split+1:]
    if not cmd or not 1 <= args.jobs <= 8 or not 1 <= args.repeat <= 9 or not 1 <= args.rounds <= 8:
        p.error("command required, jobs 1..8, repeat 1..9, rounds 1..8")
    if not 1 <= args.timeout <= 3600 or (args.target is not None and not math.isfinite(args.target)):
        p.error("invalid timeout or target")
    if args.arena:
        if not 2 <= len(set(args.arena)) == len(args.arena) <= 16:
            p.error("provide 2..16 distinct values, baseline first")
        base = args.arena[0]
    else:
        lo, start, hi = args.tune
        if not lo <= start <= hi or lo == hi:
            p.error("LOW <= START <= HIGH and LOW < HIGH")
        base = str(start)
        step = max(1, (hi - lo) // 4)
    sign = -1 if args.maximize else 1
    scores = {}
    errors = {}

    def evaluate(value):
        try:
            samples = [measure(cmd, value, args.timeout) for _ in range(args.repeat)]
            median = statistics.median(samples)
            if not math.isfinite(median):
                raise ValueError("median overflow")
            return value, median, samples
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            return value, None, type(exc).__name__

    def reached():
        return args.target is not None and sign * scores[best] <= sign * args.target

    best = base
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for turn in range(args.rounds + 1):
            if args.arena:
                batch = args.arena
            elif turn == 0:
                batch = [base]
            else:
                batch = [str(n) for n in (int(best)-step, int(best)+step) if lo <= n <= hi]
            fresh = [v for v in batch if v not in scores and v not in errors]
            for value, median, evidence in pool.map(evaluate, fresh):
                if median is None:
                    errors[value] = evidence
                else:
                    scores[value] = median
                print(json.dumps(dict(value=value, median=median, evidence=evidence)))
            if base not in scores:
                print("invalid baseline", file=sys.stderr)
                return 2
            previous = best
            best = min(scores, key=lambda v: sign * scores[v])
            if args.arena or reached():
                break
            if turn and best == previous:
                if step == 1:
                    break
                step = max(1, step // 2)
    print(json.dumps(dict(best=best, baseline=scores[base], score=scores[best],
                          rejected=len(errors), target_met=reached() if args.target is not None else None)))
    if len(scores) == 1 and errors:
        return 2
    return int(args.target is not None and not reached())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
