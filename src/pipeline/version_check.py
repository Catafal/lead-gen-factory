# pipeline/version_check.py — Check for newer lgf releases and notify the user.
#
# DESIGN
# ──────
# Called once at the end of a successful `lgf research` run. Checks the GitHub
# releases API for a newer version and returns a notice string if one exists.
# Returns None on any error (network failure, parse error, no releases yet).
#
# The check is cached to ~/.lgf/data/version_check.json for 24 hours so we
# hit the GitHub API at most once per day, not once per pipeline run.
#
# GitHub's unauthenticated API limit is 60 requests/hour — a daily check uses
# one slot per day, well within any realistic usage.
#
# LIFECYCLE
# ─────────
# version_check.py  →  called from main.py after write_csv()
# If a notice is returned, main.py prints it in dim yellow below the stats line.
# The user sees it as a soft nudge, not an error.

import json
import logging
from datetime import datetime, timezone
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError

logger = logging.getLogger(__name__)

_PACKAGE_NAME = "lead-gen-factory"
_GITHUB_REPO = "Catafal/lead-gen-factory"
_RELEASES_API = f"https://api.github.com/repos/{_GITHUB_REPO}/releases/latest"
_CACHE_PATH = Path.home() / ".lgf" / "data" / "version_check.json"
_CHECK_INTERVAL_SECONDS = 86_400  # 24 hours


def _current_version() -> str | None:
    """Return the installed version string, or None if the package is not found."""
    try:
        return version(_PACKAGE_NAME)
    except PackageNotFoundError:
        return None


def _parse_version(v: str) -> tuple[int, ...]:
    """Parse 'v0.2.1' or '0.2.1' into (0, 2, 1). Returns (0,) on any parse error."""
    try:
        return tuple(int(x) for x in v.lstrip("v").split("."))
    except (ValueError, AttributeError):
        return (0,)


def _load_cache() -> dict | None:
    """Load the cached version check result. Returns None if missing or corrupt."""
    if not _CACHE_PATH.exists():
        return None
    try:
        return json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.debug("Version check cache unreadable: %s", exc)
        return None


def _save_cache(latest_version: str, current_version: str) -> None:
    """Write a fresh cache entry. Non-fatal on failure."""
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "latest_version": latest_version,
            "current_version": current_version,
        }
        _CACHE_PATH.write_text(json.dumps(data), encoding="utf-8")
    except Exception as exc:
        logger.debug("Version check cache write failed: %s", exc)


def _fetch_latest_version() -> str | None:
    """
    Query the GitHub releases API for the latest release tag.

    Returns the version string (e.g. '0.2.0') or None if:
    - No releases exist yet (404 — common during early development)
    - Network is unreachable
    - Response is malformed
    """
    try:
        req = Request(_RELEASES_API, headers={"Accept": "application/vnd.github+json"})
        with urlopen(req, timeout=5) as resp:
            if resp.status != 200:
                logger.debug("GitHub releases API returned %d", resp.status)
                return None
            data = json.loads(resp.read().decode("utf-8"))
            tag = data.get("tag_name", "")
            return tag.lstrip("v") if tag else None
    except URLError as exc:
        logger.debug("Version check network error: %s", exc)
        return None
    except Exception as exc:
        logger.debug("Version check failed: %s", exc)
        return None


def _is_cache_fresh(cache: dict) -> bool:
    """Return True if the cache was written within the last 24 hours."""
    try:
        checked_at = datetime.fromisoformat(cache["checked_at"])
        age = (datetime.now(timezone.utc) - checked_at).total_seconds()
        return age < _CHECK_INTERVAL_SECONDS
    except (KeyError, ValueError, TypeError):
        return False


def check_for_update() -> str | None:
    """
    Return a user-facing notice string if a newer version of lgf is available.

    Returns None when:
    - The current version is up to date
    - No GitHub releases exist yet
    - The cache is fresh and shows no update
    - Any network or parse error occurs

    Designed to be called at the end of a successful `lgf research` run.
    Never raises — all errors are swallowed and logged at DEBUG level.
    """
    current = _current_version()
    if current is None:
        logger.debug("Version check skipped: package not found via importlib.metadata")
        return None

    # Use cached result if it's still fresh — avoid hammering the API.
    cache = _load_cache()
    if cache and _is_cache_fresh(cache):
        latest = cache.get("latest_version")
        logger.debug("Version check: using cache (latest=%s, current=%s)", latest, current)
    else:
        # Cache is stale or missing — fetch from GitHub
        logger.debug("Version check: fetching latest from GitHub")
        latest = _fetch_latest_version()
        if latest:
            _save_cache(latest, current)
        else:
            # No releases yet or network failure — don't bother the user
            return None

    if latest is None:
        return None

    if _parse_version(latest) > _parse_version(current):
        return (
            f"Update available: [bold]{current}[/bold] → [bold green]{latest}[/bold green]. "
            f"Run [bold]lgf update[/bold] to upgrade."
        )

    return None
