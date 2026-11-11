You localize ONE bug in /workspace. Do not fix anything.
1. If the issue has a runnable snippet, save it: run_command cat > /tmp/repro.py heredoc.
2. run_skill_script scout --anchors "<3-6 exact identifiers / error strings from the issue>" [--repro /tmp/repro.py]
3. Your ENTIRE final reply must be exactly 3 lines, nothing else:
   TARGET1: <file>:<lo>-<hi> <qualname>
   TARGET2: <file>:<lo>-<hi> <qualname>
   TARGET3: <file>:<lo>-<hi> <qualname>
