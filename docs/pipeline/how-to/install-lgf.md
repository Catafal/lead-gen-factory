# How to Install and Configure `lgf`

This guide covers the complete setup from cloning the repo to running your first pipeline.

## Prerequisites

- Python 3.12+
- API keys: Tavily (required), OpenRouter (required). See `reference/env-vars.md` for optional keys.

## Step 1 — Install

**Option A: editable install (for contributors)**

```bash
git clone https://github.com/your-org/lead-gen-factory
cd lead-gen-factory
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

**Option B: global install with pipx (for users who just want the tool)**

```bash
pipx install git+https://github.com/your-org/lead-gen-factory
```

Both options produce the `lgf` binary.

## Step 2 — Initialize

```bash
lgf init
```

The wizard prompts for:
- `TAVILY_API_KEY` (required)
- `OPENROUTER_API_KEY` (required)
- `FIRECRAWL_API_KEY`, `APOLLO_API_KEY`, `HUNTER_API_KEY` (optional — press Enter to skip)

Keys are written to `~/.lgf/.env`. Safe to re-run if you need to update a key.

## Step 3 — Verify

```bash
lgf doctor
```

Expected output — all required rows green, optional rows yellow if not configured:

```
Service          Status  Note
Config file      ✓       ~/.lgf/.env
Tavily API key   ✓       set
OpenRouter key   ✓       set
LLM connection   ✓       google/gemini-2.0-flash-001 responded: 'OK'
Tavily search    ✓       connected (1 result)
Firecrawl        ⚠       not configured (crawl fallback disabled)
Apollo           ⚠       not configured (email enrichment disabled)
Hunter           ⚠       not configured (email enrichment disabled)
Google Sheets    ⚠       not configured (CRM sync disabled)
```

If any required row is red, check the key and re-run `lgf init`.

## Step 4 — Run

```bash
lgf research --icp icp_examples/skillia_spain.md
```

Or with a dry-run first to preview the generated queries without spending API quota:

```bash
lgf research --icp icp_examples/skillia_spain.md --dry-run
```

## Local override

If you want per-project settings (e.g. a different LLM model for one client), create
a `.env` in the project directory. Local `.env` values take precedence over `~/.lgf/.env`.
Environment variables always win over both.

```
# Priority: env vars > .env (CWD) > ~/.lgf/.env
```

## Updating lgf

Run the built-in update command:

```bash
lgf update
```

This delegates to `pipx upgrade lead-gen-factory` under the hood — the recommended path
for users who installed via `pipx`. If pipx is not on your PATH or you installed a
different way, the command prints the correct manual steps for your setup.

**Manual update — pipx (force reinstall from latest git commit):**

```bash
pipx install --force git+https://github.com/Catafal/lead-gen-factory
```

**Manual update — editable install (contributors):**

```bash
cd lead-gen-factory
git pull
pip install -e .
```

After updating, run `lgf doctor` to confirm everything still works.

### Update notifications

At the end of each successful `lgf research` run, lgf checks GitHub for a newer release
at most once every 24 hours. If one is available you will see:

```
Update available: 0.1.0 → 0.2.0. Run lgf update to upgrade.
```

The check is silent — it never blocks the run and never prints anything if GitHub is
unreachable or no newer release exists.

## Updating a key

Re-run `lgf init` and confirm the overwrite prompt. Or edit `~/.lgf/.env` directly —
it is a plain `KEY=VALUE` file.

## Related

- CLI flags: `reference/cli-commands.md`
- All env vars: `reference/env-vars.md`
- First-run tutorial: `tutorials/first-run.md`
- Architecture decision: `adr/ADR-017-lgf-cli-packaging.md`
