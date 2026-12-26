from typing import Optional, Dict, Any, Literal
from pydantic import BaseModel, Field


class IssueDisposition(BaseModel):
    disposition: Literal["acknowledged", "dismissed", "resolved"]
    reason: str = Field(min_length=1, max_length=1000)


class ReviewMutationRequest(BaseModel):
    schema_version: str = "2.0.0"
    note_id: int
    source_revision_id: str
    extraction_id: str
    source_hash: str
    expected_lock_version: int
    expected_head_event_id: Optional[str] = None
    idempotency_key: Optional[str] = None
    event_kind: Literal["draft_saved", "review_completed", "review_reopened"] = "review_completed"
    item_decisions: Dict[str, Any] = Field(default_factory=dict)
    category_acknowledgments: Dict[str, bool] = Field(default_factory=dict)
    issue_dispositions: Dict[str, IssueDisposition] = Field(default_factory=dict)
    reviewed_snapshot: Optional[Dict[str, Any]] = None
    review_duration_ms: Optional[int] = None
