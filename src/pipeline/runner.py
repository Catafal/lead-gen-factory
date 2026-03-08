# pipeline/runner.py — Orchestrates the two-pass lead research pipeline.
#
# Two-pass architecture solves the "no contact name" problem:
#   PASS 1 — Company discovery: find companies that match the ICP.
#   PASS 2 — Contact discovery: for each company, find a named decision-maker
#             via targeted LinkedIn snippet search (no crawl required).
#
# Each pass is its own async function with a clear input/output contract.
# The public entry point (run_pipeline) wires them together and handles
# dry-run, progress reporting, and final filtering.

import asyncio
import logging
from datetime import date
from typing import Callable
from urllib.parse import urlparse

from src.agents.company_extractor import extract_company
from src.agents.contact_finder import find_contact
from src.agents.icp_parser import parse_icp
from src.agents.icp_scorer import score_lead
from src.agents.query_generator import generate_queries
from src.agents.snippet_filter import filter_snippets
from src.config import settings
from src.pipeline.crawler import crawl_urls
from src.pipeline.deduplicator import deduplicate
from src.pipeline.searcher import search_all, search_one
from src.pipeline.seen_tracker import SeenTracker
from src.schemas.company import CompanyLead
from src.schemas.icp import ICPInput
from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Type alias for the optional progress callback — called with status strings
ProgressCallback = Callable[[str], None]

# Minimum words required in Tavily's inline raw_content to treat it as usable.
# Mirrors the _MIN_WORD_COUNT threshold in crawler.py.
_MIN_CONTENT_WORDS = 50

# Domains that crawl4ai + Scrapling cannot handle: JS-rendered or auth-walled.
# Only used as a fallback filter when FIRECRAWL_API_KEY is NOT configured.
# With Firecrawl available, these are included — Firecrawl can render JS directories.
_DIRECTORY_DOMAINS = frozenset([
    # JS-rendered directories — rich company data, require JS to render listings
    "clutch.co",
    "sortlist.com",
    "sortlist.es",
    "g2.com",
    "crunchbase.com",
    "capterra.com",
    "getapp.com",
    "trustpilot.com",
    "hubspot.com/marketplace",
    # Social / auth-walled — crawl4ai gets login pages or empty content
    # LinkedIn is accessed in Pass 2 via Tavily snippets, not crawled directly
    "linkedin.com",
    "instagram.com",
    "facebook.com",
    "twitter.com",
    "x.com",
])

# Domains to skip when resolving a company's official website from Tavily results.
# These are news outlets, directories, and social networks — not the company itself.
_SKIP_DOMAINS_FOR_WEBSITE = (
    "linkedin", "clutch", "g2.", "crunchbase", "glassdoor",
    "twitter", "facebook", "instagram", "youtube", "trustpilot",
    "techcrunch", "eleconomista", "elreferente", "expansion",
    "forbes", "businessinsider", "reuters", "bloomberg",
)


async def _resolve_website(company_name: str) -> str | None:
    """
    Find a company's root domain via Tavily when company_extractor returned website=None.

    This happens when a company is discovered from a news article or blog post that
    mentions the company but doesn't link to their own site.

    Strategy: one targeted search → scan results → first URL that belongs to the company
    (not a news site or directory) → strip to root domain using urlparse.

    Args:
        company_name: The company name to search for.

    Returns:
        Clean root URL like "https://company.com", or None if nothing plausible found.
    """
    results = await search_one(f'"{company_name}" official website')
    for r in results:
        url = r.get("url", "")
        parsed = urlparse(url)
        # Skip malformed, non-HTTP, or known non-company domains
        if not parsed.netloc or parsed.scheme not in ("http", "https"):
            continue
        if any(skip in parsed.netloc for skip in _SKIP_DOMAINS_FOR_WEBSITE):
            continue
        return f"{parsed.scheme}://{parsed.netloc}"
    return None


async def _pass1_discover_companies(
    icp: ICPInput,
    queries: list[str],
    on_progress: ProgressCallback | None,
    tracker: SeenTracker | None = None,
) -> list[CompanyLead]:
    """
    Pass 1: Find companies that match the ICP.

    Runs: search (parallel) → snippet filter → crawl (parallel) → company extract → dedup.

    Args:
        icp:         Parsed ICP used for filtering and extraction.
        queries:     Company-discovery queries from query_generator.
        on_progress: Optional callback for UI status updates.

    Returns:
        Deduplicated list of CompanyLead (company-level data, no contacts yet).
    """

    def _p(msg: str) -> None:
        logger.info(msg)
        if on_progress:
            on_progress(msg)

    # Search — all queries fire in parallel.
    # include_raw_content=True (set in searcher.py) means Tavily returns page text inline.
    _p(f"[Pass 1] Searching ({len(queries)} queries in parallel)...")
    raw_results = await search_all(queries)

    if not raw_results:
        _p("[Pass 1] No search results. Check Tavily API key.")
        return []

    # Build url→content map from Tavily's inline page content.
    # URLs in this map skip crawl_urls() entirely — no re-fetch needed.
    tavily_content: dict[str, str] = {
        r["url"]: r["raw_content"]
        for r in raw_results
        if r.get("raw_content") and len(r["raw_content"].split()) >= _MIN_CONTENT_WORDS
    }
    if tavily_content:
        logger.info("[Pass 1] Tavily pre-fetched %d pages (crawl skipped for these).", len(tavily_content))

    # Snippet pre-filter — ONE batch LLM call, drops ~70% of noise URLs
    _p(f"[Pass 1] Filtering {len(raw_results)} snippets...")
    filtered_urls = await filter_snippets(raw_results, icp)

    if not filtered_urls:
        _p("[Pass 1] No relevant URLs after filtering.")
        return []

    # Pages where Tavily already has content — use it directly, no crawl needed.
    tavily_pages = [
        {"url": u, "content": tavily_content[u]}
        for u in filtered_urls
        if u in tavily_content
    ]

    # Remaining URLs need crawling.
    # With Firecrawl configured: include directory domains (G2, Clutch, etc.) — Firecrawl
    # can render JS-heavy pages that crawl4ai and Scrapling cannot.
    # Without Firecrawl: drop those domains as before to avoid wasted crawl attempts.
    urls_needing_crawl = [u for u in filtered_urls if u not in tavily_content]
    if settings.firecrawl_api_key:
        urls_to_crawl = urls_needing_crawl
    else:
        urls_to_crawl = [u for u in urls_needing_crawl if not any(d in u for d in _DIRECTORY_DOMAINS)]
        dropped = len(urls_needing_crawl) - len(urls_to_crawl)
        if dropped:
            logger.info("[Pass 1] Dropped %d directory URLs (set FIRECRAWL_API_KEY to unlock).", dropped)

    # Crawl only what Tavily didn't already fetch
    crawled_pages: list[dict] = []
    if urls_to_crawl:
        _p(f"[Pass 1] Crawling {len(urls_to_crawl)} URLs (Tavily provided {len(tavily_pages)} directly)...")
        crawled_pages = await crawl_urls(urls_to_crawl)

    pages = tavily_pages + crawled_pages

    if not pages:
        _p("[Pass 1] No pages with content (crawl failures + no Tavily content).")
        return []

    # Extract company from each page — sequential (LLM rate limit awareness)
    _p(f"[Pass 1] Extracting companies from {len(pages)} pages...")
    companies: list[CompanyLead] = []

    for page in pages:
        company = await extract_company(
            page_content=page["content"],
            url=page["url"],
            icp=icp,
        )
        if company:
            companies.append(company)

    _p(f"[Pass 1] Found {len(companies)} companies before dedup.")

    # Within-run dedup by exact normalized name (fast — fuzzy dedup is in deduplicator.py)
    seen_names: dict[str, CompanyLead] = {}
    for c in companies:
        key = c.business.lower().strip()
        if key not in seen_names:
            seen_names[key] = c

    unique = list(seen_names.values())
    removed = len(companies) - len(unique)
    if removed:
        logger.info("[Pass 1] Dedup: removed %d duplicate companies", removed)

    # Cross-run dedup — skip companies already found in previous runs
    if tracker:
        unique = tracker.filter_new(unique)
        _p(f"[Pass 1] After cross-run dedup: {len(unique)} new companies to process.")

    # Resolve missing websites in parallel — one Tavily call per company without a website.
    # Runs after all dedup so we only pay the cost for companies that reach Pass 2.
    missing_website = [c for c in unique if not c.website]
    if missing_website:
        _p(f"[Pass 1] Resolving websites for {len(missing_website)} companies...")
        resolved = await asyncio.gather(*[_resolve_website(c.business) for c in missing_website])
        for company, website in zip(missing_website, resolved):
            if website:
                company.website = website
                logger.debug("Resolved website for '%s': %s", company.business, website)

    _p(f"[Pass 1] Complete: {len(unique)} unique companies.")
    return unique


async def _pass2_find_contacts(
    companies: list[CompanyLead],
    icp: ICPInput,
    on_progress: ProgressCallback | None,
) -> list[Lead]:
    """
    Pass 2: For each company, find a named decision-maker contact.

    Uses targeted LinkedIn snippet search (Tavily) — NO page crawling.
    Tavily returns snippets like "Name · Role at Company · linkedin.com/in/..."
    which contain all the person data we need without loading the profile.

    Also scores each lead against the ICP.

    Args:
        companies:   List of companies from Pass 1.
        icp:         Parsed ICP for contact role targeting and scoring.
        on_progress: Optional callback for UI status updates.

    Returns:
        List of fully enriched and scored Lead objects.
    """

    def _p(msg: str) -> None:
        logger.info(msg)
        if on_progress:
            on_progress(msg)

    _p(f"[Pass 2] Finding contacts for {len(companies)} companies...")
    today = date.today().isoformat()
    leads: list[Lead] = []

    for i, company in enumerate(companies, 1):
        _p(f"[Pass 2] {i}/{len(companies)}: {company.business}")

        # Find named contact via LinkedIn snippet (no crawl) — 3-tier fallback
        first, last, linkedin, tier, job_position = await find_contact(company, icp)

        # Build the Lead — contact fields may be None if not found at any tier
        lead = Lead(
            business=company.business,
            first=first,
            last=last,
            linkedin=linkedin,
            website=company.website,
            place_of_work=company.place_of_work,
            job_position=job_position,
            date=today,
            source_url=company.source_url,
            contact_tier=tier,
        )

        # Score against ICP
        score, reason = await score_lead(lead, icp)
        lead.icp_fit_score = score
        lead.icp_fit_reason = reason

        leads.append(lead)

    # Tier breakdown summary — useful for gauging outreach strategy
    tier_counts = {"hr": 0, "operations": 0, "leadership": 0, None: 0}
    for l in leads:
        tier_counts[l.contact_tier] = tier_counts.get(l.contact_tier, 0) + 1

    _p(
        f"[Pass 2] Complete: {len(leads)} leads — "
        f"hr={tier_counts['hr']} ops={tier_counts['operations']} "
        f"leadership={tier_counts['leadership']} no-contact={tier_counts[None]}"
    )
    return leads


async def run_pipeline(
    icp_text: str,
    min_score_override: int | None = None,
    dry_run: bool = False,
    on_progress: ProgressCallback | None = None,
) -> tuple[ICPInput, list[str], list[Lead]]:
    """
    Run the full two-pass lead research pipeline.

    Args:
        icp_text:           Raw ICP text (from file or --icp-text flag).
        min_score_override: Override the min_fit_score from the ICP (optional).
        dry_run:            If True, stop after query generation (no network calls).
        on_progress:        Optional callback for progress status messages.

    Returns:
        Tuple of:
          - icp:     Parsed ICPInput (for display)
          - queries: Generated search queries (for display in dry-run)
          - leads:   Final filtered + sorted lead list (empty in dry-run)
    """

    def _p(msg: str) -> None:
        logger.info(msg)
        if on_progress:
            on_progress(msg)

    # ── Parse ICP ─────────────────────────────────────────────────────────────
    _p("Parsing ICP...")
    icp = await parse_icp(icp_text)
    min_score = min_score_override if min_score_override is not None else icp.min_fit_score

    # ── Generate queries (company-focused — person queries moved to Pass 2) ───
    _p("Generating search queries...")
    queries = await generate_queries(icp)

    if dry_run:
        _p(f"Dry run complete — {len(queries)} queries generated.")
        return icp, queries, []

    # ── Cross-run tracker — loads seen companies from previous runs ───────────
    tracker = SeenTracker(settings.seen_companies_path)
    if tracker.count:
        _p(f"Cross-run dedup: {tracker.count} companies seen in previous runs.")

    # ── Pass 1: Company discovery (filters out previously seen companies) ─────
    companies = await _pass1_discover_companies(icp, queries, on_progress, tracker)

    if not companies:
        _p("No new companies found. All discovered companies were seen in previous runs.")
        return icp, queries, []

    # ── Pass 2: Contact discovery + scoring ───────────────────────────────────
    raw_leads = await _pass2_find_contacts(companies, icp, on_progress)

    if not raw_leads:
        _p("No leads produced from contact discovery.")
        return icp, queries, []

    # ── Final: Dedup + filter by score ────────────────────────────────────────
    _p("Deduplicating leads...")
    unique_leads = deduplicate(raw_leads)

    final_leads = [l for l in unique_leads if l.icp_fit_score >= min_score]

    # ── Persist new companies so future runs skip them ────────────────────────
    tracker.add_and_save([l.business for l in final_leads])

    _p(
        f"Pipeline complete: {len(final_leads)} leads "
        f"(score ≥ {min_score}) from {len(unique_leads)} unique."
    )
    return icp, queries, final_leads
