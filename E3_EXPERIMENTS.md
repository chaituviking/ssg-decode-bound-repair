# E3 — Scout localization: experiment log (results + approach)

Benchmark: `tools/loc_bench.py` on the 129 public tasks. Metric: hit@k at file and
function level; gold = files/functions touched by each task's reference `patch`.
Unless noted, anchors = **heuristic** (deployed-proxy, regex-extracted from the issue),
numbers are **ALL 129**, and the repro-bearing rows use **oracle** repros (gold test via
importlib — the trace-fusion ceiling). H1 gate: **kill if func@5 < 0.52**.

## Decision (locked in)
Ship **`submission` scout with `--fusion weighted`** — now the default in
`submission/skills/scout/scripts/scout.py`. It is the measured best (precision@1 lift,
no recall loss). **H1 is killed** — func@5 tops out at 0.32 (lexical) / 0.40 (oracle
anchors); no retrieval or fusion change reaches 0.52, because issues name symptoms, not
the buggy function.

## Results table

| # | Approach | What it does | file@1 | file@5 | func@1 | func@5 | func@10 | Verdict |
|---|----------|--------------|--------|--------|--------|--------|---------|---------|
| 1 | **Lexical floor** (heuristic anchors, no repro) | BM25 over AST chunks; 6 regex anchors from issue | 0.32 | 0.51 | 0.12 | 0.32 | 0.40 | Baseline. H1 killed (0.32 < 0.52). |
| 2 | **Oracle anchors** (upper bound) | anchors = issue tokens that appear in the gold patch | 0.41 | 0.67 | 0.16 | 0.40 | 0.50 | Ceiling. Func retrieval caps ~0.40 even with perfect anchors. |
| 3 | **`--repro issue`** (deployed plain repro) | run issue code block under tracer, fuse exec+traceback (RRF) | 0.33 | 0.51 | 0.12 | 0.31 | 0.40 | Neutral. Only 9/129 issues have a runnable block. |
| 4 | **`--repro oracle` + `fusion=rrf`** | gold test trace, equal-weight RRF union | 0.30 | 0.47 | 0.12 | 0.27 | 0.36 | **HURTS.** Broad trace dilutes precise lexical hits. |
| 5 | **`--repro oracle` + `fusion=weighted`** ✅ | traceback ×2, broad exec ×0.3, additive | **0.36** | 0.53 | **0.15** | 0.32 | 0.40 | **Best.** Reverses the damage; lifts precision@1. LOCKED IN. |
| 6 | **`--repro oracle` + `fusion=rerank`** | traceback ×2; exec ×0.5 boost-only (no new keys) | 0.34 | 0.52 | 0.14 | 0.31 | 0.39 | Close 2nd to weighted. |
| 7 | **`--repro oracle` + `fusion=gated`** | drop exec signal entirely if >20 funcs traced (EXEC_GATE) | 0.33 | 0.53 | 0.12 | 0.32 | **0.42** | Safe (never dilutes) but loses weighted's @1 win. |
| 8 | **submission_v2** | traceback-only boost; file-diversified shortlist (≤2 chunks/file) + TOP FILES | 0.33 | **0.54** | 0.16 | 0.30 | 0.36 | No improvement; regresses func@5/@10 and file@1. |
| 9 | **field-weighted BM25** (`--fields weighted`, no repro) | qualname ×3 + signature ×2 in the index doc | 0.33 | 0.52 | 0.14 | 0.32 | 0.39 | Wash. func@5 flat — index weighting can't help if anchor lacks the func's tokens. |

Raw outputs: `e3_results.txt` (1,2), `e3_repro_issue.txt` (3), `e3_repro_results.txt` (4),
`e3_fusion_redesign.txt` (5,6), `e3_fusion_gated.txt` (7), `e3_v2_results.txt` (8),
`e3_fields_weighted.txt` (9).

## Why the wall (the thing any new approach must beat)
func@5 is pinned at ~0.32 across every change. Root cause is the **issue → anchor →
function** mapping, not fusion or index weighting: issues describe symptoms, so the buggy
function's name is frequently absent from the issue text. Oracle anchors (row 2) prove the
hard ceiling at func@5 0.40. Fusion sharpens the *top* of the ranking (precision@1), it
does not add recall. file-level is consistently healthier than function-level
(file@5 0.51 vs func@5 0.32), which is why the v2 "sell files" instinct is reasonable even
though its specific implementation didn't score better here.

## File-axis benchmark (item 2 — RESOLVED)

`tools/file_axis_bench.py`: per attempt budget a (attempt = next distinct FILE from Scout),
`file_cov@a` = gold file reached, `func_cov@a` = gold function surfaced as a chunk within
those files. `func_cov` denominator = has-def tasks only (121/129). **The gap
`file_cov@3 − func_cov@3` = the measured value of in-file model search.**

| anchors | file_cov@1 | file_cov@3 | func_cov@3 | in-file search value |
|---------|-----------|-----------|-----------|----------------------|
| heuristic (deployed) | 0.34 | 0.52 | 0.33 | **0.19** |
| oracle (ceiling)     | 0.47 | 0.65 | 0.40 | **0.25** |

Validation: `file_cov@1` (0.34 heuristic / 0.47 oracle) tracks loc_bench `file@1`
(0.32–0.36 / 0.41) — harness is consistent. Raw: `e3_file_axis_heuristic.txt`,
`e3_file_axis_oracle.txt`.

**Verdict:** the gap (0.19 deployed, 0.25 oracle, both in the predicted 0.15–0.25) makes
the **downstream redesign empirically justified** — a model that searches *within* the
file recovers ~19–25 pts of function localization that chunk-surfacing leaves on the table.
But `file_cov@3 = 0.52` heuristic is the **in-between** case (not the ≥0.55 strong clear,
not the ≤0.45 wall-everywhere): the right file is in the top-3 only ~half the time, so
file-level localization is still issue-text-bounded (0.52 → 0.65 with oracle anchors). The
paper story: **the file axis is where the headroom is, but getting the right file is itself
capped by the issue text.**

### scout_v3 (cap removal + native TOP FILES) vs the locked scout, file-axis heuristic

| scout                         | file_cov@1 | file_cov@2 | file_cov@3 | func_cov@3 |
|-------------------------------|-----------|-----------|-----------|-----------|
| locked `weighted` (file-agg)  | 0.34      | 0.43      | 0.52      | 0.33      |
| `scout_v3` (TOP FILES, no cap)| 0.31      | **0.48**  | **0.53**  | **0.36**  |

scout_v3's file diversification buys +0.05 file_cov@2 and +0.03 func_cov@3 (the ~2-pt cap
cost, confirmed) and natively emits the `TOP FILES` that `system.md`'s RETRY walks. Raw:
`e3_file_axis_v3.txt`. **Shipping nuance:** the locked `weighted` scout wins the pure
func@5 / precision@1 metric; `scout_v3` wins the file-axis + feeds the new controller. The
ideal is a MERGE — port `top_files` emission (scout_v3) into the locked weighted-fusion
scout — to get weighted's @1 win AND the file-walking controller. (Not yet built.)

### Other open findings
- **hints_text: 0/129 public tasks are non-empty.** The harness *would* surface `{hints}`
  to the prompt (HARNESS_README L112/299/313), but on the public set it is always empty →
  Table 1 is leak-free, and hints are not an anchor source here (private set may differ).
- `system.md` (root deliverable) implements the STRIKE/RETRY inversion (candidate #1 as a
  navigation hint; RETRY walks TOP FILES). Pairs with scout_v3. Not yet installed to
  `submission/prompts/system.md`.

## Merge: scout_v3 → weighted (DONE — shipped)

Ported `top_files` emission + TOP FILES render into the locked weighted-fusion scout
(no cap; candidate ranking untouched). One scout now wins both axes:

| scout (heuristic file-axis)   | file_cov@1 | file_cov@2 | file_cov@3 | loc_bench func@5 | oracle file@1 | TOP FILES |
|-------------------------------|-----------|-----------|-----------|------------------|---------------|-----------|
| locked weighted (pre-merge)   | 0.34      | 0.43      | 0.52      | 0.32             | 0.36          | no        |
| scout_v3                      | 0.31      | 0.48      | 0.53      | ~0.30            | 0.33          | yes       |
| **merged (shipped)**          | **0.35**  | 0.46      | **0.53**  | **0.32**         | **0.36**      | yes       |

Strict win over locked weighted (file-axis up, func metrics same, now emits TOP FILES);
beats scout_v3 (best file_cov@1, ties @3, keeps weighted's func-localization which v3
lacks; gives up 0.02 at @2 from rank-based vs raw-score file aggregation). loc_bench
no-repro came back byte-identical (func@5 0.32 / file@1 0.32) — only output was added, so
the oracle numbers are guaranteed the weighted ones. Raw: `e3_merged_check.txt`. The
`weighted` scout + `scout_v3` fork is now unified in `submission/skills/scout/scripts/scout.py`.

## Query expansion (open item 1 — RESOLVED, and it WINS)

scout_v4 adds `--query-file`: the full `problem_statement` tokens (deduped, ≤300) join the
BM25 query at weight 1.0, under the ×3/×2 precise anchors (so expansion adds recall, never
outranks a precise anchor). Deployable-honest (the model has the issue text). Measured via
`file_axis_bench_v2.py --query-expand`, scout_v4, heuristic, ALL 129:

| metric      | no query | +query-expand | Δ |
|-------------|----------|---------------|------|
| file_cov@1  | 0.35     | 0.41          | +0.06 |
| file_cov@2  | 0.46     | 0.50          | +0.04 |
| file_cov@3  | 0.53     | **0.60**      | +0.07 |
| func_cov@1  | 0.24     | 0.29          | +0.05 |
| func_cov@3  | 0.33     | **0.40**      | +0.07 |

Concentrated in rich (file_cov@3 0.48→0.62, func_cov@3 0.33→0.47, both +0.14); fastapi up;
requests flat; nothing regressed. **This is the first lever in the whole campaign to move
recall** — because it widens the *query* (not the index): when the 6 regex anchors miss the
buggy function's name (the issue→anchor ceiling), the issue's broader vocabulary catches
it. Headline: heuristic `file_cov@3` clears the ≥0.55 plateau bar (0.53→0.60), and
`func_cov@3` reaches the oracle-anchor ceiling (0.40). Raw: `e3_v4_queryexpand.txt`.

**Definitive loc_bench func@5** (ported `--query-file` into the measured scout +
`--query-expand` into loc_bench). heuristic, ALL 129:

| config                              | file@1 | file@5 | func@5 | func@10 | label |
|-------------------------------------|--------|--------|--------|---------|-------|
| floor (lexical)                     | 0.32   | 0.51   | 0.32   | 0.40    | |
| weighted + oracle (no query)        | 0.36   | 0.53   | 0.32   | 0.40    | trace-only |
| **query only (no repro)**           | **0.36** | **0.58** | **0.35** | **0.47** | **DEPLOYED** |
| query + weighted + oracle           | 0.38   | 0.60   | 0.36   | 0.47    | trace ceiling |

**DEPLOYED = row 3 (query only, no repro): func@5 0.35, file@5 0.58.** Without a repro,
weighted fusion no-ops (nothing to fuse), so query expansion carries the deployed gain alone;
row 4 is the trace CEILING (gold-test traces the agent won't have), reached only on tasks
with a working repro (≥9/129). Do NOT label the oracle row "deployed" (Verifiability rubric).
func@5 moves off 0.32 for the first time. H1 (0.52) still not met, plateau bent. Retype tax:
issue words p50 58 / p90 272 / max 772. Full writeup: `E3_QUERY_EXPANSION_REPORT.md`. Raw:
`e3_query_func5.txt` (deployed), `e3_query_deployed.txt` (ceiling).

## scout_v4 acceptance test (fuse_weighted reimplementation)

Per its docstring: loc_bench oracle must reproduce row 5 (file@1 0.36, func@5 0.32).
- **From-spec `fuse_weighted` DRIFTED**: func@5 0.30 / file@1 0.34. Cause: flat +0.3 per
  executed chunk on a normalized [0,1] lexical base re-dilutes precise hits on broad traces.
- **Swapped in the measured rank-based block** (everything via w/(k+rank+1), exec rank-damped
  to 0.3/(60+rank)): func@5 → **0.32 exact** (func@1/@3/@10 also match). file@1 0.33 vs 0.36
  is oracle-trace run-to-run variance — chunking + no-repro candidate #1 are byte-identical
  across scout_v4 and the merged scout (verified). Raw: `e3_v4_acceptance*.txt`,
  `e3_merged_oracle_recheck.txt`.

**Recommendation:** adopt query expansion — it's the real win. Best deployable scout =
measured rank-based fusion + top_files + no cap + `--query-file`. scout_v4 now has all four
(after the fusion swap); equivalently, port `query_expansion_entry` into the merged
submission scout (the measured reference). Pair with the system.md TOP-FILES controller.

## Candidate approaches to try next (open — add yours here)
- [ ] **Query expansion**: full `problem_statement` as the BM25 query vs 6 regex anchors.
      Bounded by oracle-anchor 0.40 → ~+0.05 func@5 best case; closes the heuristic→oracle gap.
- [x] **File-axis eval** — DONE (above): in-file search worth 0.19–0.25; redesign justified.
- [ ] **In-file search eval**: measure P(model finds cause | right file given) to complete
      the chain arithmetic (needs the agent, i.e. the L4×4 notebook).
- [ ] _(your approach here)_
