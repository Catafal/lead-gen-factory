# doctor.py — `lgf doctor` command: colored health check for all configured services.
#
# Design:
#   - Each check runs independently — one failure never skips others.
#   - Required checks (Tavily, OpenRouter) → exit 1 on failure.
#   - Optional checks (Firecrawl, Apollo, Hunter, Google Sheets) → ⚠ warning only.
#   - Live connectivity probes make one minimal API call each to confirm the key works.

import asyncio
import logging
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from src.config import settings

_LGF_HOME = Path.home() / ".lgf"
_GLOBAL_ENV = _LGF_HOME / ".env"

logger = logging.getLogger(__name__)
console = Console(stderr=True)

# Status glyphs — keeps the table scannable at a glance
_OK = "[green]✓[/green]"
_FAIL = "[red]✗[/red]"
_WARN = "[yellow]⚠[/yellow]"


def doctor() -> None:
    """Color-coded health check: verify API keys and live connectivity."""

    console.print("\n[bold]lgf doctor — service health check[/bold]\n")

    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Service", min_width=22)
    table.add_column("Status", min_width=4)
    table.add_column("Note")

    # Track whether any required check failed — determines exit code.
    required_ok = True

    # ── Config file ───────────────────────────────────────────────────────────
    if _GLOBAL_ENV.exists():
        table.add_row("Config file", _OK, str(_GLOBAL_ENV))
    else:
        table.add_row("Config file", _WARN, f"not found at {_GLOBAL_ENV} — run `lgf init`")

    # ── Required API keys (presence check only) ───────────────────────────────
    if settings.tavily_api_key:
        table.add_row("Tavily API key", _OK, "set")
    else:
        table.add_row("Tavily API key", _FAIL, "missing — pipeline will not run")
        required_ok = False

    if settings.openrouter_api_key:
        table.add_row("OpenRouter key", _OK, "set")
    else:
        table.add_row("OpenRouter key", _FAIL, "missing — pipeline will not run")
        required_ok = False

    # ── Live connectivity probes ──────────────────────────────────────────────
    # Only probe if the key is set — avoids confusing "connection failed" when
    # the real problem is simply a missing key.
    if settings.openrouter_api_key:
        llm_ok, llm_note = asyncio.run(_check_llm())
        table.add_row(
            "LLM connection",
            _OK if llm_ok else _FAIL,
            llm_note,
        )
        if not llm_ok:
            required_ok = False
    else:
        table.add_row("LLM connection", _WARN, "skipped — no key set")

    if settings.tavily_api_key:
        tavily_ok, tavily_note = asyncio.run(_check_tavily())
        table.add_row(
            "Tavily search",
            _OK if tavily_ok else _FAIL,
            tavily_note,
        )
        if not tavily_ok:
            required_ok = False
    else:
        table.add_row("Tavily search", _WARN, "skipped — no key set")

    # ── Optional services (warnings only) ────────────────────────────────────
    _add_optional(table, "Firecrawl", settings.firecrawl_api_key, "crawl fallback disabled")
    _add_optional(table, "Apollo", settings.apollo_api_key, "email enrichment disabled")
    _add_optional(table, "Hunter", settings.hunter_api_key, "email enrichment disabled")
    _add_optional(table, "Google Sheets", settings.google_sheet_id, "CRM sync disabled")

    console.print(table)

    # ── Exit code ─────────────────────────────────────────────────────────────
    if not required_ok:
        console.print("\n[red]One or more required checks failed. Run `lgf init` to configure.[/red]")
        raise typer.Exit(1)

    console.print("\n[green]All required checks passed.[/green]\n")


def _add_optional(table: Table, name: str, value: str, disabled_note: str) -> None:
    """Add an optional-service row: ✓ if set, ⚠ if not (never fails the run)."""
    if value:
        table.add_row(name, _OK, "configured")
    else:
        table.add_row(name, _WARN, f"not configured ({disabled_note})")


async def _check_llm() -> tuple[bool, str]:
    """Send a one-token prompt to OpenRouter to confirm the key and endpoint work."""
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
        )
        resp = await client.chat.completions.create(
            model=settings.default_llm_model,
            messages=[{"role": "user", "content": "Reply with the single word OK."}],
            max_tokens=5,
        )
        reply = resp.choices[0].message.content or ""
        return True, f"{settings.default_llm_model} responded: {reply.strip()!r}"
    except Exception as exc:
        logger.debug("LLM probe failed: %s", exc)
        return False, f"connection failed: {exc}"


async def _check_tavily() -> tuple[bool, str]:
    """Run a minimal Tavily search to confirm the key and quota are active."""
    try:
        from tavily import AsyncTavilyClient
        client = AsyncTavilyClient(api_key=settings.tavily_api_key)
        result = await client.search("test", max_results=1)
        count = len(result.get("results", []))
        return True, f"connected ({count} result)"
    except Exception as exc:
        logger.debug("Tavily probe failed: %s", exc)
        return False, f"connection failed: {exc}"
