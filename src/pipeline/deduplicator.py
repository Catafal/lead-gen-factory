# pipeline/deduplicator.py — Removes duplicate leads using fuzzy company name matching.
#
# Pure function — no LLM, no I/O. Easy to unit test.
#
# Why fuzzy? "Acme Corp", "Acme Corporation", "ACME" are the same company.
# Exact string match would miss these and pollute the output with duplicates.

import logging

from thefuzz import fuzz

from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Token-sort ratio handles word order differences: "Acme Corp" vs "Corp Acme"
SIMILARITY_THRESHOLD = 85  # 0-100, higher = stricter


def deduplicate(leads: list[Lead]) -> list[Lead]:
    """
    Remove duplicate leads based on fuzzy company name similarity.

    On collision (two leads for the same company), keep the one with
    the higher icp_fit_score. This ensures quality over quantity.

    Args:
        leads: Raw list of leads (may contain duplicates).

    Returns:
        Deduplicated list, sorted by icp_fit_score descending.
    """
    if not leads:
        return []

    # We build a list of "canonical" leads — one per unique company
    unique: list[Lead] = []

    for candidate in leads:
        matched = False
        for i, existing in enumerate(unique):
            a = candidate.business.lower()
            b = existing.business.lower()
            # Use max of both ratios: token_sort handles word order,
            # partial handles abbreviations ("Corp" inside "Corporation")
            similarity = max(fuzz.token_sort_ratio(a, b), fuzz.partial_ratio(a, b))
            if similarity >= SIMILARITY_THRESHOLD:
                # Duplicate found — keep the higher-scored lead
                if candidate.icp_fit_score > existing.icp_fit_score:
                    unique[i] = candidate
                    logger.debug(
                        "Replaced duplicate '%s' (score %d > %d)",
                        existing.business,
                        candidate.icp_fit_score,
                        existing.icp_fit_score,
                    )
                matched = True
                break

        if not matched:
            unique.append(candidate)

    removed = len(leads) - len(unique)
    if removed:
        logger.info("Deduplication: removed %d duplicates (%d → %d)", removed, len(leads), len(unique))

    # Sort best leads first
    return sorted(unique, key=lambda l: l.icp_fit_score, reverse=True)
