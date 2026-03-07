# test_deduplicator.py — Pure function tests for fuzzy deduplication.
# No mocking needed — this module has no external dependencies.

from src.pipeline.deduplicator import deduplicate
from src.schemas.lead import Lead


def _make_lead(business: str, score: int = 5) -> Lead:
    return Lead(
        business=business,
        date="2026-03-06",
        source_url="https://example.com",
        icp_fit_score=score,
    )


def test_no_duplicates_unchanged():
    leads = [_make_lead("Acme"), _make_lead("Beta Corp"), _make_lead("Gamma SL")]
    result = deduplicate(leads)
    assert len(result) == 3


def test_exact_duplicate_removed():
    leads = [_make_lead("Acme Corp", score=5), _make_lead("Acme Corp", score=8)]
    result = deduplicate(leads)
    assert len(result) == 1
    assert result[0].icp_fit_score == 8  # higher score wins


def test_fuzzy_duplicate_removed():
    # "Acme Corporation" and "Acme Corp" should be considered the same
    leads = [_make_lead("Acme Corporation", score=7), _make_lead("Acme Corp", score=4)]
    result = deduplicate(leads)
    assert len(result) == 1
    assert result[0].icp_fit_score == 7


def test_sorted_by_score_descending():
    leads = [_make_lead("A", score=3), _make_lead("B", score=9), _make_lead("C", score=6)]
    result = deduplicate(leads)
    scores = [l.icp_fit_score for l in result]
    assert scores == sorted(scores, reverse=True)


def test_empty_list():
    assert deduplicate([]) == []
