# E3 — File-axis run report

Scope: evaluate the three deliverables (`file_axis_bench.py`, `system.md`, `scout_v3.py`)
and close the two open items (`file_cov` headline, `hints_text`). Benchmark:
`tools/file_axis_bench.py` on the 129 public tasks against the locked fusion-weighted
scout (no repro / lexical file ordering). attempt = next distinct FILE from Scout.

## Headline: file-axis coverage

| anchors              | file_cov@1 | file_cov@2 | file_cov@3 | func_cov@1 | func_cov@2 | func_cov@3 | in-file search value (file−func @3) |
|----------------------|-----------|-----------|-----------|-----------|-----------|-----------|-------------------------------------|
| heuristic (deployed) | 0.34      | 0.43      | 0.52      | 0.22      | 0.28      | 0.33      | **0.19** |
| oracle (ceiling)     | 0.47      | 0.56      | 0.65      | 0.26      | 0.33      | 0.40      | **0.25** |

`func_cov` conditioned on has-def tasks (121/129). Raw: `e3_file_axis_heuristic.txt`,
`e3_file_axis_oracle.txt`.

### What it means
- **Sanity holds:** `file_cov@1` (0.34 / 0.47) tracks loc_bench `file@1` (0.32–0.36 / 0.41)
  — the harness is consistent.
- **In-file model search is worth 0.19 (deployed) / 0.25 (oracle)** — both inside the
  predicted 0.15–0.25. This is the measured value of the downstream redesign (model
  searches *within* the file vs only reading surfaced chunks), and it empirically
  justifies it. Paper figure.
- **`file_cov@3 = 0.52` heuristic is the in-between case** — not the ≥0.55 strong clear,
  not the ≤0.45 wall-everywhere. The right file is in the top-3 only ~half the time, and
  that is itself issue-text-bounded (0.52 → 0.65 with oracle anchors). Story: *the file
  axis is where the headroom is, but getting the right file is capped by the issue text.*

## scout_v3 (cap removal + native TOP FILES) vs locked scout — file-axis, heuristic

| scout                          | file_cov@1 | file_cov@2 | file_cov@3 | func_cov@3 |
|--------------------------------|-----------|-----------|-----------|-----------|
| locked `weighted` (file-agg)   | 0.34      | 0.43      | 0.52      | 0.33      |
| `scout_v3` (TOP FILES, no cap) | 0.31      | **0.48**  | **0.53**  | **0.36**  |

scout_v3's file diversification + cap removal: **+0.05 file_cov@2, +0.03 func_cov@3** (the
~2-pt cap cost, confirmed), at a hair's cost at @1. It also natively emits the `TOP FILES`
that `system.md`'s RETRY consumes. Raw: `e3_file_axis_v3.txt`.

## Deliverable checks
- **`file_axis_bench.py`** — moved to `tools/` (it resolves its default scout path relative
  to its own dir). Runs clean against the locked scout. One gotcha: pass an **absolute**
  `--scout` path (the bench runs scout with `cwd=ws`, so a relative path isn't found there).
- **`scout_v3.py`** — confirmed it drops v2's ≤2-per-file cap and emits `top_files`. The
  locked scout has **no cap** (started from v1), so scout_v3's cap removal isn't needed to
  fix it — but scout_v3 is the better scout for the file-axis + the new controller.
- **`system.md`** — implements the STRIKE/RETRY inversion (candidate #1 as navigation hint;
  RETRY walks TOP FILES). Pairs with scout_v3. Not yet installed to
  `submission/prompts/system.md`.

## hints_text (open item)
**0/129 public tasks have non-empty `hints_text`.** The harness would surface `{hints}` to
the prompt (HARNESS_README L112/299/313) when present, but on the public set it is always
empty → **Table 1 is leak-free**, and hints are **not an anchor source** here. (Private set
may differ.)

## Shipping nuance / next build
Locked `weighted` wins pure func@5 + precision@1; `scout_v3` wins the file axis and feeds
the new controller. They are not yet unified — the clean next step is to **port `top_files`
emission into the weighted-fusion scout** so weighted's @1 win and the file-walking
controller coexist. CPU track is otherwise done; E1/E0/E4 need the L4×4 notebook.
