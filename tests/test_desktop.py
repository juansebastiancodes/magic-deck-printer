"""Desktop, local image and editor API integration checks without network or UI."""
from uuid import UUID

import pytest
from flask import Flask

import app as web
import desktop
import paths
import scryfall


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setitem(web.app.config, "LIBRARY_DB", tmp_path / "decks.sqlite3")
    monkeypatch.setattr(scryfall, "CACHE", tmp_path)
    return web.app.test_client()


def test_deck_count_uses_the_import_parser(client):
    text = "# encabezado\nCommander\n1 Sol Ring\nDeck\n2x Island\nLightning Bolt x3\n// comentario"
    assert client.post("/api/count", json={"text": text}).json == {"count": 6}
    assert client.post("/api/count", json={"text": ""}).json == {"count": 0}
    assert client.post("/api/count", json={"text": None}).status_code == 400


def test_library_limit_is_separate_and_local_only(client):
    too_big = {"text": "x" * 520_000}
    assert client.post("/api/count", json=too_big).status_code == 413
    assert client.post("/api/decks", json=too_big).status_code == 400
    assert client.post("/api/decks", json={"text": "x" * 4_200_000}).status_code == 413
    assert client.post("/api/decks", json={}, headers={"Origin": "https://example.com"}).status_code == 403
    assert client.get("/api/decks").json == {"decks": []}
    assert client.post("/api/open-output", json={"folder": True}).status_code == 404


def test_cached_previews_are_scoped_to_existing_faces(client, tmp_path):
    key = str(UUID(int=45))
    (tmp_path / f"{key}-front.jpg").write_bytes(b"front")
    images = client.post("/api/cached", json={"ids": [key, key]}).json["images"]
    assert list(images[key]) == ["front"]
    with client.get(images[key]["front"]) as response:
        assert response.data == b"front"
    assert client.get(f"/api/cached/{key}/back").status_code == 404
    assert client.post("/api/cached", json={"ids": ["../config.yml"]}).status_code == 400


def test_windows_opens_only_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(desktop, "RESULTS_DIR", tmp_path)
    calls = []
    monkeypatch.setattr(desktop.os, "startfile", calls.append, raising=False)
    name = "deck_20261224_123456_654321.pdf"
    (tmp_path / name).write_bytes(b"%PDF")
    app = Flask(__name__)
    with app.test_request_context(json={"name": name}):
        desktop.open_output()
    with app.test_request_context(json={"folder": True}):
        desktop.open_output()
    for value in ("../" + name, "C:\\Windows\\notepad.exe", "config.yml", "deck_20261224_123456_111111.pdf", None):
        with app.test_request_context(json={"name": value}), pytest.raises(ValueError):
            desktop.open_output()
    assert calls == [str(tmp_path / name), str(tmp_path)]


def test_packaged_executable_uses_writable_root(tmp_path, monkeypatch):
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "executable", str(tmp_path / "dist" / "Magic Deck Printer.exe"))
    monkeypatch.setattr(paths, "HOME", tmp_path / "profile")
    assert paths.project_root() == tmp_path / "profile"
    (tmp_path / "app.py").touch()
    assert paths.project_root() == tmp_path
