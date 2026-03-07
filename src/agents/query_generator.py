# agents/query_generator.py — Generates company-discovery queries from the ICP.
#
# Pass 1 only. These queries find COMPANIES — not named contacts.
# Contact discovery (person queries) happens in Pass 2 via contact_finder.py.
#
# Query quality is the #1 factor in lead quality. This agent generates diverse
# queries targeting company-level sources: directories, news, job boards,
# funding announcements — NOT LinkedIn person profiles (that's Pass 2's job).

import logging

from src.llm import call_llm_json
from src.schemas.icp import ICPInput

logger = logging.getLogger(__name__)

# Structured output schema — a single array of query strings.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "queries": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["queries"],
    "additionalProperties": False,
}

_SYSTEM = "You are an expert B2B sales researcher who knows how to find companies on the internet."

_PROMPT_TEMPLATE = """
Generate 10 targeted search queries to find COMPANIES (not individuals) that match
this Ideal Customer Profile (ICP):

{icp_text}

Parsed ICP summary:
- Company size: {size_min}–{size_max} employees
- Industries: {industries}
- Geographies: {geographies}
- Buying signals: {signals}
- Exclude: {excludes}

Generate 10 diverse search queries focused on COMPANY DISCOVERY across these source types:
1. Spanish news/industry blogs about companies in the target sectors
2. Job boards (site:infojobs.net OR site:indeed.es) — companies hiring signals ICP fit
3. Funding/growth news (recently funded or fast-growing companies in Spain)
4. Industry association lists and rankings (e.g. site:asociacionmarketing.es)
5. Company "about" or "team" pages from target sector websites

AVOID these sources — they are JavaScript-rendered and cannot be scraped:
- clutch.co, g2.com, sortlist.com, crunchbase.com, capterra.com
- site:linkedin.com/company (LinkedIn company pages return no content when crawled)
- instagram.com, facebook.com, twitter.com

Rules:
- Target companies, NOT individuals — no "HR Director name at..." queries
- Each query should be specific and actionable — not generic
- Mix English and Spanish queries (target geography is Spain)
- Use advanced search operators where helpful (site:, "quotes", OR)
- Return ONLY a JSON object: {{"queries": ["query1", "query2", ...]}}

Think carefully — the more specific and varied the queries, the better the leads.
"""


async def generate_queries(icp: ICPInput) -> list[str]:
    """
    Generate 10 diverse search queries from the ICP.

    Args:
        icp: Parsed ICP with all structured fields.

    Returns:
        List of search query strings ready to pass to Tavily.

    Raises:
        RuntimeError: If the LLM fails or returns unexpected structure.
    """
    logger.info("Generating search queries...")

    prompt = _PROMPT_TEMPLATE.format(
        icp_text=icp.raw_text,
        size_min=icp.company_size_min,
        size_max=icp.company_size_max,
        industries=", ".join(icp.industries),
        geographies=", ".join(icp.geographies),
        signals=", ".join(icp.buying_signals),
        excludes=", ".join(icp.exclude_keywords),
    )

    data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)

    queries = data.get("queries", [])
    if not queries:
        raise RuntimeError("Query generator returned empty list")

    logger.info("Generated %d search queries", len(queries))
    return queries
