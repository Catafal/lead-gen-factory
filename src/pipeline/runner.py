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
import re  # for LinkedIn employee count regex parsing
from datetime import date
from typing import Callable
from urllib.parse import urlparse

from src.agents.company_extractor import extract_company
from src.agents.contact_finder import find_contact, find_contacts_multi, should_multi_thread
from src.agents.email_enricher import enrich_emails as _enrich_v1
from src.agents.email_enricher_v2 import enrich_emails as _enrich_v2
from src.agents.icp_parser import parse_icp
from src.agents.icp_scorer import score_lead
from src.agents.query_generator import generate_queries
from src.agents.snippet_filter import filter_snippets
from src.config import settings
from src.pipeline.crawler import crawl_urls
from src.pipeline.deduplicator import deduplicate
from src.pipeline.searcher import search_all, search_one
from src.pipeline.checkpoint import clear_checkpoint, load_checkpoint, save_checkpoint
from src.pipeline.seen_tracker import SeenTracker
from src.pipeline.stats import reset_stats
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

# Spanish location keywords — checked case-insensitively against place_of_work.
# Used by _is_spanish() to identify companies based in Spain.
# Covers country names, major cities, and the .es ccTLD domain suffix.
# Employee count buckets used for size gates.
# LinkedIn uses standardized buckets in their company page snippets.
# _LARGE_EMPLOYEE_BUCKETS: companies too large for standard Pass 2 (output as Phase 2 stubs).
# _TOO_SMALL_EMPLOYEE_BUCKETS: definitively micro-companies — drop them entirely.
_LARGE_EMPLOYEE_BUCKETS = frozenset([
    "500+",        # from company_extractor LLM (coarse)
    "501-1000",    # from LinkedIn
    "1001-5000",   # from LinkedIn
    "5001-10000",  # from LinkedIn
    "10001+",      # from LinkedIn
])

_TOO_SMALL_EMPLOYEE_BUCKETS = frozenset([
    "1-10",  # LinkedIn's micro-company bucket — definitively below any ICP minimum
])

_SPAIN_INDICATORS = frozenset([
    "spain", "españa", "spanish",
    "barcelona", "madrid", "valencia", "sevilla", "seville",
    "bilbao", "zaragoza", "málaga", "malaga", "alicante", "murcia",
    "palma", "vitoria", "valladolid", "córdoba", "cordoba",
    "vigo", "gijón", "gijon", "granada", "pamplona", "santander",
    "donostia", "san sebastián", "san sebastian", ".es",
])


def _is_spanish(company: CompanyLead) -> bool:
    """
    Return True if the company is in Spain or has no known location.

    This is a hard disqualification gate — only rejects companies where we can
    positively identify a non-Spanish location in place_of_work or website.
    When location is unknown (None), we keep the company (benefit of the doubt).

    Args:
        company: The company to check.

    Returns:
        True = keep, False = discard (clearly not in Spain).
    """
    # .es website domain is a definitive Spanish indicator — accept immediately
    if company.website and ".es" in company.website.lower():
        return True

    # No location info → keep (can't disqualify what we don't know)
    if not company.place_of_work:
        return True

    loc = company.place_of_work.lower()
    return any(indicator in loc for indicator in _SPAIN_INDICATORS)


def _is_too_small(company: CompanyLead) -> bool:
    """
    Return True if the company is definitively below ICP minimum size.

    Conservative: only drops LinkedIn's "1-10" bucket (micro-companies).
    "11-50" and any unknown size are kept — benefit of the doubt.
    """
    return company.estimated_size in _TOO_SMALL_EMPLOYEE_BUCKETS


def _is_large_company(company: CompanyLead) -> bool:
    """
    Return True if the company is too large for standard Pass 2 contact search.

    These companies still appear in the final CSV output but with blank contact fields,
    tagged contact_tier="500+" for separate Phase 2 outreach.
    """
    return company.estimated_size in _LARGE_EMPLOYEE_BUCKETS


async def _get_linkedin_size(company_name: str) -> str | None:
    """
    Query LinkedIn company page via Tavily to get a precise employee count bucket.

    LinkedIn uses standardized buckets in their company snippets, e.g.:
      "4,231 followers · 51–200 employees · Barcelona, Spain"
    These are more precise than the LLM-estimated "1-50" / "50-200" buckets from
    company_extractor — specifically resolves the ambiguous "1-50" range.

    We only UPGRADE estimated_size if a LinkedIn value is found; otherwise keep the LLM estimate.

    Args:
        company_name: The company name to search for.

    Returns:
        Normalized bucket string like "1-10", "11-50", "51-200", "501-1000", etc.
        or None if no employee count found in any result snippet.
    """
    results = await search_one(f'"{company_name}" site:linkedin.com/company')
    for r in results:
        snippet = r.get("snippet", "") or ""
        # Match LinkedIn patterns: "51-200 employees", "1,001–5,000 employees", "10,001+ employees"
        match = re.search(r'([\d,]+[–\-][\d,]+|[\d,]+\+)\s+employees?', snippet, re.IGNORECASE)
        if match:
            # Normalize: strip commas, standardize en-dash to hyphen
            raw = match.group(1).replace(",", "").replace("–", "-")
            return raw
    return None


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


async def _enrich_news(company_name: str) -> str | None:
    """
    Fetch a recent news/activity snippet for a company to enrich the ICP scorer.

    Called in parallel for all Pass 1 companies before scoring begins.
    Results are stored in company.news_context and passed to the scorer as extra context.

    Args:
        company_name: The company name to search for.

    Returns:
        Short snippet string (max 300 chars) or None if nothing relevant found.
    """
    results = await search_one(
        f'"{company_name}" (funding OR hiring OR expansion OR "people team" OR "L&D") 2025 OR 2026'
    )
    for r in results:
        snippet = r.get("snippet") or r.get("content", "")
        # Only use snippets that actually mention the company (avoid false matches)
        if company_name.lower().split()[0] in snippet.lower():
            return snippet[:300]
    return None


async def _check_hiring_signal(company_name: str) -> bool:
    """
    Check if a company is actively posting HR/People/L&D roles on LinkedIn.

    Only called AFTER score filtering — so we spend credits only on leads that
    passed the quality bar. The result tags leads as hot prospects for outreach.

    Args:
        company_name: The company name to search for.

    Returns:
        True if LinkedIn job results found, False otherwise.
    """
    results = await search_one(
        f'"{company_name}" site:linkedin.com/jobs ("HR" OR "People" OR "Talent" OR "L&D" OR "Learning")'
    )
    return bool(results)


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

    # Extract company from each page — parallel, semaphore-bounded.
    # Each page's LLM call is fully independent (no shared state between pages).
    # The semaphore prevents more concurrent LLM calls than the rate limit allows.
    _p(f"[Pass 1] Extracting companies from {len(pages)} pages "
       f"(up to {settings.max_concurrent_extractions} in parallel)...")
    sem_p1 = asyncio.Semaphore(settings.max_concurrent_extractions)

    async def _extract_one(page: dict) -> CompanyLead | None:
        """Semaphore-guarded wrapper so extract_company calls don't all fire at once."""
        async with sem_p1:
            return await extract_company(
                page_content=page["content"],
                url=page["url"],
                icp=icp,
            )

    # gather preserves input order; filter out None (pages that yielded no company)
    p1_results = await asyncio.gather(*[_extract_one(p) for p in pages])
    companies: list[CompanyLead] = [c for c in p1_results if c is not None]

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

    # Geography gate — discard companies with a known non-Spanish location.
    # Runs after within-run dedup (no point filtering duplicates we'd discard anyway).
    # Runs before cross-run dedup (no point recording non-Spanish companies as "seen").
    before_geo = len(unique)
    unique = [c for c in unique if _is_spanish(c)]
    geo_dropped = before_geo - len(unique)
    if geo_dropped:
        logger.info("[Pass 1] Geography gate: removed %d non-Spanish companies.", geo_dropped)

    # LinkedIn size enrichment — one Tavily search per company, all in parallel.
    # LinkedIn's standardized buckets ("1-10", "11-50", ...) are more precise than the LLM's
    # coarse buckets ("1-50"). We upgrade estimated_size in-place if LinkedIn has better data.
    # Fires AFTER geography gate — no point paying for companies already discarded.
    if unique:
        _p(f"[Pass 1] Checking LinkedIn employee counts for {len(unique)} companies...")
        linkedin_sizes = await asyncio.gather(*[_get_linkedin_size(c.business) for c in unique])
        for company, linkedin_size in zip(unique, linkedin_sizes):
            if linkedin_size:
                company.estimated_size = linkedin_size
                logger.debug("LinkedIn size for '%s': %s", company.business, linkedin_size)

    # Size gate — drop confirmed micro-companies (1-10 employees) only.
    # "11-50" and unknown sizes are kept (benefit of the doubt).
    # 500+ companies are NOT dropped here — they get Phase 2 stubs in run_pipeline().
    before_size = len(unique)
    unique = [c for c in unique if not _is_too_small(c)]
    size_dropped = before_size - len(unique)
    if size_dropped:
        logger.info("[Pass 1] Size gate: removed %d micro-companies (1-10 employees).", size_dropped)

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


async def _process_company(
    company: CompanyLead,
    icp: ICPInput,
    today: str,
    sem: asyncio.Semaphore,
) -> list[Lead]:
    """
    Find contact(s) and score all leads for one company.

    Called concurrently across companies via asyncio.gather in _pass2_find_contacts.
    The semaphore limits how many companies run at once, keeping LLM + Tavily
    call volume within rate-limit bounds.

    Always returns at least one Lead row (blank contact) so company-level data
    (score, website, signals) is never silently dropped from the output.

    Args:
        company: Company discovered in Pass 1.
        icp:     Parsed ICP for contact targeting and lead scoring.
        today:   ISO date string injected into each Lead row.
        sem:     Shared semaphore — all concurrent company tasks share one instance.

    Returns:
        List of scored Lead objects — 1 row minimum, up to 3 for multi-contact companies.
    """
    async with sem:
        logger.info("[Pass 2] Processing: %s", company.business)

        # Multi-thread decision: LLM rubric decides if this company warrants multiple
        # contacts (CPO + HR Director, etc.) or just the single best match.
        multi = await should_multi_thread(company, icp)

        if multi:
            contacts = await find_contacts_multi(company, icp)
            logger.info("[multi][%s] → %d contact(s) via multi-thread search.", company.business, len(contacts))
        else:
            first, last, linkedin, tier, title = await find_contact(company, icp)
            contacts = [(first, last, linkedin, tier, title)] if (first or last) else []

        # Always emit at least one row — preserves company data even when no contact was found
        if not contacts:
            contacts = [(None, None, None, None, None)]

        rows: list[Lead] = []
        for first, last, linkedin, tier, title in contacts:
            lead = Lead(
                business=company.business,
                first=first,
                last=last,
                linkedin=linkedin,
                website=company.website,
                place_of_work=company.place_of_work,
                job_position=title,
                date=today,
                source_url=company.source_url,
                contact_tier=tier,
            )
            # Score against ICP — pass company so scorer has enrichment data (size, funding, signals)
            score, reason = await score_lead(lead, icp, company)
            lead.icp_fit_score = score
            lead.icp_fit_reason = reason
            rows.append(lead)

        logger.debug("[Pass 2] Done: %s — %d lead(s).", company.business, len(rows))
        return rows


async def _pass2_find_contacts(
    companies: list[CompanyLead],
    icp: ICPInput,
    on_progress: ProgressCallback | None,
    on_lead: Callable[[Lead], None] | None = None,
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
        on_lead:     Optional callback fired for each lead as soon as it is scored.
                     Used by checkpoint — saves accumulated leads after each company
                     so interrupted runs can resume without losing scored work.

    Returns:
        List of fully enriched and scored Lead objects.
    """

    def _p(msg: str) -> None:
        logger.info(msg)
        if on_progress:
            on_progress(msg)

    _p(f"[Pass 2] Finding contacts for {len(companies)} companies "
       f"(up to {settings.max_concurrent_extractions} in parallel)...")
    today = date.today().isoformat()

    # All company tasks share one semaphore — bounds concurrent LLM + Tavily calls
    # regardless of how many companies were discovered in Pass 1.
    sem = asyncio.Semaphore(settings.max_concurrent_extractions)

    async def _process_and_notify(company: CompanyLead) -> list[Lead]:
        """Thin wrapper: run _process_company then fire on_lead for each result lead."""
        leads = await _process_company(company, icp, today, sem)
        if on_lead:
            for lead in leads:
                on_lead(lead)
        return leads

    tasks = [_process_and_notify(c) for c in companies]

    # gather preserves input order → final leads list is in the same company order
    p2_results = await asyncio.gather(*tasks)

    # Flatten: each task returns 1-N Lead rows; concat preserves per-company order
    leads: list[Lead] = [lead for company_leads in p2_results for lead in company_leads]

    # Tier breakdown summary — useful for gauging outreach strategy.
    # multi-contact companies contribute multiple rows, all counted by their tier.
    tier_counts = {"hr": 0, "operations": 0, "leadership": 0, None: 0}
    for l in leads:
        tier_counts[l.contact_tier] = tier_counts.get(l.contact_tier, 0) + 1

    _p(
        f"[Pass 2] Complete: {len(leads)} leads from {len(companies)} companies — "
        f"hr={tier_counts['hr']} ops={tier_counts['operations']} "
        f"leadership={tier_counts['leadership']} no-contact={tier_counts[None]}"
    )
    return leads


async def run_pipeline(
    icp_text: str,
    min_score_override: int | None = None,
    dry_run: bool = False,
    on_progress: ProgressCallback | None = None,
    pre_seed_companies: list[str] | None = None,
) -> tuple[ICPInput, list[str], list[Lead]]:
    """
    Run the full two-pass lead research pipeline.

    Args:
        icp_text:             Raw ICP text (from file or --icp-text flag).
        min_score_override:   Override the min_fit_score from the ICP (optional).
        dry_run:              If True, stop after query generation (no network calls).
        on_progress:          Optional callback for progress status messages.
        pre_seed_companies:   Company names to treat as already-seen before Pass 1.
                              Used to pre-seed the SeenTracker with CRM companies so
                              the pipeline skips re-researching them entirely.

    Returns:
        Tuple of:
          - icp:     Parsed ICPInput (for display)
          - queries: Generated search queries (for display in dry-run)
          - leads:   Final filtered + sorted lead list (empty in dry-run)
    """

    # Fresh counter for this run — prevents bleed if run_pipeline is called multiple times
    reset_stats()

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

    # ── Checkpoint resume — load any leads scored before a previous crash ─────
    # checkpoint.json is keyed by an ICP hash — wrong ICP → checkpoint ignored.
    # checkpoint_leads are injected into the output BEFORE deduplication so they
    # get email enrichment alongside the freshly discovered leads.
    checkpoint_leads: list[Lead] = load_checkpoint(icp_text) or []
    if checkpoint_leads:
        _p(f"Resuming from checkpoint: {len(checkpoint_leads)} leads already scored — skipping those companies.")

    # accumulated is shared between the checkpoint callback and the final merge.
    # It starts with whatever the checkpoint had so each save includes the full list.
    accumulated: list[Lead] = list(checkpoint_leads)

    def _checkpoint_lead(lead: Lead) -> None:
        """Append a freshly-scored lead to the running list and overwrite the checkpoint."""
        accumulated.append(lead)
        save_checkpoint(accumulated, icp_text)

    # ── Cross-run tracker — loads seen companies from previous runs ───────────
    tracker = SeenTracker(settings.seen_companies_path)
    if tracker.count:
        _p(f"Cross-run dedup: {tracker.count} companies seen in previous runs.")

    # Pre-seed tracker with checkpoint companies so Pass 1 filter_new() skips
    # them — they're already scored and stored; no need to re-process.
    if checkpoint_leads:
        tracker.seed([l.business for l in checkpoint_leads])

    # Seed tracker with CRM companies so Pass 1 filter_new() skips them.
    # Not persisted to seen_companies.json — the CRM is their canonical store.
    if pre_seed_companies:
        tracker.seed(pre_seed_companies)
        _p(f"CRM pre-filter: {len(pre_seed_companies)} companies from Google Sheets will be skipped.")

    # ── Pass 1: Company discovery (filters out previously seen companies) ─────
    companies = await _pass1_discover_companies(icp, queries, on_progress, tracker)

    if not companies:
        _p("No new companies found. All discovered companies were seen in previous runs.")
        # Still return checkpoint leads — they were fully scored before the crash.
        return icp, queries, checkpoint_leads

    # ── 500+ split — large companies bypass Pass 2 entirely ───────────────────
    # Split BEFORE news enrichment: large companies never reach the ICP scorer,
    # so fetching news for them would waste Tavily quota with zero benefit.
    # They are output as Lead stubs with blank contacts, tagged contact_tier="500+".
    large_companies  = [c for c in companies if _is_large_company(c)]
    normal_companies = [c for c in companies if not _is_large_company(c)]

    if large_companies:
        _p(f"{len(large_companies)} large companies (500+) — flagged for Phase 2 outreach (no contact search).")

    # ── News enrichment — one Tavily search per company, all in parallel ──────
    # Adds recent activity context (funding, hiring, growth signals) to each company
    # before scoring. Only run for normal companies — large companies skip Pass 2 / scoring
    # entirely, so enriching them would discard the result immediately after.
    if normal_companies:
        _p(f"Enriching {len(normal_companies)} companies with recent news context...")
        news_results = await asyncio.gather(*[_enrich_news(c.business) for c in normal_companies])
        for company, news in zip(normal_companies, news_results):
            if news:
                company.news_context = news
                logger.debug("News context for '%s': %.80s", company.business, news)

    # ── Pass 2: Contact discovery + scoring (normal companies only) ───────────
    # Pass on_lead=_checkpoint_lead so the checkpoint is written after each company.
    raw_leads = await _pass2_find_contacts(normal_companies, icp, on_progress, on_lead=_checkpoint_lead)

    # Prepend checkpoint leads so they flow through email enrichment below.
    # They were already deduped against Pass 1 via tracker.seed() above, so no
    # company overlap is possible — only the final deduplicate() pass is needed.
    raw_leads = checkpoint_leads + raw_leads

    # Build Lead stubs for large companies — company data filled, contacts blank.
    # contact_tier="500+" is the machine-readable marker for Phase 2 outreach.
    today = date.today().isoformat()
    large_leads = [
        Lead(
            business=c.business,
            website=c.website,
            place_of_work=c.place_of_work,
            date=today,
            source_url=c.source_url,
            contact_tier="500+",
            icp_fit_score=0,
            icp_fit_reason="Large company (500+) — Phase 2 outreach",
        )
        for c in large_companies
    ]

    if not raw_leads and not large_leads:
        _p("No leads produced from contact discovery.")
        return icp, queries, []

    # ── Final: Dedup + filter by score (normal leads only) ────────────────────
    _p("Deduplicating leads...")
    unique_leads = deduplicate(raw_leads)
    # Score filter applies only to normal leads — large_leads have score=0 by design
    final_leads = [l for l in unique_leads if l.icp_fit_score >= min_score]

    # ── Hiring signal — tag hot leads (only qualified normal leads) ───────────
    # Marks leads where the company is actively posting HR/People/L&D roles.
    # Large company stubs skip this — they're already flagged for separate outreach.
    if final_leads:
        _p(f"Checking hiring signals for {len(final_leads)} qualified leads...")
        hiring_flags = await asyncio.gather(*[_check_hiring_signal(l.business) for l in final_leads])
        for lead, is_hiring in zip(final_leads, hiring_flags):
            lead.hiring_signal = is_hiring
            if is_hiring:
                logger.info("Hiring signal: %s is actively posting HR/People roles", lead.business)

    # ── Email enrichment — Apollo (primary) → Hunter (fallback) ──────────────
    # Best-effort: fills lead.email for named contacts only.
    # Large company stubs (500+) have no contact, so they're skipped automatically.
    # No-op if neither APOLLO_API_KEY nor HUNTER_API_KEY is configured.
    if final_leads:
        # v2 = search-first (finds the RIGHT champion via Apollo Search)
        # v1 = match by name (fast, uses whoever Tavily found in Pass 2)
        enrich_fn = _enrich_v2 if settings.apollo_enricher_version == "v2" else _enrich_v1
        _p(f"Enriching emails (Apollo / Hunter, enricher={settings.apollo_enricher_version})...")
        await enrich_fn(final_leads)
        enriched_count = sum(1 for l in final_leads if l.email)
        _p(f"Email enrichment: {enriched_count}/{len(final_leads)} emails found.")

    # Combine: qualified normal leads + 500+ Phase 2 stubs
    all_output_leads = final_leads + large_leads

    # ── Persist ALL to tracker so future runs skip both normal and large companies ─
    tracker.add_and_save([l.business for l in all_output_leads])

    hiring_count = sum(1 for l in final_leads if l.hiring_signal)
    _p(
        f"Pipeline complete: {len(final_leads)} qualified leads + {len(large_leads)} large (500+), "
        f"{hiring_count} with active hiring signal."
    )

    # ── Clear checkpoint — successful run means nothing to resume ─────────────
    clear_checkpoint()

    return icp, queries, all_output_leads
