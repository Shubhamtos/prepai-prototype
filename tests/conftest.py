"""Shared fixtures: offline fake model, a fresh database per test, test-only secrets."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["PREPAI_MOCK"] = "1"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("PREPAI_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("FACULTY_PASSWORD", "test-only-password")
    monkeypatch.setenv("PROGRESS_HMAC_KEY", "test-only-key")


@pytest.fixture
def app():
    from streamlit.testing.v1 import AppTest

    def start(module: str = None, **query):
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        for k, v in query.items():
            at.query_params[k] = v
        at.run()
        if module:
            at.sidebar.selectbox[0].select(module).run()
        return at
    return start


def button(at, label):
    return next(b for b in at.button if b.label == label)


def send(at, text):
    """Type a message and confirm the preview."""
    at.chat_input[0].set_value(text).run()
    button(at, "Send this").click().run()
    return at
