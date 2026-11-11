# E3 — Scout localization on the 129 public tasks (report)

## 0. The thing you asked to see first: field keys + snapshot listing

**`tasks.jsonl`** — 129 records, one JSON object per line. Keys (all present, none missing):

```
instance_id, repo, base_commit, patch, test_patch, problem_statement, hints_text, created_at
```

Field reads `loc_bench.py` depends on — all populated in 129/129:
- `instance_id`  → e.g. `"fastapi_15661"`
- `repo`         → e.g. `"fastapi/fastapi"`
- `patch`        → unified diff, the GOLD (files/functions touched)
- `problem_statement` → issue text (anchors extracted from here)
- `test_patch`   → gold test diff (used only by the new `--repro oracle` mode)

**Snapshots** — ship as `snapshots/<instance_id>.tgz`, exactly the first name `extract_snapshot()` tries. Clean 1:1 with tasks (129 ↔ 129). Each tarball extracts as `./…` (repo root with `.git`, package dir, `tests/`, …).

```
snapshots/fastapi_11194.tgz
snapshots/fastapi_11355.tgz
snapshots/rich_3061.tgz
snapshots/requests_7505.tgz
...
```

Per-repo breakdown and sizes:

| group        | files | size      | needed? |
|--------------|-------|-----------|---------|
| snapshots/   | 129   | 21.5 GB   | yes (repo trees) |
| embeddings/  | 127   | 467 MB    | no (GPU runs)   |
| graphs/      | 127   | 422 MB    | no (GPU runs)   |
| wheels/      | 124   | 27.8 MB   | no (GPU runs)   |
| tasks.jsonl  | 1     | 2 MB      | yes             |
| HARNESS_README.md | 1 | 56 KB    | ref             |

Task/snapshot repo distribution: `fastapi/fastapi` 67, `Textualize/rich` 48, `psf/requests` 13, `encode/httpx` 1.

**Verdict on the two assumptions you flagged: both hold. `loc_bench.py` needed ZERO edits.**
Field names match (`problem_statement`, `patch`, `instance_id`/`repo`); snapshot naming is `<instance_id>.tgz`. No `extract_snapshot()` / field-read changes required.

### Data-access note (non-obvious)
The `KGAT_…` token does **not** work with the installed `kaggle` CLI (1.7.4.5) or `kagglehub` (0.3.13) — both only do classic username+key. It **does** work as a raw Bearer token against the REST API, which is what I used:
```
curl -H "Authorization: Bearer KGAT_…" \
  "https://www.kaggle.com/api/v1/competitions/data/download/gemma-4-developer-agent/snapshots%2F<id>.tgz"
```
Gotcha: encode the `/` in subdir paths as `%2F`, else you get a 404 HTML page. No competition-rules acceptance was needed.

---

## 1. E3 baseline (lexical, no `--repro`) — the H1 verdict

```
== anchors=heuristic (deployed / honest — Table 1) ==
repo              n   file@1 @3  @5  @10   func@1 @3  @5  @10
Textualize/rich  48   .27 .40 .48 .52    .08 .23 .31 .42
fastapi/fastapi  67   .24 .43 .46 .54    .10 .24 .27 .36
psf/requests     13   .85 .85 .85 .92    .31 .46 .54 .54
encode/httpx      1   (n=1, ignore)
ALL             129   .32 .47 .51 .57    .12 .26 .32 .40

== anchors=oracle (upper bound) ==
ALL             129   .41 .61 .67 .74    .16 .30 .40 .50
```

- **H1 killed on the lexical floor:** deployed **heuristic func@5 = 0.32** vs the 0.52 kill-line; func@10 (0.40) also below the BM25-no-tests reference (0.54).
- Oracle−heuristic gap is small at function level (func@5 +0.08) but larger at file level (+0.16): **anchor extraction is not the bottleneck for finding the right function — function-granularity retrieval is the ceiling** (oracle func@5 still only 0.40).
- Per-repo spread is the overfitting warning: the two dominant repos (fastapi 67 + rich 48 = 115/129) are the weak ones (~0.27–0.31); requests (0.54) carries the average.
- Measurement caveat: `func@k` is pessimistic — new-file / no-def-hunk tasks count in the denominator but can never score a func hit; `file@k` is the more robust signal.

---

## 2. `--repro` wired up, then re-run — does trace fusion lift the floor?

Added `--repro {none,issue,oracle}` to `loc_bench.py` (auto-runs the no-repro baseline for a clean A/B; `trc` column = tasks with >0 traced calls; sets `PYTHONPATH=ws` to emulate the harness's pip-installed repo).
- `issue`  = largest import-bearing fenced code block from `problem_statement` (the DEPLOYED-honest source — a plain repro script).
- `oracle` = the gold `test_patch` driven via importlib (the CEILING). *Not* pytest: `pytest.main()` owns `sys.setprofile` and defeats Scout's tracer.

```
== heuristic, repro=none → issue (deployed) ==
                 trc   func@5   file@5
no repro           0    0.32     0.51
+ issue repro    9/129  0.31     0.51      (coverage: 7 fastapi + 2 rich)

== heuristic, repro=none → oracle (ceiling) ==
                 trc    func@5   file@5
no repro           0     0.32     0.51
+ oracle repro  127/129* 0.27     0.47     (rich 0.31 → 0.21)
```
\* `trc` counts ≥1 call, so fastapi's 67 are mostly hollow (import dies on `annotated_doc`). Genuine traces: rich 46/48, requests 13, httpx 1. Only `rich` imports cleanly on a bare machine.

### Finding: trace fusion does NOT lift Scout off the lexical floor — neutral (issue) to negative (oracle).

**Why (real mechanism, not a bug):** scout's RRF (`k=60`) fuses lexical + traceback + a broad execution-call set. A precise lexical hit at rank 0 scores `1/61`; a generic hot function the test calls first (`__init__`, `render`) enters at exec-rank 0 and scores the **same** `1/61`. Broad traces dilute precise anchors and push the true target out of the top-5 — the wider the trace, the worse (whole gold tests hurt more than minimal issue repros).

**Implications:**
- H1 stays killed; lexical is the ceiling for this fusion design.
- The fix is a **fusion redesign**, not more reproducers: down-weight the exec signal vs lexical, use only the deepest traceback frame (not the broad call set), or **intersect** trace∩lexical instead of RRF-union.

---

---

## 3. Fusion redesign — does better fusion recover the loss?

Added `--fusion {rrf,weighted,rerank}` to `scout.py` (threaded through `loc_bench.py`).
Lexical is always weight 1.0 / additive. The two repro signals are tuned:
- `rrf`      — baseline: traceback & exec both weight 1.0, additive (equal-weight union).
- `weighted` — deep traceback 2.0, broad exec **0.3**, both additive.
- `rerank`   — traceback 2.0; exec 0.5 but **boost-only** (can't add keys lexical/traceback didn't surface).

A fourth mode, `gated`, adds a confidence gate: a large exec set (>20 funcs) means a
whole test ran (noise) → drop the exec signal, keep only lexical + deep traceback; a
small set (focused repro) is trusted and kept. Threshold `EXEC_GATE = 20`.

Oracle A/B, ALL 129 tasks:

| config                | file@1 | file@3 | file@5 | file@10 | func@1 | func@5 | func@10 |
|-----------------------|--------|--------|--------|---------|--------|--------|---------|
| no repro (floor)      | 0.32   | 0.47   | 0.51   | 0.57    | 0.12   | 0.32   | 0.40    |
| oracle + rrf (union)  | 0.30   | 0.45   | 0.47   | 0.58    | 0.12   | **0.27** ↓ | 0.36 |
| oracle + weighted     | **0.36** | **0.50** | 0.53 | 0.60  | **0.15** | 0.32 | 0.40    |
| oracle + rerank       | 0.34   | 0.49   | 0.52   | 0.59    | 0.14   | 0.31   | 0.39    |
| oracle + gated        | 0.33   | 0.49   | 0.53   | 0.60    | 0.12   | 0.32   | **0.42** |

Where the gain lands — rich (46/48 genuinely traced), weighted:

| rich              | file@1 | func@1 |
|-------------------|--------|--------|
| no repro          | 0.27   | 0.08   |
| oracle + weighted | **0.38 (+0.11)** | **0.15 (+0.07)** |

**Conclusion:** the mechanism diagnosis was correct. Equal-weight union RRF is the only
mode that *hurts*; down-weighting the broad exec signal and up-weighting the deep
traceback frame (`weighted`) reverses the −0.05 damage and gives a **net lift
concentrated at precision@1** while recall@5 stays flat.

The `gated` ablation adds a twist: dropping the broad exec signal entirely *matches*
weighted on recall (file@5/@10) but *loses* the precision@1 win (file@1 0.33 vs 0.36;
func@1 0.12 vs 0.15). So even a broad, noisy trace carries weak-but-real signal (the
buggy function IS in the executed set) — **attenuate the trace, don't discard it.**
Deployment note: the gate only fires on pathologically broad traces; deployed repros are
focused (small exec sets), so in production `gated` ≡ `weighted` but auto-protects
against a runaway trace — the safer default at a hair of @1 cost on broad traces.

**Recommendation:** ship `weighted` for raw performance (best @1), or `gated` as the
safer default (≡ weighted on focused repros, can't be diluted). **H1 still stays
killed** — func@5 tops out at 0.32 (the floor) in every mode; better fusion sharpens the
top hit, not the recall H1 needs (0.52).

---

## 4. submission_v2 evaluation — does the file-axis redesign improve?

`submission_v2/skills/scout/scripts/scout.py` bakes in the E3 findings: removes the RRF
union + exec signal, keeps only the deepest ≤2 traceback frames as a dominant boost on
the lexical score, then adds file-level aggregation (`TOP FILES`) and a file-diversified
shortlist (≤2 chunks/file). Benchmarked via `loc_bench --scout …` (auto-skips `--fusion`,
which v2 removed).

Oracle, ALL 129 — v2 vs current best (`submission` + `weighted`):

| config                    | file@1 | file@3 | file@5 | file@10 | func@1 | func@5 | func@10 |
|---------------------------|--------|--------|--------|---------|--------|--------|---------|
| current best (weighted)   | **0.36** | 0.50 | 0.53 | 0.60    | 0.15   | **0.32** | **0.40** |
| submission_v2             | 0.33   | 0.50   | **0.54** | 0.60  | **0.16** | 0.30 | 0.36    |

**Verdict: v2 does not improve.** It wins by a hair where it bet (file@5 +0.01, func@1
+0.01) but regresses where it costs: file@1 −0.03, func@5 −0.02, func@10 −0.04. Causes:
(a) the ≤2-chunks/file diversification drops gold functions that are the 3rd+ chunk in a
file (func recall hit); (b) dropping the exec signal entirely loses the down-weighted-exec
nudge that gave `weighted` its file@1 win. Caveat: v2's separate `TOP FILES` block isn't
scored by loc_bench's candidate-based file@k — if the intent is the model consuming TOP
FILES, that needs a different eval. On the agreed retrieval metric, keep `submission` +
`weighted`. Results: `e3_v2_results.txt`.

**Recurring signal across all experiments: func@5 is pinned at ~0.32 — recall, not fusion,
is the ceiling.** Next lever: retrieval recall (see §5).

---

## 5. Recall lever — field-weighted BM25 (and the real ceiling)

Added `--fields {plain,weighted}` to `scout.py`: the `weighted` doc repeats the qualname
(×3) and signature line (×2) so a name/signature match outranks an incidental body hit.

No-repro, ALL 129:

| config (ALL)        | file@1 | file@5 | func@1 | func@5 | func@10 |
|---------------------|--------|--------|--------|--------|---------|
| plain BM25 (floor)  | 0.32   | 0.51   | 0.12   | 0.32   | 0.40    |
| field-weighted BM25 | 0.33   | 0.52   | 0.14   | 0.32   | 0.39    |

**Wash.** Tiny @1 gains, func@5 flat at 0.32, no repo moved (rich6 showed a 0.17→0.33
jump that did not generalize). The diagnosis: index field-weighting can't help when the
anchor doesn't contain the function's tokens at all. **The ceiling is the issue→anchor→
function mapping, not the index.** Issues describe symptoms; the buggy function's name is
often absent from the issue text. Proof: even **oracle anchors** (issue tokens that appear
in the gold patch) cap at func@5 **0.40** — so lexical localization is fundamentally
bounded ~0.40, and heuristic extraction gives up another ~0.08. Results:
`e3_fields_weighted.txt`.

**Open lever not yet tried:** query expansion (use the full `problem_statement` as the
BM25 query instead of ≤6 regex-extracted symbols) — bounded above by the oracle-anchor
0.40, so best-case ~+0.05 on func@5, still far under the 0.52 H1 bar.

---

## Artifacts
- `tools/loc_bench.py` — `--repro` + `--fusion` wiring, `trc` column, `PYTHONPATH` emulation.
- `submission/skills/scout/scripts/scout.py` — `--fusion {rrf,weighted,rerank}` + weighted `fuse()`.
- `e3_results.txt` — lexical baseline (both anchor modes).
- `e3_repro_results.txt` — heuristic × none-vs-oracle repro (fusion=rrf).
- `e3_repro_issue.txt` — heuristic × none-vs-issue repro.
- `e3_fusion_redesign.txt` — oracle A/B for fusion=weighted and fusion=rerank.
- `e3_fusion_gated.txt` — oracle A/B for fusion=gated (confidence gate, EXEC_GATE=20).
- `e3_v2_results.txt` — submission_v2 scout, oracle A/B (no improvement).
- `e3_fields_weighted.txt` — field-weighted BM25, no-repro (wash; func@5 ceiling).
- `data/tasks.jsonl` + `data/snapshots/*.tgz` (129, 21 GB).
