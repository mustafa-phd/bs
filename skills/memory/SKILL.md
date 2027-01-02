---
name: memory
description: >-
  Read, write, organize, and semantically search persistent markdown memories in
  the DevBox memory filesystem (~/memory/default) using standard file tools and
  the mfs-lite (mfs) CLI.
---

# memory

Maintain and recall persistent markdown memories across agent sessions using the
FUSE memory filesystem mounted at `~/memory` (default group at
`~/memory/default`, backed by `~/.gemini/jetski/memory/mount`) and the
`mfs-lite` (`mfs`) CLI. In standalone sandboxes configured with
`MFS_USE_GUEST_FUSE_SETUP=0`, the mountpoint is `/mnt/memory/default`.

## Memory Filesystem Layout (`~/memory/default`)

Memories are markdown files stored under `~/memory/default`. Both standard agent
file tools (`view_file`, `write_to_file`, `replace_file_content`, `list_dir`)
and shell commands (`ls`, `cat`, `grep`, `mkdir`, `rm`, `mv`) operate directly
on `~/memory/default` (using the expanded `$HOME/memory/default` path when a
tool requires an absolute path).

Memories are **not** conversation artifacts — never pass `ArtifactMetadata` when
calling `write_to_file` on paths under `~/memory`.

Recommended directory structure under `~/memory/default`:

-   `~/memory/default/preferences.md`: User workflow rules, communication
    preferences, and global mandates (`visibility: PINNED` in frontmatter).
-   `~/memory/default/user.md`: Stable profile of the user (name, role, team,
    primary languages, core projects).
-   `~/memory/default/topics/<domain>.md`: Domain rules, coding conventions,
    testing strategies, and non-obvious gotchas (e.g. `topics/testing.md`,
    `topics/code-style.md`).
-   `~/memory/default/projects/<name>.md`: Active project context, architecture
    decisions, build targets, and status.

## Memory File Format & YAML Frontmatter

Every memory file must begin with a YAML frontmatter block containing a concise
one-sentence `description`:

```markdown
---
description: Guidelines and conventions for running DevBox integration tests
visibility: PINNED
---
# DevBox Testing Conventions

- Always run unit tests before uploading changes #direct
- Use `mfs ping` to verify the Dumbo reverse tunnel (`$MFS_ADDR` / `dumbo.tunnel:80`)
```

### Direct vs. Indirect Provenance

-   Tag facts, preferences, or rules explicitly stated by the user with
    `#direct`.
-   Leave observations discovered by reading code, logs, or test output
    unlabeled.

## Semantic Recall & CLI (`mfs` / `mfs-lite`)

The `mfs-lite` binary (also aliased on `PATH` as `mfs`) connects to Dumbo
(`learning.gemini.memory.MemoryService` & `GroupService`) over `$MFS_ADDR`
(defaulting to `dumbo.tunnel:80`):

```bash
# Semantic search across memories by natural language query (single or multiple groups, max 20):
mfs search "DevBox integration test conventions"
mfs search "team runbook" --groups "users/me/groups/default,users/groupagent-needlework/groups/shared"

# Find memories semantically similar to an existing memory file (useful for deduplication):
mfs similar "$HOME/memory/default/topics/testing.md"

# Check mount status, Dumbo connectivity, and mounted group status:
mfs status
mfs ping

# Inspect, create, or delete a memory group:
mfs group get [group] [--json]
mfs group create [group] --description "Project memory group" [--readers "mdbgroup/my-team"] [--writers "gaiauser/12345"]
mfs group delete <group>

# Share a memory group with MDB groups or GAIA users (update_mode: replace | add | remove):
mfs group update-readers [group] "mdbgroup/my-team, gaiauser/12345" --update_mode=add
mfs group update-writers [group] "mdbgroup/my-team-leads" --update_mode=replace
```

### Shared & Team-Owned Memory Groups

-   **Sharing principals**: `readers` and `writers` accept
    `mdbgroup/<group_name>` and `gaiauser/<gaia_id>`.
-   **Team-owned ("ownerless") groups**: Use
    `users/groupagent-<team>/groups/<group_id>` so any admin of the Borg role
    `groupagent-<team>` (via `owner_only_for_agent`) has owner permissions
    without tying the group to a single individual's GAIA account.
-   **Multi-group search limit**: Dumbo supports up to **20** parent groups per
    `mfs search --groups` call.
