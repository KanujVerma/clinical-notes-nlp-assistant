from conftest import explicit_accepts

SID = "test-session-abc"
SID2 = "other-session-xyz"


def _create_note(client, text="BP: 120/80. HR: 72.", sid=SID):
    resp = client.post("/api/notes", json={"text": text}, headers={"X-Session-ID": sid})
    assert resp.status_code == 201
    return resp.get_json()["note_id"]


def _validate_note(client, note_id, sid=SID):
    note_info = client.get(f"/api/notes/{note_id}", headers={"X-Session-ID": sid}).json
    source = client.get(f"/api/notes/{note_id}/source", headers={"X-Session-ID": sid}).json
    item_decisions = explicit_accepts(note_info.get("extracted_json") or {})
    resp = client.post(
        f"/api/extractions/{note_info['current_extraction_id']}/reviews",
        json={
            "note_id": note_id,
            "source_revision_id": note_info["current_source_revision_id"],
            "extraction_id": note_info["current_extraction_id"],
            "source_hash": source["sha256"],
            "expected_lock_version": note_info["lock_version"],
            "event_kind": "review_completed",
            "item_decisions": item_decisions,
            "category_acknowledgments": {
                "metadata": True, "vitals": True, "medications": True, "instructions": True,
            },
        },
        headers={"X-Session-ID": sid},
    )
    return resp


def test_queue_missing_session_returns_400(client):
    resp = client.get("/api/queue")
    assert resp.status_code == 400
    assert resp.get_json()["code"] == "MISSING_SESSION_ID"


def test_queue_empty_initially(client):
    resp = client.get("/api/queue", headers={"X-Session-ID": SID})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["notes"] == []
    assert data["count"] == 0


def test_queue_returns_pending_notes(client):
    note_id = _create_note(client)
    resp = client.get("/api/queue", headers={"X-Session-ID": SID})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["count"] == 1
    note = data["notes"][0]
    assert note["id"] == note_id
    assert set(note.keys()) >= {"id", "filename", "source", "created_at"}


def test_queue_returns_multiple_notes_in_order(client):
    id1 = _create_note(client, "BP: 110/70.")
    id2 = _create_note(client, "HR: 88.")
    resp = client.get("/api/queue", headers={"X-Session-ID": SID})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["count"] == 2
    ids = [n["id"] for n in data["notes"]]
    assert ids == sorted(ids)
    assert id1 in ids
    assert id2 in ids


def test_queue_excludes_validated_notes(client):
    id1 = _create_note(client, "BP: 120/80.")
    id2 = _create_note(client, "HR: 60.")
    vresp = _validate_note(client, id1)
    assert vresp.status_code in (200, 201)

    resp = client.get("/api/queue", headers={"X-Session-ID": SID})
    data = resp.get_json()
    ids = [n["id"] for n in data["notes"]]
    assert id1 not in ids
    assert id2 in ids
    assert data["count"] == 1


def test_queue_isolates_by_session(client):
    # SID creates a note; SID2 should not see it in their queue
    _create_note(client, "BP: 120/80.", sid=SID)
    resp = client.get("/api/queue", headers={"X-Session-ID": SID2})
    assert resp.get_json()["count"] == 0
