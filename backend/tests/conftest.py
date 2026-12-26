import sys, os, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

from app import create_app
from utils.db import init_db, get_engine


@pytest.fixture
def engine(tmp_path):
    db_path = f"sqlite:///{tmp_path / 'test.db'}"
    engine = get_engine(db_path)
    init_db(engine)
    return engine


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "DATABASE_URL": f"sqlite:///{tmp_path / 'test.db'}",
    })


@pytest.fixture
def client(app):
    with app.test_client() as c:
        yield c


def explicit_accepts(extracted):
    result = {}
    for category in ("vitals", "instructions", "metadata"):
        for key, value in (extracted.get(category) or {}).items():
            if value is not None:
                result[f"{category}.{key}"] = {"decision": "accept"}
    for idx, med in enumerate(extracted.get("medications") or []):
        med_id = med.get("id") or med.get("source_occurrence_id") or f"med_{idx}"
        result[f"med.{med_id}"] = {"decision": "accept"}
    return result
