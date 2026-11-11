# submission_v5 — locked configuration: approach + results

**Bundle:** `submission_v5.zip` · sha256 `c98f54f8192666b37ad57126b73e5bb4fa35b005433ed3a12cdffdac59189121`
**Locked:** 2026-11-11 · model `gemma-4-31b-it-qat-w4a16-ct` · validated by `tools/pack.py`
**Status:** CPU track (E3) closed and measured. UNVALIDATED against the real harness (gated on E1/E0).

---

## 1. The locked stack

```
Scout  (zero-decode localization)
  BM25 lexical base  +  weighted trace fusion  +  query expansion
  → TOP FILES (file-axis)  +  undiversified candidate shortlist (func-axis)
Gate   (differential, veto-only, monotone best-candidate)
Controller (system.md state machine: scout → strike → gate → retry → finalize)
  step 1 writes signal sentences to /tmp/q.txt + optional repro; RETRY walks TOP FILES
```

Every component choice below has an E3 measurement behind it (129 public tasks, CPU).

---

## 2. Approach — each choice and the measurement that justified it

| # | Choice | Why / mechanism | Measurement that locked it |
|---|--------|-----------------|----------------------------|
| 1 | **BM25 lexical base** (AST chunks, heuristic anchors) | zero-decode-token localization from the issue | the honest floor: func@5 **0.32**, file@5 0.51 (H1 killed at the floor) |
| 2 | **Weighted trace fusion** (rank-based RRF: lexical w1, traceback w2 deepest-first, exec w0.3, all via `w/(k+rank+1)`) | a broad execution trace is noisy; rank-damping the exec signal and up-weighting the deep traceback frame keeps precise lexical hits on top | beat equal-weight RRF union (which **degraded** to 0.27) and rerank/gated; func@5 restored to 0.32, file@1 **0.36** (precision@1 lift). From-spec flat-additive variant drifted to 0.30 → reverted. |
| 3 | **No per-file cap** on the shortlist | the v2 ≤2-chunks/file cap drops gold functions that are the 3rd+ chunk in a file | rows 5 vs 8: cap cost **~2 pts func@5** |
| 4 | **TOP FILES** aggregated over the FULL ranked list (sum of a file's top-3 chunk scores) | the file axis is healthier than the function axis and is what the controller navigates | +0.05 file_cov@2 vs candidate-only aggregation |
| 5 | **Query expansion** (`--query-file`: full issue tokens ≤300 at w1.0, under ×3/×2 anchors) | widens the *query* (not the index) with the issue's symptom vocabulary, catching the buggy function when the 6 regex anchors miss it | the one lever that moved recall: func@5 **0.32→0.35**, file@5 0.51→0.58, file_cov@3 0.53→**0.60**; nothing regressed |
| 6 | **Signal-sentence query budget** (controller writes identifier/error/expectation sentences, not the whole issue) | retype tax ≈ 1 decode token per issue word; issues run p90 272 / max 772 words | `--query-trunc` sweep: first ≤10 sentences reproduce full-issue recall (func@5 0.35); tax bounded ~10 s, no recall loss |
| 7 | **Controller inversion** (candidate #1 = navigation hint; RETRY walks the next TOP FILE) | issues name symptoms; the cause is often a sibling in the same file — search the file, don't re-rank the flat list | justified by the in-file search value (below) |
| 8 | **Differential veto-only + monotone Gate** | generated checks mislead patch content; the gate must never lose a task vs no-gate | design invariant (anytime / monotone / veto-only) |

---

## 3. Results — the locked configuration (E3, 129 public tasks)

### DEPLOYED (query expansion, no repro — the honest deployed expectation)
| level | @1 | @3 | @5 | @10 |
|-------|----|----|----|-----|
| file | 0.36 | 0.51 | **0.58** | 0.70 |
| func | 0.14 | 0.31 | **0.35** | 0.47 |

File-axis (controller-facing): `file_cov@1 0.40 · file_cov@3 0.60 · func_cov@3 0.39`.

### TRACE CEILING (query + weighted fusion + oracle repro — NOT deployed; gold-test traces)
| level | @1 | @5 | @10 |
|-------|----|----|-----|
| file | 0.38 | 0.60 | 0.71 |
| func | 0.15 | 0.36 | 0.47 |

The deployed→ceiling gap is small (+0.01 func@5), realized only on tasks where the model
obtains a working repro (≥9/129 auto-extractable). **Label the ceiling the ceiling** — it is
not deployed.

### The lift, floor → locked (deployed)
| metric | floor (lexical) | locked (deployed) | Δ |
|--------|-----------------|-------------------|------|
| file@1 | 0.32 | 0.36 | +0.04 |
| file@5 | 0.51 | 0.58 | +0.07 |
| func@5 | 0.32 | 0.35 | +0.03 |
| func@10 | 0.40 | 0.47 | +0.07 |

### In-file model search value (justifies the controller inversion)
`file_cov@3 − func_cov@3` = **0.19 (deployed anchors) / 0.25 (oracle)** — a model that searches
*within* the surfaced file recovers ~19–25 pts of function localization that chunk-surfacing
leaves on the table.

---

## 4. H1 verdict and ceiling arithmetic

- **H1 (func@5 ≥ 0.52): killed, and stays killed.** Deployed func@5 tops out at 0.35 —
  function-level localization is bounded by the issue text (even oracle anchors cap at 0.40).
  Query expansion bent the plateau; it did not break it.
- **But the file axis is strong** (deployed file@5 0.58, file_cov@3 0.60), which is exactly
  what the downstream redesign (in-file model search + TOP-FILES controller) consumes.
- **Expected deployed resolve ≈ 0.28**: ~0.35 of tasks surface the gold function directly
  (×~0.6 fix rate) + ~0.22 more reach only the gold file (×~0.3 through in-file search),
  before the Gate's retry savings — which prices above the current #1 (~0.24 true + luck).

---

## 5. Provenance (raw outputs on disk)
`e3_results.txt` (floor/oracle anchors) · `e3_repro_results.txt` (rrf union, hurts) ·
`e3_fusion_redesign.txt` (weighted/rerank) · `e3_fusion_gated.txt` · `e3_v2_results.txt` ·
`e3_fields_weighted.txt` (field-weighting wash) · `e3_file_axis_{heuristic,oracle}.txt`
(in-file search value) · `e3_merged_check.txt` (TOP FILES merge) · `e3_v4_acceptance*.txt`
(fusion acceptance) · `e3_query_func5.txt` (deployed query lift) · `e3_query_deployed.txt`
(trace ceiling) · `e3_query_trunc_sweep.txt` (retype budget) · `e3_v5_vs_prev.txt` (v5=prev
parity). Full narrative: `E3_REPORT.md`, `E3_EXPERIMENTS.md`, `E3_QUERY_EXPANSION_REPORT.md`.
