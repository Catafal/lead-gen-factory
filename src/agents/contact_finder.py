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
# We try each tier in order and stop as soon as a match is found (early exit).
# The tier is returned alongside the contact so outreach can be personalized.
#
# PROMPT ENGINEERING NOTES
# ────────────────────────
# - Query: uses "linkedin.com/in" instead of just "linkedin" to bias Tavily toward
#   actual LinkedIn profile snippets (structured "Name · Title · Company" format).
# - Prompt: XML-tagged sections + few-shot examples at the TOP (before the data),
#   avoiding the "lost in the middle" problem where instructions get ignored.
# - Seniority priority + Spanish name/role awareness explicitly stated.
# - LinkedIn URL reconstruction rules handle the 3 common snippet formats.

import asyncio
import logging

from src.config import settings
from src.llm import call_llm_json
from src.pipeline.searcher import search_one
from src.schemas.company import CompanyLead
from src.schemas.icp import ICPInput

logger = logging.getLogger(__name__)

# HR role clusters for Tier 1 broad search.
#
# WHY CLUSTERS, NOT ONE BIG LIST
# ──────────────────────────────
# Tavily queries degrade with too many OR clauses (>4 gets messy).
# More importantly, different companies use completely different naming
# conventions for the same role — someone called "CPO" at one company
# is "Head of People" at another and "Responsable de Personas" at a third.
# One query can't catch all variants reliably.
#
# Solution: 3 parallel Tavily searches, one per cluster, results combined.
# Each cluster targets a distinct naming convention.
_HR_ROLE_CLUSTERS: list[list[str]] = [
    # Cluster A — "People" naming (modern, startup-heavy)
    ["Head of People", "Chief People Officer", "CPO", "People Director"],

    # Cluster B — "HR / Human Resources" naming (traditional, corporate)
    ["HR Director", "Human Resources Director", "HR Manager", "Human Resources Manager"],

    # Cluster C — "Talent / L&D / Culture" + Spanish equivalents
    ["Talent Director", "Head of Talent", "Director de Recursos Humanos", "Responsable de Personas"],
]

# Fallback roles for Tiers 2 and 3 — stable business logic, not config.
# Spanish variants included — profiles at Spanish companies often use Spanish titles.
_OPERATIONS_ROLES = [
    "COO", "VP Operations", "Chief Operating Officer", "VP People & Operations",
    "Director de Operaciones", "Directora de Operaciones", "VP de Operaciones",
]
_LEADERSHIP_ROLES = [
    "CEO", "Founder", "Co-founder", "Managing Director", "General Manager",
    "Director General", "Directora General", "CEO & Founder", "Cofundador", "Cofundadora",
]

# Structured output schema — strict: True compatible.
# All fields required; contact fields are nullable when found: false.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "found":    {"type": "boolean"},
        "first":    {"type": ["string", "null"]},
        "last":     {"type": ["string", "null"]},
        "title":    {"type": ["string", "null"]},   # job title as written in the source
        "linkedin": {"type": ["string", "null"]},   # full https://linkedin.com/in/handle URL
    },
    "required": ["found", "first", "last", "title", "linkedin"],
    "additionalProperties": False,
}

# System prompt — specific role + domain expertise.
# Mentioning Spanish companies explicitly primes the model for accented names.
_SYSTEM = (
    "You are an expert B2B contact researcher specializing in Spanish and international "
    "tech companies. You extract decision-maker details from web search snippets with "
    "precision — you never guess or invent data not explicitly present in the results."
)

# Prompt template — structured with XML tags to avoid the "lost in the middle" problem.
# Rules and examples are placed BEFORE the search data so they are processed first.
# Few-shot examples cover the 4 most common snippet patterns Tavily returns.
_PROMPT_TEMPLATE = """Find the best decision-maker at <company>{business}</company> matching the target roles.

<target_roles>
{roles}
</target_roles>

<rules>
1. Only return a person who clearly works at "{business}" — ignore people at other companies.
2. If multiple matches found, prefer the most senior:
   Director / Head / Chief  >  Manager  >  Coordinator / Specialist
3. Extract first name and last name separately. Handle Spanish accented characters
   correctly (García, Pérez, Martínez, López, Rodríguez, Gómez, Sánchez...).
4. For the LinkedIn URL, apply these rules in order:
   a) If the result URL starts with linkedin.com/in/ → use it as the profile URL.
   b) If the snippet text contains linkedin.com/in/handle → build https://linkedin.com/in/handle.
   c) Strip trailing paths (/recent-activity/, /posts/, /overlay/) — keep only the base /in/handle.
   d) If no LinkedIn URL found but person is clearly identified → set linkedin to null.
5. If no clear match across all results → return {{"found": false}} with all fields null.
</rules>

<examples>
Example 1 — clean LinkedIn profile snippet:
  URL: https://es.linkedin.com/in/ana-garcia-hr-director
  Title: Ana García - HR Director at TechCorp SL | LinkedIn
  Snippet: Ana García · HR Director at TechCorp SL · Barcelona, Spain · 312 connections
  → {{"found": true, "first": "Ana", "last": "García", "title": "HR Director", "linkedin": "https://linkedin.com/in/ana-garcia-hr-director"}}

Example 2 — LinkedIn handle embedded in snippet text:
  URL: https://www.techcorp.es/equipo
  Title: Nuestro equipo | TechCorp
  Snippet: Ana García, Directora de Personas · linkedin.com/in/anagarcia · Pedro López, CEO
  → {{"found": true, "first": "Ana", "last": "García", "title": "Directora de Personas", "linkedin": "https://linkedin.com/in/anagarcia"}}

Example 3 — person works at a different company, not a match:
  URL: https://es.linkedin.com/in/maria-soler-hr
  Snippet: María Soler · HR Director at OtherCompany · Madrid
  → {{"found": false, "first": null, "last": null, "title": null, "linkedin": null}}

Example 4 — person identified from a press release, no LinkedIn:
  URL: https://blog.empresa.es/nueva-incorporacion
  Snippet: Carlos Ruiz se incorpora a Empresa ABC como Head of People tras su etapa en Cabify.
  → {{"found": true, "first": "Carlos", "last": "Ruiz", "title": "Head of People", "linkedin": null}}
</examples>

<search_results>
{snippets}
</search_results>"""


async def _search_tier(
    company_name: str,
    roles: list[str],
    max_results: int,
    tier_name: str,
) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Search LinkedIn snippets for a contact matching the given roles at this company.

    Single-responsibility: build query → Tavily → format snippets → LLM extract.
    Called once per tier from find_contact().

    Query design: "linkedin.com/in" biases Tavily toward actual LinkedIn profile
    URLs rather than news articles. Profile snippets follow the structured
    "Name · Title at Company · Location" format that LLMs extract cleanly.

    Args:
        company_name: Company to search within (used in query + LLM prompt).
        roles:        Role titles to search for (e.g. ["HR Director", "Head of People"]).
        max_results:  Max Tavily results to fetch for this tier.
        tier_name:    Tier label for logging ("hr", "operations", "leadership").

    Returns:
        (first, last, title, linkedin_url) if found, (None, None, None, None) if not.
    """
    # Cap at 4 roles to keep query clean — OR-joins all variants in one shot.
    # "linkedin.com/in" is more precise than just "linkedin": it targets profile
    # pages whose snippets have the "Name · Title · Company" structure we need.
    roles_query = " OR ".join(f'"{r}"' for r in roles[:4])
    query = f'"{company_name}" ({roles_query}) linkedin.com/in'

    logger.debug("[%s][%s] Query: %s", tier_name, company_name, query)

    results = await search_one(query, max_results=max_results)

    if not results:
        logger.debug("[%s][%s] No snippets returned from Tavily.", tier_name, company_name)
        return None, None, None, None

    logger.debug("[%s][%s] %d snippets to analyze.", tier_name, company_name, len(results))

    # Format all snippets into a single block — one LLM call handles all of them.
    # Prefixing each with [N] lets the LLM reference specific results in its reasoning.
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
        logger.debug("[%s][%s] LLM: no match found in snippets.", tier_name, company_name)
        return None, None, None, None

    first    = data.get("first") or None
    last     = data.get("last") or None
    title    = data.get("title") or None
    linkedin = data.get("linkedin") or None

    logger.debug(
        "[%s][%s] LLM extracted → name='%s %s' title='%s' linkedin=%s",
        tier_name, company_name, first, last, title,
        linkedin if linkedin else "none",
    )

    return first, last, title, linkedin


async def _search_hr_broad(
    company_name: str,
    icp_roles: list[str],
    max_results: int,
) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Tier 1 search — casts a wide net across all HR/People naming conventions.

    Runs _HR_ROLE_CLUSTERS + the ICP-specific roles in parallel (one Tavily
    search per cluster), deduplicates results by URL, then feeds everything
    to the LLM in a single call.

    This catches contacts regardless of whether their title is "CPO", "Head of
    People", "HR Director", "Responsable de Personas", or anything in between.

    Args:
        company_name: Company to search for.
        icp_roles:    ICP-parsed target roles (merged into Cluster A).
        max_results:  Max Tavily results per cluster search.

    Returns:
        (first, last, title, linkedin_url) or (None, None, None, None).
    """
    # Merge ICP roles into the first cluster so they're always included.
    # Deduplicate in case ICP already has "Head of People" etc.
    cluster_a = list(dict.fromkeys(icp_roles[:2] + _HR_ROLE_CLUSTERS[0]))[:4]
    clusters = [cluster_a] + _HR_ROLE_CLUSTERS[1:]

    all_roles = list(dict.fromkeys(
        role for cluster in clusters for role in cluster
    ))

    logger.debug("[hr][%s] Broad search: %d clusters, roles=%s", company_name, len(clusters), all_roles)

    # Fire all cluster searches in parallel — one Tavily call per cluster
    async def _search_cluster(cluster: list[str]) -> list[dict]:
        roles_query = " OR ".join(f'"{r}"' for r in cluster)
        query = f'"{company_name}" ({roles_query}) linkedin.com/in'
        logger.debug("[hr][%s] Cluster query: %s", company_name, query)
        return await search_one(query, max_results=max_results)

    cluster_results = await asyncio.gather(*[_search_cluster(c) for c in clusters])

    # Combine + deduplicate by URL — same page shouldn't appear twice in the LLM context
    seen_urls: set[str] = set()
    combined: list[dict] = []
    for batch in cluster_results:
        for r in batch:
            url = r.get("url", "")
            if url not in seen_urls:
                seen_urls.add(url)
                combined.append(r)

    if not combined:
        logger.debug("[hr][%s] No snippets returned across all clusters.", company_name)
        return None, None, None, None

    logger.debug("[hr][%s] %d unique snippets after dedup (from %d clusters).",
                 company_name, len(combined), len(clusters))

    # Single LLM call over all combined snippets
    snippets_text = "\n\n".join(
        f"[{i+1}] URL: {r.get('url', '')}\n"
        f"    Title: {r.get('title', '')}\n"
        f"    Snippet: {r.get('content', r.get('snippet', ''))}"
        for i, r in enumerate(combined)
    )

    prompt = _PROMPT_TEMPLATE.format(
        business=company_name,
        roles=", ".join(all_roles),
        snippets=snippets_text,
    )

    data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)

    if not data.get("found"):
        logger.debug("[hr][%s] LLM: no match found across all clusters.", company_name)
        return None, None, None, None

    first    = data.get("first") or None
    last     = data.get("last") or None
    title    = data.get("title") or None
    linkedin = data.get("linkedin") or None

    logger.debug("[hr][%s] LLM extracted → name='%s %s' title='%s' linkedin=%s",
                 company_name, first, last, title, linkedin or "none")

    return first, last, title, linkedin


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
        All None if no contact found across all 3 tiers.
    """
    max_results = settings.max_contact_searches
    name = company.business

    # ── Tier 1: HR/People broad search ────────────────────────────────────────
    # Runs 3 parallel searches across all HR naming conventions (People/HR/Talent)
    # combined with the ICP-specific roles. Wider net → better champion hit rate.
    logger.debug("[hr][%s] ► Starting tier 1 (hr) broad search.", name)
    first, last, title, linkedin = await _search_hr_broad(name, icp.target_roles, max_results)
    if first or last:
        logger.info("[hr][%s] ✓ Contact found: %s %s | %s | %s", name, first, last, title, linkedin or "no LinkedIn")
        return first, last, linkedin, "hr", title

    # ── Tier 2: Operations roles ───────────────────────────────────────────────
    # At 50-200 person companies, COO/VP Ops often owns People ops and tooling.
    logger.debug("[operations][%s] ► Tier 1 miss — trying tier 2 (operations).", name)
    first, last, title, linkedin = await _search_tier(name, _OPERATIONS_ROLES, max_results, "operations")
    if first or last:
        logger.info("[operations][%s] ✓ Contact found: %s %s | %s | %s", name, first, last, title, linkedin or "no LinkedIn")
        return first, last, linkedin, "operations", title

    # ── Tier 3: Leadership roles ───────────────────────────────────────────────
    # CEO/Founder is the final decision maker at this company size — last resort.
    logger.debug("[leadership][%s] ► Tier 2 miss — trying tier 3 (leadership).", name)
    first, last, title, linkedin = await _search_tier(name, _LEADERSHIP_ROLES, max_results, "leadership")
    if first or last:
        logger.info("[leadership][%s] ✓ Contact found: %s %s | %s | %s", name, first, last, title, linkedin or "no LinkedIn")
        return first, last, linkedin, "leadership", title

    logger.info("[contact][%s] ✗ No contact found across all 3 tiers.", name)
    return None, None, None, None, None
