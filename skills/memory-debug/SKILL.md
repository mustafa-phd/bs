---
name: memory-debug
description: >-
  Run diagnostics for the mfs-lite FUSE mount (~/memory, backed by
  ~/.gemini/jetski/memory/mount) and Dumbo reverse tunnel ($MFS_ADDR /
  dumbo.tunnel:80) inside DevBox. Read this skill first when troubleshooting
  memory filesystem or mfs CLI issues.
---

# memory-debug

Diagnose `mfs-lite` (`mfs`) FUSE mount availability and Dumbo gRPC reverse
tunnel connectivity inside a DevBox microVM.

## Diagnostic Steps

1.  **Run built-in diagnostics**:

    ```bash
    mfs status
    mfs-lite debug
    ```

    These commands automatically resolve the active `MemoryConfig` at
    `~/.gemini/jetski/memory/config.txtpb` (mount root
    `~/.gemini/jetski/memory/mount`, linked at `~/memory`) and report:

    -   Configured gRPC tunnel address (`$MFS_ADDR` or `dumbo.tunnel:80`) and
        Dumbo group (`users/me/groups/default` by default).
    -   Whether `~/memory/default` (`~/.gemini/jetski/memory/mount/default`, or
        `/mnt/memory/default` in standalone `MFS_USE_GUEST_FUSE_SETUP=0` mode)
        is actively mounted via FUSE and the running daemon PID.
    -   Whether the Dumbo backend is reachable via `GroupService.GetGroup`.

2.  **Inspect daemon process and logs**:

    ```bash
    pgrep -af mfs
    cat /tmp/mfs_start.log
    ```

    (In standalone `MFS_USE_GUEST_FUSE_SETUP=0` mode, check
    `/var/log/mfs-lite.log`.)

3.  **Restart if the FUSE daemon exited**: If `~/memory/default` is not mounted
    under JPv2 `guest_fuse_mount`, restart the daemon against the session's
    converged config and ensure the `~/memory` symlink points to the mount root:

    ```bash
    nohup setsid mfs-lite daemon start \
      --config="$HOME/.gemini/jetski/memory/config.txtpb" \
      </dev/null >/tmp/mfs_start.log 2>&1 &
    ln -sfn "$HOME/.gemini/jetski/memory/mount" "$HOME/memory"
    ```

    (In standalone `MFS_USE_GUEST_FUSE_SETUP=0` sandboxes without
    `config.txtpb`, run
    `mfs-lite mount --mountpoint /mnt/memory --allow-other --daemon`.)
