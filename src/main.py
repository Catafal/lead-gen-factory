# main.py — CLI entry point for Lead Gen Factory.
#
# Two commands:
#   research     — full pipeline: ICP → leads CSV
#   validate-icp — parse and display an ICP file without running the pipeline
#
# Agent-friendly design:
#   - All progress goes to stderr (stdout stays clean)
#   - Non-interactive: no prompts, no confirmations
#   - Exit code 0 = success, 1 = error

import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from src.pipeline.runner import run_pipeline
from src.utils.output import (
    default_output_path,
    display_icp_summary,
    display_leads_table,
    display_queries_table,
    write_csv,
)

app = typer.Typer(
    name="lead-gen-factory",
    help="CLI pipeline: ICP description → scored B2B leads CSV.",
    add_completion=False,
)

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
        base = icp.read_text(encoding="utf-8")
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
    focus: Optional[str] = typer.Option(
        None, "--focus",
        help="Extra constraint combined with --icp/--icp-text (takes priority). E.g. 'marketing agencies only'.",
    ),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output CSV path"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Generate queries only, no search/crawl"),
    min_score: Optional[int] = typer.Option(None, "--min-score", help="Override min ICP fit score (0-10)"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show debug logs"),
) -> None:
    """Run the full lead research pipeline: ICP → search → extract → score → CSV."""
    _configure_logging(verbose)
    raw_text = _read_icp_text(icp, icp_text, focus)
    output_path = output or default_output_path()

    # Progress callback: print status lines to stderr with rich styling
    def on_progress(msg: str) -> None:
        console.print(f"[dim]→ {msg}[/dim]")

    console.print("\n[bold green]Lead Gen Factory[/bold green]")
    console.print(f"Mode: {'dry-run' if dry_run else 'full pipeline'}\n")

    try:
        parsed_icp, queries, leads = asyncio.run(
            run_pipeline(
                icp_text=raw_text,
                min_score_override=min_score,
                dry_run=dry_run,
                on_progress=on_progress,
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
    display_leads_table(leads)

    if leads:
        write_csv(leads, output_path)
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
