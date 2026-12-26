import pytest
from app import create_app
from conftest import explicit_accepts

SID = "test-session-abc"
SID2 = "other-session-xyz"


@pytest.fixture
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE_URL": "sqlite:///" + str(tmp_path / "test.db"),
        "EVAL_RESULTS_PATH": str(tmp_path / "nonexistent_results.json"),
    })
    with app.test_client() as c:
        yield c


def _submit_review(client, sid, text, edit_bp=None):
    note_data = client.post("/api/notes", json={"text": text}, headers={"X-Session-ID": sid}).get_json()
    note_id = note_data["note_id"]
    rev_id = note_data["revision_id"]
    ext_id = note_data["extraction_id"]
    source = client.get(f"/api/notes/{note_id}/source", headers={"X-Session-ID": sid}).json
    decisions = explicit_accepts(note_data["extracted_json"])
    if edit_bp is not None:
        decisions["vitals.blood_pressure"] = {"decision": "edit", "value": edit_bp}
    else:
        decisions["vitals.blood_pressure"] = {"decision": "accept"}
    return client.post(f"/api/extractions/{ext_id}/reviews", json={
        "note_id": note_id,
        "source_revision_id": rev_id,
        "extraction_id": ext_id,
        "source_hash": source["sha256"],
        "expected_lock_version": 0,
        "event_kind": "review_completed",
        "item_decisions": decisions,
        "category_acknowledgments": {
            "metadata": True, "vitals": True, "medications": True, "instructions": True,
        },
    }, headers={"X-Session-ID": sid})


def test_metrics_missing_session_returns_400(client):
    resp = client.get("/api/metrics")
    assert resp.status_code == 400
    assert resp.get_json()["code"] == "MISSING_SESSION_ID"


def test_metrics_has_correction_rates_key(client):
    resp = client.get("/api/metrics", headers={"X-Session-ID": SID})
    assert resp.status_code == 200
    data = resp.get_json()
    assert "correction_rates" in data["db_stats"]


def test_metrics_correction_rates_shape_when_empty(client):
    resp = client.get("/api/metrics", headers={"X-Session-ID": SID})
    rates = resp.get_json()["db_stats"]["correction_rates"]
    assert "by_category" in rates
    assert "by_field" in rates
    for cat in ("vitals", "medications", "instructions", "metadata"):
        assert cat in rates["by_category"]


def test_metrics_correction_rates_after_validation(client):
    res = _submit_review(client, SID, "BP: 120/80. HR: 72.", edit_bp="130/85")
    assert res.status_code == 201

    resp = client.get("/api/metrics", headers={"X-Session-ID": SID})
    rates = resp.get_json()["db_stats"]["correction_rates"]
    assert "vitals.blood_pressure" in rates["by_field"]
    field_stat = rates["by_field"]["vitals.blood_pressure"]
    assert field_stat["reviewed"] >= 1
    assert field_stat["corrected"] >= 1
    cat_stat = rates["by_category"]["vitals"]
    assert cat_stat["reviewed"] >= 1
    assert cat_stat["rate"] > 0


def test_metrics_correction_rate_zero_when_no_corrections(client):
    res = _submit_review(client, SID, "BP: 120/80.")
    assert res.status_code == 201

    resp = client.get("/api/metrics", headers={"X-Session-ID": SID})
    rates = resp.get_json()["db_stats"]["correction_rates"]
    for cat in ("vitals", "medications", "instructions", "metadata"):
        assert rates["by_category"][cat]["corrected"] == 0


def test_metrics_uses_bounded_queries_for_many_reviewed_notes(tmp_path):
    from sqlalchemy import event

    app = create_app({
        "TESTING": True,
        "DATABASE_URL": "sqlite:///" + str(tmp_path / "metrics_n.db"),
        "EVAL_RESULTS_PATH": str(tmp_path / "nonexistent_results.json"),
    })
    with app.test_client() as c:
        for i in range(20):
            note_resp = c.post(
                "/api/notes",
                json={"text": f"Note {i}. BP: 120/80. HR: 72."},
                headers={"X-Session-ID": SID},
            )
            note_data = note_resp.get_json()
            note_id = note_data["note_id"]
            ext_id = note_data["extraction_id"]
            source = c.get(f"/api/notes/{note_id}/source", headers={"X-Session-ID": SID}).json
            res = c.post(
                f"/api/extractions/{ext_id}/reviews",
                json={
                    "note_id": note_id,
                    "source_revision_id": note_data["revision_id"],
                    "extraction_id": ext_id,
                    "source_hash": source["sha256"],
                    "expected_lock_version": 0,
                    "event_kind": "review_completed",
                    "item_decisions": _explicit_accepts(note_data["extracted_json"]),
                    "category_acknowledgments": {
                        "metadata": True, "vitals": True, "medications": True, "instructions": True,
                    },
                },
                headers={"X-Session-ID": SID},
            )
            assert res.status_code == 201

        queries = []

        def count_sql(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        engine = app.config["ENGINE"]
        event.listen(engine, "before_cursor_execute", count_sql)
        try:
            resp = c.get("/api/metrics", headers={"X-Session-ID": SID})
        finally:
            event.remove(engine, "before_cursor_execute", count_sql)

        assert resp.status_code == 200
        assert resp.get_json()["db_stats"]["correction_rates"]["by_category"]["vitals"]["reviewed"] >= 20
        assert len(queries) <= 12, f"Expected bounded SQL queries, got {len(queries)}"


def test_metrics_isolates_by_session(client):
    _submit_review(client, SID2, "BP: 120/80.", edit_bp="130/85")

    resp = client.get("/api/metrics", headers={"X-Session-ID": SID})
    db_stats = resp.get_json()["db_stats"]
    assert db_stats["by_status"] == []
    for cat in ("vitals", "medications", "instructions", "metadata"):
        assert db_stats["correction_rates"]["by_category"][cat]["reviewed"] == 0
