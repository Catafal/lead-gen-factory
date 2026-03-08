# schemas/lead.py — Lead output contract.
#
# All nullable fields (email, phone) are intentionally left for manual enrichment later.
# The CSV column order matches exactly what the user specified:
#   Business, First, Last, Email, LinkedIn, Website, Phone, Date, Place of Work

from pydantic import BaseModel, Field


class Lead(BaseModel):
    """A single extracted and scored lead."""

    # Core identity — must have at minimum a business name
    business: str = Field(description="Company name")
    first: str | None = Field(default=None, description="Decision maker first name")
    last: str | None = Field(default=None, description="Decision maker last name")

    # Contact — email and phone are empty in MVP, filled manually later
    email: str | None = Field(default=None, description="Champion email (manual enrichment)")
    linkedin: str | None = Field(default=None, description="Contact LinkedIn profile URL")
    website: str | None = Field(default=None, description="Company website URL")
    phone: str | None = Field(default=None, description="Contact phone (manual enrichment)")

    # Context
    date: str = Field(description="ISO date the lead was discovered (auto-filled by runner)")
    place_of_work: str | None = Field(
        default=None, description="Company name + city/country"
    )
    job_position: str | None = Field(
        default=None, description="Contact's job title (e.g. HR Director, CEO, COO)"
    )

    # Scoring — filled by icp_scorer agent
    icp_fit_score: int = Field(default=0, ge=0, le=10, description="ICP fit score 0-10")
    icp_fit_reason: str = Field(default="", description="LLM explanation for the score")

    # Provenance — useful for debugging and dedup
    source_url: str = Field(description="URL the lead was extracted from")

    # Contact tier — which fallback level found this contact (used for outreach personalization)
    # "hr" = ICP target role found | "operations" = COO/VP Ops | "leadership" = CEO/Founder | None = no contact
    contact_tier: str | None = Field(
        default=None,
        description="Contact tier: 'hr' | 'operations' | 'leadership' | '500+' | None",
    )

    # Hiring signal — True if the company is actively posting HR/People/L&D roles on LinkedIn.
    # Tagged after scoring (only for leads above the score threshold) to save Tavily credits.
    # Hot leads for outreach: high score AND hiring_signal=True.
    hiring_signal: bool = Field(
        default=False,
        description="True if company is actively posting HR/People/L&D roles",
    )

    # CSV column order for output (must match user spec)
    CSV_COLUMNS: list[str] = [
        "business",
        "first",
        "last",
        "email",
        "linkedin",
        "website",
        "phone",
        "date",
        "place_of_work",
        "icp_fit_score",
        "icp_fit_reason",
        "source_url",
        "contact_tier",
        "hiring_signal",
    ]
