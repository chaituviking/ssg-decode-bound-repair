# E3 — Query expansion run report

Scope: implement query expansion in the measured scout + a `--query-file` passthrough in
loc_bench, and measure the definitive **func@5** lift (the H1 metric), isolated and in the
full deployed stack. Benchmark: `tools/loc_bench.py`, 129 public tasks, anchors=heuristic.

## What was built
- `submission/skills/scout/scripts/scout.py` → `query_expansion_entry()` + `--query-file`:
  full `problem_statement` tokens (deduped, ≤300) join the BM25 query at weight 1.0, under
  the ×3/×2 precise anchors — so expansion only ADDS recall, never outranks a precise anchor.
- `tools/loc_bench.py` → `--query-expand` (writes each task's `problem_statement` to a temp
  file, passes `--query-file`; auto-detected via `--query-file` in the scout source).

## Result 1 — query expansion isolated (no repro): the definitive func@5 lift

| metric  | no query | +query-expand | Δ |
|---------|----------|---------------|------|
| file@1  | 0.32     | 0.36          | +0.04 |
| file@3  | 0.47     | 0.51          | +0.04 |
| file@5  | 0.51     | 0.58          | +0.07 |
| file@10 | 0.57     | 0.70          | +0.13 |
| func@1  | 0.12     | 0.14          | +0.02 |
| func@3  | 0.26     | 0.31          | +0.05 |
| **func@5**  | **0.32** | **0.35**  | **+0.03** |
| func@10 | 0.40     | 0.47          | +0.07 |

**First lever in the whole campaign to move func@5 off the 0.32 floor.** Gains grow with k
→ it's a recall win (pulls the right file/func into the set). Per repo: rich func@10
0.42→0.56 (+0.14), file@10 0.52→0.73 (+0.21); fastapi func@5 0.27→0.30; requests flat
(already saturated). Query expansion alone (0.35) even **beats the oracle-repro+weighted
config (0.32)** — widening the query beats trace fusion. Raw: `e3_query_func5.txt`.

## Result 2 — the full stack (they compose)

| config (ALL 129)                    | file@1 | file@5 | func@5 | func@10 | label |
|-------------------------------------|--------|--------|--------|---------|-------|
| floor (lexical, no repro, no query) | 0.32   | 0.51   | 0.32   | 0.40    | |
| weighted + oracle repro (no query)  | 0.36   | 0.53   | 0.32   | 0.40    | trace-only |
| **query only (no repro)**           | **0.36** | **0.58** | **0.35** | **0.47** | **DEPLOYED** |
| query + weighted + oracle repro     | 0.38   | 0.60   | 0.36   | 0.47    | trace ceiling |

**IMPORTANT (labeling):** the honest **deployed** expectation is row 3 (query only, no
repro): file@1 0.36, file@5 0.58, func@5 0.35. Without a repro, weighted fusion no-ops (no
traceback/exec signals to fuse), so query expansion carries the deployed gain by itself.
Row 4 uses GOLD-TEST traces the agent will never have — it is the **trace ceiling**, not
deployed. The deployed→ceiling gap is small (+0.02 file@1 / +0.01 func@5) and is realized
only on tasks where the model obtains a working repro (≥9/129 auto-extractable, more if it
synthesizes one). Calling an oracle column "deployed" is a Verifiability-rubric error — do
not. Raw: `e3_query_deployed.txt` (ceiling), `e3_query_func5.txt` (deployed).

## Why query expansion works (where field-weighting didn't)
Field-weighting re-weighted the INDEX; the 6 regex anchors still lacked the buggy function's
tokens (the issue→anchor ceiling). Query expansion widens the QUERY — adding the issue's full
symptom vocabulary — so the right file/function is caught even when the precise anchors miss
it. It is deployable-honest (the model has the `problem_statement`) and non-leaky (public
`hints_text` is empty; expansion uses only the issue body).

## H1 status
Deployed func@5 reaches **0.35** (query only; 0.36 at the trace ceiling), the highest all
campaign — but still below the 0.52 H1 bar. The plateau bent, it did not break: func-level
localization remains issue-text bounded. The file axis, however, is now strong — **deployed
file@5 0.58** (0.60 ceiling; right file in top-5 ~58% of the time), which is what the
downstream redesign (in-file model search, `system.md` TOP-FILES controller) consumes.

## Deployment cost — the retype tax
Query expansion is fed the full `problem_statement` here; in deployment the model must heredoc
it to `/tmp/q.txt`, paying ~1 decode token per issue word. Issue length (words):
**p50 58 / p90 272 / max 772.** Median is cheap (~4 s); the tail is real, so the controller
should write *key sentences*, not the whole issue.

`--query-trunc N` sweep (query = first N sentences; heuristic, no repro, ALL 129):

| query = first N sentences          | file@5 | func@5 | func@10 |
|------------------------------------|--------|--------|---------|
| N=5                                | 0.57   | 0.34   | 0.47    |
| N=10                               | 0.57   | 0.35   | 0.47    |
| all (full issue)                   | 0.58   | 0.35   | 0.47    |

**Budget set: first 10 sentences reproduce the full-issue recall exactly** (func@5 0.35,
func@10 0.47); N=5 is within 0.01. So the controller writes ~5–10 key sentences, bounding the
retype tax to ~10 s even on the 772-word tail, with no recall loss. Raw:
`e3_query_trunc_sweep.txt`.

Controller-facing file-axis (query, no repro, measured scout): **file_cov@3 = 0.60**
(file_cov@1 0.40, file_cov@2 0.50) — the number the in-file-search redesign consumes.

## Recommendation
Ship query expansion. Deployable best config = measured rank-based `weighted` fusion +
`top_files` + no cap + `--query-file`, paired with the TOP-FILES controller. The agent writes
key issue sentences to a temp file and passes `--query-file`; the ×3/×2 anchors keep their
edge so expansion is pure upside.

## submission_v5 bundle integrity (fix applied)
`submission_v5/skills/scout/scripts/scout.py` shipped the **drifted from-spec `fuse_weighted`**
(normalized [0,1] + flat +0.3 exec) — the version that FAILS the acceptance test (func@5 0.30,
file@1 0.34). Swapped it for the **measured rank-based block** (reproduces row 5: func@5 0.32,
file@1 0.36), matching the fix already applied to submission_v4. v5 scout otherwise has query
expansion + full-ranking TOP FILES + no cap. Build `submission_v5.zip` only from this fixed
tree, else "every component has a measurement behind it" is false for the fusion.

## Artifacts
- `e3_query_trunc_sweep.txt` — retype-budget sweep (N=5/10/all) + controller file_cov@3.
- `e3_query_func5.txt` — loc_bench heuristic no-repro, query off vs on (isolated func@5).
- `e3_query_deployed.txt` — loc_bench heuristic oracle + weighted + query (deployed stack).
- `submission/.../scout.py` (`--query-file`), `tools/loc_bench.py` (`--query-expand`).
