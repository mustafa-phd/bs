---
name: priority-metrics
description: Use when defining, reevaluating, or recording measurements for the product priority's metrics.
---

# Priority metrics

Priority metrics are numbers that track progress on the product priority over
time. Each measurement of a metric is a point.

The API calls the product priority a goal, so the tools are `goal_api:*` and the
product priority's resource name is `workspaces/{workspace ID}/goals/{goal ID}`.

## Defining metrics

If the product priority has no metrics, come up with metrics that show progress
on the product priority and that you can actually measure with the available
product context sources:

-   Aim for one to three. If nothing meaningful can be measured, it's fine to
    have no metrics.
-   Don't use insight counts as metrics. They depend on the active insight cap,
    and users already see the insights.
-   Choose the most direct measure you can find. Data from real usage (such as a
    monitoring integration) usually beats measuring the product yourself (such
    as a lab benchmark or audit tool), which beats counting patterns in code.
    Sanity-check the data before trusting it.
-   Write each `method` clearly enough that a future run, with no memory of this
    one, would measure it the same way. Describe how to measure, not this run's
    results.
-   Follow any guidance on metrics in the product priority, skills, or product
    context. It takes precedence over these defaults.

## Maintaining metrics

Check that existing metrics still follow the guidance above, are still relevant
to the product priority, and are still measurable. Update, add, or remove
metrics as needed, while keeping in mind that changing how a metric is measured
makes its history harder to compare.

## Recording measurements

Measure each metric as its method describes, then record the value as a point.
If the method is too vague to repeat reliably, sharpen it first. If you can't
measure a metric this run, record a point without a value and explain why in its
note, instead of reusing an old value from past points or memory.
