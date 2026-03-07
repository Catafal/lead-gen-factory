# agents/contact_finder.py — Pass 2 agent: find a named contact for a company.
#
# Strategy: Tavily LinkedIn snippet extraction (NO crawl).
#
# LinkedIn profiles are auth-walled — crawl4ai can't access them. But Tavily
# returns search snippets that look like:
#   "Ana García · HR Director at Capchase · Barcelona · linkedin.com/in/anagarcia"
# All the data we need is in the snippet itself. We never need to load the page.
#
# Flow:
#   1. Build a targeted query: site:linkedin.com/in/ "HR Director" "CompanyName"
#   2. Call Tavily for 3 results (snippets only)
#   3. Pass all snippets to LLM in ONE call → extract best match
#   4. Return (first, last, linkedin_url) or (None, None, None)

import logging

from src.config import settings
from src.llm import call_llm_json
from src.pipeline.searcher import search_one
from src.schemas.company import CompanyLead
from src.schemas.icp import ICPInput

logger = logging.getLogger(__name__)

_SYSTEM = "You are a B2B sales researcher extracting contact information from LinkedIn search snippets."

_PROMPT_TEMPLATE = """You are looking for a decision-maker at the company "{business}" who matches this role profile.

Target roles: {roles}

Below are LinkedIn search result snippets. Each snippet may contain a name, title, company, and LinkedIn URL.

Search snippets:
{snippets}

Instructions:
- Find the person who best matches the target roles AND works at "{business}".
- Extract their first name, last name, and LinkedIn profile URL.
- If no matching person is found, return {{"found": false}}.
- Use only information explicitly present in the snippets — do not invent data.

Return JSON:
{{
  "found": true,
  "first": "Ana",
  "last": "García",
  "linkedin": "https://linkedin.com/in/anagarcia"
}}
"""


async def find_contact(
    company: CompanyLead,
    icp: ICPInput,
) -> tuple[str | None, str | None, str | None]:
    """
    Find a named contact for a company using LinkedIn snippet search.

    Pass 2 agent — NO page crawling. Reads Tavily snippets only.

    Args:
        company: The company to find a contact for (from Pass 1).
        icp:     Parsed ICP — used to target the right role in the search query.

    Returns:
        Tuple of (first, last, linkedin_url). All None if no contact found.
    """
    # Build targeted LinkedIn person search query
    # Using site: operator + quoted role + quoted company name for precision
    roles_snippet = " OR ".join(f'"{r}"' for r in icp.target_roles[:3])
    query = f'site:linkedin.com/in/ ({roles_snippet}) "{company.business}"'

    logger.debug("Contact search query: %s", query)

    # Fetch snippets (no crawl — Tavily returns the person data in the snippet itself)
    results = await search_one(query, max_results=settings.max_contact_searches)

    if not results:
        logger.debug("No LinkedIn snippets found for '%s'", company.business)
        return None, None, None

    # Format all snippets for the LLM in one batch call
    snippets_text = "\n\n".join(
        f"[{i+1}] URL: {r.get('url', '')}\n"
        f"    Title: {r.get('title', '')}\n"
        f"    Snippet: {r.get('content', r.get('snippet', ''))}"
        for i, r in enumerate(results)
    )

    prompt = _PROMPT_TEMPLATE.format(
        business=company.business,
        roles=", ".join(icp.target_roles),
        snippets=snippets_text,
    )

    data = await call_llm_json(prompt=prompt, system=_SYSTEM)

    if not data.get("found"):
        logger.debug("LLM found no contact match for '%s'", company.business)
        return None, None, None

    first = data.get("first") or None
    last = data.get("last") or None
    linkedin = data.get("linkedin") or None

    if first or last:
        logger.debug("Found contact: %s %s at %s", first, last, company.business)

    return first, last, linkedin
