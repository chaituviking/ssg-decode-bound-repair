#!/usr/bin/env python3
"""Decode-budget sweep generator (the paper's scaling-law figure).

Creates experiments/budget_<N>tok/ variants of the submission where the only
difference is the per-task decode allowance, then prints the swegemma commands
to run them. Resolution-rate vs decoded-tokens is Figure 2.

Usage:
  decode_budget_sweep.py --submission submission --out experiments \
      [--budgets 500 1000 2000 4000] [--tasks tasks.jsonl --snapshots-dir snapshots]
"""
import argparse
import os
import re
import shutil


def set_budget(sub_dir, tokens):
    # the decode allowance is enforced through max_output_tokens + thinking_budget
    # (approximate: output cap per turn; the trace reports exact decoded tokens)
    samp = os.path.join(sub_dir, "configs", "sampling.yaml")
    text = open(samp).read()
    # cap a single turn's output at min(budget, 4096)
    text = re.sub(r"max_output_tokens: \d+", "max_output_tokens: %d" % min(tokens, 4096), text)
    # thinking gets a quarter of the budget, rounded to vLLM-friendly steps
    think = max(0, min(tokens // 4, 2048))
    text = re.sub(r"thinking_budget: \d+", "thinking_budget: %d" % think, text)
    open(samp, "w").write(text)
    # stamp the budget into the system prompt so the model self-polices
    prompt = os.path.join(sub_dir, "prompts", "system.md")
    with open(prompt, "a") as f:
        f.write("\nTOKEN BUDGET: you have roughly %d output tokens for this whole task. Spend them on the edit, not on prose.\n" % tokens)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--submission", default="submission")
    ap.add_argument("--out", default="experiments")
    ap.add_argument("--budgets", type=int, nargs="+", default=[500, 1000, 2000, 4000])
    ap.add_argument("--tasks", default="tasks.jsonl")
    ap.add_argument("--snapshots-dir", default="snapshots")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    cmds = []
    for b in args.budgets:
        dst = os.path.join(args.out, "budget_%dtok" % b)
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(args.submission, dst)
        set_budget(dst, b)
        for seed in (1, 2, 3):
            cmds.append(
                "swegemma eval --tasks %s --snapshots-dir %s --submission-dir %s "
                "--results-dir results/budget_%d_seed%d --sandbox docker --concurrency 2"
                % (args.tasks, args.snapshots_dir, dst, b, seed)
            )
    print("Variants written under %s/. Run (flags per HARNESS_README; verify names):\n" % args.out)
    for c in cmds:
        print(c)
    print("\nThen: stats.py curve results/budget_*  -> resolution rate vs mean decoded tokens (from traces/*.json usage fields).")


if __name__ == "__main__":
    main()
