# init.py — `lgf init` command: guided first-time setup wizard.
#
# Writes API keys and settings to ~/.lgf/.env so the pipeline can be run
# from any directory without a local .env file.
#
# Design:
#   - Idempotent: safe to re-run. Warns before overwriting existing config.
#   - Required keys gate the wizard: exit 1 if Tavily or OpenRouter are left blank.
#   - Optional keys are silently skipped when left blank — no empty lines written.
#   - Uses standard KEY=VALUE format compatible with python-dotenv.

import logging
from pathlib import Path

import typer
from rich.console import Console

# ~/.lgf/ layout (mirrored from config.py to avoid importing Settings here —
# importing Settings at command-load time would force .env resolution before init runs)
_LGF_HOME = Path.home() / ".lgf"
_GLOBAL_ENV = _LGF_HOME / ".env"
_PROFILES_DIR = _LGF_HOME / "profiles"
_DATA_DIR = _LGF_HOME / "data"

logger = logging.getLogger(__name__)
console = Console(stderr=True)


def init() -> None:
    """Guided first-time setup: collect API keys and write ~/.lgf/.env."""

    console.print("\n[bold green]Lead Gen Factory — First-time Setup[/bold green]")
    console.print("This wizard creates [bold]~/.lgf/.env[/bold] with your API keys.\n")

    # ── Overwrite guard ────────────────────────────────────────────────────────
    if _GLOBAL_ENV.exists():
        console.print(f"[yellow]Config already exists at {_GLOBAL_ENV}[/yellow]")
        if not typer.confirm("Overwrite?", default=False):
            console.print("Aborted — existing config unchanged.")
            raise typer.Exit(0)
        console.print("")

    # ── Collect required keys ─────────────────────────────────────────────────
    # Both keys are needed for the pipeline to start at all.
    console.print("[bold]Required API keys[/bold]")
    tavily_key = typer.prompt("TAVILY_API_KEY").strip()
    openrouter_key = typer.prompt("OPENROUTER_API_KEY").strip()

    if not tavily_key or not openrouter_key:
        console.print("[red]Both TAVILY_API_KEY and OPENROUTER_API_KEY are required.[/red]")
        raise typer.Exit(1)

    # ── Collect optional keys (blank = skip) ──────────────────────────────────
    console.print("\n[bold]Optional keys[/bold] (press Enter to skip)")
    firecrawl_key = typer.prompt("FIRECRAWL_API_KEY", default="").strip()
    apollo_key = typer.prompt("APOLLO_API_KEY", default="").strip()
    hunter_key = typer.prompt("HUNTER_API_KEY", default="").strip()
    apollo_version = typer.prompt("APOLLO_ENRICHER_VERSION", default="v1").strip()

    # ── Google Sheets CRM sync (blank sheet ID = skip entire section) ─────────
    # All three vars are written together if the user provides a sheet ID —
    # even if tab/credentials are left at their defaults — so the user can
    # see and adjust them directly in ~/.lgf/.env afterward.
    console.print("\n[bold]Google Sheets CRM sync[/bold] (press Enter to skip)")
    sheet_id = typer.prompt("GOOGLE_SHEET_ID", default="").strip()
    sheet_tab = ""
    creds_path = ""
    if sheet_id:
        sheet_tab = typer.prompt("GOOGLE_SHEET_TAB", default="Sheet1").strip()
        creds_path = typer.prompt("GOOGLE_CREDENTIALS_PATH", default="client_secret.json").strip()
        logger.debug("Google Sheets config: sheet_id=%s, tab=%s, creds=%s", sheet_id, sheet_tab, creds_path)

        # Warn if credentials file is not on disk yet — this is common on first
        # setup (the user hasn't downloaded the JSON from Google Cloud Console).
        # We still write the value so the path is visible and editable in .env.
        if not Path(creds_path).exists():
            console.print(
                f"[yellow]Note: credentials file not found at '{creds_path}'. "
                "Download it from Google Cloud Console → APIs & Services → Credentials.[/yellow]"
            )
            logger.warning("Credentials file not found at: %s — user must download from Google Cloud Console", creds_path)

    # ── Create directories ────────────────────────────────────────────────────
    _PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    logger.debug("Created directories: %s, %s", _PROFILES_DIR, _DATA_DIR)

    # ── Write ~/.lgf/.env ─────────────────────────────────────────────────────
    # Only write non-empty values — no clutter from blank optional keys.
    lines: list[str] = [
        "# Lead Gen Factory — global config written by `lgf init`",
        "# Override any key by setting it in a local .env or as an env var.\n",
        f"TAVILY_API_KEY={tavily_key}",
        f"OPENROUTER_API_KEY={openrouter_key}",
    ]

    if firecrawl_key:
        lines.append(f"FIRECRAWL_API_KEY={firecrawl_key}")
    if apollo_key:
        lines.append(f"APOLLO_API_KEY={apollo_key}")
    if hunter_key:
        lines.append(f"HUNTER_API_KEY={hunter_key}")
    if apollo_version and apollo_version != "v1":
        # Only write non-default value — keeps the file minimal
        lines.append(f"APOLLO_ENRICHER_VERSION={apollo_version}")

    # Write all three Google Sheets vars together (or none if sheet_id was blank)
    if sheet_id:
        lines.append(f"GOOGLE_SHEET_ID={sheet_id}")
        lines.append(f"GOOGLE_SHEET_TAB={sheet_tab}")
        lines.append(f"GOOGLE_CREDENTIALS_PATH={creds_path}")

    _GLOBAL_ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Config written to %s", _GLOBAL_ENV)

    # ── Success summary ───────────────────────────────────────────────────────
    console.print(f"\n[green]✓ Config saved to {_GLOBAL_ENV}[/green]")
    console.print("[dim]Run [bold]lgf doctor[/bold] to verify, then:[/dim]")
    console.print("[dim]  lgf research --icp <file>   — run the pipeline[/dim]")
    console.print("[dim]  lgf profile add <name> --icp <file>   — save a reusable ICP[/dim]\n")
