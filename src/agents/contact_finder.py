# agents/contact_finder.py — Pass 2 agent: find a named contact for a company.
#
# Strategy: Tavily LinkedIn snippet extraction (NO crawl).
#
# LinkedIn profiles are auth-walled — crawl4ai can't access them. But Tavily
# returns search snippets that look like:
#   "Ana García · HR Director at Capchase · Barcelona · linkedin.com/in/anagarcia"
# All the data we need is in the snippet itself. We never need to load the page.
#
# 3-TIER FALLBACK — mirrors the real buying hierarchy at 50-200 person companies:
#   Tier 1 "hr"         → ICP target roles (HR Director, Head of People...)
#                          Best contact: feels the pain, drives adoption.
#   Tier 2 "operations" → COO / VP Operations
#                          Often owns HR at this company size. Cares about efficiency.
#   Tier 3 "leadership" → CEO / Founder
#                          Final decision maker. Involved in tooling at this scale.
#
# We try each tier in order and stop as soon as we find a match (early exit).
# The tier is returned alongside the contact so outreach can be personalized.

import logging

from src.config import settings
from src.llm import call_llm_json
from src.pipeline.searcher import search_one
from src.schemas.company import CompanyLead
from src.schemas.icp import ICPInput

logger = logging.getLogger(__name__)

# Fallback roles — stable business logic, not config.
# Tier 1 is built dynamically from icp.target_roles (varies per ICP).
_OPERATIONS_ROLES = ["COO", "VP Operations", "Chief Operating Officer", "VP People & Operations"]
_LEADERSHIP_ROLES = ["CEO", "Founder", "Co-founder", "Managing Director", "General Manager"]

# Structured output schema — strict: True compatible.
# All fields required; contact fields are nullable when found: false.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "found":    {"type": "boolean"},
        "first":    {"type": ["string", "null"]},
        "last":     {"type": ["string", "null"]},
        "title":    {"type": ["string", "null"]},   # job title e.g. "HR Director", "CEO"
        "linkedin": {"type": ["string", "null"]},
    },
    "required": ["found", "first", "last", "title", "linkedin"],
    "additionalProperties": False,
}

_SYSTEM = (
    "You are a B2B sales researcher extracting contact information from web search results. "
    "Sources may include LinkedIn profiles, company team pages, press releases, or conference bios."
)

_PROMPT_TEMPLATE = """You are looking for a decision-maker at the company "{business}" who matches this role profile.

Target roles: {roles}

Below are web search results. Each result may contain a name, title, company, and LinkedIn URL.
Sources may be LinkedIn profiles, company /team or /about pages, press releases, or speaker bios.

Search results:
{snippets}

Instructions:
- Find the person who best matches the target roles AND works at "{business}".
- Extract their first name, last name, job title, and LinkedIn profile URL.
- The LinkedIn URL may appear in the result URL itself, in the snippet text, or not at all.
- If no LinkedIn URL is found but the person is clearly identified, set linkedin to null.
- If no matching person is found across all results, return {{"found": false}}.
- Use only information explicitly present in the results — do not invent data.

Return JSON:
{{
  "found": true,
  "first": "Ana",
  "last": "García",
  "title": "HR Director",
  "linkedin": "https://linkedin.com/in/anagarcia"
}}
"""


async def _search_tier(
    company_name: str,
    roles: list[str],
    max_results: int,
) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Search LinkedIn snippets for a contact matching any of the given roles at this company.

    Single-responsibility helper — handles ONE tier search end-to-end:
      build query → Tavily → format snippets → LLM extract → return contact or None.

    Args:
        company_name: Company to search within (used in query + LLM prompt).
        roles:        Role titles to search for (e.g. ["HR Director", "Head of People"]).
        max_results:  Max Tavily results to fetch for this tier.

    Returns:
        (first, last, title, linkedin_url) if found, (None, None, None, None) if not.
    """
    # Open web query: no site: restriction — finds LinkedIn profiles, team pages, press bios.
    # "linkedin OR team OR about" biases toward people-profile pages without excluding others.
    # Capping roles at 4 keeps the query clean; OR-joining searches all role variants at once.
    roles_query = " OR ".join(f'"{r}"' for r in roles[:4])
    query = f'"{company_name}" ({roles_query}) linkedin OR team OR about'

    logger.debug("Tier search query: %s", query)

    results = await search_one(query, max_results=max_results)
    if not results:
        return None, None, None, None

    # Format snippets for batch LLM call — all in one request, not per snippet
    snippets_text = "\n\n".join(
        f"[{i+1}] URL: {r.get('url', '')}\n"
        f"    Title: {r.get('title', '')}\n"
        f"    Snippet: {r.get('content', r.get('snippet', ''))}"
        for i, r in enumerate(results)
    )

    prompt = _PROMPT_TEMPLATE.format(
        business=company_name,
        roles=", ".join(roles),
        snippets=snippets_text,
    )

    data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)

    if not data.get("found"):
        return None, None, None, None

    return (
        data.get("first") or None,
        data.get("last") or None,
        data.get("title") or None,
        data.get("linkedin") or None,
    )


async def find_contact(
    company: CompanyLead,
    icp: ICPInput,
) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    """
    Find a named contact for a company using LinkedIn snippet search.

    Tries 3 tiers in order, stopping as soon as a contact is found:
      1. ICP target roles  (HR Director, Head of People...)  → tier="hr"
      2. Operations roles  (COO, VP Operations...)           → tier="operations"
      3. Leadership roles  (CEO, Founder...)                 → tier="leadership"

    Pass 2 agent — NO page crawling. Reads Tavily snippets only.

    Args:
        company: The company to find a contact for (from Pass 1).
        icp:     Parsed ICP — Tier 1 roles come from icp.target_roles.

    Returns:
        5-tuple: (first, last, linkedin_url, contact_tier, job_title).
        All None if no contact found across all tiers.
    """
    max_results = settings.max_contact_searches

    # Tier 1 — ICP target roles (the ideal champion: HR Director, Head of People...)
    first, last, title, linkedin = await _search_tier(company.business, icp.target_roles, max_results)
    if first or last:
        logger.info("Contact found [hr tier]: %s %s at %s", first, last, company.business)
        return first, last, linkedin, "hr", title

    # Tier 2 — Operations (COO often owns HR in a 50-200 person company)
    logger.debug("No HR contact found for '%s', trying operations tier...", company.business)
    first, last, title, linkedin = await _search_tier(company.business, _OPERATIONS_ROLES, max_results)
    if first or last:
        logger.info("Contact found [operations tier]: %s %s at %s", first, last, company.business)
        return first, last, linkedin, "operations", title

    # Tier 3 — Leadership (CEO/Founder — final decision maker at this company size)
    logger.debug("No operations contact found for '%s', trying leadership tier...", company.business)
    first, last, title, linkedin = await _search_tier(company.business, _LEADERSHIP_ROLES, max_results)
    if first or last:
        logger.info("Contact found [leadership tier]: %s %s at %s", first, last, company.business)
        return first, last, linkedin, "leadership", title

    logger.debug("No contact found across all tiers for '%s'", company.business)
    return None, None, None, None, None
