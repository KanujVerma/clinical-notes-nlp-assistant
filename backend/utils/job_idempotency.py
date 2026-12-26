"""Shared idempotency validation, hashing, and commit helpers for Job creation."""
import hashlib
import json
from typing import Any, Callable, Optional
from sqlalchemy.exc import IntegrityError
from models import Job


def is_valid_idempotency_key(idempotency_key: Any) -> bool:
    if idempotency_key is None:
        return True
    return (
        isinstance(idempotency_key, str)
        and bool(idempotency_key.strip())
        and len(idempotency_key) <= 128
    )


def hash_job_request(data: dict) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def find_job_by_idempotency_key(db, workspace_id: str, idempotency_key: Optional[str]) -> Optional[Job]:
    if not idempotency_key:
        return None
    return db.query(Job).filter(
        Job.workspace_id == workspace_id,
        Job.idempotency_key == idempotency_key,
    ).first()


def commit_job_with_idempotency(
    db,
    workspace_id: str,
    job: Job,
    idempotency_key: Optional[str],
    replay_or_conflict: Callable[[Job], Any],
):
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = find_job_by_idempotency_key(db, workspace_id, idempotency_key)
        if existing:
            return replay_or_conflict(existing)
        raise
    return None
