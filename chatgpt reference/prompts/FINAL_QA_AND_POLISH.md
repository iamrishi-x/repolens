# FINAL QA, PRODUCT POLISH, AND RELEASE PROMPT

Act as a senior QA engineer, product designer, and release engineer. Audit the existing RepoLens implementation. Do not rewrite working code unnecessarily.

## Functional audit
- Start backend and frontend using documented commands.
- Verify health check.
- Add a real local fixture repository.
- Run analysis and verify persisted results.
- Verify ignore rules, secret exclusion, size limits, and root restrictions.
- Verify dashboard metrics reflect analysis data.
- Open each navigation item and test its main actions.
- Test file explorer, module explorer, architecture graph, dependency graph, API explorer, execution flow, docs editor, preview, save, export, AI settings, chat fallback, and impact analysis.
- Test empty, loading, partial, and error states.
- Verify no button is decorative or falsely reports success.

## Visual audit
Compare implementation to `ui-reference/UI_REFERENCE.md` and both SVG wireframes.
- Consistent spacing, alignment, type scale, contrast, borders, and icon usage.
- Good desktop layout and responsive behavior.
- No overflow or clipped dialogs.
- Graph remains usable with many nodes.
- Loading and empty states are polished.
- Keyboard focus and accessible labels work.

## Security audit
- No repository code execution.
- No path traversal.
- No symlink escape.
- No secret values in logs, database, browser storage, or model context.
- API key never reaches frontend.
- No source files overwritten by generated docs.
- No unsafe HTML rendering.

## Engineering audit
Run available:
- Backend tests
- Frontend tests
- TypeScript check
- Linter
- Build
- Formatting check

Fix failures. Do not suppress errors just to get green output. Add tests for fixed bugs.

## Release readiness
- Ensure README commands are correct for this workspace.
- Ensure `.env.example` contains placeholders only.
- Ensure generated artifacts are handled correctly.
- Ensure progress log records evidence.
- Summarize verified functionality and remaining limitations.

Continue until every feasible check is complete. Do not stop after listing findings; fix them.
