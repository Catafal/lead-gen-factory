# agents/lead_extractor.py — Extracts a structured lead from a crawled page.
#
# Each crawled page is sent to the LLM with the ICP context. The LLM looks for
# a decision maker + company that matches the ICP and returns structured JSON.
# Returns None if the page doesn't contain a usable lead — never raises on "no lead".

import logging

from src.llm import call_llm_json
from src.schemas.icp import ICPInput
from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Structured output schema — strict: True compatible.
# All fields required; optional contact fields are nullable (["type", "null"]).
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "found":         {"type": "boolean"},
        "business":      {"type": ["string", "null"]},
        "first":         {"type": ["string", "null"]},
        "last":          {"type": ["string", "null"]},
        "linkedin":      {"type": ["string", "null"]},
        "website":       {"type": ["string", "null"]},
        "place_of_work": {"type": ["string", "null"]},
    },
    "required": ["found", "business", "first", "last", "linkedin", "website", "place_of_work"],
    "additionalProperties": False,
}

_SYSTEM = "You are an expert B2B sales researcher. Extract lead information from web pages."

_PROMPT_TEMPLATE = """
Extract a B2B lead from the page content below. You are looking for decision makers
at companies that match this ICP:

{icp_text}

Roles to prioritize: {roles}
Company size: {size_min}–{size_max} employees
Industries: {industries}
Geographies: {geographies}

Page URL: {url}

Page content:
{content}

Return a JSON object. If you find a usable lead, fill all available fields:
{{
  "found": true,
  "business": "Company name",
  "first": "First name or null",
  "last": "Last name or null",
  "linkedin": "LinkedIn profile URL or null",
  "website": "Company website URL or null",
  "place_of_work": "Company name + city/country or null"
}}

If the page does NOT contain a useful lead matching the ICP, return:
{{"found": false}}

Rules:
- Only extract ONE lead per page (the best match)
- Prefer decision makers with matching roles (HR, People, L&D)
- Set fields to null if not found — do NOT invent information
- Return ONLY the JSON object
"""


async def extract_lead(page_content: str, url: str, icp: ICPInput) -> Lead | None:
    """
    Extract a structured lead from crawled page content.

    Args:
        page_content: Clean markdown content from crawl4ai.
        url:          The URL this content came from (stored for provenance).
        icp:          Parsed ICP for role/industry/geo matching.

    Returns:
        A Lead with extracted fields, or None if no usable lead was found.
        icp_fit_score is left at 0 — filled by icp_scorer in the next stage.
    """
    if not page_content or not page_content.strip():
        return None

    # Truncate very long pages — LLMs work better with focused content
    content_excerpt = page_content[:8000] if len(page_content) > 8000 else page_content

    prompt = _PROMPT_TEMPLATE.format(
        icp_text=icp.raw_text,
        roles=", ".join(icp.target_roles),
        size_min=icp.company_size_min,
        size_max=icp.company_size_max,
        industries=", ".join(icp.industries),
        geographies=", ".join(icp.geographies),
        url=url,
        content=content_excerpt,
    )

    try:
        data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)
    except RuntimeError as exc:
        logger.warning("Lead extraction failed for %s: %s", url, exc)
        return None

    if not data.get("found"):
        return None

    # Build Lead — source_url and date are injected here and in the runner
    try:
        lead = Lead(
            business=data.get("business", ""),
            first=data.get("first"),
            last=data.get("last"),
            linkedin=data.get("linkedin"),
            website=data.get("website"),
            place_of_work=data.get("place_of_work"),
            source_url=url,
            date="",  # filled by runner after all extraction is done
        )
    except Exception as exc:
        logger.warning("Lead schema validation failed for %s: %s", url, exc)
        return None

    # Reject leads without a business name — they're not usable
    if not lead.business:
        return None

    logger.debug("Lead extracted: %s | %s %s", lead.business, lead.first, lead.last)
    return lead
