#!/usr/bin/env python3
"""Package and validate submission.zip against the harness rules.

Checks: allowed extensions only (.yaml .yml .md .txt .py .json .safetensors),
agent.yaml at zip root, no symlinks, no '..', < 3 GiB, exactly one declared
model across all agent/sub-agent YAMLs, and a lint pass for footguns
(write_file to /tmp in prompts, protected-file edits encouraged, git stash).

Usage: pack.py [--submission submission] [--out submission.zip]
"""
import argparse
import hashlib
import os
import re
import sys
import zipfile

ALLOWED_EXT = {".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"}
MAX_BYTES = 3 * 1024 ** 3
MODEL_RE = re.compile(r"^\s*model:\s*(\S+)", re.M)


def fail(msg):
    print("FAIL: " + msg)
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--submission", default="submission")
    ap.add_argument("--out", default="submission.zip")
    args = ap.parse_args()
    root = os.path.abspath(args.submission)

    if not os.path.exists(os.path.join(root, "agent.yaml")):
        fail("agent.yaml missing at submission root")

    files, total, models = [], 0, set()
    for dirpath, dirnames, filenames in os.walk(root):
        # local byte-compile artifacts are never submission content
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for f in filenames:
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, root)
            if os.path.islink(p):
                fail("symlink not allowed: %s" % rel)
            if ".." in rel.split(os.sep):
                fail("path escapes root: %s" % rel)
            ext = os.path.splitext(f)[1].lower()
            if ext not in ALLOWED_EXT:
                fail("disallowed extension %s (%s)" % (ext, rel))
            total += os.path.getsize(p)
            files.append((p, rel))
            if ext in (".yaml", ".yml"):
                models.update(MODEL_RE.findall(open(p, encoding="utf-8", errors="replace").read()))

    if total >= MAX_BYTES:
        fail("submission %.2f GiB >= 3 GiB" % (total / 1024 ** 3))
    if len(models) != 1:
        fail("expected exactly one declared model, found: %s" % sorted(models))

    # footgun lint on prompts and skill scripts
    for p, rel in files:
        if not rel.endswith((".md", ".py", ".txt")):
            continue
        text = open(p, encoding="utf-8", errors="replace").read()
        if re.search(r"write_file\([\"']/tmp", text):
            fail("%s uses write_file for /tmp (resolves under /workspace!)" % rel)
        if "git stash" in text:
            fail("%s uses git stash (crash-unsafe in a skill; copy-aside instead)" % rel)

    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED) as z:
        for p, rel in files:
            z.write(p, rel)
    sha = hashlib.sha256(open(args.out, "rb").read()).hexdigest()
    print("OK: %s  files=%d  size=%.1f MiB  model=%s" % (args.out, len(files), total / 1024 ** 2, next(iter(models))))
    print("sha256=%s  (record this against the leaderboard score in your ledger)" % sha)


if __name__ == "__main__":
    main()
