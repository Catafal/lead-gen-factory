# ADR-017: Package as globally-installable `lgf` CLI with `~/.lgf/` config home

## Status
Accepted

## Context

The pipeline was feature-complete but not usable by anyone who cloned the repo:

- **No entry point** — only `python -m src.main` worked; no `lgf` binary.
- **Config tied to CWD** — pydantic-settings read `.env` from the working directory.
  Install the tool globally and the `.env` is not found; every user had to keep a
  `.env` next to every project clone.
- **No guided setup** — first run gave a cryptic Pydantic `ValidationError` for
  missing required fields instead of a clear prompt to configure keys.
- **No reusable ICP library** — users had to remember and retype file paths for
  every run; no way to save a named profile.

The goal was to make `lgf` work exactly like a proper CLI tool (e.g. `gh`, `notion-cli`):
clone once, install globally, configure once, run from anywhere.

## Decision

Introduce a `~/.lgf/` global config home and register `lgf` as a binary entry point.

**Three concrete changes:**

1. **`pyproject.toml`** — add `[project.scripts] lgf = "src.main:app"` and a
   `[build-system]` block so `pip install -e .` and `pipx install .` both produce
   the `lgf` binary.

2. **`src/config.py`** — change `env_file=".env"` to `env_file=[str(_GLOBAL_ENV), ".env"]`.
   pydantic-settings v2 reads the list left-to-right; later files win. Priority chain:
   ```
   ~/.lgf/.env  (global, written by lgf init)
       ↓ overridden by
   .env (CWD)   (developer local override)
       ↓ overridden by
   env vars     (CI/CD, Docker, shell export — always wins)
   ```
   This is the only code change needed to support global install.

3. **`src/commands/`** — new package with three command files:
   - `init.py` — interactive wizard that creates `~/.lgf/`, collects API keys, writes `~/.lgf/.env`
   - `doctor.py` — health check table with live connectivity probes; exit 1 on required failures
   - `profile.py` — `lgf profile add/list/remove` sub-app for managing `~/.lgf/profiles/*.md`

   `src/main.py` becomes a pure assembler — it registers these commands and adds
   `--profile` to `research` (resolves a saved profile into the same `raw_text` path).

## Alternatives Considered

- **Environment variable only, no global file**: User must `export TAVILY_API_KEY=...`
  in their shell profile. Works but is error-prone, invisible, and not portable across
  machines without a manual step. Rejected — `lgf init` is a better UX.

- **XDG-style `~/.config/lgf/`**: Technically more correct on Linux. Rejected for
  simplicity — `~/.lgf/` works on macOS, Linux, and Windows WSL without any
  `platformdirs` dependency. Matches `notion-cli`'s pattern.

- **Single config file, no list `env_file`**: Add a custom loader that reads
  `~/.lgf/.env` if it exists. Rejected — pydantic-settings v2 already supports
  `env_file` as a list; adding a custom loader is unnecessary complexity.

- **Click-based config (`.lgfrc`)**: TOML or YAML config instead of `.env`.
  Rejected — `.env` is already the project's config format. A second format
  (TOML) would create two sources of truth with no benefit.

## Consequences

### Positive
- `pip install -e . && lgf init && lgf research --icp ...` is the full onboarding flow.
- `python -m src.main` continues to work unchanged for developers (typer supports both).
- Zero changes to any agent, pipeline, or schema file — config layering is transparent.
- `lgf doctor` surfaces misconfigured keys before a full pipeline run wastes API quota.
- Named profiles (`lgf profile add spain-hr --icp ...`) eliminate repetitive file paths.
- `SEEN_COMPANIES_PATH` now defaults to `~/.lgf/data/seen_companies.json` — one shared
  dedup history per machine instead of one per project clone.

### Negative
- First-time users must run `lgf init` before `lgf research`. The error message if they
  skip it is still a Pydantic `ValidationError` (required keys missing), though `lgf doctor`
  makes it diagnosable.
- `~/.lgf/.env` is a plaintext file storing API keys. No keychain integration.
  Acceptable for a developer CLI where `.env` files are already the norm.
- `src/commands/` adds three new files to maintain. Each is under 100 lines with a
  single responsibility, so the maintenance burden is minimal.

## Related

- Config source: `src/config.py`
- Command source: `src/commands/init.py`, `src/commands/doctor.py`, `src/commands/profile.py`
- CLI reference: `reference/cli-commands.md`
- Env vars reference: `reference/env-vars.md`
- Installation how-to: `how-to/install-lgf.md`
