"""Local, revision-checked snapshots of the deck editor."""
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request


library = Blueprint("library", __name__, url_prefix="/api/decks")
SUMMARY = "id, name, updated, revision, cardCount, tokenCount, cover"
STATE_FIELDS = {
    "rows": list, "source": str, "resolvedLang": str, "local": bool,
    "tokenRows": list, "tokensOnly": bool, "moxTokens": list,
    "config": dict, "alternative": bool, "mode": str,
}


@contextmanager
def _database(write=False):
    path = Path(current_app.config["LIBRARY_DB"])
    if not write and not path.exists():
        yield None
        return
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""
            CREATE TABLE IF NOT EXISTS decks (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, updated TEXT NOT NULL,
                revision INTEGER NOT NULL, cardCount INTEGER NOT NULL,
                tokenCount INTEGER NOT NULL, cover TEXT, state TEXT NOT NULL
            )
        """)
        yield db


@library.after_request
def no_cache(response):
    response.cache_control.no_store = True
    return response


@library.errorhandler(sqlite3.Error)
@library.errorhandler(OSError)
def storage_error(exc):
    current_app.logger.error("Deck library: %s", exc)
    return jsonify(error="No se pudo acceder a la biblioteca local. Revisá los permisos y el espacio disponible."), 500


@library.errorhandler(ValueError)
def invalid_input(exc):
    return jsonify(error=str(exc)), 400


def _payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Se esperaba un objeto JSON.")
    return data


def _revision(data):
    value = data.get("revision")
    if type(value) is not int or not 1 <= value < 2**63:
        raise ValueError("Falta una revisión válida del mazo.")
    return value


def _copies(rows):
    count = 0
    for row in rows:
        if not isinstance(row, dict) or type(row.get("qty")) is not int:
            raise ValueError("Revisá las cantidades del mazo.")
        if row.get("error") and not row.get("card"):
            continue  # Keep unresolved lines editable, without counting them as printable.
        card = row.get("card")
        if not 1 <= row["qty"] <= 1000 or not isinstance(card, dict):
            raise ValueError("Revisá las cartas y sus cantidades.")
        if not all(isinstance(card.get(key), str) and card[key] for key in ("name", "id")):
            raise ValueError("Falta el nombre o la edición de una carta.")
        for side in ("image", "back"):
            url = card.get(side)
            if url is not None and (not isinstance(url, str) or not url.startswith(
                    ("https://cards.scryfall.io/", "https://c1.scryfall.com/", "/api/local/"))):
                raise ValueError("Una imagen del mazo tiene una dirección no válida.")
        count += row["qty"]
    return count


def _snapshot(data):
    name, state = data.get("name"), data.get("state")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
        raise ValueError("Escribí un nombre de entre 1 y 120 caracteres.")
    if not isinstance(state, dict) or not all(isinstance(state.get(k), t) for k, t in STATE_FIELDS.items()):
        raise ValueError("Faltan datos del mazo para guardarlo.")
    if (state["mode"] not in ("pdf", "fronts", "separate")
            or not all(isinstance(item, dict) for item in state["moxTokens"])):
        raise ValueError("Revisá las opciones del mazo.")
    cards, tokens = state["rows"], state["tokenRows"]
    if not cards and not tokens:
        raise ValueError("Agregá cartas o tokens antes de guardar.")
    card_count, token_count = _copies(cards), _copies(tokens)
    cover = next((r["card"]["image"] for rows in (cards, tokens) for r in rows
                  if r.get("card") and r["card"].get("image")), None)
    try:
        snapshot = json.dumps(state, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Los datos del mazo no son válidos.") from exc
    return name.strip(), card_count, token_count, cover, snapshot


def _missing():
    return jsonify(error="No se encontró el mazo en la biblioteca."), 404


def _failed_change(db, deck_id):
    if db.execute("SELECT 1 FROM decks WHERE id=?", (deck_id,)).fetchone():
        return jsonify(error="El mazo cambió desde que lo abriste. Volvé a abrirlo o guardá una copia."), 409
    return _missing()


@library.get("")
def list_decks():
    with _database() as db:
        if db is None:
            return jsonify(decks=[])
        rows = db.execute(f"SELECT {SUMMARY} FROM decks ORDER BY updated DESC, rowid DESC")
        return jsonify(decks=[dict(row) for row in rows])


@library.get("/<deck_id>")
def get_deck(deck_id):
    with _database() as db:
        row = db.execute("SELECT * FROM decks WHERE id=?", (deck_id,)).fetchone() if db else None
        if row is None:
            return _missing()
        result = dict(row)
        result["state"] = json.loads(result["state"])
        return jsonify(result)


@library.post("")
@library.post("/<deck_id>")
def save_deck(deck_id=None):
    data = _payload()
    name, card_count, token_count, cover, state = _snapshot(data)
    updated = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    creating = deck_id is None
    revision = 0 if creating else _revision(data)
    with _database(write=True) as db:
        if creating:
            deck_id = uuid4().hex
            db.execute(f"INSERT INTO decks ({SUMMARY}, state) VALUES (?, ?, ?, 1, ?, ?, ?, ?)",
                       (deck_id, name, updated, card_count, token_count, cover, state))
        else:
            # The revision check must be part of the write, even with concurrent tabs.
            change = db.execute("""
                UPDATE decks SET name=?, updated=?, revision=revision+1, cardCount=?,
                                 tokenCount=?, cover=?, state=? WHERE id=? AND revision=?
            """, (name, updated, card_count, token_count, cover, state, deck_id, revision))
            if not change.rowcount:
                return _failed_change(db, deck_id)
        summary = db.execute(f"SELECT {SUMMARY} FROM decks WHERE id=?", (deck_id,)).fetchone()
        return jsonify(dict(summary)), 201 if creating else 200


@library.post("/<deck_id>/delete")
def delete_deck(deck_id):
    revision = _revision(_payload())
    with _database(write=True) as db:
        change = db.execute("DELETE FROM decks WHERE id=? AND revision=?", (deck_id, revision))
        if not change.rowcount:
            return _failed_change(db, deck_id)
        return jsonify(ok=True)
