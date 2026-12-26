"""Regression tests for Pass 2 bug fixes."""
import datetime
import json
import sys
import types
from pathlib import Path

import pytest

from app import create_app
from config import Config
from evaluation.compare import compare_medications
from evaluation.replay_vital_scoring import replay as replay_vitals
from evaluation.strict_evaluator import compare_strict_medications
from models import (
    AcquisitionRun,
    Extraction,
    InferenceRun,
    Job,
    Note,
    NoteRevision,
    OperationalIssue,
    SourceAsset,
    Workspace,
)
from routes.seed import seed_notes
from schemas.review import ReviewMutationRequest
from services.review_service import derive_reviewed_snapshot, process_review_mutation
from services.showcase_evidence import ShowcaseEvidenceError, verified_frozen_benchmark
from utils import ai_provider
from utils.db import get_session
from validation.checker import check_extraction


SID = "pass2-workspace-a"


@pytest.fixture
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE_URL": f"sqlite:///{tmp_path / 'test.db'}",
    })
    with app.test_client() as c:
        yield c


def _create_note(client, text="Patient: Jane Doe\nBP: 120/80.\n", sid=SID):
    resp = client.post("/api/notes", json={"text": text}, headers={"X-Session-ID": sid})
    assert resp.status_code == 201
    return resp.get_json()


def test_capabilities_reports_paid_ai_available_from_ai_provider(client, monkeypatch):
    monkeypatch.setattr(Config, "APP_MODE", "local")
    monkeypatch.setattr(Config, "ENABLE_EXTERNAL_EXPLAINER", True)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-123")
    res = client.get("/api/capabilities")
    assert res.status_code == 200
    assert res.get_json()["paid_ai_available"] is True

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    res2 = client.get("/api/capabilities")
    assert res2.get_json()["paid_ai_available"] is False

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-123")
    monkeypatch.setattr(Config, "APP_MODE", "hosted_demo")
    res3 = client.get("/api/capabilities")
    assert res3.get_json()["paid_ai_available"] is False


def test_review_mutation_rejects_literal_extraction_id_bypass(client):
    created = _create_note(client)
    note_id = created["note_id"]
    rev_id = created["revision_id"]
    ext_public_id = created["extraction_id"]

    with get_session(client.application.config["ENGINE"]) as session:
        rev = session.query(NoteRevision).filter_by(id=rev_id).one()
        ext = session.query(Extraction).filter_by(public_id=ext_public_id).one()

        bad_req = ReviewMutationRequest(
            note_id=note_id,
            source_revision_id=rev_id,
            extraction_id="Extraction.id",
            source_hash=rev.sha256,
            event_kind="draft_saved",
            expected_lock_version=0,
            expected_head_event_id=None,
            item_decisions={},
            category_acknowledgments={},
            issue_dispositions={},
        )
        with pytest.raises(ValueError, match="not bound to revision"):
            process_review_mutation(session, SID, bad_req, bad_req.model_dump())

        # Integer ID string bound to the same note and revision still resolves cleanly.
        int_req = bad_req.model_copy(update={"extraction_id": str(ext.id)})
        ev, replay = process_review_mutation(session, SID, int_req, int_req.model_dump())
        assert replay is False
        assert ev.note_id == note_id

        # Integer ID string from a different revision must not match.
        other_rev = NoteRevision(
            note_id=note_id,
            workspace_id=SID,
            revision_number=2,
            raw_text="Other text",
            normalized_text="Other text",
            sha256="a" * 64,
            creation_reason="test",
        )
        session.add(other_rev)
        session.flush()
        wrong_rev_req = bad_req.model_copy(update={
            "source_revision_id": other_rev.id,
            "source_hash": other_rev.sha256,
            "extraction_id": str(ext.id),
        })
        with pytest.raises(ValueError, match="not bound to revision"):
            process_review_mutation(session, SID, wrong_rev_req, wrong_rev_req.model_dump())


def test_review_service_allows_boolean_prn_addition():
    raw_text = "Take ibuprofen 400 mg as needed."
    snapshot, has_corrections = derive_reviewed_snapshot(
        extracted_data={"vitals": {}, "medications": [], "instructions": {}, "metadata": {}},
        raw_text=raw_text,
        item_decisions={
            "med.med_add_1.name": {
                "decision": "add",
                "value": "ibuprofen",
                "no_direct_span_reason": "reviewer added",
            },
            "med.med_add_1.prn": {
                "decision": "add",
                "value": True,
                "no_direct_span_reason": "reviewer added",
            },
        },
        client_snapshot=None,
        is_completing=False,
    )
    assert has_corrections is True
    assert snapshot["medications"][0]["prn"] is True


def test_non_dict_json_payloads_return_4xx_not_500(client):
    created = _create_note(client)
    note_id = created["note_id"]
    ext_id = created["extraction_id"]
    headers = {"X-Session-ID": SID}

    with get_session(client.application.config["ENGINE"]) as session:
        iss = OperationalIssue(
            workspace_id=SID,
            note_id=note_id,
            source_revision_id=created["revision_id"],
            extraction_id=ext_id,
            issue_code="TEST_WARN",
            severity="warning",
            category="clinical_canary",
            safe_explanation="test",
            check_policy_version="1.0.0",
            status="open",
        )
        session.add(iss)
        session.commit()
        issue_id = iss.id

    assert client.post("/api/explain", json=[1], headers=headers).status_code == 400
    assert client.post("/api/extract", json=[1]).status_code == 400
    assert client.post("/api/extract", json={"text": None}).status_code == 400
    assert client.post("/api/notes", json=[1], headers=headers).status_code == 400
    assert client.post("/api/notes", json={"text": 123}, headers=headers).status_code == 400
    assert client.post(f"/api/issues/{issue_id}/disposition", json=[1], headers=headers).status_code == 400
    assert client.post(f"/api/extractions/{ext_id}/reviews", json=[1], headers=headers).status_code == 422
    assert client.post(f"/api/notes/{note_id}/revisions", json=[1], headers=headers).status_code == 422
    assert client.post(f"/api/notes/{note_id}/verify-evidence-geometry", json=[1], headers=headers).status_code == 422


def test_history_invalid_pagination_returns_400_and_caps_per_page(client):
    headers = {"X-Session-ID": SID}
    for qs in ("?page=abc", "?page=0", "?per_page=-5", "?per_page=0"):
        res = client.get(f"/api/history{qs}", headers=headers)
        assert res.status_code == 400
        assert res.get_json()["code"] == "INVALID_PAGINATION"

    res_cap = client.get("/api/history?per_page=500", headers=headers)
    assert res_cap.status_code == 200
    assert res_cap.get_json()["per_page"] == 100


def test_ai_candidates_none_provenance_not_marked_current(client):
    with get_session(client.application.config["ENGINE"]) as session:
        note = Note(
            raw_text="Synthetic note",
            source="paste",
            session_id=SID,
            workspace_id=SID,
            current_source_revision_id=None,
            current_extraction_id=None,
        )
        session.add(note)
        session.flush()
        rev = NoteRevision(
            note_id=note.id,
            workspace_id=SID,
            revision_number=1,
            raw_text="Synthetic note",
            normalized_text="Synthetic note",
            sha256="0" * 64,
            creation_reason="acquisition",
        )
        session.add(rev)
        session.flush()
        note.current_source_revision_id = rev.id
        run = InferenceRun(
            workspace_id=SID,
            note_id=note.id,
            source_revision_id=rev.id,
            task_type="semantic_candidates",
            model_name="test-model",
            input_hash="0" * 64,
            status="completed",
            alignment_results_json="{}",
            parsed_candidate_json="{}",
            discrepancies_json="[]",
        )
        session.add(run)
        session.commit()
        note_id = note.id

    res = client.get(f"/api/notes/{note_id}/ai-candidates", headers={"X-Session-ID": SID})
    assert res.status_code == 200
    assert res.get_json()[0]["is_current"] is False


def test_reset_workspace_deletes_jobs_source_assets_and_acquisition_runs_without_notes(client):
    with get_session(client.application.config["ENGINE"]) as session:
        asset = SourceAsset(
            workspace_id=SID,
            sha256="b" * 64,
            storage_key="dummy/path.bin",
            mime_type="image/png",
            byte_size=10,
            original_filename="scan.png",
            acquisition_kind="upload",
        )
        session.add(asset)
        session.flush()
        acq = AcquisitionRun(
            source_asset_id=asset.id,
            engine="pymupdf_tesseract",
            status="completed",
            pages_json="[]",
        )
        job = Job(
            workspace_id=SID,
            kind="eval_run",
            idempotency_key="job-key-1",
            status="queued",
            payload_json="{}",
        )
        session.add_all([acq, job])
        session.commit()

    res = client.delete("/api/reset", headers={"X-Session-ID": SID})
    assert res.status_code == 200

    with get_session(client.application.config["ENGINE"]) as session:
        assert session.query(Job).filter_by(workspace_id=SID).count() == 0
        assert session.query(SourceAsset).filter_by(workspace_id=SID).count() == 0
        assert session.query(AcquisitionRun).count() == 0


def test_append_revision_allows_legacy_session_id_note_without_workspace_id(client):
    with get_session(client.application.config["ENGINE"]) as session:
        note = Note(
            raw_text="Initial text",
            source="paste",
            session_id=SID,
            workspace_id=None,
            lock_version=0,
        )
        session.add(note)
        session.flush()
        rev = NoteRevision(
            note_id=note.id,
            workspace_id=SID,
            revision_number=1,
            raw_text="Initial text",
            normalized_text="Initial text",
            sha256="c" * 64,
            creation_reason="acquisition",
        )
        session.add(rev)
        session.flush()
        note.current_source_revision_id = rev.id
        session.commit()
        note_id = note.id
        rev_id = rev.id

    res = client.post(
        f"/api/notes/{note_id}/revisions",
        headers={"X-Session-ID": SID},
        json={
            "raw_text": "Updated text BP 120/80.",
            "expected_source_revision_id": rev_id,
            "expected_lock_version": 0,
        },
    )
    assert res.status_code == 201


def test_seed_notes_rejects_modified_packaged_source_file(client, tmp_path, monkeypatch):
    import hashlib

    notes_dir = tmp_path / "dev" / "notes"
    notes_dir.mkdir(parents=True)
    (notes_dir / "note1.txt").write_text("Modified source on disk", encoding="utf-8")
    stale_text = "Original fixture text"
    monkeypatch.setattr(Config, "APP_MODE", "local")
    monkeypatch.setattr(Config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr("routes.seed.load_precomputed_scenarios", lambda: {
        "note1.txt": {
            "raw_text": stale_text,
            "sha256": hashlib.sha256(stale_text.encode("utf-8")).hexdigest(),
            "extraction": {"vitals": {}, "medications": [], "instructions": {}, "metadata": {}},
            "issues": [],
        }
    })
    with get_session(client.application.config["ENGINE"]) as session:
        with pytest.raises(ValueError, match="integrity verification"):
            seed_notes(session, SID)


def test_ai_provider_passes_temperature_zero_and_rejects_non_dict_json(monkeypatch):
    captured = {}

    class FakeMessages:
        def create(self, **kwargs):
            captured.update(kwargs)
            return types.SimpleNamespace(content=[types.SimpleNamespace(text='["not-an-object"]')])

    fake_anthropic = types.SimpleNamespace(
        Anthropic=lambda api_key: types.SimpleNamespace(messages=FakeMessages())
    )
    monkeypatch.setitem(sys.modules, "anthropic", fake_anthropic)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")

    with pytest.raises(ai_provider.AIError, match="expected a JSON object"):
        ai_provider.explain("medication", "metformin", {})
    assert captured["temperature"] == 0


def test_expired_workspace_returns_401_on_repeat_requests(client):
    with get_session(client.application.config["ENGINE"]) as session:
        ws = Workspace(
            id="expired-ws-1",
            capability_token_hash="hash",
            mode="normal",
            state="active",
            expires_at=datetime.datetime(2020, 1, 1),
        )
        session.add(ws)
        session.commit()

    headers = {"X-Workspace-ID": "expired-ws-1", "X-Workspace-Token": "tok"}
    r1 = client.get("/api/history", headers=headers)
    r2 = client.get("/api/history", headers=headers)
    assert r1.status_code == 401
    assert r1.get_json()["code"] == "TOKEN_EXPIRED"
    assert r2.status_code == 401
    assert r2.get_json()["code"] == "TOKEN_EXPIRED"


def test_checker_handles_non_int_evidence_and_decimal_or_abbrev_sentences():
    raw_text = "Meds: albuterol 2.5 mg p.o. PRN, fluticasone 110 mcg inhaled BID."
    rev = NoteRevision(id="r1", note_id=1, workspace_id=SID, raw_text=raw_text, normalized_text=raw_text, sha256="d" * 64)
    ext = Extraction(
        id=1,
        public_id="e1",
        note_id=1,
        workspace_id=SID,
        source_revision_id="r1",
        extracted_json=json.dumps({
            "vitals": {},
            "medications": [
                {"id": "m1", "name": "albuterol", "dose": "2.5 mg", "evidence": {"start": None, "end": 10}},
                {"id": "m2", "name": "fluticasone", "dose": "110 mcg", "evidence": {"start": 35, "end": 46, "raw_quote": "fluticasone"}},
            ],
            "instructions": {},
            "metadata": {},
        }),
    )
    issues = check_extraction(rev, ext)
    assert any(i.issue_code == "A09_MULTIPLE_MEDICATIONS_IN_SENTENCE" for i in issues)


def test_compare_medications_duplicates_none_dose_and_route_freq():
    pred = [
        {"name": "Prednisone", "dose": "20 mg", "route": "PO", "frequency": "QAM"},
        {"name": "Prednisone", "dose": None, "route": "PO", "frequency": "QPM"},
        {"name": "Aspirin", "dose": "81 mg", "route": "IV", "frequency": "daily"},
    ]
    label = [
        {"name": "Prednisone", "dose": "20 mg", "route": "PO", "frequency": "QAM"},
        {"name": "Prednisone", "dose": "10 mg", "route": "PO", "frequency": "QPM"},
        {"name": "Aspirin", "dose": "81 mg", "route": "PO", "frequency": "daily"},
    ]
    tp, fp, fn = compare_medications(pred, label)
    assert (tp, fp, fn) == (1, 2, 2)


def test_strict_evaluator_records_occurrence_ids_on_association_mismatch():
    res = compare_strict_medications(
        [{"name": "aspirin", "source_occurrence_id": "occ_a", "span": [0, 7]}],
        [{"name": "aspirin", "source_occurrence_id": "occ_b", "span": [0, 7]}],
    )
    assert res["pairs"][0]["attribute_mismatches"]["source_association"] == ("occ_a", "occ_b")


def test_verified_frozen_benchmark_rejects_non_dict_arm(tmp_path):
    p = tmp_path / "bench.json"
    p.write_text(json.dumps({
        "schema_version": "1",
        "dataset_role": "frozen_printed_synthetic_image_benchmark",
        "synthetic_only": True,
        "not_clinical_validation": True,
        "raw_recordings_published": False,
        "case_count": 24,
        "attempted_cases": 24,
        "exclusions": 0,
        "medication_support": 23,
        "vital_support": 5,
        "manifest_sha256": "c30cfdd3ce457b157d1ee89a7859dfbe137c71e17990e84dcab49a74c6e6c332",
        "evidence_zip_sha256": "d073a12c5f9f7b9ff2a3cb406a5d4c06e50c7812f4ddda43e72001007a73a80d",
        "source_document": "docs/validation/PR8_REAL_THREE_ARM_RESULTS.md",
        "arms": ["not-a-dict"],
    }), encoding="utf-8")
    with pytest.raises(ShowcaseEvidenceError, match="FROZEN_BENCHMARK_INVALID"):
        verified_frozen_benchmark(p)


def test_metrics_issues_summary_total_counts_current_issues_only(client):
    created = _create_note(client)
    with get_session(client.application.config["ENGINE"]) as session:
        session.add(OperationalIssue(
            workspace_id=SID,
            note_id=created["note_id"],
            source_revision_id="old-rev",
            extraction_id="old-ext",
            issue_code="OLD_WARN",
            severity="warning",
            category="clinical_canary",
            safe_explanation="superseded",
            check_policy_version="1.0.0",
            status="open",
        ))
        session.commit()

    res = client.get("/api/metrics", headers={"X-Session-ID": SID})
    assert res.status_code == 200
    summary = res.get_json()["db_stats"]["issues_summary"]
    assert summary["total"] == summary["open_blockers"] + summary["open_warnings"] + summary["resolved"]


def test_upload_image_without_mimetype_uses_image_mime(client, monkeypatch):
    import io
    captured = {}

    def fake_acquire_document(file_bytes, original_filename, mime_type, workspace_id, storage_root):
        captured["mime_type"] = mime_type
        asset = SourceAsset(
            workspace_id=workspace_id,
            sha256="f" * 64,
            storage_key="dummy/path.bin",
            mime_type=mime_type,
            byte_size=len(file_bytes),
            original_filename=original_filename,
            acquisition_kind="upload",
        )
        acq = AcquisitionRun(
            engine="tesseract_ocr",
            status="completed",
            canonical_text="BP 120/80",
            pages_json=json.dumps([{"page_number": 1, "acquisition_method": "tesseract_ocr", "confidence": 0.9}]),
        )
        return asset, acq, {
            "canonical_text": "BP 120/80",
            "pages": [{"page_number": 1, "acquisition_method": "tesseract_ocr", "confidence": 0.9}],
        }

    monkeypatch.setattr("routes.upload.acquire_document", fake_acquire_document)
    resp = client.post(
        "/api/upload",
        headers={"X-Session-ID": SID},
        data={"file": (io.BytesIO(b"fake-png-bytes"), "scan.png", "")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    assert captured["mime_type"] == "image/png"
    with get_session(client.application.config["ENGINE"]) as session:
        asset = session.query(SourceAsset).filter_by(workspace_id=SID).one()
        assert asset.mime_type == "image/png"


def test_replay_vital_scoring_handles_null_nested_fields(tmp_path):
    manifest = tmp_path / "manifest.json"
    report = tmp_path / "report.json"
    manifest.write_text("{}", encoding="utf-8")
    report.write_text(json.dumps({
        "status": "completed_local_actual_predictions",
        "synthetic_only": True,
        "not_clinical_validation": True,
        "arms_run": ["qwen3_vl"],
        "model_digests": None,
        "dataset": None,
    }), encoding="utf-8")
    from unittest.mock import patch
    with patch("evaluation.replay_vital_scoring.load_gold_manifest", return_value=([], {"manifest_sha256": "abc"})):
        with pytest.raises(ValueError, match="EVALUATION_PROVENANCE_MISMATCH"):
            replay_vitals(manifest, report, tmp_path)
