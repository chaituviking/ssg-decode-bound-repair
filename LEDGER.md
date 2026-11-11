# Submission ledger

One line per packaged bundle: sha256 ↔ config ↔ measured numbers ↔ leaderboard score.
Record the leaderboard score next to the sha256 after each submission.

## submission_v5.zip — LOCKED 2026-11-11
- **sha256:** `c98f54f8192666b37ad57126b73e5bb4fa35b005433ed3a12cdffdac59189121`
- **model:** gemma-4-31b-it-qat-w4a16-ct  · 8 files · agent.yaml at root · pack.py validated
- **Config (every component measured):** Scout = measured rank-based `weighted` fusion
  (reproduces row 5: func@5 0.32) + full-ranking TOP FILES + no per-file cap + `--query-file`
  query expansion; differential Gate (veto-only, monotone best-candidate); controller wires
  signal-sentence query into step 1 (`/tmp/q.txt`) + optional repro, RETRY walks TOP FILES.
- **Measured localization (E3, 129 public tasks, CPU):**
  - DEPLOYED (query, no repro): file@1 0.36, file@5 0.58, func@5 0.35, func@10 0.47;
    file-axis file_cov@3 0.60.
  - TRACE CEILING (query + weighted + oracle repro): file@1 0.38, file@5 0.60, func@5 0.36.
  - Retype budget: signal sentences (≈ first ≤10) reproduce full-issue recall.
- **Ceiling arithmetic (expected deployed resolve):** ~0.28 (≈0.35 gold-func direct ×~0.6 fix
  + ~0.22 gold-file-only ×~0.3 in-file search), before Gate retry savings — prices above
  current #1 (~0.24 true).
- **Status:** CPU track closed. UNVALIDATED against the real harness — gated on E1 (do skill
  scripts execute in Container A?) and E0 (decode tok/s → recalibrate max_time_minutes).
- **Leaderboard score:** _(pending first submission)_
