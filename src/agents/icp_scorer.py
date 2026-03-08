# agents/icp_scorer.py — Multi-dimensional ICP scoring with explicit rubric.
#
# Scoring is separate from extraction — single responsibility per agent.
# The score + reason are attached to the Lead before dedup and output filtering.
#
# Four dimensions are scored independently by the LLM, then combined in Python
# with fixed weights. This makes the final score transparent and auditable:
# the reason string carries the full breakdown so you can see exactly why a
# lead scored 7 vs 4.
#
# Weights (sum to 1.0):
#   40% company_fit    — right type of company? (industry, size, geography)
#   30% contact_fit    — right decision-maker found? (role, tier)
#   15% data_confidence — how complete is our data? (fields present vs missing)
#   15% intent_signals — are they in buying mode? (hiring, funding, growth)

import logging

from src.llm import call_llm_json
from src.schemas.company import CompanyLead
from src.schemas.icp import ICPInput
from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Four dimensional scores + one-sentence reason.
# Each dimension is an integer 0-10; final score is computed in Python.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "company_fit":     {"type": "integer"},
        "contact_fit":     {"type": "integer"},
        "data_confidence": {"type": "integer"},
        "intent_signals":  {"type": "integer"},
        "reason":          {"type": "string"},
    },
    "required": ["company_fit", "contact_fit", "data_confidence", "intent_signals", "reason"],
    "additionalProperties": False,
}

_SYSTEM = "You are a B2B sales qualification expert. Score leads against an ICP objectively using the provided rubric."

_PROMPT_TEMPLATE = """Score this lead across 4 dimensions (each 0–10).

── ICP ──────────────────────────────────────────────────────
{icp_text}

Target roles:   {roles}
Size range:     {size_min}–{size_max} employees
Industries:     {industries}
Geographies:    {geographies}
Buying signals: {signals}
Disqualifiers:  {excludes}

── Lead data ────────────────────────────────────────────────
Business:       {business}
Estimated size: {estimated_size}
Funding stage:  {funding_stage}
Location:       {place_of_work}
Website:        {website}
Contact:        {first} {last}
Job title:      {job_position}
Contact tier:   {contact_tier}
LinkedIn:       {linkedin}
Growth signals: {growth_signals}
Recent news:    {news_context}

── Scoring rubric ───────────────────────────────────────────

company_fit (0–10) — Does this company match the ICP profile?
  9–10: Industry + size + geography all clearly match
  6–8:  2 of 3 match, or 1 is uncertain
  3–5:  Only 1 criterion clearly matches, others unknown or partial
  0–2:  Clear mismatch on industry or geography

contact_fit (0–10) — Did we reach the right decision-maker?
  9–10: Tier is "hr" AND title exactly matches ICP target roles
  7–8:  Tier is "hr" with a closely related role
  5–6:  Tier is "operations" (COO, VP Ops, Chief People Officer)
  3–4:  Tier is "leadership" (CEO, Founder, MD)
  0–2:  No contact found OR title is clearly off-ICP

data_confidence (0–10) — How complete and reliable is our data?
  9–10: Website + size + location + contact name + LinkedIn all present
  6–8:  Most fields present, 1–2 missing
  3–5:  Several fields missing (no size, no location, or no LinkedIn)
  0–2:  Only company name known, minimal other data

intent_signals (0–10) — Is this company likely in buying mode right now?
  9–10: Multiple strong signals (hiring HR/L&D roles + recent funding + growth news)
  7–8:  One strong signal (actively hiring People roles, or just raised funding)
  4–6:  Mild signals (general growth mention, team expansion)
  0–3:  No signals detected

Return JSON with all 4 scores and a one-sentence reason summarising the overall fit:
{{
  "company_fit": <0-10>,
  "contact_fit": <0-10>,
  "data_confidence": <0-10>,
  "intent_signals": <0-10>,
  "reason": "<one sentence>"
}}
"""


async def score_lead(lead: Lead, icp: ICPInput, company: CompanyLead) -> tuple[int, str]:
    """
    Score a lead's ICP fit across 4 dimensions, then combine into a weighted score.

    The LLM scores each dimension independently using an explicit rubric.
    Python computes the final score so weights are deterministic and auditable.

    Args:
        lead:    Extracted and enriched lead to evaluate.
        icp:     Parsed ICP with criteria.
        company: The CompanyLead from Pass 1 — carries enrichment data (estimated_size,
                 funding_stage, growth_signals, news_context) not stored on Lead.

    Returns:
        Tuple of (final_score 0-10, reason string with dimensional breakdown).
        On failure, returns (0, "Scoring failed") — never raises.
    """
    prompt = _PROMPT_TEMPLATE.format(
        icp_text=icp.raw_text,
        roles=", ".join(icp.target_roles),
        size_min=icp.company_size_min,
        size_max=icp.company_size_max,
        industries=", ".join(icp.industries),
        geographies=", ".join(icp.geographies),
        signals=", ".join(icp.buying_signals),
        excludes=", ".join(icp.exclude_keywords),
        business=lead.business,
        estimated_size=company.estimated_size or "unknown",
        funding_stage=company.funding_stage or "unknown",
        place_of_work=lead.place_of_work or "unknown",
        website=lead.website or "unknown",
        first=lead.first or "",
        last=lead.last or "",
        job_position=lead.job_position or "unknown",
        contact_tier=lead.contact_tier or "none",
        linkedin=lead.linkedin or "unknown",
        growth_signals=", ".join(company.growth_signals) if company.growth_signals else "none detected",
        news_context=company.news_context or "none available",
    )

    try:
        data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)

        # Clamp each dimension independently before computing the weighted total
        cf  = max(0, min(10, int(data.get("company_fit",     0))))
        ct  = max(0, min(10, int(data.get("contact_fit",     0))))
        dc  = max(0, min(10, int(data.get("data_confidence", 0))))
        ist = max(0, min(10, int(data.get("intent_signals",  0))))

        # Weighted combination — computed in Python so weights are explicit and testable
        final_score = max(0, min(10, round(
            0.40 * cf +
            0.30 * ct +
            0.15 * dc +
            0.15 * ist
        )))

        # Prepend dimensional breakdown to reason for full transparency in output/CRM
        breakdown = f"company={cf} | contact={ct} | confidence={dc} | intent={ist}"
        reason = f"{breakdown} → {data.get('reason', '')}"

        return final_score, reason

    except Exception as exc:
        logger.warning("Scoring failed for '%s': %s", lead.business, exc)
        return 0, "Scoring failed"
