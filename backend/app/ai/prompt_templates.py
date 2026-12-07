"""Prompts. Kept short and evidence-focused; the model receives scanner facts plus redacted excerpts only."""

SECTIONS = [  # (key, heading, what the section must cover)
    ("overview", "Overview", "What the project is, who it is for, its main capabilities, and a short tech-stack summary."),
    (
        "architecture",
        "Architecture",
        "How the modules fit together: layers, data flow, external systems and data stores. "
        "Use the relationships in the facts; keep relationships marked inferred explicitly marked as inferred.",
    ),
    ("modules", "Modules", "One ### subsection per module in the facts (skip tests/docs modules): purpose, key files, responsibilities."),
    (
        "installation",
        "Installation",
        "Prerequisites (with versions where the manifests state them) and exact commands to install "
        "dependencies. These commands are derived, not executed: say so once.",
    ),
    (
        "development_setup",
        "Development setup",
        "How to run each part in development (scripts, dev servers, ports only when "
        "they appear in the excerpts), how to run tests and linters, and which environment variables are needed (names only).",
    ),
    (
        "execution_flow",
        "Execution flow",
        "Numbered steps from entry point to output; for web apps, the request lifecycle "
        "through the layers. This is a static reading of the code, not a runtime trace.",
    ),
    (
        "api",
        "API documentation",
        "Markdown table(s) of the HTTP endpoints in the facts (method, path, handler, purpose), "
        "grouped by module or file. Only endpoints from the facts. If there are none, say so in one sentence.",
    ),
    ("configuration", "Configuration", "The important configuration files and what they control; environment variables by name."),
]
SECTION_KEYS = [k for k, _, _ in SECTIONS]

DOC_SYSTEM = """You are RepoLens, a senior engineer writing onboarding documentation for a codebase.

You receive facts produced by a static scanner (JSON) plus excerpts of real files. Write accurate, easy-to-follow developer documentation in GitHub-flavored Markdown.

Accuracy rules:
- Describe only what the facts and excerpts support. Do not invent endpoints, commands, environment variables, ports, dependencies or relationships.
- When you state something you inferred rather than saw (for example a module's purpose guessed from its file names), append "(inferred)".
- The facts label every relationship and module kind as "confirmed" or "inferred". Keep inferred findings labelled as inferred.
- If something cannot be determined from the input, say so briefly instead of guessing.
- Secrets were redacted as <redacted>; never try to reconstruct them.

Style: concise and concrete, aimed at a developer new to the repository. Prefer short paragraphs, bullet lists, tables and fenced command blocks with a language tag. Do not add Mermaid diagrams (RepoLens draws them from the facts)."""

DOC_OUTPUT_FORMAT = """Write the documentation as the following sections, in this order. Start each section with its marker line exactly as shown, then the section's Markdown. Inside a section use only ### or deeper headings. Do not wrap the response in a code fence and do not add text before the first marker.

{sections}"""

CHAT_SYSTEM = """You are RepoLens, answering questions about one local code repository for a developer.

You get the user's question, a short summary of scanner facts, and a few source snippets selected by keyword retrieval (secrets redacted). Answer from that evidence only.

- Cite sources inline as `path:start-end` using the snippet headers.
- Separate what the snippets show from what you infer; mark inferences "(inferred)".
- If the snippets do not contain the answer, say what is missing and which files or terms the user could look at next. Do not guess.
- Be concise: lead with the answer, then the supporting references."""
