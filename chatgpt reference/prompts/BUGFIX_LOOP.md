# BUGFIX LOOP PROMPT

Fix the reported RepoLens issue using a disciplined loop.

1. Reproduce the issue before editing.
2. Identify the responsible component, API, service, or data flow.
3. Inspect related tests and call sites.
4. State the root cause briefly.
5. Implement the smallest durable fix.
6. Add or update a regression test.
7. Run the focused test.
8. Run relevant broader checks.
9. Verify no unrelated behavior regressed.
10. Update `BUILD_PROGRESS.md`.

Do not hide errors, replace real data with hardcoded values, disable tests, or add fake success states. If the problem cannot be reproduced, explain what you inspected and what evidence is missing.
