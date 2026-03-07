# conftest.py — Shared pytest fixtures.

import pytest
from src.schemas.icp import ICPInput
from src.schemas.lead import Lead


@pytest.fixture
def sample_icp() -> ICPInput:
    return ICPInput(
        raw_text="HR Directors at 50-200 person tech companies in Spain",
        target_roles=["HR Director", "Head of People"],
        company_size_min=50,
        company_size_max=200,
        industries=["technology", "SaaS"],
        geographies=["Spain", "Barcelona"],
        buying_signals=["hiring L&D roles", "recently funded"],
        exclude_keywords=["recruiting agency"],
        min_fit_score=6,
    )


@pytest.fixture
def sample_lead() -> Lead:
    return Lead(
        business="TechCorp SL",
        first="Ana",
        last="García",
        linkedin="https://linkedin.com/in/anagarcia",
        website="https://techcorp.es",
        place_of_work="TechCorp SL, Barcelona",
        date="2026-03-06",
        source_url="https://linkedin.com/company/techcorp",
        icp_fit_score=8,
        icp_fit_reason="Matches all ICP criteria — Barcelona tech company, HR Director role.",
    )
