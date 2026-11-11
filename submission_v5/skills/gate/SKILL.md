# Gate skill

Differential, veto-only patch verification with a monotone best-candidate rule.

## When to use
After every edit (`check`), before starting a new attempt (`next`), and once
before the final submit (`finalize`).

## Usage
```
gate.py check      # verdict on the current tree: PASS / WEAK / REJECT
gate.py next       # revert to baseline to start a NEW attempt (patches never stack)
gate.py finalize   # restore the best verified candidate, then submit_patch
```

## What `check` does (all deterministic, 0 decode tokens)
1. Structural vetoes: empty diff, protected files (tests/conftest/pyproject/...),
   oversized diff, syntax errors (py_compile).
2. Differential reproducer: reruns /tmp/repro.py and compares against the base-tree
   record (/tmp/base_repro.json, saved by Scout). Byte-identical behaviour = no-op
   = REJECT. Error gone = PASS.
3. Nearby tests: runs Scout-selected + convention-matched test files with a 45s
   timeout. Only NEW failures (not failing on base) are a veto.
4. Monotone rule: /tmp/best.patch only ever improves (PASS > WEAK > none). If the
   current attempt scores below the stored best, the tree is restored to the best.

The Gate is a veto and tie-breaker only — never guidance for how to write the fix.
