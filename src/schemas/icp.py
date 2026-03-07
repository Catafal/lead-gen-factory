# schemas/icp.py — Ideal Customer Profile input contract.
#
# The user provides a free-text ICP (markdown file or inline string).
# The icp_parser agent converts that text into this structured model.
# All downstream agents receive ICPInput — never the raw string alone.

from pydantic import BaseModel, Field


class ICPInput(BaseModel):
    """Structured ICP after LLM parsing. Carries raw_text for prompt injection."""

    # The original text is kept so prompts can reference the full nuance,
    # not just the extracted fields.
    raw_text: str = Field(description="Original ICP text as provided by the user")

    # Parsed fields — populated by icp_parser agent
    target_roles: list[str] = Field(description="Decision maker job titles to target")
    company_size_min: int = Field(description="Minimum company headcount")
    company_size_max: int = Field(description="Maximum company headcount")
    industries: list[str] = Field(description="Target verticals/sectors")
    geographies: list[str] = Field(description="Target countries, regions, or cities")
    buying_signals: list[str] = Field(
        description="Observable behaviors that indicate the company needs Skillia"
    )
    exclude_keywords: list[str] = Field(
        description="Terms or company types that disqualify a lead"
    )
    min_fit_score: int = Field(
        default=6,
        ge=0,
        le=10,
        description="Minimum ICP fit score (0-10) required for a lead to appear in output",
    )
