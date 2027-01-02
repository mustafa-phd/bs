---
name: memory-study
description: >-
  Performs autonomous deep study on diverse input sources (codebases, docs, or
  websites) to synthesize rich narrative memories into ~/memory/default. Use
  when tasked with mastering a domain and recording durable technical memories.
---

# memory-study

Study the specified input sources deeply and synthesize accurate, narrative
memories into `~/memory/default` (`$HOME/memory/default`).

## Workflow

1.  **Ingestion & Active Reading**:
    -   Read source files and documentation thoroughly (`view_file`,
        `code_search`, or shell tools).
    -   Take detailed scratch notes covering architecture, data flow,
        non-obvious invariants, and exact file paths/symbols.
2.  **Critical Evaluation**:
    -   Distinguish verified facts from code (`[code]`), documentation
        (`[doc]`), direct user statements (`[user]`), and inferences
        (`[inferred]`).
    -   Note any potentially stale or unverified claims for the `## Distrust
        Notes` section.
3.  **Self-Quizzing & Deduplication**:
    -   Run `mfs search "<topic>"` and `ls "$HOME/memory/default"` to check for
        existing memories on the topic before writing.
    -   Amend existing memory files rather than creating duplicates.
4.  **Memory Synthesis**:

    -   Write structured markdown files under
        `~/memory/default/topics/<slug>.md` or
        `~/memory/default/projects/<slug>.md` with YAML frontmatter:

        ```markdown
        ---
        description: <One-line summary of what this memory covers>
        sourced_date: <YYYY-MM-DD>
        confidence: <high|medium|low>
        ---
        # <Topic Name>

        ## Architecture / How It Works
        ...

        ## Key Details & Non-Obvious Behaviors
        ...

        ## Relationships & Dependencies
        ...

        ## Distrust Notes
        ...
        ```
5.  **Verification**:

    -   Re-read each written file in `~/memory/default` (`$HOME/memory/default`)
        using `view_file` to confirm frontmatter formatting and factual
        accuracy.
    -   Run `mfs similar "$HOME/memory/default/<path>.md"` to verify semantic
        indexing and check for overlapping files.
