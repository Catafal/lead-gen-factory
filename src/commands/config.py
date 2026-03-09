# commands/config.py — `lgf config` command: show and modify the global config.
#
# Two behaviours:
#   lgf config          — show all effective settings in a Rich table (API keys masked)
#   lgf config set KEY VALUE — update or add KEY=VALUE in ~/.lgf/.env
#
# Design:
#   - `show` reads from the live `settings` object — reflects the real effective value
#     regardless of which .env file or env var provided it.
#   - `set` writes only to ~/.lgf/.env (the user's global config). It does NOT touch
#     local .env files or shell env vars. Most useful keys: DEFAULT_LLM_MODEL,
#     FALLBACK_LLM_MODEL, and any other setting the user wants to change globally.
#   - API keys are masked in the table output (shows only the last 4 chars) to avoid
#     accidentally leaking keys when screensharing or copying terminal output.
#   - If ~/.lgf/.env doesn't exist, `set` creates it. `show` still works (reads defaults).

import logging
import re
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from src.config import settings

# Global config home — mirrors init.py constant (not imported to avoid circular deps)
_LGF_HOME = Path.home() / ".lgf"
_GLOBAL_ENV = _LGF_HOME / ".env"

logger = logging.getLogger(__name__)
console = Console(stderr=True)

# Valid env-var key pattern: uppercase letters, digits, underscores (standard convention).
# Rejects anything that could break the KEY=VALUE format or inject extra lines.
_KEY_PATTERN = re.compile(r'^[A-Z][A-Z0-9_]*$')

config_app = typer.Typer(
    name="config",
    help="Show or modify the global LGF configuration (~/.lgf/.env).",
    invoke_without_command=True,  # `lgf config` with no subcommand → show
)


@config_app.callback()
def config_default(ctx: typer.Context) -> None:
    """Show effective configuration when called without a subcommand."""
    if ctx.invoked_subcommand is None:
        _show_config()


@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help="Config key to set (e.g. DEFAULT_LLM_MODEL)"),
    value: str = typer.Argument(..., help="Value to assign to the key"),
) -> None:
    """Set a config value in ~/.lgf/.env.

    Creates the file if it doesn't exist. Updates the key in-place if it already
    exists, otherwise appends it. Changes take effect on the next `lgf` invocation.

    Examples:
      lgf config set DEFAULT_LLM_MODEL anthropic/claude-3-5-sonnet
      lgf config set FALLBACK_LLM_MODEL google/gemini-2.0-flash-001
      lgf config set MAX_SEARCH_RESULTS 15
    """
    key = key.upper().strip()
    # Do NOT strip value — leading/trailing spaces may be intentional in some keys.
    # We only validate for characters that would break the .env file format.

    if not key:
        console.print("[red]Error: key cannot be empty.[/red]")
        raise typer.Exit(1)

    # Reject keys that don't match env-var convention — prevents KEY=VAL\nEVIL=x injection.
    if not _KEY_PATTERN.match(key):
        console.print(f"[red]Invalid key '{key}': must be uppercase letters, digits, underscores (e.g. DEFAULT_LLM_MODEL).[/red]")
        logger.warning("config set: rejected invalid key %r", key)
        raise typer.Exit(1)

    # Reject newlines in value — they would inject extra lines into ~/.lgf/.env.
    if '\n' in value or '\r' in value:
        console.print("[red]Invalid value: cannot contain newline characters.[/red]")
        logger.warning("config set: rejected value with newlines for key %r", key)
        raise typer.Exit(1)

    _write_env_key(key, value)
    logger.info("config set: %s updated in %s", key, _GLOBAL_ENV)
    console.print(f"[green]✓ {key}={value}[/green]  (saved to {_GLOBAL_ENV})")
    console.print("[dim]Restart lgf or re-run the command for changes to take effect.[/dim]")


# ── Internal helpers ──────────────────────────────────────────────────────────

def _show_config() -> None:
    """Print all effective settings in a grouped Rich table."""
    console.print("\n[bold]lgf config — effective settings[/bold]")
    console.print(f"[dim]Source priority: env vars > {_GLOBAL_ENV} > defaults[/dim]\n")

    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Key", min_width=30)
    table.add_column("Value")

    # ── Required API keys (masked) ────────────────────────────────────────────
    _add_section(table, "Required")
    table.add_row("TAVILY_API_KEY", _mask(settings.tavily_api_key))
    table.add_row("OPENROUTER_API_KEY", _mask(settings.openrouter_api_key))

    # ── LLM settings (key ones the user can change) ───────────────────────────
    _add_section(table, "LLM")
    table.add_row("DEFAULT_LLM_MODEL", settings.default_llm_model)
    table.add_row("FALLBACK_LLM_MODEL", settings.fallback_llm_model)
    table.add_row("OPENROUTER_BASE_URL", settings.openrouter_base_url)

    # ── Pipeline tuning ───────────────────────────────────────────────────────
    _add_section(table, "Pipeline")
    table.add_row("MAX_SEARCH_RESULTS", str(settings.max_search_results))
    table.add_row("MAX_CONCURRENT_CRAWLS", str(settings.max_concurrent_crawls))
    table.add_row("MAX_CONTACT_SEARCHES", str(settings.max_contact_searches))
    table.add_row("MAX_CONCURRENT_EXTRACTIONS", str(settings.max_concurrent_extractions))
    table.add_row("MULTI_THREAD_SCORE_THRESHOLD", str(settings.multi_thread_score_threshold))
    table.add_row("SEEN_COMPANIES_PATH", settings.seen_companies_path)

    # ── Email enrichment ──────────────────────────────────────────────────────
    _add_section(table, "Email Enrichment")
    table.add_row("APOLLO_API_KEY", _mask(settings.apollo_api_key) if settings.apollo_api_key else "[dim]not set[/dim]")
    table.add_row("APOLLO_ENRICHER_VERSION", settings.apollo_enricher_version)
    table.add_row("HUNTER_API_KEY", _mask(settings.hunter_api_key) if settings.hunter_api_key else "[dim]not set[/dim]")
    table.add_row("FIRECRAWL_API_KEY", _mask(settings.firecrawl_api_key) if settings.firecrawl_api_key else "[dim]not set[/dim]")

    # ── CRM sync ──────────────────────────────────────────────────────────────
    _add_section(table, "CRM Sync")
    table.add_row("GOOGLE_SHEET_ID", settings.google_sheet_id or "[dim]not set[/dim]")
    table.add_row("GOOGLE_SHEET_TAB", settings.google_sheet_tab)
    table.add_row("GOOGLE_CREDENTIALS_PATH", settings.google_credentials_path)

    console.print(table)
    console.print(
        "\n[dim]Use [bold]lgf config set KEY VALUE[/bold] to change any value in ~/.lgf/.env[/dim]\n"
    )


def _add_section(table: Table, title: str) -> None:
    """Add a blank separator row followed by a bold section header."""
    table.add_row("", "")
    table.add_row(f"[bold dim]── {title} ──[/bold dim]", "")


def _mask(value: str) -> str:
    """Mask an API key: show only the last 4 chars, rest replaced with ****."""
    if not value:
        return "[dim]not set[/dim]"
    if len(value) <= 4:
        return "****"
    return f"****{value[-4:]}"


def _write_env_key(key: str, value: str) -> None:
    """Write KEY=VALUE to ~/.lgf/.env, updating in-place or appending.

    Reads existing lines, replaces the matching KEY= line if found,
    otherwise appends. Preserves all other content (comments, blank lines).
    """
    # Ensure the directory and file exist
    _LGF_HOME.mkdir(parents=True, exist_ok=True)

    existing_lines: list[str] = []
    if _GLOBAL_ENV.exists():
        existing_lines = _GLOBAL_ENV.read_text(encoding="utf-8").splitlines()

    new_line = f"{key}={value}"
    updated = False

    for i, line in enumerate(existing_lines):
        # Match KEY= at the start of line, ignoring inline comments
        stripped = line.strip()
        if stripped.startswith(f"{key}=") or stripped == key:
            existing_lines[i] = new_line
            updated = True
            logger.debug("config set: replaced line %d: %r → %r", i, line, new_line)
            break

    if not updated:
        # Key not found — append it with a blank line separator if file is non-empty
        if existing_lines and existing_lines[-1].strip():
            existing_lines.append("")
        existing_lines.append(new_line)
        logger.debug("config set: appended new key %s", key)

    _GLOBAL_ENV.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")
