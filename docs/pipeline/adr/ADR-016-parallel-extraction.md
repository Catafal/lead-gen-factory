# ADR-016: Parallel Company Extraction and Contact Discovery

## Status
Accepted

## Context

Two hot paths in the pipeline were fully sequential despite having no data dependency
between iterations — every iteration is independent (one page, one LLM call, one result):

**Pass 1 — `extract_company` loop (was `runner.py` lines 342–349):**

```python
# Before: sequential
for page in pages:
    company = await extract_company(page_content=..., url=..., icp=icp)
    if company:
        companies.append(company)
```

With 20–30 crawled pages and ~1 second per LLM call, this sequential loop added
20–30 seconds to every run. Each `extract_company` call is independent (one page → one
LLM call → one `CompanyLead | None`). There is no shared state between calls that
could cause a race condition.

**Pass 2 — per-company for loop (was `runner.py` lines 447–490):**

```python
# Before: sequential
for i, company in enumerate(companies, 1):
    multi  = await should_multi_thread(company, icp)   # 1 LLM call
    ...
    first, last, linkedin, tier, title = await find_contact(company, icp)  # 3–5 Tavily + 1–3 LLM
    ...
    score, reason = await score_lead(lead, icp, company)  # 1 LLM call
```

With 15–20 companies, 5–8 seconds per company, this sequential loop added 75–160 seconds.
Each company is fully independent — the output for company A does not affect company B.

The comment in Pass 1 said "sequential (LLM rate limit awareness)", but Gemini Flash via
OpenRouter supports 60+ RPM on free tier and 1000+ RPM on paid. Serialising 20 calls to
avoid hitting a 60-RPM limit is overly conservative — a semaphore with concurrency=5
achieves the same rate-limit protection without the latency penalty.

## Decision

**Convert both loops to `asyncio.gather` with a shared `asyncio.Semaphore`.**

The semaphore is the right primitive: it lets all N tasks start their awaitable lifecycle
immediately (so their I/O wait times overlap), but gates how many hold an active
LLM/Tavily connection at once. Result: wall-clock time becomes
`ceil(N / concurrency) × avg_latency` instead of `N × avg_latency`.

**New config key:** `MAX_CONCURRENT_EXTRACTIONS` (default: `5`) — controls the semaphore
size for both passes. One setting governs both because both compete for the same
resources (OpenRouter LLM endpoint + Tavily search).

**New module-level function `_process_company(company, icp, today, sem)`:**
Extracted the per-company block from `_pass2_find_contacts` into its own function.
This applies SRP: `_pass2_find_contacts` is now orchestration-only (build tasks,
gather, flatten), while `_process_company` owns the per-company business logic
(multi-thread decision + contact search + scoring).

### Pass 1 — After

```python
sem_p1 = asyncio.Semaphore(settings.max_concurrent_extractions)

async def _extract_one(page: dict) -> CompanyLead | None:
    async with sem_p1:
        return await extract_company(page_content=page["content"], url=page["url"], icp=icp)

p1_results = await asyncio.gather(*[_extract_one(p) for p in pages])
companies   = [c for c in p1_results if c is not None]
```

`asyncio.gather` preserves input order — `companies` is in the same order as `pages`.

### Pass 2 — After

```python
sem   = asyncio.Semaphore(settings.max_concurrent_extractions)
tasks = [_process_company(c, icp, today, sem) for c in companies]

p2_results = await asyncio.gather(*tasks)
leads      = [lead for company_leads in p2_results for lead in company_leads]
```

`asyncio.gather` preserves input order — `leads` preserves company order.
`_process_company` always returns at least one Lead row per company (blank contact),
matching the previous guarantee.

## Alternatives Considered

- **ThreadPoolExecutor**: Not needed. `extract_company` and `find_contact` are already
  fully async (httpx). Python threads would add overhead without benefit for I/O-bound tasks.

- **Separate semaphore per pass**: Considered using one for Pass 1, another for Pass 2.
  Rejected — both passes bottleneck on the same LLM endpoint. A single setting is
  simpler and prevents both passes from simultaneously saturating the LLM if they ever
  run closer together.

- **Raise default to 10**: The default is 5, which is conservative and works safely on
  free-tier OpenRouter and free-tier Tavily. Operators on paid tiers can raise it via
  `MAX_CONCURRENT_EXTRACTIONS=10` in `.env`.

- **asyncio.TaskGroup (Python 3.11+)**: Functionally equivalent to `asyncio.gather` for
  this use case but provides better error propagation. Deferred — the current codebase
  targets Python 3.12 but the existing `asyncio.gather` pattern is consistent with other
  pipeline code. Can be migrated later.

## Consequences

### Positive

- **Pass 1 latency**: ~20–30 pages × ~1s → ~2–3 batch rounds × ~1s = **6–10× faster**.
- **Pass 2 latency**: ~15–20 companies × ~6s → ~3–4 batch rounds × ~6s = **4–5× faster**.
- **Output determinism**: `asyncio.gather` guarantees result order matches task order,
  so CSV row order is stable across runs (same company order as Pass 1 output).
- **SRP**: `_process_company` is independently readable and testable — it owns the
  per-company logic with no dependency on the outer loop.

### Negative

- **Log ordering is non-deterministic**: the sequential `[Pass 2] i/N: company`
  progress log (with a stable counter) is replaced by per-company INFO logs whose
  order depends on which tasks acquire the semaphore first. Operators watching live
  logs will see company names in unpredictable order.
- **Error isolation**: if `_process_company` raises an unhandled exception for one
  company, `asyncio.gather` propagates it and cancels all in-flight tasks. This matches
  the previous behavior (an unhandled exception in the for loop also propagated). The
  existing per-function error handling in `find_contact` / `score_lead` absorbs
  network errors gracefully before reaching `gather`.

## Related

- Architecture overview: [`explanation/pipeline-overview.md`](../explanation/pipeline-overview.md)
- Original two-pass decision: [`ADR-005-two-pass-pipeline.md`](ADR-005-two-pass-pipeline.md)
- Efficiency pass (quota + dead code): [`ADR-015-pipeline-efficiency-pass.md`](ADR-015-pipeline-efficiency-pass.md)
- Tuning knob: `MAX_CONCURRENT_EXTRACTIONS` in [`reference/env-vars.md`](../reference/env-vars.md)
- Implementation: `src/pipeline/runner.py` — `_process_company()`, `_pass1_discover_companies()`, `_pass2_find_contacts()`
