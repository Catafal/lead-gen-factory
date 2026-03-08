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

import logging
from datetime import date
from typing import Callable

from src.agents.company_extractor import extract_company
from src.agents.contact_finder import find_contact
from src.agents.icp_parser import parse_icp
from src.agents.icp_scorer import score_lead
from src.agents.query_generator import generate_queries
from src.agents.snippet_filter import filter_snippets
from src.config import settings
from src.pipeline.crawler import crawl_urls
from src.pipeline.deduplicator import deduplicate
from src.pipeline.searcher import search_all
from src.pipeline.seen_tracker import SeenTracker
from src.schemas.company import CompanyLead
from src.schemas.icp import ICPInput
from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Type alias for the optional progress callback — called with status strings
ProgressCallback = Callable[[str], None]

# Domains that crawl4ai cannot meaningfully scrape: they require JavaScript execution,
# authentication, or rate-limit bots instantly. Filtering these before crawling saves
# concurrency slots and avoids empty-content LLM calls.
_UNCRAWLABLE_DOMAINS = frozenset([
    # JS-rendered directories — require JavaScript to render company listings
    "clutch.co",
    "sortlist.com",
    "sortlist.es",
    "g2.com",
    "crunchbase.com",
    "capterra.com",
    "getapp.com",
    "trustpilot.com",
    "hubspot.com/marketplace",
    # Social / auth-walled — crawl4ai gets login pages or minimal content
    # LinkedIn company pages are used in Pass 2 (Tavily snippets) — not Pass 1 crawl
    "linkedin.com",
    "instagram.com",
    "facebook.com",
    "twitter.com",
    "x.com",
])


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

    # Search — all queries fire in parallel
    _p(f"[Pass 1] Searching ({len(queries)} queries in parallel)...")
    raw_results = await search_all(queries)

    if not raw_results:
        _p("[Pass 1] No search results. Check Tavily API key.")
        return []

    # Snippet pre-filter — ONE batch LLM call, drops ~70% of noise URLs
    _p(f"[Pass 1] Filtering {len(raw_results)} snippets...")
    filtered_urls = await filter_snippets(raw_results, icp)

    if not filtered_urls:
        _p("[Pass 1] No relevant URLs after filtering.")
        return []

    # Drop known JS-heavy or bot-blocked domains before crawling
    crawlable = [u for u in filtered_urls if not any(d in u for d in _UNCRAWLABLE_DOMAINS)]
    dropped = len(filtered_urls) - len(crawlable)
    if dropped:
        logger.info("[Pass 1] Dropped %d URLs from uncrawlable domains.", dropped)

    # Crawl — semaphore-limited parallel fetching
    _p(f"[Pass 1] Crawling {len(crawlable)} URLs...")
    pages = await crawl_urls(crawlable)

    if not pages:
        _p("[Pass 1] No pages crawled successfully.")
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
