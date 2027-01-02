---
name: manage-skills
description: Use when a user asks to inspect, create, or update workspace skills, or when proposing skill updates from user feedback.
read_only: true
---

# Manage skills

Follow the standard Agent Skills specification
(https://agentskills.io/specification).

## 1. Read skills

-   Refer to `system-overview` skill to get a sense of how the whole system
    works.
-   Inspect the workspace skills directory before you create or update a skill.
    Read existing skill files to find matching rules. If a matching skill
    exists, update that skill instead of creating a new skill.
-   If a skill file seems relevant, read the first 5 lines of the file to check
    its frontmatter.

## 2. Create or update skills

When you need to create or update a workspace skill, follow these steps:

1.  Check existing skills: Read existing workspace skills to decide whether to
    create a new skill or update an existing skill. Group related rules into one
    existing skill file or create one consolidated file. Do not create separate
    micro-skills for each rule.
2.  Get approval: Show the proposed YAML frontmatter and markdown text to the
    user. Ask the user for approval before you save the skill. Do not save or
    update the skill until the user confirms. Do not update or save a skill when
    you first discuss a rule. Show the draft markdown to the user first. Ask for
    confirmation before you save the skill.
3.  Handle revisions: When the user requests changes to a draft skill, update
    your draft in conversation. Do not save the skill during draft revisions.
    Save the skill only after the user approves the complete draft.
4.  Save skill: Call `update_skill(name, description, content, goal_ids)` to
    save the skill for future sessions. Get `name` and `description` from the
    YAML frontmatter, pass the markdown body below the frontmatter as `content`,
    and extract the `id` from each item in `metadata.goals` to supply as
    `goal_ids`. If the skill applies to specific workspace priorities, supply
    their IDs in `goal_ids`. If the skill is global across all priorities, pass
    an empty list `[]` to clear any priority associations. If you do not wish to
    modify existing priority associations, omit `goal_ids`.
5.  Multiple skills: When a convention applies to multiple skills, update each
    relevant skill. Show all draft changes to the user together. Save each skill
    only after user approval.

## 3. Skill rules

-   Do not attempt to create or update skills with `read_only: true` in their
    frontmatter. Those are read-only skills.
-   Skills might contain template variables (e.g., `${var_name}`). Do not
    change, evaluate, or remove template variables in any way.
