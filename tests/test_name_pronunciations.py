from contextlib import closing
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.voice.name_pronunciations import NamePronunciations
from app.web.rest import pronunciation_routes


@pytest.fixture
def db(tmp_path):
    database = ChatDatabase(tmp_path / "voice.db")
    with closing(database._get_conn()):
        yield database


def test_preview_is_temporary_and_whole_longest_name_wins_in_one_pass(db):
    names = NamePronunciations(db, "reader")
    names.change("Saoirse", "Sur sha")
    names.change("Sur sha", "Shasha")
    line = "Saoirse Lane rang Saoirse from Saoirseville."
    assert names.preview(line, "Saoirse Lane", "SEER sha Lane") == (
        "SEER sha Lane rang Sur sha from Saoirseville.")
    assert names.prepare(line) == "Sur sha Lane rang Sur sha from Saoirseville."
    names.change("Saoirse Lane", "SEER sha Lane")
    assert names.prepare(line) == "SEER sha Lane rang Sur sha from Saoirseville."
    assert names.prepare("Saoirse's note, Saoirse-Jane and O’Saoirse.") == (
        "Sur sha's note, Saoirse Jane and O’Saoirse.")
    assert names.prepare("saoirse and SAOIRSE") == "saoirse and SAOIRSE"
    with pytest.raises(ValueError, match="whole name"):
        names.preview("Saoirseville and https://example.com/Saoirse", "Saoirse", "Seer sha")


def test_owner_restart_edit_and_remove(db):
    first = NamePronunciations(db, "one")
    first.change("Jo-Ann", "Joan")
    other = NamePronunciations(db, "two")
    assert other.prepare("Jo-Ann") == "Jo Ann"
    reopened = NamePronunciations(db, "one")
    assert reopened.prepare("Jo-Ann") == "Joan"
    reopened.change("Jo-Ann", "Joe Ann")
    assert reopened.prepare("Jo-Ann") == "Joe Ann"
    first.change("Maeve", "Mayv")
    reopened.change("Jo-Ann", None)
    assert NamePronunciations(db, "one").entries() == {"Maeve": "Mayv"}


def test_api_rejects_bad_input_and_unavailable_voice_without_writing(db):
    names = NamePronunciations(db, "reader")
    app = FastAPI()
    session = SimpleNamespace(name_pronunciations=names, _tts_engine=None,
                              _settings=SimpleNamespace(tts=SimpleNamespace(enabled=False)))
    pronunciation_routes.register(app, session)
    url = "/api/voice/pronunciations"
    with TestClient(app) as client:
        entry = {"name": "Saoirse", "spoken": "Sur sha"}
        assert client.put(url, json={**entry, "spoken": "[[pause]]"}).status_code == 422
        response = client.post(url + "/preview", json={**entry, "sentence": "Saoirse."})
        assert response.status_code == 409
        assert client.get(url).json() == {}
