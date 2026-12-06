# RESUME AND CONTINUE PROMPT

Continue the RepoLens implementation from the current workspace. Do not restart or recreate working features.

1. Read `BUILD_PROGRESS.md` first. If missing, inspect the workspace and create it based on actual files and test results.
2. Read `prompts/MASTER_PROMPT.md` for the full product contract and `BUILD_CHECKLIST.md` for acceptance criteria.
3. Inspect Git status and existing changes. Do not discard user work.
4. Verify the last claimed completed phase with actual files/tests before trusting the progress log.
5. Identify the highest-priority incomplete acceptance criterion.
6. Implement it end-to-end, run relevant tests, fix failures, and update `BUILD_PROGRESS.md`.
7. Continue through all remaining feasible phases. Do not stop after planning or a progress summary.
8. If Fable credentials/specification are missing, keep the mock provider functional and complete all other features.
9. Never claim tests passed unless you ran them.
10. When blocked, document the exact blocker, finish independent tasks, and proceed.

Your objective is to finish the product, not merely describe what remains. Start by reading the progress log and inspecting the current state.
