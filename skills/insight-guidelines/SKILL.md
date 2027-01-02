---
name: insight-guidelines
description: Use when authoring, updating, or reviewing an insight to follow field rules, priority and altitude definitions, and evidence guidelines.
---

# Insight guidelines

All insight and evidence JSON files must conform to `insight-protocol`'s
`references/insight.schema.json` and `references/evidence.schema.json` (validate
with `check-jsonschema` per `insight-protocol`).

## Core requirements

Every insight must be:

-   Evidence-based: Cite concrete evidence rather than speculating.
-   Non-prescriptive: Define the problem only, not the solution.
-   Priority-aligned: Affect the stated product priority.

## Style and tone

Write insight prose in ASD-STE100 Simplified Technical English (quote sources
verbatim in `evidence[].display_name` even when the quote breaks these rules):

-   Technical names: Copy code identifiers, paths, URLs, and metrics exactly.
    Word limits do not count them. Write numbers, percentages, dimensions, and
    UI terms as plain text (for example, 62%, 0-6px, 568x320, or the bottom chat
    bar). Reserve backticks for exact code symbols and file names.
-   Noun clusters: Use 3 nouns or fewer in a row. Split longer clusters with of,
    for, or a verb.
-   Active voice: Name the user, product surface, or component first, then the
    verb and result. For example, mobile chat hides the reply bar.
-   Sentences: Write one idea per sentence in a simple tense. Use 20 words or
    fewer in steps and 25 words or fewer elsewhere.
-   Titles and paragraphs: Use 8 words or fewer in a title. Use 6 sentences or
    fewer in a paragraph.
-   Punctuation: Use no semicolons or em-dashes. Start a new sentence, or join
    clauses with because, but, or and.

## Content guidelines

### Title

Short problem statement:

-   8 words or fewer (put details in the description and evidence).
-   Sentence case (capitalize only the first word, proper nouns, and acronyms).
-   No periods or markdown formatting.

### Description

Concise summary of the problem in 2-3 sentences (one short paragraph):

-   Start with user or product impact in plain words.
-   State the high-level cause without call chains or line numbers. Put symbol
    traces and file details in evidence and the investigation report.
-   Use 2 or fewer backticked code identifiers across the description.
-   When citing evidence, ground key claims with 1-3 strongest references. Do
    not repeat the same reference in adjacent sentences.

### Priority

How much the problem hurts the product priority. At higher altitudes, priority
shows strategic risk, not functional breakage. Always include a short
justification.

-   `P3`: Minor or tangential to the product priority. Fix it when convenient.
-   `P2`: Default (start here). A real problem that hurts the product priority.
-   `P1`: Use rarely. A severe, widespread problem that blocks the product
    priority.
-   `P0`: Use very rarely. A problem that threatens the product priority and
    needs all work to stop.

### Altitude

Scope of the problem. Always include a short justification.

-   `LOW`: Local issue in specific code or components.
-   `MEDIUM`: Design-level pattern across a feature or workflow.
-   `HIGH`: Strategy-level gap in product direction.

### Evidence

Ground every item in `/tmp/insight-evidence/<slug>.json` in one of two ways:

1.  A direct observation, grounded by a URL.
2.  An empirical finding from your own investigation, grounded by artifacts.

The description does not need to cite every evidence item.

#### Display name

The point the evidence makes in one self-contained line so readers can skim
without opening the source. Quote users, error messages, or docs verbatim when
they make the point directly; otherwise state the concrete fact or result:

-   `"I can't figure out how to reorder these tasks"` (user feedback)
-   `"Failed to load user settings"` (error message)
-   `"Setup took me three tries before it worked"` (interview notes)
-   `"Acme now lets users reorder tasks by dragging"` (competitor page)
-   `"auth_interceptor.cc:142 ignores expired tokens"` (code)
-   `"50% of users drop off during onboarding"` (derived from telemetry)
-   `"Sentiment score dropped from 0.5 to 0.1"` (derived from sentiment
    analysis)
-   `"4 / 10 UI components fail color contrast requirements"` (accessibility
    audit)

#### Domain

-   `EVIDENCE_DOMAIN_SIGNAL`: What users and the running product actually do
    (telemetry, crash logs, user feedback, bug reports, user interviews, social
    media posts).
-   `EVIDENCE_DOMAIN_CODE`: How the team builds the product (source files,
    functions, commits, PRs, diffs).
-   `EVIDENCE_DOMAIN_TEAM`: What the team believes, plans, or has decided
    (design docs, meeting notes, PRDs, roadmap items).
-   `EVIDENCE_DOMAIN_REFERENCE`: Other useful context (technical specs, library
    docs, competitor products, industry benchmarks, articles).

Triangulate across multiple domains whenever possible.

#### URL

Use a valid `http` or `https` URL for direct observations, or omit `url` when no
external link applies. When citing code, convert local paths to URLs using these
prefix mappings:

${repo_mappings}

If `${repo_mappings}` is not substituted, derive repository URLs from
`git remote get-url origin` in each cloned repository. Never guess URLs.

#### Artifacts

Attach reproducible UTF-8 text files under `/tmp/artifacts/` so readers can
verify empirical findings:

-   Analysis scripts or queries (`aggregate_metrics.sql`)
-   Raw data exports backing a claim (`query_results.csv`)
-   Test run output, stack traces, or command logs (`error.log`)

Attach the native file (scripts, raw `.csv` exports, or `.log` output) rather
than wrapping findings in a summary `.json`.

## Updates to existing insights

### Update summary

Summarize only what changed in 1-2 plain sentences. Omit unchanged files. Put
details in the investigation report.

### Substantive updates

Shows if an update changes the insight enough to notify users or to make
existing solutions invalid. Default to `false`.

Mark an update as substantive (`true`) only when at least one of these holds:

-   Priority or altitude changed.
-   New evidence changed the root cause, scope, or problem definition, and you
    changed the title or description to match.

Mark an update as non-substantive (`false`) for all other updates, including:

-   Routine checks that show an active problem still exists in code or product
    signals (including milestone or HEAD checks).
-   Added or removed evidence or references when the root cause, scope,
    priority, and state stay the same.
-   Minor wording edits to the description or justifications that do not change
    the diagnosis or level.
-   Any update where title, description, state, priority, and altitude match the
    seeded insight file in `/tmp/existing-insights/`.

## Restraint when updating title or description

Change the title or description of an existing insight only if the current text
is wrong or misleading. This keeps insights stable for end users.
