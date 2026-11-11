#!/usr/bin/env python3
"""Noise-aware statistics for SSG runs.

Subcommands:
  stats.py paired A_dir1 [A_dir2 ...] -- B_dir1 [B_dir2 ...]
      Paired per-task comparison of config A vs config B across seeds.
      Reads task_results.jsonl from each results dir; reports per-task pass
      probabilities, mean difference, and a paired bootstrap 95% CI.
  stats.py curve results_dir1 [results_dir2 ...]
      One row per dir: resolve rate +/- binomial SE and mean decoded tokens
      (if traces carry usage) -> the decode-budget scaling figure's data.

Never rank configs by a single leaderboard draw: at ~0.2 accuracy on 58 tasks
the SD is ~0.05 (3 tasks).
"""
import glob
import json
import os
import random
import sys


def load_dir(d):
    # task_id -> 1/0 resolved for one run directory
    path = os.path.join(d, "task_results.jsonl")
    out = {}
    if not os.path.exists(path):
        print("WARN: missing %s" % path)
        return out
    for line in open(path):
        if not line.strip():
            continue
        r = json.loads(line)
        tid = r.get("task_id") or r.get("instance_id")
        out[tid] = 1 if r.get("resolved") or r.get("passed") else 0
    return out


def probs(dirs):
    # per-task pass probability over seeds
    runs = [load_dir(d) for d in dirs]
    tasks = sorted(set().union(*[set(r) for r in runs]) if runs else [])
    return {t: sum(r.get(t, 0) for r in runs) / max(sum(1 for r in runs if t in r), 1) for t in tasks}


def paired(a_dirs, b_dirs, n_boot=10000):
    pa, pb = probs(a_dirs), probs(b_dirs)
    common = sorted(set(pa) & set(pb))
    if not common:
        print("no common tasks")
        return
    diffs = [pa[t] - pb[t] for t in common]
    mean = sum(diffs) / len(diffs)
    rng = random.Random(0)
    boots = []
    for _ in range(n_boot):
        s = [diffs[rng.randrange(len(diffs))] for _ in diffs]
        boots.append(sum(s) / len(s))
    boots.sort()
    lo, hi = boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)]
    print("tasks=%d  A=%.3f  B=%.3f  diff=%+.3f  95%% CI [%+.3f, %+.3f]  %s"
          % (len(common),
             sum(pa[t] for t in common) / len(common),
             sum(pb[t] for t in common) / len(common),
             mean, lo, hi,
             "SIGNIFICANT" if lo > 0 or hi < 0 else "not significant"))
    movers = [(t, pa[t], pb[t]) for t in common if abs(pa[t] - pb[t]) >= 0.5]
    for t, x, y in sorted(movers, key=lambda z: -(z[1] - z[2]))[:15]:
        print("  %-40s A=%.2f B=%.2f" % (t, x, y))


def mean_decoded_tokens(d):
    # sum completion tokens per trace if the harness records usage
    tots = []
    for tp in glob.glob(os.path.join(d, "traces", "*.json")):
        try:
            tr = json.load(open(tp))
        except Exception:
            continue
        tot = 0

        def walk(o):
            nonlocal tot
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in ("completion_tokens", "candidates_token_count", "output_tokens") and isinstance(v, (int, float)):
                        tot += v
                    else:
                        walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(tr)
        if tot:
            tots.append(tot)
    return sum(tots) / len(tots) if tots else None


def curve(dirs):
    print("%-40s %8s %8s %12s" % ("results_dir", "resolve", "±SE", "mean_dec_tok"))
    for d in dirs:
        r = load_dir(d)
        if not r:
            continue
        n = len(r)
        p = sum(r.values()) / n
        se = (p * (1 - p) / n) ** 0.5
        mt = mean_decoded_tokens(d)
        print("%-40s %8.3f %8.3f %12s" % (d, p, se, ("%.0f" % mt) if mt else "n/a"))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == "paired":
        args = sys.argv[2:]
        if "--" not in args:
            print("usage: stats.py paired A... -- B...")
            return
        i = args.index("--")
        paired(args[:i], args[i + 1:])
    elif cmd == "curve":
        curve(sys.argv[2:])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
