# SSG — Scout → Strike → Gate

Build of the SSG design doc (7 Nov 2026) for the Gemma 4 Developer Agent
Competition + Paper Track. Design A is complete and packageable; Design B
(parallel-propose / serial-verify) is included but gated on E1/E4/E5/E6.

> Everything here is UNTESTED against the real harness. The two hard gates
> before trusting anything: **E1** (do skill scripts run in Container A, and is
> run_skill_script output capped?) and **E0** (real decode tok/s at TP=4).

## Layout
```
submission/                  Design A — becomes submission.zip (agent.yaml at zip root)
  agent.yaml                 root LlmAgent, 5 tools, 2 skills
  eval_config.yaml           4.5 min / 22 calls / 48 turns / 60 s command timeout
  configs/sampling.yaml      T=0.2, 4096 out, thinking 1024 (E2 sweeps it)
  prompts/system.md          the state machine: scout -> strike -> gate -> retry -> finalize
  skills/scout/              zero-decode-token localization (BM25 + repro trace, RRF)
  skills/gate/               differential veto gate + monotone best-candidate rule
design_b/                    EXPERIMENTAL parallel proposers (do not submit before E1/E4/E5/E6)
tools/
  pack.py                    validate + zip + sha256 ledger line
  loc_bench.py               E3: Scout hit@k, heuristic AND oracle anchors, per repo
  e4_parallel_bench.py       E4: wall-clock scaling of k concurrent decodes + prefix-cache probe
  decode_budget_sweep.py     generates budget_{500,1k,2k,4k} variants -> scaling-law figure
  stats.py                   paired bootstrap across seeds; resolve-rate/token curve
```

## Run order (maps to the doc's experiments)
```bash
# E1 + E0 (Kaggle L4x4 notebook, internet off, wheelhouse attached)
#   E1: put a trivial print-cwd script in skills/, run one task, read the trace.
#   E0: swegemma eval on 3 tasks, --concurrency 1, read traces for tok/s + setup time.

# E3 (any CPU machine, needs tasks.jsonl + snapshots/)
python tools/loc_bench.py --tasks tasks.jsonl --snapshots-dir snapshots --anchors both

# E4 (notebook, after the official vLLM server is up)
python tools/e4_parallel_bench.py --base-url http://localhost:8000/v1 --model gemma-4-31b-it-qat-w4a16-ct

# decode-budget scaling law (paper Figure 2)
python tools/decode_budget_sweep.py --submission submission --out experiments

# package
python tools/pack.py --submission submission --out submission.zip

# compare two configs, >=1 seed dirs each side
python tools/stats.py paired results/a_s1 results/a_s2 -- results/b_s1 results/b_s2
```

## Known unknowns baked into the code (verify, then edit)
- `agent.yaml`: whether `run_skill_script` must be declared in `tools:` (E1).
- `eval_config.yaml` / swegemma flag names: copied from HARNESS_README notes; re-check.
- `gate.py` assumes the `_swegemma_baseline` commit exists (falls back to HEAD).
- Design B YAML field names (`agent_class`, `output_key`, `include_contents`,
  `config_path`) follow the ADK spec as documented; validate before packaging.
- Skill-relative paths in design_b YAMLs must be flattened into the zip.
- `loc_bench.py` snapshot naming (`<instance_id>.tgz` or `<repo__name>.tgz`): adjust
  `extract_snapshot` to the actual dataset layout.

## The three invariants the whole design rests on
1. **Anytime**: the working tree is graded on timeout, so always leave the best
   candidate in it (`gate finalize` before submit; never end without submit_patch).
2. **Monotone**: /tmp/best.patch only improves (PASS > WEAK > none); a worse retry
   is auto-restored. The gate can waste time but cannot lose a task vs no-gate.
3. **Veto-only**: the gate never guides patch content — generated checks mislead.
