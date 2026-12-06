# RepoLens UI Reference

This document defines the intended product experience. The companion SVGs are low-fidelity layout references, not final pixel-perfect assets.

## Product personality
A serious engineering workspace: calm, precise, technical, fast, and trustworthy. It should feel like a developer tool rather than a generic AI chatbot.

## Visual tokens

| Token | Value | Use |
|---|---|---|
| App background | `#0B1020` | Main canvas |
| Sidebar | `#111827` | Navigation |
| Card | `#151E30` | Panels |
| Elevated | `#1B263B` | Hover/selected surfaces |
| Border | `#263247` | Dividers |
| Primary | `#818CF8` | Main actions/focus |
| Cyan | `#22D3EE` | Secondary highlights |
| Text | `#F8FAFC` | Main copy |
| Muted | `#94A3B8` | Secondary copy |
| Success | `#34D399` | Completed/healthy |
| Warning | `#FBBF24` | Partial/inferred |
| Error | `#F87171` | Failure |

Use semantic design tokens rather than scattering raw colors. Support a light theme later if time permits, but dark mode is the MVP default.

## App shell
- Fixed/collapsible left sidebar on desktop, drawer on mobile.
- Top bar contains project selector, global search, analysis status, settings.
- Main content uses consistent page title, short explanatory subtitle, and primary action.
- Use breadcrumbs for deep project views.
- Avoid multiple competing primary buttons.

## Dashboard layout
1. Page title and active project selector.
2. Project summary card with repository path and scan state.
3. KPI row: files, languages, modules, APIs, dependencies, docs.
4. Main two-column area: architecture preview and language distribution.
5. Recent activity and quick actions.
6. New workspace empty state: explain the three steps (add repo, analyze, explore).

KPI cards must use real values. Avoid vanity metrics and charts with fabricated data.

## Architecture explorer
Three-pane layout:
- Left navigation/tree panel (roughly 240–280px).
- Center graph canvas (flexible).
- Right inspector (roughly 300–340px).
Panels should be resizable/collapsible if practical.

Graph:
- Group nodes by architectural layer or module.
- Use distinct but restrained node styles by entity type.
- Solid edges for confirmed relationships; dashed edges for inferred relationships.
- Edge selection reveals evidence.
- Selected node highlights direct neighbors.
- Provide search, filters, zoom, fit, minimap, and export.
- Include a legend and a helpful no-graph state.

## Documentation studio
- Left document list.
- Center Markdown editor.
- Right live preview on wide screens; toggle preview on smaller screens.
- Sticky toolbar: save, regenerate section, copy, export.
- Show unsaved state.
- Mermaid code should render safely.
- Generated content should include source evidence/links where relevant.

## Ask Your Code
- Conversation column with clear user/assistant distinction.
- Context indicator showing active repository.
- Source citations rendered as clickable file references where supported.
- Suggested starter questions only when chat is empty.
- Streaming/loading indicator if supported.
- Explicit provider unavailable and mock mode states.

## API explorer
- Searchable endpoint table.
- Method badges, route, handler, source path, auth detection, DTO summary.
- Detail drawer/page with evidence and related service path.
- Filters by method, controller, and auth status.

## Interaction rules
- Every button has a real action.
- Destructive actions require confirmation.
- Long-running scans show progress and can recover from failure.
- Empty states explain how to get started.
- Errors explain what happened and what the user can do.
- Tooltips explain unfamiliar graph controls.
- Avoid modal dialogs for simple confirmations if inline feedback is enough.

## Responsive behavior
- Desktop: full app shell and multi-pane explorers.
- Tablet: collapsible sidebar and inspector.
- Mobile: stacked panels, graph controls accessible, tables become cards or horizontally scrollable with clear affordance.

## Motion
Use restrained 120–200ms transitions for hover, drawer, and selection. Respect reduced-motion preferences. Do not animate graph nodes continuously.

## Reference files
- `dashboard-wireframe.svg`: dashboard structure and hierarchy.
- `architecture-wireframe.svg`: three-pane architecture explorer.
- `../examples/architecture-example.mmd`: Mermaid style/content example.

The wireframes are deliberately low fidelity. Use them for information hierarchy and layout, then implement a polished cohesive design.
