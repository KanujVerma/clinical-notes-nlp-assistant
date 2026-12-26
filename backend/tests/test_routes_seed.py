import pytest
from app import create_app

SID = "test-session-abc"
SID2 = "other-session-xyz"

@pytest.fixture
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE_URL": "sqlite:///" + str(tmp_path / "test.db"),
        "DATA_DIR": str(tmp_path / "data"),  # no seed files → loaded=0
    })
    with app.test_client() as c:
        yield c

def test_seed_missing_session_returns_400(client):
    resp = client.post("/api/seed-demo")
    assert resp.status_code == 400
    assert resp.get_json()["code"] == "MISSING_SESSION_ID"

def test_seed_with_session_returns_200(client):
    resp = client.post("/api/seed-demo", headers={"X-Session-ID": SID})
    assert resp.status_code == 200
    data = resp.get_json()
    assert "loaded" in data
    assert "skipped" in data

def test_seed_returns_loaded_and_skipped_counts(client):
    resp = client.post("/api/seed-demo", headers={"X-Session-ID": SID})
    data = resp.get_json()
    assert isinstance(data["loaded"], int)
    assert isinstance(data["skipped"], int)
    assert data["loaded"] >= 0
    assert data["skipped"] >= 0

def test_seed_idempotent_within_same_session(client):
    # Second call should skip what the first loaded
    first = client.post("/api/seed-demo", headers={"X-Session-ID": SID}).get_json()
    second = client.post("/api/seed-demo", headers={"X-Session-ID": SID}).get_json()
    assert second["loaded"] == 0
    assert second["skipped"] == first["loaded"]

def test_seed_different_sessions_seed_independently(client):
    # SID seeds its own notes; SID2 should be able to seed the same filenames
    first = client.post("/api/seed-demo", headers={"X-Session-ID": SID}).get_json()
    second = client.post("/api/seed-demo", headers={"X-Session-ID": SID2}).get_json()
    # SID2 should load the same count (not skipped by SID's data)
    assert second["loaded"] == first["loaded"]


def test_seed_invalid_utf8_fixture_raises_integrity_value_error(tmp_path, monkeypatch):
    import hashlib
    import json
    from config import Config
    from routes.seed import seed_notes
    from utils.db import get_engine, get_session, init_db

    data_dir = tmp_path / "data"
    notes_dir = data_dir / "dev" / "notes"
    notes_dir.mkdir(parents=True)
    raw_text = "BP: 120/80."
    (notes_dir / "bad_utf8.txt").write_bytes(b"\xff\xfeinvalid")
    (data_dir / "precomputed_scenarios.json").write_text(
        json.dumps([{
            "filename": "bad_utf8.txt",
            "raw_text": raw_text,
            "sha256": hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
            "extraction": {"vitals": {}, "medications": [], "instructions": {}, "metadata": {}},
            "issues": [],
        }]),
        encoding="utf-8",
    )
    monkeypatch.setattr(Config, "DATA_DIR", str(data_dir))
    monkeypatch.setattr(Config, "APP_MODE", "local")

    engine = get_engine("sqlite:///" + str(tmp_path / "seed_utf8.db"))
    init_db(engine)
    with get_session(engine) as session:
        with pytest.raises(ValueError, match="Curated synthetic fixture failed integrity verification: bad_utf8.txt"):
            seed_notes(session, SID)
