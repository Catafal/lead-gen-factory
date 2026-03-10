# Checkpoint and Resume

## The Problem

A full pipeline run takes 15–20 minutes. The slow phase is **Pass 2** — contact discovery
and ICP scoring — which runs one Tavily search + one LLM scoring call per company. If the
run is killed mid-way (network timeout, OOM, `Ctrl+C`, SSH disconnect), two things go wrong:

1. `write_csv()` never fires → the scored leads are lost.
2. `tracker.add_and_save()` never fires → the companies are not marked as seen.

On restart, the user starts from scratch: re-searching the same companies, re-spending
Tavily quota, re-paying LLM credits. On a 30-company run that crashed at company 22, that
is 22 wasted companies of work — about 10 minutes lost.

## The Solution: Write-After-Each-Company

After each company finishes Pass 2 (contact found, ICP score assigned), the pipeline
immediately writes the full accumulated lead list to `~/.lgf/data/checkpoint.json`.

If the run crashes at company 22, the checkpoint holds 21 complete leads. The next run
with the same ICP finds the checkpoint, loads those 21 leads, and pre-seeds the
`SeenTracker` with their company names — Pass 1 skips them entirely. Pass 2 resumes
from company 22 onward.

## How Resume Works Step by Step

```
Run 1 (crashes at company 22/30):
  ├─ Pass 1: discovers 30 companies
  ├─ Pass 2:
  │    companies 1-21: scored ✓ → checkpoint saved after each one
  │    company 22: in progress...
  │    CRASH — checkpoint holds 21 leads
  └─ write_csv(): never called

Run 2 (same ICP):
  ├─ load_checkpoint() → 21 leads found, ICP hash matches
  │    → "Resuming from checkpoint: 21 leads already scored"
  ├─ tracker.seed(checkpoint_leads.businesses) → 21 companies pre-seeded
  ├─ Pass 1: discovers companies → filter_new() removes the 21 → 9 new companies remain
  ├─ Pass 2: processes only those 9 new companies; checkpoint_lead() called after each
  ├─ Merge: 21 checkpoint leads + new leads → dedup + score filter
  ├─ Email enrichment: runs on ALL qualified leads (including checkpoint ones)
  ├─ write_csv(): writes the complete result
  └─ clear_checkpoint(): checkpoint deleted — run is complete
```

## The ICP Hash Guard

The checkpoint stores an 8-character MD5 prefix of the raw ICP text. On load, the stored
hash is compared to the hash of the current ICP text. If they differ, the checkpoint is
**silently ignored** — the run starts fresh.

This prevents a checkpoint from a Spain run from being loaded when the user starts a France
run. Since both runs share the same `checkpoint.json` path, the hash guard is the only
thing that distinguishes them.

```
checkpoint.json:  { "icp_hash": "a3f7bc12", "leads": [...] }
current ICP hash:  "a3f7bc12"  → match → checkpoint loaded
current ICP hash:  "f8d2a901"  → mismatch → checkpoint ignored, fresh run
```

**Hash collision risk:** 8 hex characters = 32 bits of entropy. The probability that two
different ICP files share the same 8-char prefix is ~1 in 4 billion — negligible in practice.

## Atomic Writes

The checkpoint is never partially written. Every save uses a `.tmp` → rename swap:

```
write checkpoint.tmp  (complete JSON)
rename checkpoint.tmp → checkpoint.json  (atomic on POSIX filesystems)
```

If the process is killed between the write and the rename, `checkpoint.tmp` may be left
on disk but `checkpoint.json` still holds the previous complete checkpoint. The `.tmp`
file is safe to delete manually.

## Error Handling

All three functions (`save_checkpoint`, `load_checkpoint`, `clear_checkpoint`) swallow
exceptions and log a `WARNING` instead of raising. The rationale:

- A failed checkpoint **save** is not a fatal error — the pipeline continues and the
  next company's save will retry. The user may lose one company's leads if the process
  crashes immediately after a failed save, but this is rare (e.g. disk full).
- A failed checkpoint **load** means the pipeline starts fresh — a safe, conservative
  default. No corrupt state is loaded.
- A failed checkpoint **clear** after a successful run is non-fatal — the stale
  checkpoint will be ignored on the next run anyway (ICP hash won't match once the ICP
  changes, and will be overwritten if the ICP is the same).

## Email Enrichment for Resumed Leads

Checkpoint leads that were scored in a previous run **do** pass through email enrichment
in the current run. They are merged with fresh leads **before** the enrichment step:

```python
raw_leads = checkpoint_leads + raw_leads  # merge before dedup
# ...
await enrich_fn(final_leads)              # enrichment runs on all qualified leads
```

This means a lead that was scored before the crash but hadn't yet received an email
attempt will get one on resume. Apollo and Hunter credits are spent on this pass — the
same as a fresh run. If the user does not want re-enrichment, they can delete the
checkpoint manually before resuming.

## Manual Checkpoint Management

The checkpoint file lives at `~/.lgf/data/checkpoint.json`. It is safe to:

- **View** with any JSON viewer: `cat ~/.lgf/data/checkpoint.json | python -m json.tool | head -30`
- **Delete** to force a fresh run: `rm ~/.lgf/data/checkpoint.json`

There is no CLI command for checkpoint management yet. Deleting the file has the same
effect as a fresh run — the pipeline will discover all companies again from Pass 1.

## What Is NOT Checkpointed

- **Pass 1 company discovery** — Pass 1 is fast (search + LLM extraction, bounded by
  `seen_companies.json`). Re-running it is acceptable and ensures fresh search results.
- **500+ large company stubs** — these bypass Pass 2 entirely and are reconstructed in
  seconds from the Pass 1 output on resume.
- **Email enrichment state** — no mid-enrichment checkpoint. If the run crashes during
  Pass 3, enrichment re-runs from scratch on the next run. Apollo credits may be
  double-spent in this edge case.
- **Hiring signal checks** — same as enrichment: re-runs on resume.

## Related

- `adr/ADR-019-checkpoint-resume-and-model-flag.md` — decision record
- `adr/ADR-007-cross-run-dedup.md` — SeenTracker (which checkpoint pre-seeds)
- `explanation/deduplication.md` — full dedup lifecycle
- `explanation/pipeline-overview.md` — Pass 2 architecture
