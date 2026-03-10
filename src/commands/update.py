# commands/update.py — `lgf update` command.
#
# Upgrades lgf to the latest version by delegating to the tool that installed it.
#
# Primary path (recommended install): pipx upgrade lead-gen-factory
# Fallback (contributor editable install): print git pull instructions.
#
# We do NOT attempt to detect the install method — pipx itself tells us if the
# package is not managed by it. Attempting detection is fragile (checking PATH,
# PIPX_HOME, sys.prefix...) for zero real benefit.

import subprocess
import shutil
import logging

import typer
from rich.console import Console

logger = logging.getLogger(__name__)
console = Console(stderr=True)

# Package name as registered in pyproject.toml [project] name
_PACKAGE_NAME = "lead-gen-factory"


def update() -> None:
    """Update lgf to the latest version."""

    console.print("\n[bold]Updating lgf...[/bold]")

    # pipx is the recommended install tool for end users.
    # If it is not on PATH, fall straight through to the manual instructions.
    if shutil.which("pipx") is None:
        _print_manual_instructions("pipx not found on PATH")
        raise typer.Exit(1)

    # Let pipx do the work — it knows where it installed the package and how to
    # update it. If lgf was NOT installed via pipx, pipx prints a clear error and
    # exits non-zero, which we surface to the user.
    result = subprocess.run(
        ["pipx", "upgrade", _PACKAGE_NAME],
        capture_output=False,  # let pipx output flow directly to the terminal
    )

    if result.returncode == 0:
        console.print("\n[green]lgf updated. Run `lgf doctor` to verify.[/green]")
    else:
        # pipx found but upgrade failed (e.g. package not managed by pipx,
        # network error, or no newer version). pipx already printed its error.
        console.print("")
        _print_manual_instructions("pipx upgrade failed — see above")
        raise typer.Exit(1)


def _print_manual_instructions(reason: str) -> None:
    """Print manual update paths for non-pipx installs."""
    logger.debug("Falling back to manual update instructions: %s", reason)
    console.print(f"\n[yellow]Automatic update unavailable ({reason}).[/yellow]")
    console.print("\nUpdate manually based on how you installed lgf:\n")
    console.print(
        "  [bold]pipx install[/bold] (re-install from latest git):\n"
        "    pipx install --force git+https://github.com/Catafal/lead-gen-factory\n"
    )
    console.print(
        "  [bold]Editable / git clone[/bold]:\n"
        "    git pull && pip install -e .\n"
    )
