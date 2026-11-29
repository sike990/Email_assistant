import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

# Point the app at a throwaway SQLite file BEFORE api.database is imported.
_TMP_DB = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from api.database import Base, SessionLocal, engine  # noqa: E402
from api.main import app, get_llm  # noqa: E402
from api.seed import seed_database  # noqa: E402


class FakeLLM:
    """Deterministic stand-in for services.llm_services; records calls."""

    def __init__(self):
        self.calls = []
        self.fail_on = set()   # email bodies containing these substrings fail
        self.missing_key = False

    def _check(self, text=""):
        if self.missing_key:
            raise RuntimeError("Groq API Key is absent")
        if any(s in text for s in self.fail_on):
            raise ValueError("provider timeout")

    def categorize_email(self, text, instructions=""):
        self._check(text)
        self.calls.append(("categorize", instructions))
        return ["Important", "To-Do", "Important"]  # duplicate on purpose

    def extract_action_items(self, text, instructions=""):
        self._check(text)
        return {"task": "Reply to sender", "deadline": "Friday"}

    def generate_auto_reply(self, text, instructions=""):
        self._check(text)
        return "Thanks, will do."

    def process_global_query(self, emails, query, history=None):
        self._check()
        self.calls.append(("global", len(emails), len(history or [])))
        return f"You have {len(emails)} emails."

    def generate_draft(self, instruction, name, address, subject):
        self._check()
        return f"Hi {name or 'there'}, {instruction}"


@pytest.fixture
def fake_llm():
    return FakeLLM()


@pytest.fixture
def client(fake_llm):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    app.dependency_overrides[get_llm] = lambda: fake_llm
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
