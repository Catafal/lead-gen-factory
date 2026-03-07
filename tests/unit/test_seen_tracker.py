# test_seen_tracker.py — Unit tests for cross-run company deduplication.
# No mocking needed — SeenTracker is pure Python with no external dependencies.
# File I/O uses tmp_path (pytest built-in fixture) for isolation.

import json
import pytest

from src.pipeline.seen_tracker import SeenTracker
from src.schemas.company import CompanyLead


def _make_company(business: str) -> CompanyLead:
    return CompanyLead(business=business, source_url="https://example.com")


# ── Basic persistence ──────────────────────────────────────────────────────────

def test_empty_tracker_on_missing_file(tmp_path):
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    assert tracker.count == 0


def test_saves_and_reloads(tmp_path):
    path = str(tmp_path / "seen.json")
    tracker = SeenTracker(path)
    tracker.add_and_save(["Acme Corp", "Beta SL"])

    # New instance — should reload from file
    tracker2 = SeenTracker(path)
    assert tracker2.count == 2
    assert tracker2.is_seen("Acme Corp")
    assert tracker2.is_seen("Beta SL")


def test_corrupt_file_starts_fresh(tmp_path):
    path = tmp_path / "seen.json"
    path.write_text("not valid json")
    tracker = SeenTracker(str(path))
    assert tracker.count == 0


# ── is_seen / fuzzy matching ──────────────────────────────────────────────────

def test_exact_match_seen(tmp_path):
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    tracker.add_and_save(["TechCorp SL"])
    assert tracker.is_seen("TechCorp SL")


def test_case_insensitive_match(tmp_path):
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    tracker.add_and_save(["techcorp sl"])
    assert tracker.is_seen("TechCorp SL")


def test_fuzzy_match_abbreviation(tmp_path):
    # "Acme Corp" stored, "Acme Corporation" queried → should match
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    tracker.add_and_save(["Acme Corp"])
    assert tracker.is_seen("Acme Corporation")


def test_different_company_not_seen(tmp_path):
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    tracker.add_and_save(["Acme Corp"])
    assert not tracker.is_seen("Beta Technologies")


# ── filter_new ────────────────────────────────────────────────────────────────

def test_filter_new_removes_seen(tmp_path):
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    tracker.add_and_save(["Acme Corp"])

    companies = [_make_company("Acme Corp"), _make_company("Beta SL")]
    new = tracker.filter_new(companies)

    assert len(new) == 1
    assert new[0].business == "Beta SL"


def test_filter_new_all_fresh(tmp_path):
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    companies = [_make_company("Alpha"), _make_company("Beta")]
    assert len(tracker.filter_new(companies)) == 2


def test_filter_new_all_seen(tmp_path):
    tracker = SeenTracker(str(tmp_path / "seen.json"))
    tracker.add_and_save(["Alpha", "Beta"])
    companies = [_make_company("Alpha"), _make_company("Beta")]
    assert tracker.filter_new(companies) == []


# ── add_and_save deduplication ────────────────────────────────────────────────

def test_add_does_not_duplicate(tmp_path):
    path = str(tmp_path / "seen.json")
    tracker = SeenTracker(path)
    tracker.add_and_save(["Acme Corp"])
    tracker.add_and_save(["Acme Corp"])  # add again
    assert tracker.count == 1
