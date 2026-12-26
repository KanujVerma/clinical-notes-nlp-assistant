from flask import Blueprint, jsonify, g
from sqlalchemy import or_
from models.note import Note
from models.extraction import Extraction
from models.validation import Validation
from models.note_revision import NoteRevision
from models.review_event import ReviewEvent
from models.operational_issue import OperationalIssue, IssueEvent
from models.inference_run import InferenceRun
from models.job import Job
from models.source_asset import SourceAsset
from models.acquisition_run import AcquisitionRun
from utils.session import require_session

bp = Blueprint("reset", __name__)


@bp.delete("/api/reset")
def reset_workspace():
    sid = require_session()

    notes = g.db.query(Note).filter(or_(Note.session_id == sid, Note.workspace_id == sid)).all()
    note_ids = [n.id for n in notes]

    deleted_extractions = 0
    deleted_validations = 0
    if note_ids:
        deleted_extractions = g.db.query(Extraction).filter(Extraction.note_id.in_(note_ids)).count()
        deleted_validations = g.db.query(Validation).filter(Validation.note_id.in_(note_ids)).count()
        g.db.query(Validation).filter(Validation.note_id.in_(note_ids)).delete(synchronize_session=False)

    issue_filter = or_(OperationalIssue.workspace_id == sid, OperationalIssue.note_id.in_(note_ids)) if note_ids else (OperationalIssue.workspace_id == sid)
    issue_ids = [row[0] for row in g.db.query(OperationalIssue.id).filter(issue_filter).all()]
    if issue_ids:
        g.db.query(IssueEvent).filter(IssueEvent.issue_id.in_(issue_ids)).delete(synchronize_session=False)

    asset_ids = [row[0] for row in g.db.query(SourceAsset.id).filter(SourceAsset.workspace_id == sid).all()]

    review_filter = or_(ReviewEvent.workspace_id == sid, ReviewEvent.note_id.in_(note_ids)) if note_ids else (ReviewEvent.workspace_id == sid)
    g.db.query(ReviewEvent).filter(review_filter).delete(synchronize_session=False)
    if issue_ids:
        g.db.query(OperationalIssue).filter(OperationalIssue.id.in_(issue_ids)).delete(synchronize_session=False)
    inf_filter = or_(InferenceRun.workspace_id == sid, InferenceRun.note_id.in_(note_ids)) if note_ids else (InferenceRun.workspace_id == sid)
    g.db.query(InferenceRun).filter(inf_filter).delete(synchronize_session=False)
    ext_filter = or_(Extraction.workspace_id == sid, Extraction.note_id.in_(note_ids)) if note_ids else (Extraction.workspace_id == sid)
    g.db.query(Extraction).filter(ext_filter).delete(synchronize_session=False)
    rev_filter = or_(NoteRevision.workspace_id == sid, NoteRevision.note_id.in_(note_ids)) if note_ids else (NoteRevision.workspace_id == sid)
    g.db.query(NoteRevision).filter(rev_filter).delete(synchronize_session=False)
    g.db.query(Job).filter(Job.workspace_id == sid).delete(synchronize_session=False)
    g.db.query(Note).filter(or_(Note.session_id == sid, Note.workspace_id == sid)).delete(synchronize_session=False)
    if asset_ids:
        g.db.query(AcquisitionRun).filter(AcquisitionRun.source_asset_id.in_(asset_ids)).delete(synchronize_session=False)
    g.db.query(SourceAsset).filter(SourceAsset.workspace_id == sid).delete(synchronize_session=False)
    g.db.commit()

    return jsonify({
        "deleted_notes": len(note_ids),
        "deleted_extractions": deleted_extractions,
        "deleted_validations": deleted_validations,
    })
