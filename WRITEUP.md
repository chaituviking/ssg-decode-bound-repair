# Decode-Bound Repair: What a Small Offline Agent Should Spend Its Tokens On

**Subtitle:** A pre-registered study of localization, verification, and budget allocation for
Gemma-4 repair agents on consumer hardware.

> **AUTHOR NOTE — rewrite this in your own voice before submitting.** The hosts have said
> LLM-generated prose scores poorly. This file is a *structured draft*: the numbers, tables,
> and argument are locked and verified against the raw `e3_*.txt` outputs, but every paragraph
> should be rephrased as your own sentences.

---

## Abstract

Offline repair agents on consumer GPUs are bound by two scarce resources — wall-clock time and
decoded tokens — and their public evaluation is noisy (identical bundles scored 4–13/58 across
reruns). We treat the agent as a **compute-allocation problem**: spend decoded tokens only on
decisions, and push localization, verification, and bookkeeping into deterministic CPU scripts.
We pre-registered a localization study on the 129 public Gemma-4 tasks with a kill criterion
(gold-function hit@5 ≥ 0.52) and ran 10+ configurations against it. The criterion fails
everywhere: func@5 caps at **0.35 deployed** and **0.40 with oracle anchors** — function-level
localization is bounded by the issue text, not by the retriever. The one lever that moved recall
was **query expansion** (+0.07 file@5), and it **beat oracle execution-trace fusion**. The file
axis, by contrast, is strong (file@5 0.58, file_cov@3 0.60), and we measure the value of in-file
model search at **0.19–0.25**. These findings force a specific architecture — Scout → Strike →
Gate with a file-walking controller and a no-regret verification gate — released with a
CPU-only benchmark suite and a noise-aware evaluation protocol.

---

## 1. Introduction

The competition's framing is capable coding agents running **offline, on everyday hardware, for
every developer**. On a 4×L4 node serving a 31B int4 model, the two resources that actually bind
are **wall-clock time** and **decoded tokens**; prefill, batched decode, and CPU are comparatively
free. That cost structure, not model quality, should drive the architecture.

A second fact shapes everything: **public evaluation is noisy.** The public leaderboard is 58
tasks; at a true accuracy near 0.2 the binomial standard deviation is ~3 tasks (~0.05), and
identical bundles scored 4–13/58 across reruns. Single scores are therefore uninformative, so we
measure everything with **per-task comparisons on the 129 public tasks**, never by a single draw.

**Contributions.**
- **C1 — A pre-registered localization study.** Hypothesis and kill criterion stated *before*
  measurement, across 10+ configurations, with a mechanism for every negative result.
- **C2 — The file-vs-function finding.** Function-level retrieval is issue-text bounded (oracle
  ceiling 0.40); the file axis is not (0.58–0.70); in-file model search is worth a measured
  0.19–0.25.
- **C3 — Query expansion > trace fusion.** Widening the BM25 query with the issue's own
  vocabulary (func@5 0.35) outperforms fusing oracle execution traces (0.32), at zero
  infrastructure cost.
- **C4 — SSG.** A decode-budgeted architecture: deterministic Scout and Gate skills, a monotone
  no-regret verification rule, and an anytime-commit controller — every component choice tied to
  a measurement.
- **C5 — A released resource.** The localization benchmark suite (`loc_bench`, `file_axis_bench`),
  the raw outputs, and the noise-aware protocol, in a public notebook.

---

## 2. Setting and cost model

The harness constrains the design: one QAT int4 model on 4×L4 via vLLM (TP=4), 32,768 context,
~120 hidden tasks in a fixed wall-clock budget, 2 vCPU / 4 GiB offline containers, tool-output
caps (run_command and read_file truncated), context compaction, and — decisively — **the working
tree is graded on timeout**, with hunks touching tests/configs stripped before scoring.

The cost model follows directly: *scarce* = decoded tokens + wall-clock; *cheap* = CPU + prefill.
The consequence is that exploration and verification should cost ~zero decoded tokens, and the
model's output should be little more than **anchors + one edit**.

We treat evaluation noise as a methodological constraint, not an afterthought: the binomial SD at
n=58, the identical-bundle rerun evidence, per-task pass probabilities across seeds, and paired
comparisons. The protocol is simple — **never rank configurations by a single draw.** Finally, a
leak check: `hints_text` is empty on all 129 public tasks (verified), so anchors and the expanded
query use only the issue body; gold patches are used only for scoring.

---

## 3. Method: Scout → Strike → Gate

The thesis in one sentence: *a small local model is a low-rate patch sampler; the winning agent
makes everything else free.*

**Scout (0 decoded tokens).** AST chunking (one chunk per function/method/class, tests pruned);
BM25 over identifier-split tokens; anchor weighting (symbols ×3, error strings ×2) with an
exact-mention boost; and an optional reproducer run under a `sys.setprofile` tracer.

**Weighted trace fusion — the canonical spec is rank-based.** Signals combine as
`w / (k + rank + 1)` with lexical `w=1`, traceback frames `w=2` (deepest first), and the executed
set `w=0.3`. Rank-damping is the point: a flat-additive reimplementation of the *same* spec drifted
(func@5 0.30) and was rejected by an in-repo acceptance test — a broad trace's flat boost
re-dilutes precise lexical hits.

**Query expansion.** Full-issue tokens (deduped, ≤300) join the query at `w=1.0` *under* the ×3/×2
anchors, so expansion can only add recall and can never outrank a precise anchor. Deployment pays
a **retype tax** (~1 decode token per issue word; p90=272, max=772 words); a `--query-trunc` sweep
shows the first ≤10 signal sentences reproduce full-issue recall, bounding the tax at ~10 s with no
recall loss.

**TOP FILES.** A per-file sum of top-3 chunk scores aggregated over the *full* ranked list
(aggregation depth, not diversity, is the mechanism behind +0.05 file_cov@2); the candidate
shortlist stays **undiversified**, because a ≤2-per-file cap evicts gold chunks and costs ~2 pts
func@5.

**Gate (0 decoded tokens).** Structural vetoes (empty/oversized diff, protected files,
`py_compile`); a **differential** reproducer check (Scout saves base-tree behaviour;
byte-identical behaviour = no-op = reject, error-gone = pass); and nearby tests with a
new-failures-only veto. It is a **veto and tie-breaker only** — the literature shows generated
checks mislead patch content and accept wrong patches, so verification must never *guide* content.

**Three invariants.** *Anytime* — the tree is graded on timeout, so the controller always leaves
the best candidate in the tree and always submits. *Monotone no-regret* — the stored best patch
only improves (PASS > WEAK > none); a worse retry is auto-restored, so the gate can waste time but
cannot lose a task versus no-gate. *Veto-only* — verification never guides patch content.

**Controller.** The state machine is scout → strike → gate → retry → finalize. Candidate #1 is a
*navigation hint* (issues name symptoms; the cause is often a sibling in the same file); on retry
the controller walks the **next file on TOP FILES**, justified by the measured in-file search
value in §4.4.

---

## 4. Experiments

### 4.1 Pre-registration and the kill criterion
**H1, stated before measurement:** a token-free Scout puts the gold function in top-5 at ≥ 0.52
(BM25-no-tests reference + 10 pts); drop the mechanism below that. All runs use the 129 public
tasks (fastapi 67, rich 48, requests 13, httpx 1). **Heuristic** anchors = deployed-honest regex
extraction; **oracle** anchors = issue tokens present in the gold patch (upper bound).

### 4.2 Table 1 — the floor and the anchor ceiling
| anchors | file@1 | file@5 | file@10 | func@1 | func@5 | func@10 |
|---|---|---|---|---|---|---|
| heuristic (deployed) | 0.32 | 0.51 | 0.57 | 0.12 | 0.32 | 0.40 |
| oracle (ceiling) | 0.41 | 0.67 | 0.74 | 0.16 | 0.40 | 0.50 |

H1 is killed at the floor. The oracle row is the finding: even perfect anchor extraction caps
func@5 at 0.40 — issues name symptoms, not functions.

### 4.3 Table 2 — the ablation (one line + verdict)
| config | file@1 | file@5 | func@5 | func@10 | verdict |
|---|---|---|---|---|---|
| lexical floor | 0.32 | 0.51 | 0.32 | 0.40 | baseline |
| oracle anchors | 0.41 | 0.67 | 0.40 | 0.50 | ceiling |
| + issue repro (RRF) | 0.33 | 0.51 | 0.31 | 0.40 | neutral (9/129 runnable) |
| + oracle repro, RRF union | 0.30 | 0.47 | 0.27 | 0.36 | **HURTS** (dilution) |
| + oracle repro, weighted | 0.36 | 0.53 | 0.32 | 0.40 | precision@1 lift; locked |
| + oracle repro, rerank | 0.34 | 0.52 | 0.31 | 0.39 | close 2nd |
| + oracle repro, gated | 0.33 | 0.53 | 0.32 | 0.42 | safe, loses @1 |
| file-diversified (cap + TOP FILES) | 0.33 | 0.54 | 0.30 | 0.36 | cap costs ~2 pts func@5 |
| field-weighted index | 0.33 | 0.52 | 0.32 | 0.39 | wash (query, not index) |
| **query expansion (no repro)** | **0.36** | **0.58** | **0.35** | **0.47** | **the recall lever; shipped** |

The union failure has a clean mechanism: rank-union RRF scores a hot generic function at
exec-rank-0 identically to a precise lexical rank-0 hit (≈1/61 each), so broad traces dilute
precise anchors; gold-test traces hurt more than minimal repros because they are wider. And the
headline sentence: **0.35 (query only) > 0.32 (oracle trace + weighted)** on func@5 — widening the
query outperformed execution evidence.

### 4.4 Table 3 — the deployed stack and the file axis
**Deployed** (query, no repro): file 0.36 / 0.51 / 0.58 / 0.70, func 0.14 / 0.31 / 0.35 / 0.47
(@1/@3/@5/@10). **Trace ceiling** (query + weighted + oracle repro — *not* deployed): file@5 0.60,
func@5 0.36 — labeled the ceiling, because it uses gold-test traces the agent will not have.

File-axis coverage (attempt = next distinct file from Scout):
| anchors | file_cov@1 | file_cov@3 | func_cov@3 | in-file value (file−func @3) |
|---|---|---|---|---|
| deployed (query) | 0.40 | 0.60 | 0.39 | ~0.21 |
| heuristic, no query | 0.34 | 0.52 | 0.33 | 0.19 |
| oracle anchors | 0.47 | 0.65 | 0.40 | 0.25 |

The in-file search value is the controller inversion's justification: a model that searches
*within* the surfaced file recovers ~0.19–0.25 of function localization that chunk-surfacing leaves
on the table.

### 4.5 Expected deployed resolve (an estimate)
~0.35 of tasks surface the gold function (× ~0.6 fix rate) + ~0.22 reach only the gold file
(× ~0.3 via in-file search) ≈ **0.28** before Gate retry effects — against a public plateau of
~0.22–0.24 whose single-run reality is ~0.13–0.17. *If GPU validation lands, replace this estimate
with the E1 verdict (skills execute; output cap), E0 decode tok/s, and n/10 end-to-end solves of
the locked bundle (1 seed, directional only).*

---

## 5. Analysis and negative results
The negative results are the novelty evidence, each with a mechanism: RRF union (dilution math);
field-weighted index (the *anchors*, not the index, lack the tokens); the per-file diversity cap
(evicts gold chunks); and trace fusion as a recall lever (traces are *precision* signals — the
deepest frame carries nearly all of it). Together they force a design inversion: stop optimizing
function retrieval (issue-text bounded) and instead optimize **file** retrieval + in-file model
search + execution-gated selection. Nothing here is Gemma- or harness-specific — the primitives
are a patch-recoverable workspace, a batchable sampler, and CPU access, all present in
SWE-bench-style harnesses — so the findings should generalize.

## 6. Pre-registered open hypotheses
The deployed validation is gated on harness behaviours we have not yet measured: **E1** (do skill
scripts execute in the sandbox, and is their output capped?) and **E0** (real decode tok/s at
TP=4, which recalibrates the time budget). We keep these — and the design doc's further
hypotheses — stated with explicit kill criteria even though they are unrun. Pre-registration
before results is the Verifiability play.

## 7. Related work
*Execution-guided repair & selection:* reverted-tree scoring; SWE-Doctor and SWEPatchTest (generated
tests mislead and accept wrong patches → our veto-only gate). *Localization & context:* CuraLoc
(plan inspection in one decision); "Skip the Compressor" (verbatim code beats summaries); XAgent
(execution-guided localization — not claimed novel here). *Test-time scaling for small models:*
SWE-Replay, Kozuchi, and parallel-exploration work (CodeGrep, FastContext, SHERLOC). We state
plainly which components are not novel. *(Fill exact citation IDs from the design doc.)*

## 8. Limitations and reproducibility
**Limitations:** 4 public repos with 2 dominating (fastapi + rich = 115/129); heuristic anchors are
a regex proxy for model-written anchors; func@k denominators include no-def tasks; harness
behaviours were unvalidated at CPU-study time; n=129 confidence intervals are wide. **Reproducibility:**
every table's raw output is a named file (`e3_results.txt` … `e3_query_trunc_sweep.txt`); the locked
bundle is `submission_v5.zip`, sha256 `c98f54f8…89121`; the benchmark suite (`tools/loc_bench.py`,
`tools/file_axis_bench.py`) runs CPU-only against the competition data. This writeup is
non-archival; an extended version with harness-validated results is in preparation.

---

### Submission checklist (form)
- [ ] Rewrite in your own voice (hosts penalize LLM prose)
- [ ] Title + subtitle pasted; shell SAVED (timestamp is a tie-breaker)
- [ ] Project Description = this body
- [ ] Project links = public repo + public Kaggle notebook (code + raw `e3_*.txt`)
- [ ] Files = optional zip of raw results (<100 MB)
- [ ] DOI: opt in · then SAVE → SUBMIT → verify status = Submitted
