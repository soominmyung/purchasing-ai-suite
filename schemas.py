"""Pydantic schemas: the API's request and response structures, validated at the API boundary in
routers/pipeline.py. What passes between the agents inside the pipeline is plain dicts: the
analysis agent's output is described by its prompt (prompts/analysis.md) and checked by the
code checks (services/quality_checks.py).
"""
from typing import Any, Optional

from pydantic import BaseModel, Field


class RunPipelineRequest(BaseModel):
    """Pipeline input: CSV content + filename (for snapshot date extraction)."""
    csv_content: str
    csv_filename: Optional[str] = None  # e.g. Urgent_Stock_050425.csv → 2025-04-05


class RunPipelineResponse(BaseModel):
    """Pipeline execution result."""
    groups: list[dict[str, Any]] = Field(default_factory=list)  # Item Grouping result
    # Analysis reports, after a notice for each supplier whose run stopped on an error (see failures)
    reports: list[dict[str, Any]] = Field(default_factory=list)
    requests: list[dict[str, Any]] = Field(default_factory=list)  # purchase request markdown
    emails: list[dict[str, Any]] = Field(default_factory=list)  # email draft text
    evaluations: list[dict[str, Any]] = Field(default_factory=list)  # AI quality report
    # What an error kept from being made: supplier, document and error. document is "pr" or
    # "email_draft" when only that one is missing above, and null when the supplier has no draft at all
    failures: list[dict[str, Any]] = Field(default_factory=list)
    run_id: Optional[str] = None  # the run record's id (runs/<run_id>.json)
