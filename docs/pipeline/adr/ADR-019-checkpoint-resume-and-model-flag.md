# ADR-019: Checkpoint resume + per-run `--model` flag

## Status
Accepted

## Context

Two independent friction points for users running long pipeline sessions:

### Problem 1 — Lost work on interruption

A full pipeline run takes 15–20 minutes. Pass 2 (contact discovery + ICP scoring) is the
longest stage — it does one Tavily search + one LLM call per company, all bounded by a
semaphore. If the run is interrupted mid-Pass-2 (network error, OOM, `Ctrl+C`, SSH
disconnect), `write_csv()` and `tracker.add_and_save()` never fire.

**Result:** all scored leads are lost and the companies are not marked as seen.
On restart, the user starts from scratch — re-searching, re-scoring, re-spending quota.

### Problem 2 — No per-run model override

`DEFAULT_LLM_MODEL` and `FALLBACK_LLM_MODEL` live in `Settings` (pydantic-settings)
and are configurable via `lgf config set`. But there is no way to try a different model
for a single run without editing the config file. Users experimenting with models
(e.g. testing Claude Opus vs Gemini Flash for scoring quality) had to `lgf config set`
before the run and `lgf config set` again after — error-prone and slow.

`call_llm()` / `call_llm_json()` in `llm.py` already accept a `model` argument and
fall back to `settings.default_llm_model` when it is `None`. The plumbing existed;
only the CLI entry point was missing.

---

## Decision

### Checkpoint: write-after-each-company, ICP-keyed JSON file

Save scored leads to `~/.lgf/data/checkpoint.json` after each company completes in
Pass 2. On the next run with the **same** ICP, load those leads and skip their
companies in Pass 1 so they are not re-processed.

**File location:** `~/.lgf/data/checkpoint.json` — same directory as `seen_companies.json`.
Fixed path (no configuration needed); lives in the user's LGF data home.

**Schema:**
```json
{
  "icp_hash": "a3f7bc12",
  "leads": [
    { ... Lead.model_dump() ... }
  ]
}
```

`icp_hash` is the first 8 hex characters of the MD5 of the raw ICP text.
If the hash on disk does not match the current ICP, the checkpoint is silently ignored.
This prevents a stale checkpoint (from yesterday's Spain run) from polluting today's
France run even if both share the same checkpoint path.

**Write strategy:** atomic `.tmp` → rename. The checkpoint file is always either
complete-and-valid or absent — a partial write (disk full, process killed mid-write)
is never left in place. Both `checkpoint.json` and `checkpoint.tmp` are safe to delete
manually if needed.

**Error handling:** `save_checkpoint()` swallows all exceptions and logs a `WARNING`.
A failed save is not fatal — the pipeline continues and the next company's save will
retry. The user does not lose work already written.

**Lifecycle:**
1. `load_checkpoint(icp_text)` — called at the top of `run_pipeline()` after the dry-run
   guard. Returns `None` if no file, hash mismatch, or deserialization error.
2. `tracker.seed(checkpoint_leads.business)` — checkpoint companies are pre-seeded into
   the `SeenTracker` so Pass 1 `filter_new()` skips them.
3. `_checkpoint_lead(lead)` closure — called from `_pass2_find_contacts` `on_lead`
   callback after each company finishes. Appends to `accumulated` and calls
   `save_checkpoint(accumulated, icp_text)` (full list, not a delta).
4. `checkpoint_leads + raw_leads` — checkpoint leads are merged before deduplication so
   they pass through email enrichment alongside freshly discovered leads.
5. `clear_checkpoint()` — called just before `run_pipeline()` returns on success.
   Silently no-ops if the file is missing (e.g. dry-run, first run, file deleted manually).

**Why full-list saves (not append)?**
Each save overwrites with the complete accumulated list. This keeps the file always
self-consistent — any single save is a valid, complete checkpoint. An append strategy
would require merging partial writes on reload, adding complexity with no benefit in
this single-writer, single-threaded asyncio context.

**Why MD5 instead of SHA-256?**
This is a stale-guard, not a cryptographic hash. The 8-char prefix of MD5 (32 bits)
is more than sufficient to distinguish different ICP files while keeping the stored
value short. Collision probability for two distinct ICPs: ~1 in 4 billion.

### `--model` flag: in-memory `settings` mutation before `asyncio.run()`

Add `--model` to `lgf research`. Before `asyncio.run()` (and before `print_banner()`),
apply the override:

```python
if model:
    settings.default_llm_model = model
```

`settings` is a pydantic-settings singleton imported at module level. Mutating it in
the main process before `asyncio.run()` is safe — asyncio is single-threaded and all
LLM calls happen after this line. `settings.default_llm_model` is read at call time
(not cached), so every `call_llm()` and `call_llm_json()` picks up the override
automatically. The config file on disk is never written.

The banner already reads `settings.default_llm_model`, so it shows the overridden
model name without any additional changes.

**Scope:** `lgf research` only. `lgf validate-icp` does not need this flag — it only
calls `parse_icp()` which runs a single LLM call; if that use case arises it can be
added later.

---

## Alternatives Considered

### Checkpoint: append-only JSONL (rejected)

Write one JSON line per lead instead of overwriting the whole file. Cheaper per-write,
but requires parsing all lines + deduplication on load. Full-list overwrite is simpler
and the checkpoint is always ≤ a few hundred KB — the performance difference is negligible.

### Checkpoint: pass checkpoint path through all function signatures (rejected)

Would require `checkpoint_path` as a parameter on `run_pipeline`, `_pass2_find_contacts`,
and `_process_company`. Three function signatures changed for a path that users never
configure. Fixed path avoids all of this.

### Checkpoint: save only on `KeyboardInterrupt` / signal handler (rejected)

Signal-based saves are unreliable (SIGKILL cannot be caught) and don't protect against
mid-run OOM or network timeouts. Write-after-each-company costs one atomic file rename
per company — roughly 30–100ms of disk I/O over a 15-minute run.

### `--model`: add `model` parameter to `run_pipeline()` (rejected)

Would require threading `model` through `run_pipeline` → `_pass2_find_contacts` →
`_process_company` → every `call_llm()` call (6+ files). Mutating `settings` in-memory
achieves the same result with 4 lines in `main.py`.

### `--model`: save back to config file (rejected)

The user explicitly asked for a **per-run** override. Writing to disk would silently
change the global default, which is the opposite of the feature's intent.

---

## Consequences

### Positive
- Interrupted runs (network error, OOM, `Ctrl+C`) resume from the last scored company
  instead of starting over — no quota wasted, no leads lost.
- The ICP hash guard prevents stale checkpoints from contaminating unrelated runs.
- `--model` enables per-run model experimentation (quality testing, cost comparison)
  without config management overhead.
- The banner reflects the active model, so the user always knows which model a run used.

### Negative / Trade-offs
- `checkpoint.json` persists between runs. If a user abandons a run and starts a new
  one with the same ICP, the checkpoint will be loaded. They can delete it manually or
  run with a modified ICP (which invalidates the hash). A future `lgf checkpoint clear`
  command could make this more convenient.
- In-memory `settings` mutation is a module-level side effect. Tests that call
  `run_pipeline()` after `research()` has applied `--model` in the same process would
  see the mutated model name. Current tests call `run_pipeline()` independently so this
  is not a problem in practice.

---

## Implementation

| File | Change |
|---|---|
| `src/pipeline/checkpoint.py` | **New** — `save_checkpoint`, `load_checkpoint`, `clear_checkpoint` |
| `src/pipeline/runner.py` | Import checkpoint; add `on_lead` param to `_pass2_find_contacts`; load/merge/clear checkpoint in `run_pipeline` |
| `src/main.py` | Add `--model` flag; apply to `settings.default_llm_model` before `asyncio.run()` |

## Related

- `explanation/checkpoint-resume.md` — user-facing mental model
- `reference/cli-commands.md` — updated `--model` flag
- `ADR-007` — cross-run dedup (SeenTracker), which checkpoint pre-seeds
- `ADR-016` — parallel extraction (asyncio.gather pattern checkpoint hooks into)
- `ADR-018` — module-level singleton pattern (same rationale used for `--model`)
