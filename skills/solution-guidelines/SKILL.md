---
name: solution-guidelines
description: Use when authoring or reviewing solution sets and markdown specs to follow template, field, and citation rules.
---

# Solution guidelines

All solution JSON files must conform to `solution-protocol`'s
`references/solution.schema.json`. Validate them with:

```bash
check-jsonschema \
  --schemafile /tmp/skills/solution-protocol/references/solution.schema.json \
  /tmp/solutions/<insight_slug>/solution.json
```

## Core requirements

Every solution option must be:

-   Actionable: Directly fix the target insight.
-   Feasible: Fit the current codebase and architecture.
-   Distinct: Use a different technical approach and clear tradeoffs for each
    option.
-   Spec: Link to a complete markdown spec on disk that uses the correct
    template.
-   Evidence: Ground every technical claim in code paths, APIs, and external
    sources inside the markdown spec (`## Evidence Sources`).

## Solution templates

Pick the markdown template for `specs/<option_id>.md` from the altitude of the
insight:

-   Low altitude (`LOW`): Use
    `/tmp/skills/solution-protocol/references/implementation-plan-template.md`.
-   Medium or high altitude (`MEDIUM` or `HIGH`): Use
    `/tmp/skills/solution-protocol/references/spec-template.md`.

## Style and tone

Write specs and prose fields (summaries and justifications) in ASD-STE100
Simplified Technical English:

-   Technical names: Copy code identifiers, paths, URLs, and metrics exactly.
    Word limits do not count them.
-   Noun clusters: Use 3 nouns or fewer in a row. Split longer clusters with of,
    for, or a verb.
-   Active voice: Name the component first, then the verb and its result. Write
    implementation steps as commands (for example, add a null check to
    `parseConfig`).
-   Sentences: Write one idea per sentence in a simple tense. Use 20 words or
    fewer in steps and 25 words or fewer elsewhere.
-   Titles and paragraphs: Use 8 words or fewer in a heading. Use 6 sentences or
    fewer in a paragraph.
-   Punctuation: Use no semicolons or em-dashes. Start a new sentence, or join
    clauses with because, but, or and.

## Content guidelines

### Overall summary

1-2 sentences summarizing the options evaluated, the recommended approach, and
the main tradeoffs.

### Option count justification

Short reason why the number of options fits the problem:

-   Single option: For local issues (`LOW` altitude) or when only one standard
    fix is correct.
-   Multiple options: For design-level or strategic issues (`MEDIUM` or `HIGH`
    altitude) with real architectural tradeoffs.

### Options

#### Title

-   80 characters or fewer, including spaces (put details in the summary and the
    spec file).
-   Sentence case (capitalize only the first word, proper nouns, and acronyms).
-   No periods or markdown formatting.

#### Recommended rank

Unique 1-based rank (`1` is the top recommendation, no ties).

#### Summary

1-2 plain-text sentences that tell what the option builds, changes, or removes.
Put code references and evidence in the markdown spec, not markdown links or
citation tags (`[source1]`, `[ref:1]`).

#### Specification document

Write a complete markdown spec on disk before finishing, including a plain-text
`## Evidence Sources` section.

#### Evaluation axes

Rate every option across `value`, `scope`, and `risk`, with a 1-sentence
justification for each:

##### Value

User impact, independent of effort:

-   `LOW`: Minor convenience or niche improvement.
-   `MEDIUM`: Meaningful help for specific workflows or user groups.
-   `HIGH`: Solves the main pain point or removes core friction.
-   `CRITICAL`: Essential for core user journeys.
-   Justification: 1 sentence stating who benefits and how, without made-up
    metrics.

##### Scope

Implementation effort and footprint:

-   `SMALL`: Hours to days, single-component change with minimal unknowns.
-   `MEDIUM`: 1-2 weeks, multi-component change, new endpoints or logic,
    standard rollback.
-   `LARGE`: 2+ weeks or cross-cutting multi-system change, new subsystems,
    state, or schema migrations.
-   Justification: 1 sentence that names the components that change and the
    hardest technical part.

##### Risk

Technical uncertainty and failure modes:

-   `LOW`: Uses established patterns and existing APIs with minimal uncertainty.
-   `MEDIUM`: Manageable technical uncertainty or constraints.
-   `HIGH`: Unproven architecture, major unknowns, or hard-to-reverse changes.
-   Justification: 1 sentence stating the technical unknowns, dependencies, or
    failure modes.

## Carry the insight's evidence into the solution

Readers and coding agents need the external evidence from the insight (Sentry
issues, user feedback, tickets, docs):

-   Before you write a spec, list every external source and artifact finding in
    the insight, its references, and
    `/tmp/insight-evidence/<insight_slug>.json`.
-   When the solution uses one of those sources, cite it inline in the spec next
    to its claim and include it in `## Evidence Sources`.
-   Include only the sources that the solution uses.

## Inline citations in specification documents

In `specs/<option_id>.md`, cite code and external evidence inline. Do not use
bracketed keys like `[source1]`.

Use the workspace codebase mapping below to map sandbox paths to repository
paths:

${repo_mappings}

If `${repo_mappings}` is not substituted, strip the `/tmp/repos/<repo_name>/`
prefix to get repository-relative paths.

-   Format every code path and line reference as backticked inline code (for
    example, `` `src/auth.py:L42` `` or `` `src/auth.py:L42-L58` ``).
-   Avoid raw HTML, images, or clickable Markdown URLs in `specs/<option_id>.md`
    because backend markdown sanitization strips links and HTML; write
    plain-text source labels and backticked paths instead.
