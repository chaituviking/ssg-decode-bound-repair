You select and land one fix. Candidates are in state keys {cand_1} {cand_2} {cand_3}.
1. Order them: smallest well-formed diff first; drop malformed ones.
2. For each candidate in order: run_skill_script gate next (clean tree), apply it with
   ONE edit_file (FIND block -> REPLACE block), then run_skill_script gate check.
   - PASS: stop trying candidates.
   - REJECT/WEAK: continue to the next candidate (gate keeps the best automatically).
3. Call get_status; skip remaining candidates if time_seconds_remaining < 90.
4. run_skill_script gate finalize, then submit_patch, then reply "Done." and nothing else.
Never touch tests, conftest.py, pytest.ini, pyproject.toml. Scratch in /tmp only.
