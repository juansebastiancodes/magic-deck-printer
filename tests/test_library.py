"""Exercise the saved-deck API offline against a temporary SQLite file."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import UUID

import pytest
from flask import Flask

from library import library


def make_app(path):
    app = Flask(__name__)
    app.config.update(TESTING=True, LIBRARY_DB=path)
    app.register_blueprint(library)
    return app


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path / "local" / "test.sqlite")


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def state():
    def printing(n, lang):
        return dict(id=str(UUID(int=n)), name="Island", set="abc", collector=str(n),
                    image=f"https://cards.scryfall.io/normal/front/{n}.jpg",
                    back=None, lang=lang)

    rows = [
        dict(qty=2, line=2, name="Island", card=printing(1, "en"), manual=True),
        dict(qty=3, line=3, name="Island", card=printing(2, "es")),
    ]
    token = dict(printing(3, "es"), name="Treasure",
                 back="https://cards.scryfall.io/normal/back/3.jpg")
    return dict(rows=rows, source="# Prueba\n2 Island (ABC) 1\n3 Island (ABC) 2",
                resolvedLang="es", local=False, tokensOnly=False,
                tokenRows=[dict(card=token, token=True, qty=4, sources=["Una carta"])],
                moxTokens=[{"set": "tabc", "collector_number": "3"}],
                config={"black-borders": True, "border-mm": 0.25},
                alternative=True, mode="separate")


def test_empty_library_does_not_create_folder(app, client):
    assert client.get("/api/decks").json == {"decks": []}
    assert client.get("/api/decks/missing").status_code == 404
    assert not app.config["LIBRARY_DB"].parent.exists()


def test_snapshot_survives_restart_and_preserves_order_languages_and_tokens(app, client, state):
    response = client.post("/api/decks", json=dict(name="   Prueba α   ", state=state))
    assert response.status_code == 201
    deck = response.json
    assert deck == dict(id=deck["id"], name="Prueba α", updated=deck["updated"], revision=1,
                        cardCount=5, tokenCount=4, cover=state["rows"][0]["card"]["image"])
    assert datetime.fromisoformat(deck["updated"]).utcoffset() == timedelta(0)
    reopened = make_app(app.config["LIBRARY_DB"]).test_client()
    assert reopened.get("/api/decks").json == {"decks": [deck]}
    assert reopened.get("/api/decks/" + deck["id"]).json == {**deck, "state": state}


def test_same_name_copies_independent_and_most_recent_first(client, state):
    def save():
        return client.post("/api/decks", json=dict(name="Copia", state=state)).json

    first, second = save(), save()
    assert first["id"] != second["id"]
    assert client.get("/api/decks").json["decks"] == [second, first]

    state["rows"].reverse()
    state["tokensOnly"] = True
    state["tokenRows"][0]["qty"] = 9
    url = "/api/decks/" + first["id"]
    response = client.post(url, json=dict(name="Renombrado", state=state, revision=1))
    assert response.status_code == 200
    updated = response.json
    assert updated["id"] == first["id"] and updated["revision"] == 2
    assert updated["name"] == "Renombrado" and updated["tokenCount"] == 9
    assert updated["cover"] == state["rows"][0]["card"]["image"]
    assert client.get(url).json == {**updated, "state": state}
    assert client.get("/api/decks").json["decks"] == [updated, second]

    stale = client.post(url + "/delete", json={"revision": 1})
    assert stale.status_code == 409 and stale.json["error"]
    assert client.post(url + "/delete", json={"revision": 2}).json == {"ok": True}
    assert client.get(url).status_code == 404
    assert client.post(url + "/delete", json={"revision": 2}).status_code == 404
    assert client.post(url, json=dict(name="Eliminado", state=state, revision=2)).status_code == 404
    assert client.get("/api/decks").json["decks"] == [second]


def test_concurrent_updates_cannot_overwrite_each_other(app, client, state):
    deck = client.post("/api/decks", json=dict(name="Inicial", state=state)).json
    url = "/api/decks/" + deck["id"]

    def change(name):
        with app.test_client() as tab:
            return tab.post(url, json=dict(name=name, state=state, revision=1))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(change, ["Uno", "Dos"]))
    winner, loser = sorted(results, key=lambda r: r.status_code)
    assert winner.status_code == 200 and winner.json["revision"] == 2
    assert loser.status_code == 409 and loser.json["error"]
    assert client.get(url).json["name"] == winner.json["name"]


def test_local_files_preserved_without_reading_them(client, state):
    state.update(local=True, source="", tokenRows=[], moxTokens=[], rows=[
        dict(qty=2, line=1, name="Frente", card=dict(
            id="local:F01 Frente.png", name="Frente", image="/api/local/F01%20Frente.png",
            back="/api/local/B01%20Dorso.png", set_name="Imagen local"))
    ])
    saved = client.post("/api/decks", json={"name": "Local", "state": state}).json
    assert saved["cover"] == "/api/local/F01%20Frente.png" and saved["tokenCount"] == 0
    assert client.get("/api/decks/" + saved["id"]).json["state"] == state


def test_unresolved_lines_remain_editable_and_do_not_affect_counts(client, state):
    state["rows"] = [dict(qty=2, name="Falta", line=1, error="Sin imagen")]
    state["source"] = "2 Falta"
    state["tokenRows"] = []
    saved = client.post("/api/decks", json={"name": "Borrador", "state": state}).json
    assert saved["cover"] is None and saved["cardCount"] == 0
    assert client.get("/api/decks/" + saved["id"]).json["state"] == state


@pytest.mark.parametrize("invalid", [
    {"name": "   "}, {"name": "X" * 121}, {"state": {}}, {"state": None}, {"name": 22},
])
def test_invalid_data_is_not_saved(client, state, invalid):
    result = client.post("/api/decks", json={"name": "Prueba", "state": state, **invalid})
    assert result.status_code == 400 and result.json["error"]
    assert client.get("/api/decks").json == {"decks": []}


@pytest.mark.parametrize("revision", [None, 0, True, "1", -1, 2**64])
def test_invalid_revision_does_not_change_deck(client, state, revision):
    saved = client.post("/api/decks", json={"name": "Prueba", "state": state}).json
    url = "/api/decks/" + saved["id"]
    data = dict(name="Actualizado", state=state, revision=revision)
    assert client.post(url, json=data).status_code == 400
    assert client.post(url + "/delete", json={"revision": revision}).status_code == 400
    assert client.get(url).json["name"] == "Prueba"


def test_invalid_state_rejected_on_edit(client, state):
    saved = client.post("/api/decks", json={"name": "Prueba", "state": state}).json
    url = "/api/decks/" + saved["id"]
    state["rows"][0]["qty"] = False
    response = client.post(url, json=dict(name="Mazo", state=state, revision=1))
    assert response.status_code == 400 and response.json["error"]
    assert client.get(url).json["revision"] == 1
