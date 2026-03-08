# schemas/company.py — Intermediate schema for Pass 1 (company discovery).
#
# This is NOT the final output. It's a lighter-weight model that represents
# a discovered company before we know who works there. Pass 2 (contact_finder)
# enriches these into full Lead objects.
#
# Why a separate schema? Single Responsibility — Pass 1 answers "what companies
# match the ICP?", Pass 2 answers "who is the right person at each company?".
#
# Enrichment fields (estimated_size, funding_stage, growth_signals, news_context)
# are populated progressively: the first three by company_extractor from page
# content, news_context by runner.py via a separate Tavily search.
# All are optional — missing data is fine, the scorer handles unknowns gracefully.

from pydantic import BaseModel


class CompanyLead(BaseModel):
    """A company discovered in Pass 1, before contact enrichment."""

    business: str                    # company name (required — it's the entity key)
    website: str | None = None       # homepage URL, if found on the page
    place_of_work: str | None = None # "CompanyName, City" — for context in Pass 2
    source_url: str                  # the page where we found this company

    # ── Enrichment fields — populated by company_extractor + runner enrichment step ──
    # These give the ICP scorer richer signal beyond just the company name.

    estimated_size: str | None = None
    # Approximate headcount bucket extracted from page content.
    # Values: "1-50" | "50-200" | "200-500" | "500+" | null

    funding_stage: str | None = None
    # Funding status if mentioned on the page.
    # Values: "bootstrapped" | "seed" | "series-a" | "series-b+" | "public" | null

    growth_signals: list[str] = []
    # Observable signals of growth or buying intent found in the page content.
    # E.g.: ["hiring HR roles", "raised Series A", "expanding team", "L&D investment"]

    news_context: str | None = None
    # Short snippet from a recent news/activity search (added by runner.py enrichment).
    # Gives the scorer real-time context that the crawled page may not have.
