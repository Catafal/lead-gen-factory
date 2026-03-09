# profile.py — `lgf profile` sub-app: manage saved ICP profiles in ~/.lgf/profiles/.
#
# Profiles are plain markdown files stored as ~/.lgf/profiles/<name>.md.
# They are loaded by `lgf research --profile <name>` so users can reuse ICPs
# across markets/campaigns without repeating the file path every time.
#
# Commands:
#   lgf profile add <name> --icp <file>   — save/overwrite a profile
#   lgf profile list                      — show all saved profiles
#   lgf profile remove <name>             — delete a profile
#
# Security: profile names are sanitized via _safe_profile_name() before being
# used to construct file paths — prevents path traversal (e.g. "../../evil").

import logging
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

_LGF_HOME = Path.home() / ".lgf"
_PROFILES_DIR = _LGF_HOME / "profiles"

logger = logging.getLogger(__name__)
console = Console(stderr=True)

def _safe_profile_name(name: str) -> str:
    """Sanitize a user-supplied profile name to a bare filename.

    Path(name).name strips any directory prefix (e.g. '../../evil' → 'evil'),
    then we reject edge cases like empty strings or lone dots.
    This ensures the constructed path always stays inside _PROFILES_DIR.
    """
    safe = Path(name).name  # drops any ../ or absolute path prefix
    if not safe or safe in (".", ".."):
        raise ValueError(f"Invalid profile name: {name!r}")
    logger.debug("Profile name sanitized: %r → %r", name, safe)
    return safe


# Typer sub-app — registered in main.py as `app.add_typer(profile_app, name="profile")`
profile_app = typer.Typer(
    name="profile",
    help="Manage saved ICP profiles (~/.lgf/profiles/).",
    add_completion=False,
)


@profile_app.command("add")
def profile_add(
    name: str = typer.Argument(..., help="Profile name (used as filename, no extension)"),
    icp: Path = typer.Option(..., "--icp", help="Path to the ICP markdown file to save"),
) -> None:
    """Save an ICP file as a named profile for reuse."""
    try:
        name = _safe_profile_name(name)
    except ValueError as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)

    if not icp.exists():
        console.print(f"[red]ICP file not found: {icp}[/red]")
        raise typer.Exit(1)

    _PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    dest = _PROFILES_DIR / f"{name}.md"

    # Read source and write to profile dir — simple copy, no transformation
    content = icp.read_text(encoding="utf-8")
    dest.write_text(content, encoding="utf-8")

    logger.info("Profile '%s' saved to %s", name, dest)
    console.print(f"[green]Profile '{name}' saved.[/green]")
    console.print(f"[dim]Use it with: lgf research --profile {name}[/dim]")


@profile_app.command("list")
def profile_list() -> None:
    """List all saved ICP profiles."""
    if not _PROFILES_DIR.exists():
        console.print("[yellow]No profiles directory found. Run `lgf init` first.[/yellow]")
        raise typer.Exit(0)

    profiles = sorted(_PROFILES_DIR.glob("*.md"))

    if not profiles:
        console.print("[yellow]No profiles saved yet.[/yellow]")
        console.print("[dim]Add one with: lgf profile add <name> --icp <file>[/dim]")
        return

    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("Name", min_width=20)
    table.add_column("Path")

    for p in profiles:
        table.add_row(p.stem, str(p))

    console.print(table)


@profile_app.command("remove")
def profile_remove(
    name: str = typer.Argument(..., help="Profile name to delete"),
) -> None:
    """Delete a saved ICP profile."""
    try:
        name = _safe_profile_name(name)
    except ValueError as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)

    path = _PROFILES_DIR / f"{name}.md"

    if not path.exists():
        console.print(f"[red]Profile '{name}' not found.[/red]")
        raise typer.Exit(1)

    path.unlink()
    logger.info("Profile '%s' deleted from %s", name, path)
    console.print(f"[green]Profile '{name}' removed.[/green]")


def resolve_profile(name: str) -> str:
    """Load an ICP profile by name and return its text content.

    Called by `lgf research --profile <name>` in main.py to resolve
    a saved profile into the raw ICP text string the pipeline expects.
    """
    try:
        name = _safe_profile_name(name)
    except ValueError as exc:
        console.print(f"[red]Error: {exc}[/red]")
        raise typer.Exit(1)

    path = _PROFILES_DIR / f"{name}.md"
    if not path.exists():
        console.print(f"[red]Profile '{name}' not found. Run `lgf profile list` to see available profiles.[/red]")
        raise typer.Exit(1)
    return path.read_text(encoding="utf-8")
