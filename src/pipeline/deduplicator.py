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


def _different_named_contacts(a: Lead, b: Lead) -> bool:
    """
    Return True if both leads have a named contact AND the names are clearly different.

    Used to protect multi-threaded contacts from being deduplicated out.
    Two rows for "TravelPerk" with Ana García (CPO) and Marta López (HR Director)
    are intentional — they must survive dedup.

    Two rows for "TravelPerk" with both blank contacts, or both pointing to the
    same person found via two different search paths, should still be collapsed.
    """
    # If either lead has no contact at all, they're not "different named contacts"
    if not (a.first or a.last) or not (b.first or b.last):
        return False

    name_a = f"{a.first or ''} {a.last or ''}".lower().strip()
    name_b = f"{b.first or ''} {b.last or ''}".lower().strip()

    # Fuzzy compare the names — same threshold as company dedup
    return fuzz.token_sort_ratio(name_a, name_b) < SIMILARITY_THRESHOLD


def deduplicate(leads: list[Lead]) -> list[Lead]:
    """
    Remove duplicate leads based on fuzzy company name similarity.

    Multi-thread aware: two leads for the same company with DIFFERENT named
    contacts are intentional (CPO + HR Director) and are kept as separate rows.
    Only genuine duplicates — same company + same person (or both blank) — are
    collapsed, keeping the higher-scored lead.

    Args:
        leads: Raw list of leads (may contain duplicates).

    Returns:
        Deduplicated list, sorted by icp_fit_score descending.
    """
    if not leads:
        return []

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
                # Same company — but are these different people from a multi-thread search?
                # If so, skip dedup and let both rows through.
                if _different_named_contacts(candidate, existing):
                    logger.debug(
                        "Same company '%s' but different contacts ('%s %s' vs '%s %s') — keeping both.",
                        candidate.business,
                        candidate.first, candidate.last,
                        existing.first, existing.last,
                    )
                    # Don't set matched=True — let the candidate be appended below
                    continue

                # Genuine duplicate — keep the higher-scored lead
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
