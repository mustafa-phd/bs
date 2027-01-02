---
name: run-web-app
description: Use when starting or reusing a web app dev server in the sandbox (installing dependencies if needed), or when capturing and verifying a PNG screenshot of a route at a requested viewport size.
read_only: true
---

# Run web app

Returns the running server (`http://localhost:<port>`) and, if a capture was
requested, `png_path` (a verified screenshot), or `unavailable: <reason>`. Never
block your main task on this skill: at most one server retry and one capture
retry.

## Rules

-   Never create or edit files in `/tmp/repos/<repo_name>/` (no `.env*` files,
    no source, router, auth, or config edits) to get past build errors, logins,
    ports, or missing env vars. Pass env vars via `--env` or
    `--env-file /tmp/run_web_app/<slug>.env` instead. The only exception is the
    gitignored dependency directories that installing creates (`node_modules/`,
    `.venv/`).
-   Never serve fabricated pages or start servers outside `start_server.sh` (for
    example, `python3 -m http.server` in `/tmp`). `start_server.sh` only starts
    and registers servers for app directories under `/tmp/repos/`.
-   Non-login shells miss nvm (Node 22, pnpm, yarn), pyenv, and pipx (uv,
    poetry). The scripts load `~/.profile` themselves; prefix your own commands
    with `[ -f ~/.profile ] && . ~/.profile`.
-   Other subagents share this sandbox. Never run `pkill node`, `pkill python`,
    or kill a process you did not record in `/tmp/run_web_app/servers.json`.
    Leave the server running for them when you are done.
-   Keep all logs, env files, storage states, screenshots, and local databases
    under `/tmp`.
-   Run the scripts in `scripts/` as shown below. Do not copy their contents
    into your own commands.
-   Inspect captured `.png` files directly with `view_file`.

## Bring up the server

### Phase 1: Check for a running or cached status

Check `/tmp/run_web_app/servers.json` first so you reuse a sibling subagent's
live server or skip an app that already failed bring-up:

```bash
bash /tmp/skills/run-web-app/scripts/find_server.sh <app_dir>
```

-   `RUNNING port=<port> ...`: the server is up (if `storage=<path>` is printed,
    `capture.py` loads that authenticated session automatically). Return its
    URL, or go to Capture a screen if a capture was requested.
-   `UNAVAILABLE reason=<reason>` (exit 2): another subagent already determined
    this app cannot run here. Do not retry install or start; immediately return
    `unavailable: <reason>`.
-   `NONE` (exit 1): continue to Phase 2.
-   `AMBIGUOUS ports=[...]` (exit 3): `<app_dir>` is a monorepo root with
    several live apps below it. Rerun with the specific app directory.

### Phase 2: Check for a web UI

Look for a web framework in `<app_dir>`. For backend-only APIs, CLIs, libraries,
and native mobile apps, record the status so sibling subagents skip it and
return `unavailable: no web UI`:

```bash
bash /tmp/skills/run-web-app/scripts/find_server.sh \
  --mark-unavailable <app_dir> "no web UI"
```

### Phase 3: Install dependencies

1.  Find `<project_root>`. For monorepos (`pnpm-workspace.yaml`, `turbo.json`,
    `nx.json`, or `workspaces` in the root `package.json`), it is the workspace
    root; otherwise it is the directory holding the lockfile.
2.  Use the package manager that matches the lockfile. Fetch dependencies only;
    do not build. For npm, use `npm ci --no-audit --no-fund` (`npm install` if
    there is no lockfile). For Python without uv or Poetry, create a `.venv` and
    install with `.venv/bin/pip`, never the global `pip` (chain the two with
    `bash -c "..."`).
3.  Install once, safely alongside other subagents:

    ```bash
    bash /tmp/skills/run-web-app/scripts/install_deps.sh <project_root> \
      -- <install command>
    ```

    It prints `SKIPPED` (already installed), `INSTALLED`, or `FAILED` with the
    last 40 log lines. It serializes installs on a lock, caps each at 300 s and
    2.5 GB of Node heap, automatically retries `npm ci`/`npm install` with
    `--no-package-lock` if a committed `package-lock.json` contains unreachable
    proxy URLs (for example, `ECONNREFUSED`), and runs `npx prisma generate` if
    `prisma/schema.prisma` exists. If you are bringing up several apps at once,
    add `--lock-per-app` before `<project_root>` so their installs do not wait
    on each other.

4.  On `FAILED`, inspect the log (including any npm debug log path printed) to
    fix the cause and retry once (for example, `npm install` instead of `npm ci`
    for an out-of-date lockfile). If it fails again, call
    `find_server.sh --mark-unavailable <app_dir> "<cause>"` and return
    `unavailable: <one-line cause>`.

### Phase 4: Start the server

1.  If the frontend proxies `/api` (`vite.config.*`, `next.config.*`, or
    `package.json`) to a separate backend server in the repo, start that backend
    first on its expected port (never 8080) with `--role backend`. A backend
    counts as ready once `/` returns any HTTP response (APIs often 401 or 404 on
    `/`):

    ```bash
    bash /tmp/skills/run-web-app/scripts/start_server.sh --role backend \
      <app_dir> <api_port> [--env-file /tmp/run_web_app/<slug>.env] \
      -- <backend command>
    ```

2.  Choose the frontend `dev` (else `start`) script. Never use port `8080`. Use
    the app's default port if it is free (`ss -tln`), otherwise a free port in
    3100-3999. Pass the port and `0.0.0.0` host as flags or env vars:

    ```bash
    bash /tmp/skills/run-web-app/scripts/start_server.sh <app_dir> <port> \
      [--env "KEY=VALUE"] [--env-file /tmp/run_web_app/<slug>.env] \
      -- <dev command with port/host flags>
    ```

    It prints `READY port=<port> ...` and records the server in
    `/tmp/run_web_app/servers.json`, or prints `EXITED` or `TIMEOUT` with the
    last 40 log lines.

For static sites, build first, then serve only a directory inside
`/tmp/repos/<repo_name>/` that contains `index.html` (`dist/`, `build/`,
`out/`). Never serve a repo root or `/tmp`.

### Phase 5: Recover from a failed start

On `EXITED` or `TIMEOUT`, fix the cause from the log and run Phase 4 again once:

-   Env var errors (the app's env validation fails): write placeholder values
    for the keys named in the error or in `.env.example` to
    `/tmp/run_web_app/<slug>.env` and pass `--env-file` (never write a `.env`
    file in `/tmp/repos/<repo_name>/`). Point `DATABASE_URL` at
    `file:/tmp/run_web_app/<slug>.db` (for Prisma, run
    `npx prisma db push --skip-generate` with that `DATABASE_URL` first).
-   Wrong working directory in a monorepo, port-flag syntax, or a missing
    generated client (run `npx prisma generate` in `<project_root>`).
-   `TIMEOUT` but the log says ready, or a frontend `TIMEOUT` while `/` returns
    HTTP 404: bind to `0.0.0.0` and verify the app serves `/` (not a subpath
    base URL).

If the retry fails (or the app requires external databases or real third-party
keys to boot), call `find_server.sh --mark-unavailable <app_dir> "<cause>"` and
return `unavailable: <one-line cause>`.

## Capture a screen

Requires a running server from Bring up the server.

### Phase 1: Pick the route and handle local auth if needed

Pick the route from the router or config. Do not guess.

If the target route is behind local authentication and `find_server.sh` did not
already report `storage=...`:

1.  Check seed scripts, README, `.env.example`, or auth handlers for local
    dev/demo credentials (or seed a local user into `/tmp/run_web_app/<slug>.db`
    if the app uses local SQLite).
2.  If local credentials exist, sign in once and persist the session for all
    subagents. End the actions with a `wait_for` on an element that only appears
    after login, and keep the storage file under `/tmp/run_web_app/` (other
    paths are rejected):

    ```bash
    timeout 90 /opt/jules/playwright/bin/python \
      /tmp/skills/run-web-app/scripts/capture.py \
      --port <port> \
      --route /login \
      --actions '[{"fill": ["input[type=\"email\"]", "<user>"]}, {"fill": ["input[type=\"password\"]", "<pass>"]}, {"click": "button[type=\"submit\"]"}, {"wait_for": "<post-login selector>"}]' \
      --save-storage-state /tmp/run_web_app/<slug>.storage.json \
      --out /tmp/artifacts/screens/<slug>-auth-check.png
    bash /tmp/skills/run-web-app/scripts/find_server.sh \
      --set-storage <app_dir> /tmp/run_web_app/<slug>.storage.json
    ```

    The capture fails, and nothing is saved, if a password field is still on the
    page afterwards.

3.  If the app requires external OAuth/SSO with no local credentials, return
    `unavailable: auth required`.

### Phase 2: Capture the route

Capture the route at the caller's requested viewport `<W>x<H>` (`1280x800` for
desktop, `390x844` for mobile). Add `--full` only if the caller asked for a
full-page capture; do not pass device presets or scale overrides.

```bash
timeout 90 /opt/jules/playwright/bin/python \
  /tmp/skills/run-web-app/scripts/capture.py \
  --port <port> \
  --route "<route>" \
  --out /tmp/artifacts/screens/<caller-slug>-<route-slug>.png \
  --viewport <W>x<H>
```

`capture.py` auto-loads any `storage_state` registered in `servers.json` for
`<port>` or the current directory's app. Add `--expect-login` only when
intentionally capturing a login or signup screen; it skips the registered
session so the page is not redirected into the app.

When the target UI lives inside a modal, drawer, tab, filter state, or wizard
without its own route, pass `--actions '<json>'` (up to 12 steps: `click`,
`fill`, `select`, `hover`, `press`, `wait_for`, `wait_ms`) or repeatable
`--click "<selector>"` flags plus `--wait-sel "<selector>"`, using a
state-specific filename so interactive captures do not overwrite base captures:

```bash
timeout 90 /opt/jules/playwright/bin/python \
  /tmp/skills/run-web-app/scripts/capture.py \
  --port <port> \
  --route "<route>" \
  --actions '[{"click": "button:has-text(\"Add Skill\")"}, {"fill": ["input[name=\"title\"]", "Search"]}]' \
  --wait-sel '[role="dialog"]' \
  --out /tmp/artifacts/screens/<caller-slug>-<route-slug>-<state-slug>.png \
  --viewport <W>x<H>
```

It prints the rendered DOM state plus `uncaught_errors`, `console_errors`, and
`failed_requests` (`xhr`/`fetch` >= 400 or connection failures) as JSON and
exits non-zero with `FAILED: <check>` if a check fails. The PNG is written to
`--out` (and `png_path` is set) only when every check passes, so never reuse a
file from a failed capture. On `wrong size`, recapture once with the same
command; if it fails again, return `unavailable: wrong size`.

### Phase 3: Verify the rendered page

1.  Check the JSON from Phase 2 first: confirm `url` matches the intended route,
    non-empty text, populated root mount, no `loading_shell`, error overlay, or
    directory listing, and check `failed_requests` / `uncaught_errors` to spot
    broken `/api` calls or uncaught JS crashes that left an empty shell.

    -   `loading shell` or `empty DOM`: recapture once with
        `--wait-sel "<main content selector>" --wait-ms 1000`.
    -   `interaction failed` or `wait-sel failed`: check `text_sample` and `url`
        in the JSON, fix the selector or `--actions` sequence from the component
        source, and recapture once.
    -   `failed_requests` with connection refused to a local API port: if you
        still have a server retry left, start the companion backend
        (`--role backend`), then recapture once.
    -   Error overlay, HTTP 4xx/5xx, `login wall or auth redirect` without local
        credentials, or directory listing: do not recapture unless the cause is
        environmental and you still have your server retry. Otherwise return
        `unavailable: <one-line cause>`.

2.  Visually inspect `png_path` with `view_file` once the JSON check passes:
    confirm the intended screen or opened UI state rendered legibly with no
    spinner/skeleton placeholders, client-side 404 view, unintended blocking
    modal, or broken styling. If you have capture retries left, fix, recapture,
    and re-verify; otherwise return `unavailable: <one-line cause>`.

### Phase 4: Return the capture

Return the server URL, `png_path`, its size, the URL, and the route.
