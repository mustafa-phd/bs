# Runbook: Purging Historical 4K/8K Plates, HDRIs & Deleted `pr-assets/` from Git History

> **Maintenance Window & Approval Required**: Do **NOT** execute this runbook automatically from a coding task. Rewriting Git history changes commit SHAs across all branches and requires explicit user approval, a coordinated maintenance window with no active PRs in flight, and a subsequent force-push to `origin`.

## Background & Objective

At HEAD `8cf208f9`, the `mustafa-phd/bs` packfile reached **3.12 GiB** (`3,182.6+ MiB`) across `38,463+` objects:
- `assets/plates/` accounts for **2,533.9 MiB (79.6%)** across 208 blobs (74 currently tracked plates plus 134 replaced historical plates; ~0.07% zlib compression).
- `assets/hdri/` contains **4 tracked Radiance `.hdr` files** (~23 MiB total, 3 of which exceed the 5 MiB `git_blob_guard` cap at 5.8–7.0 MiB).
- Deleted `pr-assets/` accounts for **203.0 MiB (6.4%)**.

With `.gitignore` excluding `assets/plates/*.png` and `assets/hdri/*.hdr`, `bs_media materialize-plates` / `make sync-plates` hydrating both plates (with dual-hash `sha256` / RGB24 `pixel_sha256` verification and optional `--mirror-url` / `BS_PLATE_MIRROR_URL`) and HDRIs (`admit_hdri_bytes` + exact raw SHA-256) externally from `videos/*/media_manifest.json`, and the 5 MiB tracked-blob guard active in `.githooks/pre-push` and `bs_standards_qc check-git-blobs`, this one-time cleanup reclaims ~2.75 GiB of dead Git history so `size-pack` drops below **500 MiB**.

## Preserved Directories (NEVER Purged)

The filter command strictly targets **only** `assets/plates/`, `assets/hdri/`, and deleted `pr-assets/`. All curated and read-only asset directories remain completely untouched in Git history:
- `assets/brand/`
- `assets/icons/`
- `assets/fonts/`
- `assets/emblems/`
- `assets/products/`
- `assets/people/`
- `assets/models/`
- `assets/image-source-domains.json`

## Prerequisites

1. Confirm all active PRs are merged or paused, and notify collaborators of the maintenance window.
2. Ensure `git-filter-repo` is installed locally (not pre-installed in the default DevBox sandbox):
   ```bash
   pipx install git-filter-repo
   # or: brew install git-filter-repo / apt-get install git-filter-repo
   git filter-repo --version
   ```

## Step 1: Create a Verified Off-Repo Mirror Backup

Capture a full bare mirror backup and record the pre-cleanup baseline packfile stats:

```bash
BACKUP_DIR="$HOME/backups/bs-mirror-$(date -u +%Y%m%dT%H%M%SZ).git"
mkdir -p "$(dirname "$BACKUP_DIR")"
git clone --mirror git@github.com:mustafa-phd/bs.git "$BACKUP_DIR"

# Record baseline packfile size (expected ~3.11 GiB)
git --git-dir="$BACKUP_DIR" count-objects -vH
```

## Step 2: Run `git-filter-repo` on a Fresh Working Clone

Always run `git-filter-repo` on a fresh clone (never on your only working copy):

```bash
WORK_DIR="$(mktemp -d -t bs-history-cleanup.XXXXXX)"
git clone --no-local "$BACKUP_DIR" "$WORK_DIR/bs"
cd "$WORK_DIR/bs"

# Purge all historical blobs under assets/plates/, assets/hdri/, and deleted pr-assets/
git filter-repo \
  --invert-paths \
  --path assets/plates/ \
  --path assets/hdri/ \
  --path pr-assets/
```

## Step 3: Prune Unreachable Objects & Verify Targets

Expire reflogs, run aggressive garbage collection, and verify packfile size and preserved directories:

```bash
git reflog expire --expire=now --all
git gc --prune=now --aggressive

# Target: size-pack < 500 MiB (down from 3.11 GiB)
git count-objects -vH

# Verify assets/plates/, assets/hdri/, and pr-assets/ have zero tracked files
test -z "$(git ls-files assets/plates assets/hdri pr-assets)"

# Verify read-only brand and icon assets are intact
git ls-files assets/brand/ | wc -l
git ls-files assets/icons/ | wc -l
test -f assets/brand/logo_final.svg
test -f assets/image-source-domains.json
```

### Verification Targets

| Metric | Pre-Cleanup Baseline (`8cf208f9`) | Post-Cleanup Target |
| :--- | :--- | :--- |
| `size-pack` (`git count-objects -vH`) | `3.12 GiB` | `< 500 MiB` |
| Tracked files under `assets/plates/` | `74` (208 historical blobs) | `0` |
| Tracked files under `assets/hdri/` | `4` (3 exceeding 5 MiB cap) | `0` |
| Tracked files under `pr-assets/` | `0` (203.0 MiB dead blobs) | `0` |
| `assets/brand/` & `assets/icons/` | Intact | 100% intact (unchanged) |

## Step 4: Coordinated Force-Push to `origin`

Re-add the `origin` remote (removed automatically by `git filter-repo` as a safety measure) and push only after Step 3 verification succeeds:

```bash
git remote add origin git@github.com:mustafa-phd/bs.git

# Temporarily disable branch protection on `main` if required, then push:
git push --force --all origin
git push --force --tags origin
```

Re-enable branch protection on `main` immediately afterward.

## Step 5: Post-Cleanup Re-Clone & Plate Materialization Check

Every developer and agent workspace must re-clone (do not `git pull` / merge old history back into rewritten `main`):

```bash
git clone git@github.com:mustafa-phd/bs.git bs-clean
cd bs-clean
git count-objects -vH          # Confirm < 500 MiB
make install-hooks             # Activate .githooks/pre-push 5 MiB guard
make sync-plates               # Materialize assets/plates/*.png and assets/hdri/*.hdr from videos/*/media_manifest.json
make standards                 # Confirm standards + check-git-blobs pass
```

If an offline mirror of pre-normalized plates and HDRIs is available, pass `PLATE_CACHE_DIR=/path/to/plate-cache make sync-plates` (or set `BS_PLATE_CACHE_DIR`). For an allowlisted HTTPS mirror, pass `BS_PLATE_MIRROR_URL=https://<allowlisted-host>/path make sync-plates`.
