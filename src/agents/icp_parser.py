# agents/icp_parser.py — Converts free-text ICP into a structured ICPInput.
#
# Runs ONCE at pipeline startup. The result is passed to every subsequent agent.
# Keeping parsing separate means the user can write natural-language ICPs
# without maintaining a JSON schema.

import logging

from src.llm import call_llm_json
from src.schemas.icp import ICPInput

logger = logging.getLogger(__name__)

# Structured output schema — enforces the exact shape we parse into ICPInput.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "target_roles":      {"type": "array",   "items": {"type": "string"}},
        "company_size_min":  {"type": "integer"},
        "company_size_max":  {"type": "integer"},
        "industries":        {"type": "array",   "items": {"type": "string"}},
        "geographies":       {"type": "array",   "items": {"type": "string"}},
        "buying_signals":    {"type": "array",   "items": {"type": "string"}},
        "exclude_keywords":  {"type": "array",   "items": {"type": "string"}},
        "min_fit_score":     {"type": "integer"},
    },
    # strict: True requires every property in "required" and additionalProperties: false.
    "required": ["target_roles", "company_size_min", "company_size_max",
                 "industries", "geographies", "buying_signals", "exclude_keywords",
                 "min_fit_score"],
    "additionalProperties": False,
}

_SYSTEM = "You are an expert sales analyst. Extract structured information from ICP descriptions."

_PROMPT_TEMPLATE = """
Extract the Ideal Customer Profile (ICP) from the text below and return a JSON object
with exactly these keys:

{{
  "target_roles": ["list of job titles"],
  "company_size_min": <integer, minimum employees>,
  "company_size_max": <integer, maximum employees>,
  "industries": ["list of industries/verticals"],
  "geographies": ["list of countries, regions, or cities"],
  "buying_signals": ["list of observable behaviors indicating the company needs the product"],
  "exclude_keywords": ["list of terms or company types that disqualify a lead"],
  "min_fit_score": <integer 0-10, minimum score to include a lead; default 6 if not specified>
}}

Rules:
- All list values must be strings.
- company_size_min and company_size_max must be integers (use 0 and 9999 if not specified).
- If the text contains a "## FOCUS CONSTRAINT" section, treat it as the highest-priority
  override for the fields it mentions (e.g. industries, geographies). For fields the
  FOCUS does not mention, use the values from the rest of the ICP as normal.
- Return ONLY the JSON object, no extra text.

ICP TEXT:
{icp_text}
"""


async def parse_icp(raw_text: str) -> ICPInput:
    """
    Parse a free-text ICP description into a structured ICPInput model.

    Args:
        raw_text: The ICP as a markdown file or inline string written by the user.

    Returns:
        ICPInput with all fields populated. raw_text is stored for use in prompts.

    Raises:
        RuntimeError: If the LLM returns invalid or incomplete data.
    """
    logger.info("Parsing ICP from text (%d chars)...", len(raw_text))

    prompt = _PROMPT_TEMPLATE.format(icp_text=raw_text)
    data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)

    # Merge the raw_text back in — agents use it for richer prompts
    data["raw_text"] = raw_text

    try:
        icp = ICPInput(**data)
    except Exception as exc:
        raise RuntimeError(f"ICP parsing failed — LLM returned unexpected structure: {exc}") from exc

    logger.info(
        "ICP parsed | roles=%d | industries=%d | geographies=%d | signals=%d",
        len(icp.target_roles),
        len(icp.industries),
        len(icp.geographies),
        len(icp.buying_signals),
    )
    return icp
