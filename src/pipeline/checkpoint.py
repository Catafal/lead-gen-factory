# pipeline/checkpoint.py — Save and restore in-progress lead lists across interrupted runs.
#
# PROBLEM
# ───────
# A full pipeline run takes 15-20 minutes. If it crashes mid-Pass-2 (network error,
# OOM, Ctrl+C), all scored leads are lost because write_csv() and add_and_save()
# only fire on successful completion. The user must start over from scratch.
#
# SOLUTION
# ────────
# After each company is processed in Pass 2, we append its lead(s) to a JSON
# checkpoint file (~/.lgf/data/checkpoint.json). On the next run with the same ICP,
# we load those leads and skip their companies in Pass 1 (SeenTracker pre-seed).
#
# ICP HASH GUARD
# ──────────────
# The checkpoint stores an 8-char MD5 prefix of the raw ICP text. If the user
# runs a different ICP, the hash won't match and the checkpoint is silently ignored.
# This prevents stale checkpoints from contaminating unrelated runs.
#
# LIFECYCLE
# ─────────
# 1. save_checkpoint() — called after each lead is scored in Pass 2
# 2. load_checkpoint() — called at the top of run_pipeline()
# 3. clear_checkpoint() — called on successful pipeline completion

import hashlib
import json
import logging
from pathlib import Path

from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Checkpoint file lives next to seen_companies.json in the lgf data directory.
# Using a fixed path avoids the need to pass it through the entire call chain.
_CHECKPOINT_PATH = Path.home() / ".lgf" / "data" / "checkpoint.json"


def _icp_hash(icp_text: str) -> str:
    """Return an 8-char MD5 prefix of the ICP text — used as a stale-checkpoint guard."""
    return hashlib.md5(icp_text.encode()).hexdigest()[:8]


def save_checkpoint(leads: list[Lead], icp_text: str) -> None:
    """
    Overwrite the checkpoint file with the current accumulated lead list.

    Called after each company is scored in Pass 2 — each call replaces the previous
    checkpoint with the full accumulated list (not just the new lead). This keeps the
    checkpoint file valid at any point during the run, not just after a batch.

    Silently swallows write errors — a failed checkpoint save is not a fatal error.
    The pipeline continues and the next save attempt will try again.

    Args:
        leads:    All leads accumulated so far in this run (checkpoint + new).
        icp_text: Raw ICP text used to generate the hash guard.
    """
    try:
        _CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "icp_hash": _icp_hash(icp_text),
            "leads": [lead.model_dump() for lead in leads],
        }
        # Write atomically via a temp file swap to avoid partial checkpoint reads
        tmp = _CHECKPOINT_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
        tmp.replace(_CHECKPOINT_PATH)
        logger.debug("Checkpoint saved: %d leads → %s", len(leads), _CHECKPOINT_PATH)
    except Exception as exc:
        logger.warning("Checkpoint save failed (non-fatal): %s", exc)


def load_checkpoint(icp_text: str) -> list[Lead] | None:
    """
    Load leads from a previous interrupted run if the ICP hash matches.

    Returns None (not an empty list) to distinguish "no checkpoint" from
    "checkpoint with zero leads" — callers use `or []` for the default.

    Args:
        icp_text: Raw ICP text — hash must match the stored checkpoint to be used.

    Returns:
        List of Lead objects if a valid matching checkpoint exists, None otherwise.
    """
    if not _CHECKPOINT_PATH.exists():
        return None

    try:
        data = json.loads(_CHECKPOINT_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Checkpoint file unreadable — starting fresh: %s", exc)
        return None

    # Hash guard: reject checkpoints from a different ICP
    if data.get("icp_hash") != _icp_hash(icp_text):
        logger.debug("Checkpoint ICP hash mismatch — ignoring stale checkpoint.")
        return None

    try:
        leads = [Lead(**d) for d in data.get("leads", [])]
        logger.info("Checkpoint loaded: %d leads from previous run.", len(leads))
        return leads
    except Exception as exc:
        logger.warning("Checkpoint deserialization failed — starting fresh: %s", exc)
        return None


def clear_checkpoint() -> None:
    """
    Delete the checkpoint file after a successful pipeline run.

    Silently ignores missing-file errors — if the checkpoint was never created
    (e.g. dry-run or very fast run), there's nothing to clean up.
    """
    try:
        _CHECKPOINT_PATH.unlink(missing_ok=True)
        logger.debug("Checkpoint cleared.")
    except Exception as exc:
        logger.warning("Checkpoint clear failed (non-fatal): %s", exc)
