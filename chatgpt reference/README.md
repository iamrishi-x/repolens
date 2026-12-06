# RepoLens — Claude Autonomous Build Kit

This kit is designed to be appended to an existing Claude Code session or supplied as project context. It contains one master prompt, execution/recovery prompts, UI references, acceptance criteria, and sample architecture diagrams.

## Start here

1. Extract this ZIP into the root of the workspace where RepoLens should be created.
2. Open Claude Code in that workspace.
3. Paste `prompts/MASTER_PROMPT.md` as the first instruction.
4. Let Claude inspect the workspace and implement the product in phases.
5. If the session is interrupted or context resets, paste `prompts/RESUME_AND_CONTINUE.md`.
6. Use `prompts/FINAL_QA_AND_POLISH.md` after implementation.

## Important operating principle

The master prompt tells Claude to work autonomously, keep a durable progress log, run tests, fix failures, and continue through all phases. No prompt can guarantee uninterrupted execution across session limits, machine shutdowns, missing credentials, or tool restrictions. The resume prompt is provided so work can continue from the recorded state without restarting.

## Included

- `prompts/MASTER_PROMPT.md` — complete product and implementation contract.
- `prompts/RESUME_AND_CONTINUE.md` — continue from the last verified checkpoint.
- `prompts/FINAL_QA_AND_POLISH.md` — end-to-end QA and product polish.
- `prompts/BUGFIX_LOOP.md` — systematic debugging loop.
- `ui-reference/UI_REFERENCE.md` — visual system, navigation, layouts, interaction patterns.
- `ui-reference/dashboard-wireframe.svg` — editable vector wireframe reference.
- `ui-reference/architecture-wireframe.svg` — editable vector architecture explorer reference.
- `examples/architecture-example.mmd` — sample Mermaid architecture diagram.
- `examples/repository-analysis.schema.json` — suggested analysis output contract.
- `BUILD_CHECKLIST.md` — definition of done and phase checklist.
- `FABLE_PROVIDER_NOTES.md` — safe model integration requirements.

## Suggested first message

"Read the entire RepoLens build kit, especially `prompts/MASTER_PROMPT.md` and `ui-reference/UI_REFERENCE.md`. Inspect this workspace, then execute the master prompt. Do not stop at planning. Implement, run, test, fix, and maintain `BUILD_PROGRESS.md` with verified progress and exact next actions."
