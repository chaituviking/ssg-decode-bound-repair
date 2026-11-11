#!/usr/bin/env python3
"""E4: parallel decode scaling on the actual vLLM server (the novelty's headline number).

Run inside the Kaggle L4x4 notebook AFTER starting the official vLLM server
(getting-started notebook does this). Measures wall-clock for k concurrent
completions with a SHARED PREFIX, k = 1,2,3,4, plus a prefix-cache probe.

Usage:
  e4_parallel_bench.py --base-url http://localhost:8000/v1 --model gemma-4-31b-it-qat-w4a16-ct \
      [--prefix-tokens 6000] [--max-tokens 600] [--reps 3]

Outputs a JSON + a human table:
  scale(k) = wall(k) / wall(1).  H5 kill criterion: scale(3) >= 2.0 -> drop Design B.
"""
import argparse
import json
import statistics
import threading
import time
import urllib.request

PROMPT_SEED = (
    "You are a software repair agent. Below is repository context.\n"
    + ("def example_function_%d(x):\n    return x + %d\n" * 1)
)


def build_prefix(n_tokens):
    # ~4 chars/token synthetic code prefix; identical across all k requests
    body = []
    i = 0
    while sum(len(b) for b in body) < n_tokens * 4:
        body.append("def fn_%d(a, b):\n    # add then scale\n    return (a + b) * %d\n\n" % (i, i))
        i += 1
    return "SHARED CONTEXT:\n" + "".join(body)


def one_request(base_url, model, prompt, max_tokens, results, idx):
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": 0.7,
        "seed": 1000 + idx,
    }).encode()
    req = urllib.request.Request(base_url.rstrip("/") + "/completions", data=payload,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.load(r)
    dt = time.time() - t0
    ntok = data.get("usage", {}).get("completion_tokens", max_tokens)
    results[idx] = {"wall_s": dt, "tokens": ntok}


def run_k(base_url, model, prefix, k, max_tokens):
    # divergence suffix differs per proposer, exactly like Design B
    results = [None] * k
    threads = []
    t0 = time.time()
    for i in range(k):
        prompt = prefix + "\n\nPROPOSER %d: write a different candidate fix as a diff.\n" % i
        th = threading.Thread(target=one_request, args=(base_url, model, prompt, max_tokens, results, i))
        th.start()
        threads.append(th)
    for th in threads:
        th.join()
    wall = time.time() - t0
    toks = sum(r["tokens"] for r in results if r)
    return {"k": k, "wall_s": round(wall, 2), "total_tokens": toks,
            "agg_tok_per_s": round(toks / wall, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000/v1")
    ap.add_argument("--model", required=True)
    ap.add_argument("--prefix-tokens", type=int, default=6000)
    ap.add_argument("--max-tokens", type=int, default=600)
    ap.add_argument("--reps", type=int, default=3)
    args = ap.parse_args()

    prefix = build_prefix(args.prefix_tokens)

    # prefix-cache probe: same prompt twice; a big drop in 2nd latency = caching on
    warm = run_k(args.base_url, args.model, prefix, 1, 16)
    warm2 = run_k(args.base_url, args.model, prefix, 1, 16)
    print("prefix-cache probe: first=%.2fs second=%.2fs (big drop => caching ON)" % (warm["wall_s"], warm2["wall_s"]))

    rows = []
    for k in (1, 2, 3, 4):
        walls = []
        for _ in range(args.reps):
            r = run_k(args.base_url, args.model, prefix, k, args.max_tokens)
            walls.append(r["wall_s"])
        med = statistics.median(walls)
        rows.append({"k": k, "wall_median_s": med, "all": walls})
    base = rows[0]["wall_median_s"]
    print("\nk  wall_median_s  scale(k)=wall(k)/wall(1)")
    for r in rows:
        r["scale"] = round(r["wall_median_s"] / base, 2)
        print("%d  %12.2f  %.2f" % (r["k"], r["wall_median_s"], r["scale"]))
    verdict = "H5 HOLDS (Design B viable)" if rows[2]["scale"] < 1.5 else ("H5 MARGINAL" if rows[2]["scale"] < 2.0 else "H5 KILLED -> drop Design B")
    print("\n" + verdict)
    json.dump({"probe": [warm, warm2], "rows": rows, "verdict": verdict}, open("e4_results.json", "w"), indent=2)
    print("saved e4_results.json")


if __name__ == "__main__":
    main()
