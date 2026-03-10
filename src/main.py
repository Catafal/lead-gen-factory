# main.py — CLI assembler for Lead Gen Factory (`lgf` binary).
#
# Commands:
#   lgf init         — first-time setup wizard
#   lgf doctor       — health check: API keys + live connectivity
#   lgf profile      — manage saved ICP profiles (~/.lgf/profiles/)
#   lgf research     — full pipeline: ICP → search → extract → score → CSV
#   lgf validate-icp — parse and display an ICP without running the pipeline
#
# Agent-friendly design:
#   - All progress goes to stderr (stdout stays clean)
#   - Non-interactive: no prompts, no confirmations (except init wizard)
#   - Exit code 0 = success, 1 = error

import asyncio
import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from src.commands.config import config_app
from src.commands.doctor import doctor
from src.commands.init import init
from src.commands.profile import profile_app, resolve_profile
from src.commands.update import update
from src.config import settings
from src.pipeline.crm_sync import CRMSync
from src.pipeline.runner import run_pipeline
from src.pipeline.stats import get_stats
from src.pipeline.version_check import check_for_update
from src.schemas.lead import Lead
from src.utils.output import (
    default_output_path,
    display_icp_summary,
    display_leads_table,
    display_queries_table,
    display_run_stats,
    print_banner,
    write_csv,
    write_json_stdout,
)

def _sync_to_crm(leads: list[Lead], console: Console) -> None:
    """
    Push net-new leads to the Google Sheets CRM after a pipeline run.

    Deduplicates against the current sheet state before appending — no duplicate
    companies (fuzzy match) or contacts (exact LinkedIn URL) are ever written.

    This is a best-effort step: if it fails for any reason (auth, API error,
    wrong tab name...), we log a warning and continue. The local CSV is already
    written at this point so no leads are lost.
    """
    if not settings.google_sheet_id:
        return  # CRM sync is opt-in — disabled when GOOGLE_SHEET_ID is not set

    try:
        crm = CRMSync(
            sheet_id=settings.google_sheet_id,
            credentials_path=settings.google_credentials_path,
            tab_name=settings.google_sheet_tab,
        )
        existing_businesses, existing_linkedins = crm.load_existing()
        new_leads = crm.filter_new_leads(leads, existing_businesses, existing_linkedins)

        if new_leads:
            crm.append_leads(new_leads)
            skipped = len(leads) - len(new_leads)
            console.print(
                f"[green]CRM: {len(new_leads)} new leads appended"
                + (f" ({skipped} skipped — already in sheet)" if skipped else "")
                + "[/green]"
            )
        else:
            console.print("[yellow]CRM: all leads already in sheet — nothing appended.[/yellow]")

    except Exception as exc:
        # Never crash the pipeline over a CRM sync failure — leads are already saved to CSV
        console.print(f"[yellow]CRM sync skipped: {exc}[/yellow]")


app = typer.Typer(
    name="lgf",
    help="Lead Gen Factory — free-text ICP → scored B2B leads CSV.",
    add_completion=False,
)

# Register sub-commands and sub-apps
app.command("init")(init)
app.command("doctor")(doctor)
app.command("update")(update)
app.add_typer(profile_app, name="profile")
app.add_typer(config_app, name="config")

# stderr console for user-facing messages
console = Console(stderr=True)


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s | %(name)s | %(message)s")


def _read_icp_text(
    icp: Optional[Path],
    icp_text: Optional[str],
    focus: Optional[str] = None,
) -> str:
    """
    Load ICP from file or inline string, optionally combined with a focus constraint.

    The focus text is prepended with a HIGH PRIORITY marker so the LLM treats it
    as an override — position bias + explicit label both reinforce its weight.

    Args:
        icp:       Path to a markdown ICP file.
        icp_text:  Inline ICP string (alternative to file).
        focus:     Optional free-text constraint that narrows/overrides the ICP.
                   Stacks on top of either source; takes priority in the LLM prompt.
    """
    if icp and icp_text:
        console.print("[red]Error: use --icp or --icp-text, not both.[/red]")
        raise typer.Exit(1)
    if not icp and not icp_text:
        console.print("[red]Error: provide --icp <file> or --icp-text '<description>'.[/red]")
        raise typer.Exit(1)

    if icp:
        if not icp.exists():
            console.print(f"[red]Error: ICP file not found: {icp}[/red]")
            raise typer.Exit(1)
        # resolve() follows symlinks and normalises the path; is_file() rejects
        # special files (devices, sockets) that could be misused via --icp.
        resolved = icp.resolve()
        if not resolved.is_file():
            console.print(f"[red]Error: not a regular file: {icp}[/red]")
            raise typer.Exit(1)
        logger.debug("ICP file resolved: %s", resolved)
        base = resolved.read_text(encoding="utf-8")
    else:
        base = icp_text  # type: ignore[assignment]

    if focus:
        # Prepend focus before the base ICP — position + label give it higher LLM weight.
        # All agents embed raw_text in their prompts, so this flows everywhere automatically.
        return (
            f"## FOCUS CONSTRAINT (HIGHEST PRIORITY — overrides ICP below)\n"
            f"{focus.strip()}\n\n"
            f"---\n\n"
            f"{base}"
        )

    return base


@app.command()
def research(
    icp: Optional[Path] = typer.Option(None, "--icp", help="Path to ICP markdown file"),
    icp_text: Optional[str] = typer.Option(None, "--icp-text", help="Inline ICP description"),
    profile: Optional[str] = typer.Option(
        None, "--profile",
        help="Use a saved ICP profile from ~/.lgf/profiles/<name>.md",
    ),
    focus: Optional[str] = typer.Option(
        None, "--focus",
        help="Extra constraint combined with --icp/--icp-text/--profile (takes priority). E.g. 'marketing agencies only'.",
    ),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output CSV path"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Generate queries only, no search/crawl"),
    min_score: Optional[int] = typer.Option(None, "--min-score", help="Override min ICP fit score (0-10)"),
    model: Optional[str] = typer.Option(
        None, "--model",
        help="Override LLM model for this run only (any OpenRouter model ID). Does not change saved config.",
    ),
    json_output: bool = typer.Option(False, "--json", help="Print leads as JSON to stdout (AI-friendly). Enables clean piping: lgf research --json | jq '.leads[].email'"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show debug logs"),
) -> None:
    """Run the full lead research pipeline: ICP → search → extract → score → CSV."""
    _configure_logging(verbose)

    # Per-run model override — mutates settings in-memory only; config file unchanged.
    # All call_llm() / call_llm_json() calls read settings.default_llm_model so
    # this single assignment propagates to every agent automatically.
    if model:
        settings.default_llm_model = model

    # Resolve --profile into the same raw_text path as --icp/--icp-text.
    # If --profile is set it overrides --icp/--icp-text (mutually exclusive would
    # add complexity for no real benefit — just document the precedence).
    if profile:
        icp_text = resolve_profile(profile)
        icp = None  # ensure _read_icp_text uses icp_text path

    raw_text = _read_icp_text(icp, icp_text, focus)
    output_path = output or default_output_path()

    # Progress callback: print status lines to stderr with rich styling
    def on_progress(msg: str) -> None:
        console.print(f"[dim]→ {msg}[/dim]")

    print_banner(
        mode="dry-run" if dry_run else "full pipeline",
        model=settings.default_llm_model,  # reflects --model override if set
    )

    # If CRM is configured, pre-load its company names so the pipeline skips
    # re-researching companies already in the sheet. Best-effort: if the CRM
    # can't be reached (auth error, wrong tab), warn and proceed normally —
    # the post-run dedup in _sync_to_crm() still prevents sheet duplication.
    pre_seed_companies: list[str] = []
    if settings.google_sheet_id and not dry_run:
        try:
            crm_pre = CRMSync(
                sheet_id=settings.google_sheet_id,
                credentials_path=settings.google_credentials_path,
                tab_name=settings.google_sheet_tab,
            )
            pre_seed_companies, _ = crm_pre.load_existing()
            console.print(
                f"[dim]→ CRM pre-filter: {len(pre_seed_companies)} companies already in sheet (will be skipped)[/dim]"
            )
        except Exception as exc:
            console.print(f"[yellow]CRM pre-filter skipped (pipeline will run normally): {exc}[/yellow]")

    try:
        parsed_icp, queries, leads = asyncio.run(
            run_pipeline(
                icp_text=raw_text,
                min_score_override=min_score,
                dry_run=dry_run,
                on_progress=on_progress,
                pre_seed_companies=pre_seed_companies,
            )
        )
    except RuntimeError as exc:
        console.print(f"[red]Pipeline error: {exc}[/red]")
        raise typer.Exit(1)

    # Display parsed ICP for user awareness
    display_icp_summary(parsed_icp)

    if dry_run:
        display_queries_table(queries)
        console.print("[yellow]Dry run complete. No leads fetched.[/yellow]")
        return

    # Full run: show results and write CSV
    # Skip the terminal table when --json is set — the JSON envelope replaces it.
    if not json_output:
        display_leads_table(leads)

    if leads:
        write_csv(leads, output_path)
        _sync_to_crm(leads, console)
        # Always show credit usage after a full run — helps users track free-tier limits
        display_run_stats(get_stats())
        if json_output:
            write_json_stdout(leads, parsed_icp, output_path)
        # Soft update notice — shown at most once per 24h, silent on network errors
        update_notice = check_for_update()
        if update_notice:
            console.print(f"\n[dim yellow]{update_notice}[/dim yellow]")
    else:
        console.print("[yellow]No leads met the score threshold. Try broadening the ICP.[/yellow]")
        raise typer.Exit(1)


@app.command()
def validate_icp(
    icp: Optional[Path] = typer.Option(None, "--icp", help="Path to ICP markdown file"),
    icp_text: Optional[str] = typer.Option(None, "--icp-text", help="Inline ICP description"),
    focus: Optional[str] = typer.Option(
        None, "--focus",
        help="Extra constraint combined with --icp/--icp-text (takes priority).",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show debug logs"),
) -> None:
    """Parse and display an ICP file/text without running the pipeline."""
    _configure_logging(verbose)
    raw_text = _read_icp_text(icp, icp_text, focus)

    from src.agents.icp_parser import parse_icp

    console.print("\n[bold blue]Validating ICP...[/bold blue]")

    try:
        parsed = asyncio.run(parse_icp(raw_text))
    except RuntimeError as exc:
        console.print(f"[red]ICP parsing failed: {exc}[/red]")
        raise typer.Exit(1)

    display_icp_summary(parsed)
    console.print("[green]ICP is valid.[/green]")


if __name__ == "__main__":
    app()
