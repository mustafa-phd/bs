---
name: investigation-report-guidelines
description: Use when authoring or reviewing an investigation report in /tmp/investigation-reports/.
read_only: true
---

# Investigation report guidelines

An investigation report tells the product team how we reached an insight or
update. It lists the code and context we checked, our decisions, and the open
questions.

## Format

Each report has two sections: `## Summary` and `## Timeline`.

### Summary

1-2 sentences in plain cause-and-effect terms covering:

1.  Subject: Problem space, scope, and key context (for update runs, state what
    changed since the last run).
2.  Evidence and impact: Specific findings and blast radius.

### Timeline

A numbered chronological list of steps (typically 3-7 steps). Each step covers
one distinct investigative action or pivot. Use this layout for each step,
without literal Title or Description labels:

1.  On the numbered line: the step title in bold, a short label for the step.
2.  Indented under the title: a short paragraph of 6 sentences or fewer. Name
    the mechanism we checked, the result, and the reason for the step.
3.  Below that, indented: the label `**Evidence:**`, then a bulleted list of the
    sources for that step. Include only the categories that the step used, to
    match the insight's evidence:
    -   Skills: Domain or workspace skills read or applied.
    -   Context: Product docs (`product.md`), search queries, uploaded files, or
        context tool queries.
    -   Code: Exact repository-relative file paths with line ranges
        (`repo/src/file.go:L10-L25`), package/version strings, and findings from
        source code.

Format template with a single-step example:

```markdown
## Summary

[1-2 sentences. Name the problem space, scope, and key context. For update
runs, say what changed since the last run. Then give the findings and blast
radius.]

## Timeline

1. **Audit of payment errors in checkout modules**
   We audited all 4 modules in `checkout-service`, which serves web and mobile
   clients. `payment_handler.go` catches gateway errors, logs them at WARN
   level, and returns `nil`. `cart_handler.go`, `tax_handler.go`, and
   `refund_handler.go` return wrapped errors. We also tested if
   `order_service.go` checks gateway transaction IDs. It does not, because
   `createOrder` checks only `err != nil`.

   **Evidence:**
   - **Skills**: `checkout-retry-guidelines` (errors must propagate across payment
     boundaries)
   - **Context**: `product.md` (checkout reliability target: 99.95% accuracy)
   - **Code**:
     - `checkout-service/src/checkout/payment_handler.go:L142-L198`, `processPayment` catches gateway errors and returns `nil`
     - `checkout-service/src/checkout/refund_handler.go:L45-L60`, verified clean boundary: returns wrapped `fmt.Errorf` on gateway failure

2. **[Next investigative pivot, dead end ruled out, or further exploration]**
   ...
N. **[Final decision or fix. Use as many steps as the investigation took,
   usually 2 to 7.]**
```

## Writing rules

-   Write in real time: Add each step as you investigate, not from memory at the
    end.
-   Cite exact paths and metrics: Use repository-relative paths
    (`repo/path/to/file.ext:L10-L25`) and exact package/version strings. Copy
    numbers from docs or benchmarks exactly (for example, LCP is 2.4s in
    Lighthouse chunk 1/2). Fill every placeholder.
-   Log sources per step: Under Evidence, list each skill, context doc, code
    path, or telemetry gap that the step used.

## Voice and style

-   Write for engineers, PMs, and leads. Use "this investigation" or "we" as the
    subject (for example, "We checked the schematics against the AST parser
    limits.").
-   Follow ASD-STE100 Simplified Technical English:
    -   Technical names: Copy code identifiers, paths, URLs, and metrics
        exactly. Word limits do not count them.
    -   Noun clusters: Use 3 nouns or fewer in a row. Split longer clusters with
        of, for, or a verb.
    -   Active voice: Name the actor first, then the verb and its result (for
        example, we traced the timeout to `fetchUser`).
    -   Sentences: Write one idea per sentence in a simple tense. Use 25 words
        or fewer. Timeline steps report findings, so the descriptive limit
        applies.
    -   Titles and paragraphs: Use 8 words or fewer in a step title. Use 6
        sentences or fewer in a paragraph.
    -   Punctuation: Use no semicolons or em-dashes. Start a new sentence, or
        join clauses with because, but, or and.

## What to include vs. exclude

Include:

-   Code references (repository-relative paths, line ranges, identifiers)
-   Explored context (docs, user feedback, logs, APIs, search queries)
-   Research tools and skills used
-   Priority and altitude reasoning, assumptions, dead ends, and conclusions

Exclude internal mechanics:

-   Do not mention orchestrators, subagents, delegation, or agent IDs.
-   Do not mention steps of the system protocol (such as "registered insight",
    "wrote to `/tmp/new-insights/`", or "ran the schema check").
-   Do not cite internal sandbox paths (`/tmp/existing-insights/`,
    `/tmp/leads/`, `/tmp/investigation-reports/`, `/tmp/product.md`,
    `/tmp/workspace/`). Use repository-relative paths instead.
