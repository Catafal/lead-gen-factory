# agents/email_enricher.py — Pass 3: auto-fill lead.email using Apollo + Hunter.
#
# STRATEGY
# ─────────
# After Pass 2 we already know WHO the person is (first, last, linkedin, company domain).
# This agent uses that identity to look them up in two B2B contact databases:
#
#   1. Apollo.io /people/match  — richer dataset, matches by LinkedIn URL or name+domain.
#                                 Best when we have a LinkedIn URL (highest-confidence lookup).
#   2. Hunter.io /email-finder  — purpose-built for "name + domain → email".
#                                 Better EU/Spanish coverage for work email guessing.
#
# Both are OPTIONAL — if neither API key is set in .env, this entire step is skipped
# and lead.email stays null, exactly as before. No breaking change.
#
# GDPR NOTE
# ─────────
# Spain is EU/GDPR territory. Apollo's `reveal_personal_emails=true` is blocked for
# GDPR contacts. We don't need it — we want WORK emails (name@company.com) for B2B
# outreach, which are returned from Apollo's professional database without that flag.
#
# CREDIT COST
# ───────────
# Apollo: 1 credit per match, 0 if person not found.
# Hunter: 1 credit per request (~25 free/month on free tier).
# We only call Hunter if Apollo finds nothing → minimises Hunter credit spend.

import asyncio
import logging

import httpx

from src.config import settings
from src.schemas.lead import Lead
from src.agents.email_utils import extract_domain, try_hunter
from src.pipeline.stats import get_stats

logger = logging.getLogger(__name__)

# Apollo enrichment endpoint — matches a person by name + domain + optional LinkedIn URL.
# Must use a MASTER API key (regular scoped keys return 401 on this endpoint).
_APOLLO_URL = "https://api.apollo.io/api/v1/people/match"

# Max concurrent enrichment requests — both APIs have undocumented rate limits.
# 5 concurrent is safe for free and entry-level paid tiers.
_MAX_CONCURRENT = 5


async def _try_apollo(lead: Lead, client: httpx.AsyncClient) -> str | None:
    """
    Attempt to find the lead's work email via Apollo /people/match.

    Sends name + domain as base signals. If we have a LinkedIn URL, it's included
    as an extra signal — Apollo treats it as the highest-confidence match key.

    Returns the email string on success, None if not found or on any error.
    """
    # extract_domain handles None input — no guard needed here
    domain = extract_domain(lead.website)

    # Build params — all passed as query string (Apollo's API design, not JSON body)
    params: dict = {
        "first_name": lead.first,
        "last_name": lead.last,
    }
    if domain:
        params["domain"] = domain
    if lead.linkedin:
        # LinkedIn URL dramatically improves match accuracy — exact record lookup
        params["linkedin_url"] = lead.linkedin

    try:
        resp = await client.post(
            _APOLLO_URL,
            headers={
                "x-api-key": settings.apollo_api_key,
                "Content-Type": "application/json",
                "accept": "application/json",
            },
            params=params,
            timeout=10.0,
        )

        if resp.status_code == 401:
            # Bad or non-master API key — log once at WARNING, not per-lead
            logger.warning("Apollo: 401 Unauthorized — check that APOLLO_API_KEY is a master key.")
            return None

        if resp.status_code != 200:
            logger.debug("Apollo: non-200 for %s %s — status %d", lead.first, lead.last, resp.status_code)
            return None

        data = resp.json()
        person = data.get("person") or {}
        email = person.get("email")

        if email:
            # Count credit only when Apollo actually matched — 0 credits on no-match
            get_stats().apollo_credits += 1
            logger.info("Apollo: found email for %s %s (%s)", lead.first, lead.last, lead.business)
        return email or None

    except httpx.RequestError as exc:
        logger.debug("Apollo: request error for %s %s — %s", lead.first, lead.last, exc)
        return None


async def _enrich_one(
    lead: Lead,
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
) -> None:
    """
    Enrich a single lead's email: try Apollo first, fall back to Hunter.

    Mutates lead.email in-place — same pattern as lead.hiring_signal.
    Skips silently if email is already populated (idempotent).

    The semaphore ensures we never fire more than _MAX_CONCURRENT requests
    at once, which keeps us within rate limits for both services.
    """
    # Already enriched from a previous run or source — don't overwrite
    if lead.email:
        return

    async with sem:
        # Apollo first — richer database, best when LinkedIn URL is available
        email = await _try_apollo(lead, client)

        # Hunter fallback — better at EU domain-based inference when Apollo misses
        if not email and settings.hunter_api_key:
            email = await try_hunter(lead, client)

        if email:
            lead.email = email


async def enrich_emails(leads: list[Lead]) -> None:
    """
    Fill lead.email for all named leads using Apollo (primary) and Hunter (fallback).

    This is a best-effort enrichment step — any lead we can't enrich simply
    keeps email=None. The pipeline continues normally either way.

    Called after score filtering so we only spend credits on qualified leads.
    Uses a shared httpx.AsyncClient for connection pooling across all calls.

    Args:
        leads: Final scored leads. Only leads with both first+last are enriched.
    """
    # Skip entirely if neither service is configured — zero side effects
    if not settings.apollo_api_key and not settings.hunter_api_key:
        logger.debug("Email enrichment skipped — no APOLLO_API_KEY or HUNTER_API_KEY configured.")
        return

    # Only enrich leads where we actually know who the person is
    enrichable = [l for l in leads if l.first and l.last]
    if not enrichable:
        logger.debug("Email enrichment: no leads with a named contact to enrich.")
        return

    logger.info("Email enrichment: attempting %d leads (Apollo=%s, Hunter=%s).",
                len(enrichable),
                "yes" if settings.apollo_api_key else "no",
                "yes" if settings.hunter_api_key else "no")

    sem = asyncio.Semaphore(_MAX_CONCURRENT)

    # Shared client — reuses TCP connections across all enrichment calls
    async with httpx.AsyncClient() as client:
        await asyncio.gather(*[_enrich_one(l, client, sem) for l in enrichable])
