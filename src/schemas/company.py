# schemas/company.py — Intermediate schema for Pass 1 (company discovery).
#
# This is NOT the final output. It's a lighter-weight model that represents
# a discovered company before we know who works there. Pass 2 (contact_finder)
# enriches these into full Lead objects.
#
# Why a separate schema? Single Responsibility — Pass 1 answers "what companies
# match the ICP?", Pass 2 answers "who is the right person at each company?".

from pydantic import BaseModel


class CompanyLead(BaseModel):
    """A company discovered in Pass 1, before contact enrichment."""

    business: str                    # company name (required — it's the entity key)
    website: str | None = None       # homepage URL, if found on the page
    place_of_work: str | None = None # "CompanyName, City" — for context in Pass 2
    source_url: str                  # the page where we found this company
