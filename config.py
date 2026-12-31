"""Configuration: environment variable based."""
from datetime import date
from typing import Optional
from pydantic_settings import BaseSettings

from tracing import configure_tracing


class Settings(BaseSettings):
    """Application settings."""

    # Security: loaded from .env or environment variables (no defaults)
    openai_api_key: Optional[str] = None
    
    # API access token (X-API-Key header verification)
    api_access_token: Optional[str] = None

    # Analysis and purchase request review use Haiku. Email review uses Luna
    # (services/agents.py). Both OpenAI and Anthropic credentials are required.
    judge_model: str = "claude-haiku-5-5"
    judge_effort: str = "medium"
    # An analysis that fails a blocking check is sent back to the analysis agent with the failures
    # before any document is written: up to this many times for the code checks, and as many
    # again for the judge's checks (services/agents.py).
    analysis_rewrites: int = 2
    # A purchase request whose text fails a blocking check goes back to the approval agent the same
    # way, up to this many times.
    approval_rewrites: int = 2
    # Suppliers of one CSV run at the same time; the rest wait their turn. More finish a long CSV
    # sooner and use more of the model providers' limits per minute (services/retries.py waits when
    # one is reached). 1 runs them one after another.
    suppliers_at_once: int = 3
    # Time limits on every model call, so one call that never answers cannot hold up a run.
    # Each call has its limit to itself: the analysis, and each rewrite of it, may take 120
    # seconds. On a supplier with four history documents of about two thirds of a page each, the
    # analysis takes 60 to 75 seconds.
    # A judge call that runs out is retried once; its checks are then recorded as "Not checked",
    # which counts as not passed (services/quality_checks.py).
    llm_timeout_seconds: int = 120
    llm_retries: int = 1
    judge_timeout_seconds: int = 90
    judge_retries: int = 1
    # History given to the analysis agent (agreed with the purchasing team): documents from the
    # last 12 months before the snapshot date, at most 5 per supplier and 5 per item.
    history_window_months: int = 12
    history_docs_per_scope: int = 5
    # The analysis is as of the snapshot date, so the stock data must be current (stock moves
    # every day; outbound runs at weekends too; the snapshot is taken nightly at 23:00). A run
    # accepts a snapshot up to 3 days old, and the report shows its age beside the date.
    require_fresh_snapshot: bool = True
    max_snapshot_age_days: int = 3
    # The run date the snapshot's age is measured against, and the date on the report and the
    # purchase request. Unset, it is the actual date the run is made. Set (RUN_DATE) only to run
    # fixed past data: the example case, whose snapshot is 2025-04-05, is run as of 2025-04-06
    # (the case file gives that date to scripts/run_dev_case.py).
    run_date: Optional[str] = None
    # A self-hosted model served by vLLM (OpenAI-compatible API), used for a model named
    # "local:<served model name>": the SFT base-model screening on the RTX 5090 and, later, the
    # fine-tuned analysis model on the GCP L4 VM.
    local_llm_url: str = "http://localhost:8000/v1"
    local_llm_api_key: Optional[str] = None
    local_llm_max_tokens: int = 6000
    # Run records (services/run_record.py): one JSON file per run on the server.
    run_records_enabled: bool = True
    # The quality-check document is the operator's: saved on the server beside the run record, not
    # sent to the buyer, whose drafts carry the unresolved checks at their top.
    # True sends it with the drafts too (e.g. the public demo).
    deliver_evaluation_report: bool = False
    run_records_dir: str = "runs"
    # True only behind a proxy that sets X-Forwarded-For (the Cloud Run demo). On the
    # company server the connection address is the requesting PC.
    trust_forwarded_for: bool = False


    # Security: per-IP daily request limit
    rate_limit_per_day: int = 5
    
    # LangSmith: Observability (tracing)
    langchain_tracing_v2: bool = False
    langchain_endpoint: str = "https://api.smith.langchain.com"
    langchain_api_key: Optional[str] = None
    langchain_project: str = "purchasing-automation"
    # On by default, so that real company data never reaches LangSmith by omission: traces then
    # carry structure, timings, token counts and model names, but no prompt or response text, no
    # metadata beyond fixed keys and no error message beyond the exception's type and where it was
    # raised (tracing.py). Applies wherever the pipeline runs, scripts included. Turn it off
    # (LANGSMITH_HIDE_CONTENT=false) only on synthetic data.
    langsmith_hide_content: bool = True

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

# LangSmith set up from these settings before anything is traced, whatever imports them first
# (the API server or a script): tracing.py
configure_tracing(settings)


def run_date() -> date:
    """The date of the run: the actual date, unless settings.run_date is set to run fixed past
    data as of a given day."""
    return date.fromisoformat(settings.run_date) if settings.run_date else date.today()
