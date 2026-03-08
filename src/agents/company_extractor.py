# agents/company_extractor.py — Pass 1 agent: page content → CompanyLead | None.
#
# Single Responsibility: this agent ONLY identifies the company.
# It does NOT look for a named contact — that's contact_finder's job (Pass 2).
#
# Why separate from lead_extractor? Company-discovery pages (news, directories,
# funding announcements) contain company info but rarely named HR decision-makers.
# Trying to extract both in one pass was causing the low contact-rate problem.
#
# Enrichment: alongside basic identity (name, website, location), the LLM also
# extracts estimated_size, funding_stage, and growth_signals from the same page
# content at zero extra cost. These feed the multi-dimensional ICP scorer.

import logging

from src.llm import call_llm_json
from src.schemas.company import CompanyLead
from src.schemas.icp import ICPInput

logger = logging.getLogger(__name__)

# Structured output schema — strict: True compatible.
# All fields required; optional ones use ["string", "null"] for nullable typing.
# maxLength on website prevents unterminated JSON from LLMs appending URL fragments.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "found":          {"type": "boolean"},
        "business":       {"type": ["string", "null"]},
        "website":        {"type": ["string", "null"], "maxLength": 80},
        "place_of_work":  {"type": ["string", "null"]},
        "estimated_size": {"type": ["string", "null"]},
        "funding_stage":  {"type": ["string", "null"]},
        "growth_signals": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "found", "business", "website", "place_of_work",
        "estimated_size", "funding_stage", "growth_signals",
    ],
    "additionalProperties": False,
}

_SYSTEM = "You are a B2B data extraction specialist. Extract structured company information from web page content."

_PROMPT_TEMPLATE = """Extract the main company from this web page that matches the ICP below.

ICP (Ideal Customer Profile):
{icp_text}

Industries: {industries}
Geographies: {geographies}
Company size: {size_min}–{size_max} employees

Web page URL: {url}
Web page content:
{content}

Instructions:
- Identify ONE company that best matches the ICP.
- If the page is about a single company, that company is the target.
- If the page is a list/article/directory of multiple companies (e.g. "top 10 agencies"),
  pick the FIRST company in the list that matches the ICP.
- If no company matching the ICP can be found, return {{"found": false}}.
- Do NOT extract person names or contacts — company data only.

Field rules:
- "business": the company's official name.
- "website": the company's ROOT DOMAIN only (e.g. "https://company.com").
  NEVER use the URL of the page you are reading. NEVER include paths, anchors,
  query params, or tracking codes. Set null if unknown.
- "place_of_work": "CompanyName, City, Country" or null if not mentioned.
- "estimated_size": headcount bucket from the content — "1-50", "50-200", "200-500",
  or "500+". Set null if not mentioned.
- "funding_stage": if mentioned — "bootstrapped", "seed", "series-a", "series-b+",
  or "public". Set null if not mentioned.
- "growth_signals": list of observable signals of growth or buying intent found in
  the content. Examples: "hiring HR roles", "raised Series A", "expanding team",
  "opening new office", "mentioned people challenges", "L&D investment".
  Return [] if nothing detected.

Return JSON:
{{
  "found": true,
  "business": "Company Name",
  "website": "https://company.com",
  "place_of_work": "CompanyName, City, Country",
  "estimated_size": "50-200",
  "funding_stage": "series-a",
  "growth_signals": ["hiring HR roles", "raised Series A"]
}}
"""


async def extract_company(
    page_content: str,
    url: str,
    icp: ICPInput,
) -> CompanyLead | None:
    """
    Extract company information from a crawled page.

    Pass 1 agent — company data only, no person lookup.
    Also extracts enrichment signals (size, funding, growth) for the scorer.

    Args:
        page_content: Raw text content from the crawled page.
        url:          Source URL (used in prompt for context + stored in result).
        icp:          Parsed ICP for filtering relevance.

    Returns:
        CompanyLead if a matching company is found, None otherwise.
    """
    # Skip empty pages early — no LLM call needed
    if not page_content or not page_content.strip():
        logger.debug("Skipping empty page: %s", url)
        return None

    prompt = _PROMPT_TEMPLATE.format(
        icp_text=icp.raw_text,
        industries=", ".join(icp.industries),
        geographies=", ".join(icp.geographies),
        size_min=icp.company_size_min,
        size_max=icp.company_size_max,
        url=url,
        # Truncate at 4000 chars — LLM doesn't need the full page
        content=page_content[:4000],
    )

    data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)

    if not data.get("found"):
        logger.debug("No matching company found on: %s", url)
        return None

    business = data.get("business", "").strip()
    if not business:
        logger.debug("Company name empty in LLM response for: %s", url)
        return None

    # Sanitize website: LLMs sometimes append breadcrumbs/markdown after the URL.
    # Take only the first whitespace-delimited token — a clean URL has no spaces.
    raw_website = data.get("website") or None
    website = raw_website.split()[0] if raw_website else None

    logger.debug("Extracted company '%s' from %s", business, url)
    return CompanyLead(
        business=business,
        website=website,
        place_of_work=data.get("place_of_work") or None,
        source_url=url,
        estimated_size=data.get("estimated_size") or None,
        funding_stage=data.get("funding_stage") or None,
        growth_signals=data.get("growth_signals") or [],
    )
