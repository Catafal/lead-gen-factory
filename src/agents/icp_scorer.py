# agents/icp_scorer.py — Scores a lead against the ICP (0-10) with reasoning.
#
# Scoring is separate from extraction so each agent has a single responsibility.
# The score + reason are attached to the Lead before dedup and output filtering.

import logging

from src.llm import call_llm_json
from src.schemas.icp import ICPInput
from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Structured output schema — score integer + one-sentence reason string.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "score":  {"type": "integer"},
        "reason": {"type": "string"},
    },
    "required": ["score", "reason"],
    "additionalProperties": False,
}

_SYSTEM = "You are a B2B sales qualification expert. Score leads against an ICP objectively."

_PROMPT_TEMPLATE = """
Score this lead against the ICP on a scale of 0 to 10.

ICP:
{icp_text}

Key criteria:
- Target roles: {roles}
- Company size: {size_min}–{size_max} employees
- Industries: {industries}
- Geographies: {geographies}
- Buying signals: {signals}
- Disqualifiers: {excludes}

Lead to score:
- Business: {business}
- Contact: {first} {last}
- LinkedIn: {linkedin}
- Website: {website}
- Location: {place_of_work}

Scoring guide:
  9-10: Perfect match on all criteria + buying signals present
  7-8:  Strong match, minor gaps (e.g. unknown company size)
  5-6:  Partial match — some criteria fit, others unknown or weak
  3-4:  Weak match — geography or industry mismatch
  0-2:  Clear disqualifier present (wrong industry, too small/large, excluded type)

Return a JSON object:
{{
  "score": <integer 0-10>,
  "reason": "<one sentence explaining the score>"
}}

Return ONLY the JSON object.
"""


async def score_lead(lead: Lead, icp: ICPInput) -> tuple[int, str]:
    """
    Score a lead's ICP fit.

    Args:
        lead: Extracted lead to evaluate.
        icp:  Parsed ICP with criteria.

    Returns:
        Tuple of (score 0-10, one-sentence reason string).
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
        first=lead.first or "",
        last=lead.last or "",
        linkedin=lead.linkedin or "",
        website=lead.website or "",
        place_of_work=lead.place_of_work or "",
    )

    try:
        data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)
        score = int(data.get("score", 0))
        reason = str(data.get("reason", ""))
        # Clamp to valid range in case the LLM goes out of bounds
        score = max(0, min(10, score))
        return score, reason
    except Exception as exc:
        logger.warning("Scoring failed for '%s': %s", lead.business, exc)
        return 0, "Scoring failed"
