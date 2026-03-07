# utils/output.py — CSV writing and rich terminal display helpers.
#
# All display functions write to stderr so stdout stays clean.
# This allows piping or redirecting output without polluting lead data.

import sys
from datetime import date
from pathlib import Path

import pandas as pd
from rich.console import Console
from rich.table import Table

from src.schemas.lead import Lead

# Console that writes to stderr — keeps stdout clean for agents
console = Console(stderr=True)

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
    """Print a brief ICP summary for user confirmation at pipeline start."""
    console.print("\n[bold blue]ICP Summary[/bold blue]")
    console.print(f"  Roles:      {', '.join(icp.target_roles)}")
    console.print(f"  Size:       {icp.company_size_min}–{icp.company_size_max} employees")
    console.print(f"  Industries: {', '.join(icp.industries)}")
    console.print(f"  Geography:  {', '.join(icp.geographies)}")
    console.print(f"  Min score:  {icp.min_fit_score}/10")
    console.print()
