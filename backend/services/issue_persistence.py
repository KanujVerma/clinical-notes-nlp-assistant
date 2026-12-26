"""Shared persistence helper for operational validation issues."""
import json
from typing import Iterable, Optional
from models import OperationalIssue
from validation.checker import check_extraction


def persist_extraction_issues(
    db_session,
    workspace_id: str,
    note_id: int,
    source_revision_id: str,
    extraction_id: str,
    rev=None,
    ext=None,
    pre_issues: Optional[Iterable[dict]] = None,
) -> list[OperationalIssue]:
    """Persist precomputed or dynamically checked OperationalIssue rows."""
    rows: list[OperationalIssue] = []
    if pre_issues is not None:
        for iss in pre_issues:
            evidence_span = iss.get("evidence_span")
            op_iss = OperationalIssue(
                workspace_id=workspace_id,
                note_id=note_id,
                source_revision_id=source_revision_id,
                extraction_id=extraction_id,
                issue_code=iss["issue_code"],
                category=iss["category"],
                severity=iss["severity"],
                item_id=iss.get("item_id"),
                field_path=iss.get("field_path"),
                evidence_span_json=json.dumps(evidence_span) if evidence_span else None,
                safe_explanation=iss.get("safe_explanation", ""),
                check_policy_version=iss.get("check_policy_version", "1.0.0"),
            )
            db_session.add(op_iss)
            rows.append(op_iss)
        return rows

    for iss in check_extraction(rev, ext):
        op_iss = OperationalIssue(
            workspace_id=workspace_id,
            note_id=note_id,
            source_revision_id=source_revision_id,
            extraction_id=extraction_id,
            issue_code=iss.issue_code,
            severity=iss.severity,
            category=iss.category,
            item_id=iss.item_id,
            field_path=iss.field_path,
            evidence_span_json=json.dumps(iss.evidence_span) if iss.evidence_span else None,
            safe_explanation=iss.safe_explanation,
            check_policy_version=iss.check_policy_version,
        )
        db_session.add(op_iss)
        rows.append(op_iss)
    return rows
