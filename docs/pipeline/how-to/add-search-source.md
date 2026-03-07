# How To: Add a New Search Source

**Goal:** Extend the pipeline to search a new source (e.g. a specific directory,
a job board, or a different search engine).

## Option A: Influence query generation (no code change)

The easiest approach: add instructions to the ICP or adjust the query generator
prompt to include queries targeting your new source.

In `src/agents/query_generator.py`, the prompt lists source types to target.
Add yours to the list:

```python
# In _PROMPT_TEMPLATE, add to the source types section:
"6. [Your source] (use site:yoursource.com)"
```

## Option B: Add a parallel search client (code change)

If you want to call a different search API alongside Tavily:

1. Create `src/pipeline/your_searcher.py` following the same interface:
   ```python
   async def search_all(queries: list[str]) -> list[dict]:
       # returns list of {url, title, snippet, query}
   ```

2. In `src/pipeline/runner.py`, Stage 3, gather both sources:
   ```python
   tavily_results, your_results = await asyncio.gather(
       search_all(queries),
       your_search_all(queries),
   )
   raw_results = tavily_results + your_results
   ```

The snippet filter (Stage 4) handles deduplication of URLs naturally — if both
sources return the same URL, the LLM will just pick it once.

## Related
- Search strategy explanation: `explanation/search-strategy.md`
- Searcher code: `src/pipeline/searcher.py`
- Runner code: `src/pipeline/runner.py`
