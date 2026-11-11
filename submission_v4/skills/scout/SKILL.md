# Scout skill

Zero-decode-token fault localization for the SSG agent.

## When to use
First action on every task. Call once with anchors drawn from the issue text.
On a retry (after a Gate REJECT), call with `--cached` to re-read the ranking
instead of re-indexing.

## Usage
```
scout.py --anchors "<sym1>; <sym2>; <exact error text>" [--repro /tmp/repro.py] [--query-file /tmp/q.txt] [--fusion weighted|traceback|lexical] [--cached] [--top 5]
```

- `--anchors`: 3–6 items separated by `;`. Use exact identifiers and exact
  error strings copied from the issue. Symbols are weighted 3x, error text 2x.
- `--repro`: optional path to a runnable reproduction script saved in /tmp
  (write it with a run_command heredoc, NOT write_file — write_file resolves
  under /workspace and would pollute the patch). When given, the script runs
  under a tracer and its trace joins the ranking per --fusion (default
  weighted, the E3-locked row-5 fusion: lexical base normalized, traceback
  frames additive x2 by depth, executed set x0.3); the base-tree behaviour is
  always saved to /tmp/base_repro.json for the Gate's differential check.
- `--query-file`: optional file with key issue sentences (saved via run_command
  heredoc); its tokens join the BM25 query at weight 1.0 under the anchors.
- `--cached`: print the persisted ranking from /tmp/scout.json (no re-index).

## Output
A TOP FILES line (primary signal — retries walk these files in order), an
UNdiversified ranked shortlist `file:lines qualname score`, nearby test files,
and the verbatim source of the #1 candidate. Capped at
~4.9k chars. The full ranking persists in /tmp/scout.json. The right function
may be a sibling of a listed chunk — trust files more than exact line ranges.
