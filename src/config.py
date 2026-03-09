# config.py — Single source of truth for all settings.
# All modules must import `settings` from here. Never use os.environ directly.
#
# Config priority (lowest → highest):
#   1. ~/.lgf/.env   — written by `lgf init`; permanent global keys for installed users
#   2. .env (CWD)    — developer local override (project clone)
#   3. env vars      — always wins (CI/CD, Docker, shell export)

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# ~/.lgf/ is the global config home created by `lgf init`
_LGF_HOME = Path.home() / ".lgf"
_GLOBAL_ENV = _LGF_HOME / ".env"


class Settings(BaseSettings):
    """Loads all configuration from environment variables / .env files.

    pydantic-settings v2 reads env_file as a list left-to-right, with later
    files taking precedence. Env vars always supersede all file values.
    """

    model_config = SettingsConfigDict(
        # Priority: env vars > local .env > global ~/.lgf/.env
        env_file=[str(_GLOBAL_ENV), ".env"],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API keys
    tavily_api_key: str
    openrouter_api_key: str

    # LLM settings
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    default_llm_model: str = "google/gemini-2.0-flash-001"
    fallback_llm_model: str = "anthropic/claude-3-5-haiku"

    # Pipeline tuning
    max_search_results: int = 10       # results per query from Tavily
    max_concurrent_crawls: int = 5     # parallel crawl4ai sessions
    max_contact_searches: int = 3      # Tavily results per company in Pass 2 contact search
    max_concurrent_extractions: int = 5  # parallel LLM calls: Pass 1 extraction + Pass 2 per-company

    # Firecrawl API key — optional, enables the 3rd-tier crawl fallback.
    # Leave empty to skip Firecrawl and use only crawl4ai + Scrapling.
    firecrawl_api_key: str = ""

    # Cross-run dedup — default to ~/.lgf/data/ so all users share one seen-file
    # per machine, not one per project clone. Still overridable via env var.
    seen_companies_path: str = str(_LGF_HOME / "data" / "seen_companies.json")

    # Email enrichment — both optional; enrichment is skipped when empty
    # Apollo.io: must be a MASTER API key (Settings > Integrations > Apollo API)
    apollo_api_key: str = ""
    # Hunter.io: standard API key from dashboard.hunter.io
    hunter_api_key: str = ""
    # Enricher version: "v1" = match by name (fast), "v2" = search by role (smarter)
    # v2 finds the RIGHT champion via Apollo Search instead of relying on Tavily's name.
    # Set APOLLO_ENRICHER_VERSION=v2 in .env to activate.
    apollo_enricher_version: str = "v1"

    # Google Sheets CRM sync — all optional, sync is skipped when sheet_id is empty
    google_sheet_id: str = ""                           # Sheet ID from the URL (between /d/ and /edit)
    google_sheet_tab: str = "Sheet1"                    # Tab name at the bottom of the sheet
    google_credentials_path: str = "client_secret.json" # OAuth 2.0 Desktop App credentials

    # Multi-threading threshold — avg rubric score (0–10) to trigger multi-contact search.
    # Lower = more companies get multi-threaded (more Tavily/LLM calls, more CSV rows).
    # Default 6.0: only companies with a structured People org AND growth signals qualify.
    # Set MULTI_THREAD_SCORE_THRESHOLD=10 to effectively disable multi-threading.
    multi_thread_score_threshold: float = 6.0

    # Logging
    log_level: str = "INFO"


# Module-level singleton — import this everywhere
settings = Settings()
