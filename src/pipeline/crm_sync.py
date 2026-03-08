# pipeline/crm_sync.py — Syncs new leads to the Google Sheets CRM after each run.
#
# Responsibilities (single class, 3 methods):
#   1. load_existing()      — fetch current CRM rows, return company names + linkedin URLs
#   2. filter_new_leads()   — drop leads already in the CRM (company fuzzy OR linkedin exact)
#   3. append_leads()       — write net-new leads to the sheet in one batch API call
#
# Auth: OAuth 2.0 Desktop App via gspread.
#   - First call opens a browser tab for one-time authorization.
#   - Token is cached to ~/.config/gspread/authorized_user.json and auto-refreshed.
#   - Subsequent calls are fully silent.
#
# Column positioning: the sheet has metadata columns (Total:, Lead Sourcer) before Business.
# We read the header row once in __init__ to find the exact 0-indexed positions of
# "Business" and "LinkedIn" — so the code is immune to columns being added/reordered.
#
# Writing: we use update() with an explicit cell address (e.g. "C42") instead of
# append_rows() because append_rows() lets the Sheets API auto-detect the table range,
# which can place data in the wrong columns when the header has irregular structure.

import logging

import gspread
import gspread.utils
from thefuzz import fuzz

from src.schemas.lead import Lead

logger = logging.getLogger(__name__)

# Same fuzzy threshold used by SeenTracker and deduplicator — keep consistent.
_SIMILARITY_THRESHOLD = 85

# CRM columns we write, in order — must match the actual Google Sheet header exactly.
_CRM_COLUMNS = [
    "Business",
    "Champion Full name",
    "First",
    "Last",
    "Champion(s) Email",
    "LinkedIn",
    "Job Position",
    "ICP Score",
    "Website",
    "Phone",
    "Date",
]


def _lead_to_row(lead: Lead) -> list:
    """
    Convert a Lead to a list of values matching _CRM_COLUMNS order.

    "Champion Full name" is derived by joining first + last — not stored
    separately on the Lead model, so we build it here.
    """
    full_name = f"{lead.first or ''} {lead.last or ''}".strip()
    return [
        lead.business,
        full_name,
        lead.first or "",
        lead.last or "",
        lead.email or "",
        lead.linkedin or "",
        lead.job_position or "",
        f"{lead.icp_fit_score} — {lead.icp_fit_reason}" if lead.icp_fit_reason else lead.icp_fit_score,
        lead.website or "",
        lead.phone or "",
        lead.date,
    ]


def _fuzzy_match(name: str, existing: list[str]) -> bool:
    """Return True if name fuzzy-matches any existing business name (threshold 85)."""
    a = name.lower().strip()
    for stored in existing:
        similarity = max(fuzz.token_sort_ratio(a, stored), fuzz.partial_ratio(a, stored))
        if similarity >= _SIMILARITY_THRESHOLD:
            return True
    return False


class CRMSync:
    """
    Handles reading from and writing to the Google Sheets CRM.

    Opened once per pipeline run — the worksheet handle and column indices are
    resolved in __init__ and reused across all method calls.
    """

    def __init__(self, sheet_id: str, credentials_path: str, tab_name: str) -> None:
        """
        Open the target worksheet via OAuth and resolve column positions from the header.

        Reading the header once here means load_existing() and append_leads() both
        use the same resolved indices — no repeated header parsing.

        Args:
            sheet_id:         Google Sheets file ID (from the URL).
            credentials_path: Path to client_secret.json (OAuth 2.0 Desktop App).
            tab_name:         Worksheet tab name (text label at the bottom of the sheet).
        """
        # gspread.oauth() handles the full token lifecycle:
        # - First call: opens browser for user authorization.
        # - After: reads ~/.config/gspread/authorized_user.json and refreshes silently.
        gc = gspread.oauth(credentials_filename=credentials_path)
        self._sheet = gc.open_by_key(sheet_id).worksheet(tab_name)

        # Resolve column positions from header row (0-indexed).
        # We do this once here so both load_existing() and append_leads() share them.
        header = self._sheet.row_values(1)
        try:
            self._biz_col = header.index("Business")      # 0-indexed
            self._li_col = header.index("LinkedIn")        # 0-indexed
        except ValueError as exc:
            raise ValueError(f"Required column not found in sheet header: {exc}") from exc

        logger.debug(
            "CRMSync: opened tab '%s' — Business@col%d, LinkedIn@col%d",
            tab_name, self._biz_col + 1, self._li_col + 1,
        )

    def load_existing(self) -> tuple[list[str], set[str]]:
        """
        Fetch the current CRM state for dedup.

        Uses get_all_values() (raw rows) indexed by the column positions found in
        __init__ — immune to duplicate or irregular headers elsewhere in the sheet.

        Returns:
            existing_businesses: Lowercased company names — list for fuzzy matching.
            existing_linkedins:  LinkedIn URLs — set for O(1) exact lookup.
        """
        all_rows = self._sheet.get_all_values()  # list[list[str]], row 0 = headers
        data_rows = all_rows[1:]  # skip header

        existing_businesses = [
            r[self._biz_col].lower().strip()
            for r in data_rows
            if len(r) > self._biz_col and r[self._biz_col].strip()
        ]
        existing_linkedins = {
            r[self._li_col].strip()
            for r in data_rows
            if len(r) > self._li_col and r[self._li_col].strip()
        }

        logger.info(
            "CRMSync: loaded %d companies, %d linkedin URLs from sheet",
            len(existing_businesses), len(existing_linkedins),
        )
        return existing_businesses, existing_linkedins

    def filter_new_leads(
        self,
        leads: list[Lead],
        existing_businesses: list[str],
        existing_linkedins: set[str],
    ) -> list[Lead]:
        """
        Return only leads not already present in the CRM.

        Two dedup signals — either one triggers a skip:
          - Company name: fuzzy match (handles "Acme Corp" vs "Acme Corporation")
          - LinkedIn URL: exact match (a URL either matches or it doesn't)

        Args:
            leads:                New leads from this pipeline run.
            existing_businesses:  Lowercased business names already in the CRM.
            existing_linkedins:   LinkedIn URLs already in the CRM.
        """
        new_leads = []
        for lead in leads:
            # Person-level dedup: exact linkedin URL match
            if lead.linkedin and lead.linkedin in existing_linkedins:
                logger.debug("CRMSync: skipping %s (linkedin already in CRM)", lead.business)
                continue

            # Company-level dedup: fuzzy name match
            if _fuzzy_match(lead.business, existing_businesses):
                logger.debug("CRMSync: skipping %s (company fuzzy-matched in CRM)", lead.business)
                continue

            new_leads.append(lead)

        skipped = len(leads) - len(new_leads)
        logger.info(
            "CRMSync: %d new leads to append, %d skipped as duplicates",
            len(new_leads), skipped,
        )
        return new_leads

    def append_leads(self, leads: list[Lead]) -> None:
        """
        Append new leads to the sheet at the correct column position.

        Uses update() with an explicit cell address rather than append_rows() to avoid
        the Sheets API misdetecting the table range (which caused data to land in the
        wrong columns when the sheet has irregular headers like 'Total:' before 'Business').

        Strategy: find the last non-empty row in the Business column, then write
        immediately below it — always lands in the right place regardless of sheet structure.

        Args:
            leads: Net-new leads after dedup filtering.
        """
        if not leads:
            return

        rows = [_lead_to_row(lead) for lead in leads]

        # col_values() returns values up to the last non-empty cell (1-indexed column).
        # len() gives the row number of the last occupied Business cell.
        # +1 moves to the next empty row.
        biz_col_values = self._sheet.col_values(self._biz_col + 1)  # 1-indexed
        next_row = len(biz_col_values) + 1

        # Build explicit cell address (e.g. "C42") — no ambiguity about where data lands.
        start_cell = gspread.utils.rowcol_to_a1(next_row, self._biz_col + 1)
        self._sheet.update(start_cell, rows, value_input_option="USER_ENTERED")

        logger.info(
            "CRMSync: appended %d rows starting at %s", len(rows), start_cell
        )
