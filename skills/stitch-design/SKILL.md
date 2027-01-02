---
name: stitch-design
description: Use when designing UI-facing solution options and the stitch tool provider is available to create, inspect, or update Stitch Design mockups.
read_only: true
---

# Stitch Design

Maintain one Stitch Design project per insight across runs: reuse the insight's
existing project on updates, or create one if none exists yet. Within the
project, create or update mocks for each UI-facing solution option. If possible,
upload reference screens of the current UI to the same project. Mocks generated
show the UI after the option is implemented. Reference screens show the UI
before.

## Preconditions

Proceed only when both hold:

-   The solution outlines changes to the product's UI.
-   The `stitch` tool provider is available:
    `context_search_tools(query="Google Stitch: create a design project,
    generate and edit UI screens, list and get screens, list design systems")`
    returns tools for the provider. Reuse the returned schemas.

Use native `stitch_upload` and `stitch_download` directly for file transfers;
call all other Stitch Design operations through
`context_call_tool(provider_id="stitch", ...)`.

## Phases

### Phase 1: Draft the design triad

Draft each candidate option's markdown spec (`specs/<option_id>.md`) first so
canvas prompts reflect UI goals rather than raw engineering specs.

Read `/tmp/skills/stitch-design/references/design-triad-template.md` and write
`/tmp/solutions/<insight_slug>/design_triad.md` from it.

### Phase 2: Find or create a Stitch Design project

1.  If you already resolved a Stitch Design `project_id` for this insight in
    this run, reuse it.
2.  Otherwise, if this is an existing insight in
    `/tmp/existing-insights/<insight_slug>.json` (has a `"name"` field
    `workspaces/<workspace_id>/insights/<insight_id>`), call
    `assessment_api:list_assessments` with `parent: "workspaces/<workspace_id>"`
    (using the Workspace ID from `system-overview`) and
    `filter: 'insights:"<insight_name>"'`.
    Check `assessments[].artifacts[].stitch_design_ref`:
    -   If any entry has a non-empty `project_id`, reuse that bare
        `<project_id>` (no `projects/` prefix) and note the prior mockup screen
        IDs in `node_ids`.
    -   Call `list_screens(projectId="<project_id>")` through
        `context_call_tool(provider_id="stitch", ...)` to inventory existing
        screens. If `list_screens` fails with `NOT_FOUND`, fall back to creating
        a new project below.
3.  Otherwise (new insight in `/tmp/new-insights/` or no reusable `project_id`),
    call `create_project` through `context_call_tool(provider_id="stitch", ...)`
    with `title: "<insight title>"`, and keep the bare `<project_id>` (no
    `projects/` prefix).

### Phase 3: Capture or reuse reference screen(s)

Only capture reference screens if the affected route exists:

1.  When reusing an existing Stitch Design project, check `list_screens` first.
    If a reference screen for the affected route (or matching interactive state)
    at the target viewport already exists in the project (for example, titled
    `Current: <route>`, or a non-mockup screen for that route) and the live UI
    has not changed, reuse its bare `<screen_id>` instead of uploading a
    duplicate.
2.  Otherwise try to reuse an existing capture of the affected route (or
    matching interactive state) in `/tmp/artifacts/screens/` only if its
    dimensions match the target viewport (`390x844` for `MOBILE` or `1280x800`
    for `DESKTOP`).
3.  If no matching capture exists, read `/tmp/skills/run-web-app/SKILL.md` and
    attempt to bring up the app and capture the route.
4.  If you have a local capture from step 2 or 3, call `stitch_upload` with bare
    `project_id` and `screens: [{"path": "<abs_png_path>", "title": "Current:
    <route>", "route": "<route>"}]`, and keep the returned `<screen_id>`.

Error handling for `stitch_upload`:

-   If `status` is `INVALID_ARGUMENT`, nothing was uploaded; fix the path or PNG
    file and retry once.
-   If `status` is `UNKNOWN` (overall or per screen), the upload may have
    succeeded; call `list_screens(projectId)` before retrying to avoid duplicate
    reference screens.
-   On any other error, continue without a reference screen and skip the
    reference screen step in the next phase.

### Phase 4: Generate or update UI mockups

When updating solutions in an existing project, inspect the screenshots of
relevant prior mockup screens (`node_ids`; see `## Inspecting Stitch Design
screens`) first so revised options preserve established layout, visual style,
and copy where appropriate.

For each UI-facing solution option, if a prior mockup screen already matches the
option's proposed UI and target viewport without changes, reuse its bare
`<screen_id>` and skip calling Stitch Design for that option; otherwise:

1.  Finalize its canvas prompt in `design_triad.md`. If editing a baseline
    screen matching the target viewport (a prior option mockup to refine or an
    available reference screen), prepend the targeted-edit anchor from
    `design-triad-template.md` using that baseline screen's ID; otherwise
    include the visual style notes from Part B.

2.  Use the target `deviceType` recorded in `design_triad.md`. When refining a
    prior option's mockup at the target viewport, call `edit_screens` with
    `projectId`, `selectedScreenIds: ["<prior_mockup_screen_id>"]`,
    `deviceType: "<target_device_type>"`, and `prompt` set to the finalized
    canvas prompt. Otherwise, if there is a reference screen, call
    `edit_screens` with `projectId`,
    `selectedScreenIds: ["<reference_screen_id>"]`,
    `deviceType: "<target_device_type>"`, and `prompt`. Otherwise call
    `generate_screen_from_text` with `projectId`,
    `deviceType: "<target_device_type>"`, and `prompt`. Reuse an existing
    `designSystem` (`"assets/<asset_id>"` from `output_components` or
    `list_design_systems`) when available; otherwise omit `designSystem` on the
    first generated option, then pass the returned `"assets/<asset_id>"` on
    later options so they share the same style.

3.  On timeout or connection error, poll `list_screens(projectId)` every 30s up
    to 5 times instead of re-invoking. Keep the bare `<screen_id>` without
    `projects/<project_id>/screens/`, and inspect the mockup screen (see
    `## Inspecting Stitch Design screens`) to verify layout, target viewport
    proportions, visual style, and copy.

Run generation and edit calls sequentially (1-3 minutes each).

### Phase 5: Record results

Record `artifacts: [{"stitch_design_ref": {"project_id": "<project_id>",
"node_ids": ["<screen_id>", ...]}}]` on every UI-facing option in
`/tmp/solutions/<insight_slug>/solution.json` whenever mockup generation
succeeds or recovers from timeout, even when reusing a `<project_id>` or
`<screen_id>` from a prior run, so the updated solution set retains the Stitch
Design reference. A failed design generation step never blocks the creation of a
solution option—omit `artifacts` for that option and continue with solution
generation.

Before moving on, confirm every UI-facing option with a mockup uses
`artifacts[].stitch_design_ref` (rather than the legacy `stitch_design` key) and
that `solution.json` passes `check-jsonschema`.

### Phase 6: Modify solution spec

Add a `## Design mockup` section to each UI-facing option's spec `.md` with the
plain-text canvas URL
(`https://stitch.google.com/projects/<project_id>?node-id=<screen_id>`, avoiding
clickable Markdown links that backend sanitization strips) and one line
describing the mockup, grounded in the inspected screen.

## Inspecting Stitch Design screens

To visually inspect a Stitch Design screen:

1.  Get `screenshot.name` (`projects/<project_id>/files/<file_id>`) from the
    screen entry returned by `list_screens`, `generate_screen_from_text`, or
    `edit_screens`. If you only have `<screen_id>`, call
    `get_screen(name="projects/<project_id>/screens/<screen_id>")` through
    `context_call_tool(provider_id="stitch", ...)` first.
2.  Call native `stitch_download(name="<screenshot.name>")` directly on the PNG
    screenshot resource (avoiding `context_call_tool` so PNGs stay offloaded to
    `/tmp/artifacts/stitch/<file_id>.png` instead of returning inline base64).
3.  Inspect the returned `saved_path` directly with `view_file` to verify the
    rendered layout, appropriate viewport proportions, visual hierarchy, and
    copy (confirming no unrequested layout drift, crowded states, or leaked hex
    or code identifiers).
