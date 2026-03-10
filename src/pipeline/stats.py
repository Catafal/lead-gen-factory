# pipeline/stats.py — Lightweight API credit counter for a single pipeline run.
#
# WHY A SINGLETON?
# ────────────────
# The pipeline calls Tavily, Apollo, and Hunter from many nested async functions
# (searcher, contact_finder, email_enricher, etc.). Threading a RunStats object
# through every function signature would be invasive and fragile.
#
# A module-level singleton is safe here because asyncio is single-threaded:
# there's exactly one pipeline run active per process at any time.
# reset_stats() is called at the top of run_pipeline() to ensure a clean slate.
#
# BILLING REFERENCE
# ─────────────────
# Tavily:  1 credit per search() call. Free tier: 1,000/month.
# Apollo:  1 credit per person matched (0 if not found). Free tier: 50/month.
# Hunter:  1 credit per email-finder request. Free tier: 25/month.

from dataclasses import dataclass


@dataclass
class RunStats:
    """Accumulated API usage counters for one pipeline run.

    Each field maps directly to a billable unit on the corresponding service.
    Only counts successful credit-consuming calls (e.g. Apollo only when email found).
    """
    tavily_searches: int = 0   # number of Tavily search() calls made this run
    apollo_credits: int = 0    # number of Apollo matches that returned an email
    hunter_credits: int = 0    # number of Hunter email-finder requests sent


# Module-level singleton — reset before each run, read at the end for display.
_stats = RunStats()


def get_stats() -> RunStats:
    """Return the current run's accumulated stats. Read-only by convention."""
    return _stats


def reset_stats() -> None:
    """Reset all counters to zero. Must be called at the start of each pipeline run."""
    global _stats
    _stats = RunStats()
