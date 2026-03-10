# agents/email_utils.py — Shared utilities for email enrichment agents.
#
# WHY THIS FILE EXISTS
# ────────────────────
# Both email_enricher.py (Apollo match strategy) and email_enricher_v2.py
# (Apollo search-first strategy) use the same two helpers:
#
#   extract_domain  — strips a URL to a bare domain for API lookups
#   try_hunter      — Hunter.io fallback email finder
#
# Keeping them here (Single Responsibility Principle) means a bug fix or
# behaviour change propagates automatically to both enricher versions.

import logging
from urllib.parse import urlparse

import httpx

from src.config import settings
from src.schemas.lead import Lead
from src.pipeline.stats import get_stats

logger = logging.getLogger(__name__)

# Hunter email-finder — given a domain + full name, returns the most likely work email.
# Uses pattern inference (first.last@, flast@, etc.) + SMTP verification.
_HUNTER_URL = "https://api.hunter.io/v2/email-finder"


def extract_domain(website: str | None) -> str | None:
    """
    Strip a full URL down to a bare domain suitable for Apollo/Hunter API lookups.

    Both APIs expect the domain without protocol, path, or 'www.' prefix:
      "https://www.company.es/about" → "company.es"
      "http://company.com"           → "company.com"

    Returns None if the URL is None, missing, or malformed.
    """
    if not website:
        return None
    try:
        netloc = urlparse(website).netloc
        if not netloc:
            return None
        # Strip "www." prefix — some APIs treat www.company.com and company.com differently
        return netloc.removeprefix("www.")
    except Exception:
        return None


async def try_hunter(lead: Lead, client: httpx.AsyncClient) -> str | None:
    """
    Attempt to find the lead's work email via Hunter.io /email-finder.

    Hunter requires both a domain and a name to infer the email pattern
    (first.last@company.com, flast@company.com, etc.) and then verify
    deliverability via SMTP.

    Returns the email string on success, None if not found or on any error.

    Args:
        lead:   Lead with website (for domain) and first/last (for name lookup).
        client: Shared httpx async client — caller owns the lifecycle.
    """
    domain = extract_domain(lead.website)
    if not domain:
        # Hunter can only work with a known domain — no point calling without one
        return None

    # Hunter needs a name to guess the email pattern — no name, no point calling
    if not lead.first or not lead.last:
        return None

    # Hunter charges 1 credit per request regardless of whether an email is found
    get_stats().hunter_credits += 1

    try:
        resp = await client.get(
            _HUNTER_URL,
            params={
                "first_name": lead.first,
                "last_name":  lead.last,
                "domain":     domain,
                "api_key":    settings.hunter_api_key,
            },
            timeout=10.0,
        )

        if resp.status_code == 401:
            logger.warning("Hunter: 401 Unauthorized — check HUNTER_API_KEY.")
            return None

        if resp.status_code != 200:
            logger.debug(
                "Hunter: non-200 for %s %s — status %d",
                lead.first, lead.last, resp.status_code,
            )
            return None

        email = (resp.json().get("data") or {}).get("email") or None
        if email:
            logger.info("Hunter: found email for %s %s (%s)", lead.first, lead.last, lead.business)
        return email

    except httpx.RequestError as exc:
        logger.debug("Hunter: request error for %s — %s", lead.business, exc)
        return None
