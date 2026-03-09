# test_agents.py — Unit tests for all agents with mocked LLM calls.
# Pattern: patch `src.llm.call_llm_json` to avoid real API calls.
#          patch `src.pipeline.searcher.search_one` for contact_finder tests.

import json
import pytest
from unittest.mock import AsyncMock, patch

from src.agents.icp_parser import parse_icp
from src.agents.query_generator import generate_queries
from src.agents.snippet_filter import filter_snippets
from src.agents.lead_extractor import extract_lead
from src.agents.icp_scorer import score_lead
from src.agents.company_extractor import extract_company
from src.agents.contact_finder import find_contact, find_contacts_multi, should_multi_thread
from src.schemas.company import CompanyLead


# ── ICP Parser ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_parse_icp_returns_structured(sample_icp):
    mock_response = {
        "target_roles": ["HR Director"],
        "company_size_min": 50,
        "company_size_max": 200,
        "industries": ["technology"],
        "geographies": ["Spain"],
        "buying_signals": ["hiring L&D"],
        "exclude_keywords": ["agency"],
        "min_fit_score": 6,
    }
    with patch("src.agents.icp_parser.call_llm_json", new=AsyncMock(return_value=mock_response)):
        result = await parse_icp("HR Directors at tech companies in Spain")
    assert result.target_roles == ["HR Director"]
    assert result.company_size_min == 50
    assert result.raw_text == "HR Directors at tech companies in Spain"


# ── Query Generator ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_generate_queries_returns_list(sample_icp):
    mock_response = {"queries": ["query 1", "query 2", "query 3"]}
    with patch("src.agents.query_generator.call_llm_json", new=AsyncMock(return_value=mock_response)):
        result = await generate_queries(sample_icp)
    assert len(result) == 3
    assert all(isinstance(q, str) for q in result)


@pytest.mark.asyncio
async def test_generate_queries_raises_on_empty(sample_icp):
    with patch("src.agents.query_generator.call_llm_json", new=AsyncMock(return_value={"queries": []})):
        with pytest.raises(RuntimeError, match="empty"):
            await generate_queries(sample_icp)


# ── Snippet Filter ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_filter_snippets_returns_urls(sample_icp):
    results = [
        {"url": "https://a.com", "title": "HR Director job", "snippet": "Tech company Barcelona"},
        {"url": "https://b.com", "title": "Irrelevant", "snippet": "Dog food recipes"},
    ]
    mock_response = {"relevant_indices": [0]}
    with patch("src.agents.snippet_filter.call_llm_json", new=AsyncMock(return_value=mock_response)):
        urls = await filter_snippets(results, sample_icp)
    assert urls == ["https://a.com"]


@pytest.mark.asyncio
async def test_filter_snippets_empty_input(sample_icp):
    result = await filter_snippets([], sample_icp)
    assert result == []


# ── Lead Extractor ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_extract_lead_found(sample_icp):
    mock_response = {
        "found": True,
        "business": "TechCorp SL",
        "first": "Ana",
        "last": "García",
        "linkedin": "https://linkedin.com/in/anagarcia",
        "website": "https://techcorp.es",
        "place_of_work": "TechCorp SL, Barcelona",
    }
    with patch("src.agents.lead_extractor.call_llm_json", new=AsyncMock(return_value=mock_response)):
        lead = await extract_lead("page content here", "https://example.com", sample_icp)
    assert lead is not None
    assert lead.business == "TechCorp SL"
    assert lead.first == "Ana"


@pytest.mark.asyncio
async def test_extract_lead_not_found(sample_icp):
    with patch("src.agents.lead_extractor.call_llm_json", new=AsyncMock(return_value={"found": False})):
        lead = await extract_lead("irrelevant page", "https://example.com", sample_icp)
    assert lead is None


@pytest.mark.asyncio
async def test_extract_lead_empty_content(sample_icp):
    lead = await extract_lead("", "https://example.com", sample_icp)
    assert lead is None


# ── ICP Scorer ────────────────────────────────────────────────────────────────
# score_lead now requires a CompanyLead for enrichment context — reuse sample_company.

# Multi-dimensional mock response: 4 dimension scores + reason.
# Final score = round(0.40*cf + 0.30*ct + 0.15*dc + 0.15*ist)
# For 8,8,8,8 → round(0.40*8 + 0.30*8 + 0.15*8 + 0.15*8) = round(8.0) = 8

@pytest.mark.asyncio
async def test_score_lead_returns_score(sample_lead, sample_icp, sample_company):
    mock_response = {
        "company_fit": 8, "contact_fit": 8, "data_confidence": 8, "intent_signals": 8,
        "reason": "Strong match on all ICP criteria.",
    }
    with patch("src.agents.icp_scorer.call_llm_json", new=AsyncMock(return_value=mock_response)):
        score, reason = await score_lead(sample_lead, sample_icp, sample_company)
    assert score == 8
    assert "match" in reason.lower()
    # Reason should now include dimensional breakdown
    assert "company=" in reason


@pytest.mark.asyncio
async def test_score_lead_clamped(sample_lead, sample_icp, sample_company):
    # LLM returns out-of-range scores — each dimension is clamped before weighted sum
    mock_response = {
        "company_fit": 99, "contact_fit": 99, "data_confidence": 99, "intent_signals": 99,
        "reason": "Perfect.",
    }
    with patch("src.agents.icp_scorer.call_llm_json", new=AsyncMock(return_value=mock_response)):
        score, _ = await score_lead(sample_lead, sample_icp, sample_company)
    assert score == 10


@pytest.mark.asyncio
async def test_score_lead_fails_gracefully(sample_lead, sample_icp, sample_company):
    with patch("src.agents.icp_scorer.call_llm_json", side_effect=RuntimeError("API down")):
        score, reason = await score_lead(sample_lead, sample_icp, sample_company)
    assert score == 0
    assert reason == "Scoring failed"


# ── Company Extractor ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_extract_company_found(sample_icp):
    mock_response = {
        "found": True,
        "business": "TechCorp SL",
        "website": "https://techcorp.es",
        "place_of_work": "TechCorp SL, Barcelona",
    }
    with patch("src.agents.company_extractor.call_llm_json", new=AsyncMock(return_value=mock_response)):
        company = await extract_company("page content here", "https://example.com", sample_icp)
    assert company is not None
    assert company.business == "TechCorp SL"
    assert company.website == "https://techcorp.es"
    assert company.source_url == "https://example.com"


@pytest.mark.asyncio
async def test_extract_company_not_found(sample_icp):
    with patch("src.agents.company_extractor.call_llm_json", new=AsyncMock(return_value={"found": False})):
        company = await extract_company("irrelevant page", "https://example.com", sample_icp)
    assert company is None


@pytest.mark.asyncio
async def test_extract_company_empty_content(sample_icp):
    # Should return None without calling LLM when content is empty
    company = await extract_company("", "https://example.com", sample_icp)
    assert company is None


# ── Contact Finder ────────────────────────────────────────────────────────────

@pytest.fixture
def sample_company() -> CompanyLead:
    return CompanyLead(
        business="TechCorp SL",
        website="https://techcorp.es",
        place_of_work="TechCorp SL, Barcelona",
        source_url="https://example.com",
    )


@pytest.mark.asyncio
async def test_find_contact_extracts_from_snippet(sample_company, sample_icp):
    mock_snippets = [
        {
            "url": "https://linkedin.com/in/anagarcia",
            "title": "Ana García - HR Director at TechCorp SL",
            "content": "Ana García · HR Director at TechCorp SL · Barcelona",
        }
    ]
    mock_llm = {"found": True, "first": "Ana", "last": "García", "title": "HR Director", "linkedin": "https://linkedin.com/in/anagarcia"}

    with patch("src.agents.contact_finder.search_one", new=AsyncMock(return_value=mock_snippets)):
        with patch("src.agents.contact_finder.call_llm_json", new=AsyncMock(return_value=mock_llm)):
            first, last, linkedin, tier, title = await find_contact(sample_company, sample_icp)

    assert first == "Ana"
    assert last == "García"
    assert "anagarcia" in linkedin
    assert tier == "hr"  # found at first tier
    assert title == "HR Director"


@pytest.mark.asyncio
async def test_find_contact_no_results(sample_company, sample_icp):
    # Tavily returns nothing on ALL tiers → gracefully return (None, None, None, None)
    with patch("src.agents.contact_finder.search_one", new=AsyncMock(return_value=[])):
        first, last, linkedin, tier, title = await find_contact(sample_company, sample_icp)

    assert first is None
    assert last is None
    assert linkedin is None
    assert tier is None
    assert title is None


@pytest.mark.asyncio
async def test_find_contact_llm_no_match(sample_company, sample_icp):
    mock_snippets = [{"url": "https://linkedin.com/in/someone", "title": "Someone", "content": "Unrelated"}]
    with patch("src.agents.contact_finder.search_one", new=AsyncMock(return_value=mock_snippets)):
        with patch("src.agents.contact_finder.call_llm_json", new=AsyncMock(return_value={"found": False})):
            first, last, linkedin, tier, title = await find_contact(sample_company, sample_icp)

    assert first is None
    assert last is None
    assert linkedin is None
    assert tier is None
    assert title is None


@pytest.mark.asyncio
async def test_find_contact_falls_back_to_operations(sample_company, sample_icp):
    # Tier 1 (HR) returns no results, Tier 2 (operations) finds COO
    mock_coo_snippets = [
        {
            "url": "https://linkedin.com/in/jordicoo",
            "title": "Jordi Puig - COO at TechCorp SL",
            "content": "Jordi Puig · COO at TechCorp SL · Barcelona",
        }
    ]
    mock_coo_llm = {"found": True, "first": "Jordi", "last": "Puig", "title": "COO", "linkedin": "https://linkedin.com/in/jordicoo"}

    # Tier 1 (hr) now fires 3 parallel cluster searches → 3 empty results needed.
    # Tier 2 (operations) fires 1 search → returns the COO snippet.
    search_results = [[], [], [], mock_coo_snippets]  # tier1×3=empty, tier2=hit
    with patch("src.agents.contact_finder.search_one", new=AsyncMock(side_effect=search_results)):
        with patch("src.agents.contact_finder.call_llm_json", new=AsyncMock(return_value=mock_coo_llm)):
            first, last, linkedin, tier, title = await find_contact(sample_company, sample_icp)

    assert first == "Jordi"
    assert last == "Puig"
    assert tier == "operations"
    assert title == "COO"


@pytest.mark.asyncio
async def test_find_contact_falls_back_to_leadership(sample_company, sample_icp):
    # Tiers 1 + 2 return no results, Tier 3 (leadership) finds CEO
    mock_ceo_snippets = [
        {
            "url": "https://linkedin.com/in/mariaceo",
            "title": "Maria Soler - CEO at TechCorp SL",
            "content": "Maria Soler · CEO & Founder at TechCorp SL · Barcelona",
        }
    ]
    mock_ceo_llm = {"found": True, "first": "Maria", "last": "Soler", "title": "CEO", "linkedin": "https://linkedin.com/in/mariaceo"}

    # Tier 1 fires 3 cluster searches, tier 2 fires 1, tier 3 fires 1 → 5 total.
    search_results = [[], [], [], [], mock_ceo_snippets]  # tier1×3=empty, tier2=empty, tier3=hit
    with patch("src.agents.contact_finder.search_one", new=AsyncMock(side_effect=search_results)):
        with patch("src.agents.contact_finder.call_llm_json", new=AsyncMock(return_value=mock_ceo_llm)):
            first, last, linkedin, tier, title = await find_contact(sample_company, sample_icp)

    assert first == "Maria"
    assert last == "Soler"
    assert tier == "leadership"
    assert title == "CEO"


# ── should_multi_thread ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_should_multi_thread_true(sample_company, sample_icp):
    # All rubric dimensions scored at 7 → avg 7.0 → above default threshold 6.0 → True
    mock_response = {
        "company_size": 7, "growth_trajectory": 7, "org_complexity": 7,
        "strategic_value": 7, "outreach_uplift": 7,
        "reasoning": "Large funded company with multiple HR roles.",
    }
    with patch("src.agents.contact_finder.call_llm_json", new=AsyncMock(return_value=mock_response)):
        result = await should_multi_thread(sample_company, sample_icp)
    assert result is True


@pytest.mark.asyncio
async def test_should_multi_thread_false(sample_company, sample_icp):
    # All rubric dimensions scored at 3 → avg 3.0 → below threshold 6.0 → False
    mock_response = {
        "company_size": 3, "growth_trajectory": 3, "org_complexity": 3,
        "strategic_value": 3, "outreach_uplift": 3,
        "reasoning": "Small bootstrapped startup, single HR generalist likely.",
    }
    with patch("src.agents.contact_finder.call_llm_json", new=AsyncMock(return_value=mock_response)):
        result = await should_multi_thread(sample_company, sample_icp)
    assert result is False


@pytest.mark.asyncio
async def test_should_multi_thread_llm_failure_defaults_false(sample_company, sample_icp):
    # LLM error → graceful fallback to False (single contact mode)
    with patch("src.agents.contact_finder.call_llm_json", side_effect=RuntimeError("API down")):
        result = await should_multi_thread(sample_company, sample_icp)
    assert result is False


# ── find_contacts_multi ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_find_contacts_multi_returns_multiple(sample_company, sample_icp):
    # Snippets found, LLM returns 2 contacts → 2-element list with tier="hr"
    mock_snippets = [{"url": "https://linkedin.com/in/anagarcia", "title": "Ana García - CPO", "content": "Ana García · CPO at TechCorp SL"}]
    mock_llm = {
        "contacts": [
            {"first": "Ana", "last": "García", "title": "CPO", "linkedin": "https://linkedin.com/in/anagarcia"},
            {"first": "Marta", "last": "López", "title": "HR Director", "linkedin": None},
        ]
    }
    # Tier 1 fires 3 cluster searches → all return the same snippet pool
    with patch("src.agents.contact_finder.search_one", new=AsyncMock(return_value=mock_snippets)):
        with patch("src.agents.contact_finder.call_llm_json", new=AsyncMock(return_value=mock_llm)):
            results = await find_contacts_multi(sample_company, sample_icp)

    assert len(results) == 2
    assert results[0][0] == "Ana"   # first
    assert results[0][4] == "CPO"   # title
    assert results[0][3] == "hr"    # tier
    assert results[1][0] == "Marta"


@pytest.mark.asyncio
async def test_find_contacts_multi_empty_pool_falls_back_to_single(sample_company, sample_icp):
    # Tavily returns nothing for all clusters → falls back to find_contact() single path
    # find_contact() also gets empty snippets → returns (None, None, None, None, None)
    with patch("src.agents.contact_finder.search_one", new=AsyncMock(return_value=[])):
        results = await find_contacts_multi(sample_company, sample_icp)

    # Should return the "no contact" sentinel, not crash or return empty list
    assert len(results) == 1
    assert results[0] == (None, None, None, None, None)
