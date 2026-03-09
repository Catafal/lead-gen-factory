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

# Type alias for a single contact tuple — used in both single and multi return types.
ContactTuple = tuple[str | None, str | None, str | None, str | None, str | None]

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

# Schema for multi-contact extraction — returns a ranked list instead of a single person.
# Max 3 contacts; LLM ranks by seniority (Chief > Director/Head > Manager > Coordinator).
# Empty contacts list = no valid match found in the snippet pool.
_MULTI_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "contacts": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "first":    {"type": ["string", "null"]},
                    "last":     {"type": ["string", "null"]},
                    "title":    {"type": ["string", "null"]},
                    "linkedin": {"type": ["string", "null"]},
                },
                "required": ["first", "last", "title", "linkedin"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["contacts"],
    "additionalProperties": False,
}

# Schema for the multi-thread decision rubric.
# Each dimension is scored 0–10; the average drives the go/no-go decision.
_MULTI_THREAD_RUBRIC_SCHEMA = {
    "type": "object",
    "properties": {
        "company_size":       {"type": "integer", "minimum": 0, "maximum": 10},
        "growth_trajectory":  {"type": "integer", "minimum": 0, "maximum": 10},
        "org_complexity":     {"type": "integer", "minimum": 0, "maximum": 10},
        "strategic_value":    {"type": "integer", "minimum": 0, "maximum": 10},
        "outreach_uplift":    {"type": "integer", "minimum": 0, "maximum": 10},
        "reasoning":          {"type": "string"},
    },
    "required": [
        "company_size", "growth_trajectory", "org_complexity",
        "strategic_value", "outreach_uplift", "reasoning",
    ],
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

# Multi-contact prompt — same rules/examples as the single-contact version,
# but asks for ALL relevant decision-makers ranked by seniority (max 3).
# Placed after the single-contact template intentionally — they share the same
# XML structure so the LLM generalises the extraction rules to both.
_PROMPT_TEMPLATE_MULTI = """Find ALL decision-makers at <company>{business}</company> matching the target roles. Return up to 3 people, ranked by seniority (most senior first).

<target_roles>
{roles}
</target_roles>

<rules>
1. Only include people who clearly work at "{business}" — ignore people at other companies.
2. Rank by seniority: Chief / CPO / Director / Head  >  Manager  >  Coordinator / Specialist.
3. Extract first name and last name separately. Handle Spanish accented characters correctly.
4. For LinkedIn URLs, apply in order:
   a) Result URL starts with linkedin.com/in/ → use it as the profile URL.
   b) Snippet text contains linkedin.com/in/handle → build https://linkedin.com/in/handle.
   c) Strip trailing paths (/recent-activity/, /posts/) — keep only the base /in/handle.
   d) No LinkedIn URL found → set linkedin to null.
5. Do NOT include the same person twice, even if they appear in multiple snippets.
6. If no valid match found → return {{"contacts": []}}.
</rules>

<examples>
Example 1 — two HR contacts found:
  Snippet A: Ana García · Chief People Officer at TechCorp SL · linkedin.com/in/anagarcia
  Snippet B: Marta López · HR Director at TechCorp SL · linkedin.com/in/martalopez
  → {{"contacts": [{{"first":"Ana","last":"García","title":"Chief People Officer","linkedin":"https://linkedin.com/in/anagarcia"}},{{"first":"Marta","last":"López","title":"HR Director","linkedin":"https://linkedin.com/in/martalopez"}}]}}

Example 2 — one valid HR contact + one at a different company (discard the second):
  Snippet A: Carlos Ruiz · Head of People at TechCorp SL
  Snippet B: María Soler · HR Director at OtherCompany
  → {{"contacts": [{{"first":"Carlos","last":"Ruiz","title":"Head of People","linkedin":null}}]}}

Example 3 — no valid contacts:
  All snippets mention people at other companies.
  → {{"contacts": []}}
</examples>

<search_results>
{snippets}
</search_results>"""

# Multi-thread evaluation prompt — first-principles + probabilistic rubric.
# The LLM evaluates whether this company likely has MULTIPLE distinct HR/People
# decision-makers worth contacting simultaneously.
_MULTI_THREAD_RUBRIC_PROMPT = """You are evaluating whether a B2B outreach campaign should contact MULTIPLE decision-makers at this company simultaneously (multi-thread), or just the single best contact.

Think from first principles and use probabilistic reasoning based on the signals provided.

<company_profile>
Name: {business}
Estimated size: {estimated_size}
Funding stage: {funding_stage}
Growth signals: {growth_signals}
Recent news: {news_context}
</company_profile>

<scoring_rubric>
Score each dimension 0–10. Be calibrated — 10 means near-certain, 5 means uncertain.

1. company_size (0–10)
   How likely is it that this company has MULTIPLE specialised HR/People roles?
   Calibration: 200+ employees → 8-10; 100-200 → 5-7; 50-100 → 2-4; <50 → 0-2.

2. growth_trajectory (0–10)
   Is the company growing fast enough that HR specialisation is ahead of current headcount?
   Signals: Series B/C funding, active hiring, headcount growth, expansion news → higher.
   Bootstrapped, flat, no news → lower.

3. org_complexity (0–10)
   Does the company's profile suggest a structured People team (CPO AND HR Director) vs
   a single generalist? Consider industry (tech scale-ups → higher), funding (VC-backed → higher).

4. strategic_value (0–10)
   How much does the signal quality of this company justify extra search investment?
   Strong ICP signals, hiring HR roles, stated growth targets → higher.

5. outreach_uplift (0–10)
   Probabilistically: how much does sending to 2 contacts improve response odds vs 1?
   Large structured orgs → high (gatekeepers, champions need advocates).
   Small flat orgs → low (all decisions go to CEO anyway).
</scoring_rubric>

Return your scores and a brief reasoning string (1-2 sentences explaining the decision)."""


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
        f"    Snippet: {r.get('content', r.get('snippet', r.get('description', '')))}"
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


async def _fetch_hr_snippets(
    company_name: str,
    icp_roles: list[str],
    max_results: int,
) -> tuple[str, list[str]]:
    """
    Shared search helper — runs 3 parallel Tavily cluster searches and returns
    the combined, deduplicated snippet pool formatted for LLM consumption.

    Both `_search_hr_broad` (single contact) and `_search_hr_broad_multi`
    (multi-contact) call this — no duplicated I/O logic.

    Args:
        company_name: Company to search for.
        icp_roles:    ICP-parsed target roles merged into Cluster A.
        max_results:  Max Tavily results per cluster search.

    Returns:
        (snippets_text, all_roles) — formatted snippet block and flat role list.
        Returns ("", []) if Tavily returns nothing across all clusters.
    """
    # Merge ICP roles into Cluster A — keeps the ICP champion in the search
    cluster_a = list(dict.fromkeys(icp_roles[:2] + _HR_ROLE_CLUSTERS[0]))[:4]
    clusters = [cluster_a] + _HR_ROLE_CLUSTERS[1:]

    all_roles = list(dict.fromkeys(role for cluster in clusters for role in cluster))

    logger.debug("[hr][%s] Fetching snippets: %d clusters", company_name, len(clusters))

    async def _search_cluster(cluster: list[str]) -> list[dict]:
        roles_query = " OR ".join(f'"{r}"' for r in cluster)
        query = f'"{company_name}" ({roles_query}) linkedin.com/in'
        logger.debug("[hr][%s] Cluster query: %s", company_name, query)
        return await search_one(query, max_results=max_results)

    cluster_results = await asyncio.gather(*[_search_cluster(c) for c in clusters])

    # Deduplicate by URL — same profile can appear in multiple cluster results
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
        return "", []

    logger.debug("[hr][%s] %d unique snippets after dedup.", company_name, len(combined))

    snippets_text = "\n\n".join(
        f"[{i+1}] URL: {r.get('url', '')}\n"
        f"    Title: {r.get('title', '')}\n"
        f"    Snippet: {r.get('content', r.get('snippet', r.get('description', '')))}"
        for i, r in enumerate(combined)
    )
    return snippets_text, all_roles


async def _search_hr_broad(
    company_name: str,
    icp_roles: list[str],
    max_results: int,
) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Tier 1 search — casts a wide net across all HR/People naming conventions.
    Returns the SINGLE best contact (highest seniority). Uses _fetch_hr_snippets
    for the Tavily I/O so the snippet pool is shared with the multi-contact path.

    Args:
        company_name: Company to search for.
        icp_roles:    ICP-parsed target roles (merged into Cluster A).
        max_results:  Max Tavily results per cluster search.

    Returns:
        (first, last, title, linkedin_url) or (None, None, None, None).
    """
    snippets_text, all_roles = await _fetch_hr_snippets(company_name, icp_roles, max_results)

    if not snippets_text:
        return None, None, None, None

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


async def _search_hr_broad_multi(
    company_name: str,
    icp_roles: list[str],
    max_results: int,
) -> list[tuple[str | None, str | None, str | None, str | None]]:
    """
    Multi-contact variant of _search_hr_broad — uses the same snippet pool but
    asks the LLM to return ALL relevant decision-makers (max 3, ranked by seniority).

    Called only when should_multi_thread() returns True for this company.

    Args:
        company_name: Company to search for.
        icp_roles:    ICP-parsed target roles.
        max_results:  Max Tavily results per cluster search.

    Returns:
        List of (first, last, title, linkedin_url) tuples, most senior first.
        Empty list if no contacts found.
    """
    snippets_text, all_roles = await _fetch_hr_snippets(company_name, icp_roles, max_results)

    if not snippets_text:
        return []

    prompt = _PROMPT_TEMPLATE_MULTI.format(
        business=company_name,
        roles=", ".join(all_roles),
        snippets=snippets_text,
    )
    data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_MULTI_RESPONSE_SCHEMA)

    contacts_raw = data.get("contacts", [])
    result = []
    for c in contacts_raw:
        first    = c.get("first") or None
        last     = c.get("last") or None
        title    = c.get("title") or None
        linkedin = c.get("linkedin") or None
        # Skip entries where the LLM returned nulls for both name fields
        if first or last:
            result.append((first, last, title, linkedin))

    logger.debug("[hr][%s] Multi-extract: %d contacts found.", company_name, len(result))
    return result


async def should_multi_thread(
    company: CompanyLead,
    icp: ICPInput,
) -> bool:
    """
    Decide whether to search for MULTIPLE contacts at this company.

    Uses a 5-dimension LLM rubric grounded in first-principles + probabilistic
    reasoning. Each dimension is scored 0–10; the average is compared against
    settings.multi_thread_score_threshold (default 6.0).

    Why a rubric, not a rule? Company signals are noisy — a 150-person company
    may be flat (COO owns HR) or structured (CPO + HR Director). The LLM reasons
    over all available signals (size, funding, growth, news) to estimate whether
    a multi-threaded search is worth the extra Tavily/LLM cost.

    Falls back to False (single contact) on any LLM failure so the pipeline never
    blocks.

    Args:
        company: Pass 1 company with enrichment fields (size, funding, signals).
        icp:     ICP context for strategic_value scoring.

    Returns:
        True if avg rubric score >= threshold, False otherwise.
    """
    # Format company signals for the prompt — use readable strings not raw objects
    growth_signals_str = (
        ", ".join(company.growth_signals) if company.growth_signals else "none detected"
    )
    news_str = company.news_context or "none available"
    size_str = company.estimated_size or "unknown"
    funding_str = company.funding_stage or "unknown"

    prompt = _MULTI_THREAD_RUBRIC_PROMPT.format(
        business=company.business,
        estimated_size=size_str,
        funding_stage=funding_str,
        growth_signals=growth_signals_str,
        news_context=news_str,
    )

    try:
        data = await call_llm_json(
            prompt=prompt, system=_SYSTEM, schema=_MULTI_THREAD_RUBRIC_SCHEMA
        )
    except Exception as exc:
        # On any LLM failure, default to single contact — safe fallback.
        logger.warning("[multi][%s] Rubric LLM failed (%s), defaulting to single contact.", company.business, exc)
        return False

    scores = [
        data.get("company_size", 0),
        data.get("growth_trajectory", 0),
        data.get("org_complexity", 0),
        data.get("strategic_value", 0),
        data.get("outreach_uplift", 0),
    ]
    # Clamp each score to [0, 10] in case the LLM returns out-of-range values
    scores = [max(0, min(10, s)) for s in scores]
    avg = sum(scores) / len(scores)
    decision = avg >= settings.multi_thread_score_threshold

    logger.debug(
        "[multi][%s] Rubric scores=%s avg=%.1f threshold=%.1f → %s | %s",
        company.business, scores, avg, settings.multi_thread_score_threshold,
        "MULTI" if decision else "SINGLE",
        data.get("reasoning", ""),
    )
    return decision


async def find_contacts_multi(
    company: CompanyLead,
    icp: ICPInput,
) -> list[ContactTuple]:
    """
    Multi-contact variant of find_contact — returns ALL relevant decision-makers
    found in the HR snippet pool, up to 3, ranked by seniority.

    Only called when should_multi_thread() returns True for this company. Falls
    back to the standard 3-tier single-contact flow if the multi-extract returns
    nothing (e.g. a company with only one HR person on LinkedIn).

    Args:
        company: The company to search contacts for.
        icp:     Parsed ICP for Tier 1 role targeting.

    Returns:
        Non-empty list of (first, last, linkedin, tier, title) tuples.
        Falls back to single find_contact() result if multi-extract is empty.
        Returns [(None,None,None,None,None)] if nothing found at all.
    """
    name = company.business
    max_results = settings.max_contact_searches

    logger.debug("[multi][%s] ► Running multi-contact HR broad search.", name)
    raw_contacts = await _search_hr_broad_multi(name, icp.target_roles, max_results)

    if raw_contacts:
        # Wrap each (first, last, title, linkedin) with tier="hr"
        results: list[ContactTuple] = [
            (first, last, linkedin, "hr", title)
            for first, last, title, linkedin in raw_contacts
        ]
        logger.info(
            "[multi][%s] ✓ %d contacts found: %s",
            name, len(results),
            " | ".join(f"{f} {l} ({t})" for f, l, _, _, t in results),
        )
        return results

    # Multi-extract returned nothing — fall back to standard single-contact search.
    # This handles the case where the company has one HR person or snippets are sparse.
    logger.debug("[multi][%s] Multi-extract empty — falling back to single find_contact.", name)
    single = await find_contact(company, icp)
    if single[0] or single[1]:  # first or last is non-None
        return [single]
    return [(None, None, None, None, None)]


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
