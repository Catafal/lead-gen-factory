# agents/email_enricher_v2.py — Pass 3 (v2): Apollo Search-first email enrichment.
#
# WHY v2 EXISTS
# ─────────────
# v1 (email_enricher.py) calls /people/match with the name Tavily found in Pass 2.
# Problem: Tavily often surfaces a low-level contact (e.g. "HR Business Partner")
# instead of the real decision-maker (e.g. "Chief People Officer"). We end up
# enriching the wrong person — or someone Apollo has no email for.
#
# v2 flips the approach: instead of "find the email for this person",
# it asks Apollo "who is the HR/People champion at this company?" and THEN
# reveals their email. Apollo's database is the authority, not Tavily.
#
# TWO-STEP FLOW (per lead)
# ─────────────────────────
#   STEP 1 — FREE (no credits)
#     POST /v1/mixed_people/search
#     Filter by: domain + ICP role titles (EN+ES) + seniority + has email
#     → returns a ranked list of people; pick the first (Apollo orders by relevance)
#     → get person["id"] (needed for Step 2)
#
#   STEP 2 — 1 CREDIT
#     POST /api/v1/people/bulk_match with the Apollo person ID
#     → returns real email, full name, title, LinkedIn URL
#
# BONUS: v2 can fill in first/last/title/linkedin for leads where Pass 2
# found no contact (contact_tier=None), because it searches Apollo directly.
#
# FALLBACK: If Apollo finds nobody or the lead has no domain, try Hunter.io.
#
# TOGGLE: Set APOLLO_ENRICHER_VERSION=v2 in .env to activate this strategy.

import asyncio
import logging
from urllib.parse import urlparse

import httpx

from src.config import settings
from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Apollo People Search — find who's at a company by domain + role (free, no credits)
_APOLLO_SEARCH_URL = "https://api.apollo.io/v1/mixed_people/search"

# Apollo Bulk Match — reveal full contact details including email (1 credit per person)
_APOLLO_BULK_MATCH_URL = "https://api.apollo.io/api/v1/people/bulk_match"

# Hunter email-finder — domain + name → inferred work email (fallback, 1 credit)
_HUNTER_URL = "https://api.hunter.io/v2/email-finder"

# Max concurrent enrichment requests — keeps us within API rate limits
_MAX_CONCURRENT = 5

# Titles to search for in Apollo — ordered from most to least relevant.
# Apollo does fuzzy/semantic matching, so passing multiple variants improves recall.
# Spanish variants included since we target Spain-based companies.
_ICP_TITLES = [
    # English — People/HR (primary ICP targets)
    "head of people", "chief people officer", "cpo",
    "hr director", "director of hr", "human resources director", "human resources",
    "people director", "director of people", "vp of people", "vp hr",
    "hr manager", "people manager", "human resources manager",
    "talent acquisition director", "learning and development director",
    # English — Operations/Leadership (fallback tiers, same as contact_finder.py)
    "coo", "chief operating officer",
    "ceo", "chief executive officer", "founder", "co-founder",
    # Spanish equivalents — Apollo indexes profiles in the user's profile language
    "director de recursos humanos", "directora de recursos humanos",
    "responsable de recursos humanos", "jefe de recursos humanos",
    "director de personas", "directora de personas",
    "responsable de personas", "director de talento", "directora de talento",
    "director de cultura", "directora de cultura",
    "director general", "directora general",
    "gerente de recursos humanos", "talento y cultura",
]

# Seniority levels to include — broad enough to catch all decision-making roles.
# "owner" catches founders who don't use standard C-suite titles.
_ICP_SENIORITIES = ["c_suite", "vp", "director", "manager", "owner"]


def _extract_domain(website: str | None) -> str | None:
    """
    Strip a full URL down to a bare domain suitable for Apollo/Hunter lookups.

      "https://www.citibox.com/about" → "citibox.com"
      "http://company.es"             → "company.es"

    Returns None if the URL is missing or malformed.
    """
    if not website:
        return None
    try:
        netloc = urlparse(website).netloc
        if not netloc:
            return None
        return netloc.removeprefix("www.")
    except Exception:
        return None


async def _search_apollo_people(domain: str, client: httpx.AsyncClient) -> dict | None:
    """
    Step 1 (FREE): Search Apollo for people at this domain matching ICP roles.

    Passes `contact_email_status: ["verified", "guessed"]` so Apollo only returns
    people it actually has an email for — no credit is wasted on a sure-miss match.

    Apollo returns the list ranked by relevance, so the first result is the best
    title + seniority match for the domain. We take it and move to Step 2.

    Args:
        domain: Bare company domain, e.g. "citibox.com".
        client: Shared httpx async client.

    Returns:
        The first matching person dict (with "id", "first_name", "title", etc.)
        or None if no results / request fails.
    """
    try:
        resp = await client.post(
            _APOLLO_SEARCH_URL,
            headers={
                "x-api-key": settings.apollo_api_key,
                "Content-Type": "application/json",
                "accept": "application/json",
            },
            json={
                "q_organization_domains": domain,
                "person_titles": _ICP_TITLES,
                "person_seniorities": _ICP_SENIORITIES,
                # Only return people Apollo has email data for — avoids wasting credits
                "contact_email_status": ["verified", "guessed"],
                "per_page": 5,
                "page": 1,
            },
            timeout=15.0,
        )

        if resp.status_code == 401:
            logger.warning("Apollo v2 search: 401 — check APOLLO_API_KEY is a master key.")
            return None

        if resp.status_code != 200:
            logger.debug("Apollo v2 search: non-200 for domain %s — status %d", domain, resp.status_code)
            return None

        data = resp.json()
        people = data.get("people") or []

        if not people:
            logger.debug("Apollo v2 search: no results for domain %s", domain)
            return None

        best = people[0]
        logger.info(
            "Apollo v2 search: found '%s %s' (%s) at %s",
            best.get("first_name"), best.get("last_name"), best.get("title"), domain,
        )
        return best

    except httpx.RequestError as exc:
        logger.debug("Apollo v2 search: request error for %s — %s", domain, exc)
        return None


async def _bulk_match_by_id(
    apollo_id: str,
    client: httpx.AsyncClient,
) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    """
    Step 2 (1 CREDIT): Reveal full contact details for an Apollo person ID.

    Using the ID from Step 1 guarantees we enrich the exact person Apollo found —
    no fuzzy name matching, no risk of enriching the wrong contact.

    No `reveal_personal_emails=True` — Spain is EU/GDPR. Work emails (the ones
    we want for B2B outreach) are returned without it.

    Args:
        apollo_id: Apollo internal person ID from the search response.
        client: Shared httpx async client.

    Returns:
        5-tuple (email, first, last, title, linkedin) — all may be None on failure.
    """
    _empty = (None, None, None, None, None)

    try:
        resp = await client.post(
            _APOLLO_BULK_MATCH_URL,
            headers={
                "x-api-key": settings.apollo_api_key,
                "Content-Type": "application/json",
                "accept": "application/json",
            },
            json={
                "reveal_personal_emails": False,  # GDPR-safe: work emails only
                "reveal_phone_number": False,      # async webhook — not viable for CLI
                "details": [{"id": apollo_id}],
            },
            timeout=15.0,
        )

        if resp.status_code == 401:
            logger.warning("Apollo v2 bulk_match: 401 — check APOLLO_API_KEY is a master key.")
            return _empty

        if resp.status_code != 200:
            logger.debug("Apollo v2 bulk_match: non-200 for id %s — status %d", apollo_id, resp.status_code)
            return _empty

        data = resp.json()
        matches = data.get("matches") or []

        if not matches:
            logger.debug("Apollo v2 bulk_match: no match returned for id %s", apollo_id)
            return _empty

        person = matches[0]
        email = person.get("email") or None

        # Placeholder Apollo returns when email isn't unlocked — treat as None
        if email and "email_not_unlocked" in email:
            email = None

        if email:
            logger.info(
                "Apollo v2 bulk_match: revealed email for %s %s → %s",
                person.get("first_name"), person.get("last_name"), email,
            )

        return (
            email,
            person.get("first_name") or None,
            person.get("last_name") or None,
            person.get("title") or None,
            person.get("linkedin_url") or None,
        )

    except httpx.RequestError as exc:
        logger.debug("Apollo v2 bulk_match: request error for id %s — %s", apollo_id, exc)
        return _empty


async def _try_hunter(lead: Lead, client: httpx.AsyncClient) -> str | None:
    """
    Fallback: find a work email via Hunter.io when Apollo finds nobody.

    Hunter uses domain + name to infer the email pattern (first.last@, flast@, etc.)
    and verifies via SMTP. Better EU/Spanish coverage for domain-based guessing.

    Requires a domain — skipped silently if lead has no website.
    """
    domain = _extract_domain(lead.website)
    if not domain:
        return None
    # Hunter needs a name to guess the pattern — no name, no point calling
    if not lead.first or not lead.last:
        return None

    try:
        resp = await client.get(
            _HUNTER_URL,
            params={
                "first_name": lead.first,
                "last_name": lead.last,
                "domain": domain,
                "api_key": settings.hunter_api_key,
            },
            timeout=10.0,
        )

        if resp.status_code == 401:
            logger.warning("Hunter: 401 Unauthorized — check HUNTER_API_KEY.")
            return None

        if resp.status_code != 200:
            logger.debug("Hunter: non-200 for %s %s — status %d", lead.first, lead.last, resp.status_code)
            return None

        email = (resp.json().get("data") or {}).get("email") or None
        if email:
            logger.info("Hunter: found email for %s %s (%s)", lead.first, lead.last, lead.business)
        return email

    except httpx.RequestError as exc:
        logger.debug("Hunter: request error for %s — %s", lead.business, exc)
        return None


async def _enrich_one(
    lead: Lead,
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
) -> None:
    """
    Enrich a single lead using the v2 search-first strategy.

    Mutates lead in-place:
      - lead.email          always (if found)
      - lead.first/last     only if currently None (don't overwrite Pass 2 data)
      - lead.job_position   only if currently None
      - lead.linkedin       only if currently None

    Skips silently if email is already set (idempotent).
    """
    if lead.email:
        return  # Already enriched — don't overwrite

    domain = _extract_domain(lead.website)

    async with sem:
        # ── Apollo path (requires a domain and API key) ────────────────────────
        if domain and settings.apollo_api_key:
            person = await _search_apollo_people(domain, client)

            if person and person.get("id"):
                email, first, last, title, linkedin = await _bulk_match_by_id(person["id"], client)

                if email:
                    lead.email = email
                    # Fill contact fields only when empty — v2 can bootstrap a lead
                    # that Pass 2 couldn't find a contact for (contact_tier=None)
                    if not lead.first:        lead.first = first
                    if not lead.last:         lead.last = last
                    if not lead.job_position: lead.job_position = title
                    if not lead.linkedin:     lead.linkedin = linkedin
                    return  # Done — skip Hunter

        # ── Hunter fallback ────────────────────────────────────────────────────
        if settings.hunter_api_key:
            email = await _try_hunter(lead, client)
            if email:
                lead.email = email


async def enrich_emails(leads: list[Lead]) -> None:
    """
    v2 entry point — same signature as v1, drop-in replacement.

    Enriches ALL leads that have a website domain, not just named contacts.
    This is the key v2 advantage: it can find AND email the right champion
    even when Pass 2 returned no contact.

    Called from runner.py when APOLLO_ENRICHER_VERSION=v2 is set in .env.

    Args:
        leads: Final scored leads from the pipeline.
    """
    if not settings.apollo_api_key and not settings.hunter_api_key:
        logger.debug("Email enrichment v2 skipped — no APOLLO_API_KEY or HUNTER_API_KEY configured.")
        return

    # v2 works on any lead with a domain — broader than v1 (which needs first+last)
    enrichable = [l for l in leads if l.website or (l.first and l.last)]
    if not enrichable:
        logger.debug("Email enrichment v2: no leads with a domain or name to enrich.")
        return

    logger.info(
        "Email enrichment v2 (search-first): attempting %d leads (Apollo=%s, Hunter=%s).",
        len(enrichable),
        "yes" if settings.apollo_api_key else "no",
        "yes" if settings.hunter_api_key else "no",
    )

    sem = asyncio.Semaphore(_MAX_CONCURRENT)

    async with httpx.AsyncClient() as client:
        await asyncio.gather(*[_enrich_one(l, client, sem) for l in enrichable])
