# pipeline/seen_tracker.py — Persists company names across pipeline runs.
#
# Problem: without this, every run re-discovers the same companies and re-searches
# for their contacts, wasting Tavily quota and producing duplicate CSV rows.
#
# Solution: maintain a JSON file with all previously discovered company names.
# Before Pass 2, filter out companies already in the file.
# After a successful run, append the new ones.
#
# Fuzzy matching (same threshold as deduplicator.py) handles name variations:
#   "Acme Corp" seen before → "Acme Corporation" found today → skipped.
#
# The file is human-readable JSON — you can inspect or manually edit it.
# To reset (start fresh), simply delete the file.

import json
import logging
from pathlib import Path

from thefuzz import fuzz

logger = logging.getLogger(__name__)

# Same threshold used in deduplicator.py — keep consistent across the pipeline
_SIMILARITY_THRESHOLD = 85


class SeenTracker:
    """
    Persistent store of company names discovered in previous runs.

    Backed by a JSON file (list of lowercased names).
    Uses the same fuzzy matching as the within-run deduplicator.
    """

    def __init__(self, path: str) -> None:
        self._path = Path(path)
        self._names: list[str] = self._load()
        logger.debug("SeenTracker loaded %d company names from %s", len(self._names), path)

    def _load(self) -> list[str]:
        """Load names from JSON file. Returns [] if file doesn't exist or is corrupt."""
        if not self._path.exists():
            return []
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not read seen_companies file (%s) — starting fresh.", exc)
            return []

    def _is_fuzzy_match(self, name: str) -> bool:
        """Check if name fuzzy-matches any stored name (same logic as deduplicator)."""
        a = name.lower().strip()
        for stored in self._names:
            similarity = max(fuzz.token_sort_ratio(a, stored), fuzz.partial_ratio(a, stored))
            if similarity >= _SIMILARITY_THRESHOLD:
                return True
        return False

    def is_seen(self, business: str) -> bool:
        """Return True if this company was discovered in a previous run."""
        return self._is_fuzzy_match(business)

    def filter_new(self, companies: list) -> list:
        """
        Filter a list of CompanyLead objects, returning only ones not seen before.

        Args:
            companies: List of CompanyLead from Pass 1.

        Returns:
            Subset of companies not in the seen file.
        """
        new = [c for c in companies if not self._is_fuzzy_match(c.business)]
        skipped = len(companies) - len(new)
        if skipped:
            logger.info("SeenTracker: skipped %d already-seen companies, %d new.", skipped, len(new))
        return new

    def seed(self, names: list[str]) -> None:
        """Pre-populate the tracker with names from an external source (e.g. CRM sheet).

        These names are NOT persisted to disk — they stay in-memory only for this run.
        They participate in filter_new() fuzzy matching exactly like names loaded from
        seen_companies.json, so Pass 1 will skip matching companies.

        Use this to prevent the pipeline from re-researching companies already in the
        CRM even if they're not in seen_companies.json (e.g. after a fresh install or
        a manual seen-file reset).

        Args:
            names: Lowercased company names from an external source (e.g. CRM rows).
        """
        added = 0
        for name in names:
            normalized = name.lower().strip()
            if not self._is_fuzzy_match(normalized):
                self._names.append(normalized)
                added += 1
        if added:
            logger.info("SeenTracker: seeded %d companies from external source (not persisted).", added)

    def add_and_save(self, businesses: list[str]) -> None:
        """
        Add new company names to the tracker and persist to disk.

        Only adds names that aren't already in the file (prevents bloat).

        Args:
            businesses: List of company names from the current run.
        """
        added = 0
        for name in businesses:
            normalized = name.lower().strip()
            if not self._is_fuzzy_match(name):
                self._names.append(normalized)
                added += 1

        if added:
            try:
                self._path.write_text(
                    json.dumps(self._names, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                logger.info("SeenTracker: saved %d new companies (total: %d).", added, len(self._names))
            except OSError as exc:
                logger.warning("Could not write seen_companies file: %s", exc)

    @property
    def count(self) -> int:
        """Total number of tracked company names."""
        return len(self._names)
