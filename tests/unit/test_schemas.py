# test_schemas.py — Validates ICP and Lead schema parsing.

import pytest
from pydantic import ValidationError

from src.schemas.icp import ICPInput
from src.schemas.lead import Lead


def test_icp_input_valid(sample_icp):
    assert sample_icp.company_size_min == 50
    assert sample_icp.company_size_max == 200
    assert "HR Director" in sample_icp.target_roles


def test_icp_input_min_score_default():
    icp = ICPInput(
        raw_text="test",
        target_roles=["HR"],
        company_size_min=10,
        company_size_max=100,
        industries=["tech"],
        geographies=["Spain"],
        buying_signals=[],
        exclude_keywords=[],
    )
    assert icp.min_fit_score == 6


def test_icp_score_clamped():
    with pytest.raises(ValidationError):
        ICPInput(
            raw_text="test",
            target_roles=[],
            company_size_min=10,
            company_size_max=100,
            industries=[],
            geographies=[],
            buying_signals=[],
            exclude_keywords=[],
            min_fit_score=15,  # out of range
        )


def test_lead_nullable_fields():
    lead = Lead(business="Acme", date="2026-01-01", source_url="https://example.com")
    assert lead.email is None
    assert lead.phone is None
    assert lead.first is None


def test_lead_requires_business():
    with pytest.raises(ValidationError):
        Lead(date="2026-01-01", source_url="https://example.com")  # missing business
