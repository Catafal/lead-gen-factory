# utils/output.py — CSV writing and rich terminal display helpers.
#
# All display functions write to stderr so stdout stays clean.
# This allows piping or redirecting output without polluting lead data.
#
# stdout is reserved exclusively for machine-readable output (write_json_stdout).
# This follows the Unix convention: stderr = human display, stdout = data.

import json
import logging
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.schemas.lead import Lead
from src.pipeline.stats import RunStats

# Console that writes to stderr — keeps stdout clean for machine-readable output
console = Console(stderr=True)
logger = logging.getLogger(__name__)

# CSV column order matching the user spec
CSV_COLUMNS = [
    "business",
    "first",
    "last",
    "email",
    "linkedin",
    "website",
    "phone",
    "date",
    "place_of_work",
    "icp_fit_score",
    "icp_fit_reason",
    "source_url",
]


def default_output_path() -> str:
    """Generate a default CSV filename with today's date."""
    return f"leads_{date.today().strftime('%Y%m%d')}.csv"


def write_csv(leads: list[Lead], path: str) -> None:
    """
    Write leads to a CSV file.

    Args:
        leads: List of scored, deduplicated leads.
        path:  Output file path (e.g. "leads_20260306.csv").
    """
    if not leads:
        console.print("[yellow]No leads to write.[/yellow]")
        return

    rows = [lead.model_dump() for lead in leads]
    df = pd.DataFrame(rows, columns=CSV_COLUMNS)

    # Ensure output directory exists
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8")
    console.print(f"[green]Saved {len(leads)} leads → {path}[/green]")


def display_leads_table(leads: list[Lead]) -> None:
    """
    Print a rich summary table of leads to stderr.
    Score color-coding: green ≥8, yellow 6-7, red <6.
    """
    if not leads:
        console.print("[yellow]No leads found.[/yellow]")
        return

    table = Table(title=f"Leads Found ({len(leads)})", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Business", min_width=20)
    table.add_column("Contact", min_width=16)
    table.add_column("LinkedIn", min_width=20, overflow="fold")
    table.add_column("Location", min_width=14)
    table.add_column("Score", justify="center", width=7)

    for i, lead in enumerate(leads, 1):
        score = lead.icp_fit_score
        score_str = str(score)
        if score >= 8:
            score_display = f"[green]{score_str}[/green]"
        elif score >= 6:
            score_display = f"[yellow]{score_str}[/yellow]"
        else:
            score_display = f"[red]{score_str}[/red]"

        contact = f"{lead.first or ''} {lead.last or ''}".strip() or "—"
        table.add_row(
            str(i),
            lead.business,
            contact,
            lead.linkedin or "—",
            lead.place_of_work or "—",
            score_display,
        )

    console.print(table)


def display_queries_table(queries: list[str]) -> None:
    """Print the generated search queries as a numbered list."""
    table = Table(title="Generated Search Queries", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Query", min_width=60)

    for i, query in enumerate(queries, 1):
        table.add_row(str(i), query)

    console.print(table)


def display_icp_summary(icp) -> None:
    """Print a branded ICP summary panel for user confirmation at pipeline start."""
    # Build a two-column table inside the panel for clean alignment
    table = Table(box=None, pad_edge=False, show_header=False)
    table.add_column(style="bold dim", min_width=14)
    table.add_column()

    table.add_row("Roles", ", ".join(icp.target_roles))
    table.add_row("Company size", f"{icp.company_size_min}–{icp.company_size_max} employees")
    table.add_row("Industries", ", ".join(icp.industries))
    table.add_row("Geography", ", ".join(icp.geographies))
    table.add_row("Min score", f"[bold]{icp.min_fit_score}[/bold]/10")

    console.print(Panel(table, title="[bold blue]ICP[/bold blue]", border_style="blue", padding=(0, 1)))


def write_json_stdout(leads: list[Lead], icp, output_path: str) -> None:
    """Print a JSON envelope to stdout for AI agent consumption.

    stdout is reserved for machine-readable output — all human-facing
    display (banner, progress, table) continues to go to stderr as usual.

    Enables clean piping and capture by AI coding assistants:
        lgf research --icp file.md --json | jq '.leads[].email'
        lgf research --icp file.md --json 2>/dev/null  # suppress progress

    Envelope schema:
        leads:       list of all Lead fields (Pydantic model_dump)
        count:       total number of leads
        output_file: path of the CSV written to disk
        icp:         parsed ICP fields (lets AI understand what generated these leads)
    """
    payload = {
        "leads": [lead.model_dump() for lead in leads],
        "count": len(leads),
        "output_file": output_path,
        "icp": icp.model_dump(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stdout)
    logger.debug("JSON output written to stdout (%d leads)", len(leads))


def print_banner(mode: str, model: str) -> None:
    """Print the branded LGF header shown at the start of every research run.

    Keeps the logo small so it doesn't dominate the terminal, but gives the
    user a clear visual anchor that the pipeline is starting.
    """
    logo = Text()
    logo.append("LGF", style="bold green")
    logo.append(" · Lead Gen Factory", style="dim")

    meta = Text()
    meta.append(f"mode: {mode}", style="bold" if mode == "full pipeline" else "yellow")
    meta.append("   model: ", style="dim")
    meta.append(model, style="cyan")

    content = Text.assemble(logo, "\n", meta)
    console.print(Panel(content, border_style="green", padding=(0, 2)))


def display_run_stats(stats: RunStats) -> None:
    """Print a one-line API usage summary after the pipeline completes.

    Gives users visibility into credit consumption so they can track against
    their free-tier limits (Tavily: 1000/month, Apollo: 50/month, Hunter: 25/month).

    Only shown when at least one API was actually called — skipped on dry-runs
    where no real searches or enrichment happen.

    Args:
        stats: Accumulated counters from the current pipeline run.
    """
    # Nothing to show if no API calls were made (e.g. dry-run path)
    if not (stats.tavily_searches or stats.apollo_credits or stats.hunter_credits):
        return

    parts = []
    if stats.tavily_searches:
        parts.append(f"Tavily [cyan]{stats.tavily_searches}[/cyan] searches")
    if stats.apollo_credits:
        parts.append(f"Apollo [cyan]{stats.apollo_credits}[/cyan] credits")
    if stats.hunter_credits:
        parts.append(f"Hunter [cyan]{stats.hunter_credits}[/cyan] credits")

    console.print("[dim]API usage — " + " · ".join(parts) + "[/dim]")
