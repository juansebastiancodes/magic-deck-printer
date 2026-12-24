"""Selected printings must still be usable with no network after a restart."""
from collections import OrderedDict
from io import BytesIO
import json
from types import SimpleNamespace
from uuid import UUID

from PIL import Image
import pytest

from decklist import parse_decklist
import scryfall as sf


def uid(number):
    return str(UUID(int=number))


def card(number, name="Island", **fields):
    return dict(id=uid(number), name=name, set="abc", set_name="Example",
                collector_number=str(number), lang="en", image_uris={
                    "png": f"https://cards.scryfall.io/{number}.png"
                }) | fields


def restart():
    sf._prints.clear()
    sf._get.cache_clear()


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    def unexpected(*args, **kwargs):
        pytest.fail(f"Unexpected network call: {args!r}")

    monkeypatch.setattr(sf, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(sf, "_prints", OrderedDict())
    monkeypatch.setattr(sf, "_request", unexpected)
    monkeypatch.setattr(sf.requests, "get", unexpected)
    restart()
    yield
    restart()


def test_double_face_reprint_and_local_preview_after_restart(monkeypatch):
    source = card(1, "Day // Night", image_uris=None, card_faces=[
        {"name": "Day", "image_uris": {"png": "https://cards.scryfall.io/day.png"}},
        {"name": "Night", "image_uris": {"large": "https://cards.scryfall.io/night.jpg"}},
    ])

    def image(url, **kwargs):
        stream = BytesIO()
        Image.new("RGB", (4, 5)).save(stream, "PNG" if url.endswith(".png") else "JPEG")
        return SimpleNamespace(content=stream.getvalue(), raise_for_status=lambda: None)

    with monkeypatch.context() as online:
        online.setattr(sf, "_request", lambda *a, **kw: {"data": [source]})
        online.setattr(sf.requests, "get", image)
        [row] = sf.resolve(parse_decklist("1 Day // Night"))
        assert row["card"]["id"] == uid(1)
        front, back = sf.download_card(uid(1))

    restart()
    assert sf.cached_face(uid(1), "front") == front
    assert sf.cached_face(UUID(uid(1)), "back") == back
    assert front.suffix == ".png" and back.suffix == ".jpg"
    assert sf.download_card(uid(1)) == (front, back)
    assert sf.download_card(uid(1), fronts_only=True) == (front, None)


def test_resolved_cards_and_related_tokens_survive_restart(monkeypatch):
    source = card(1, "Creator", all_parts=[dict(component="token", name="Clue", id=uid(2))])
    token = card(2, "Clue", oracle_id=uid(42))
    replies = iter([{"data": [source]}, {"data": [token]}])
    with monkeypatch.context() as online:
        online.setattr(sf, "_request", lambda *a, **kw: next(replies))
        sf.resolve(parse_decklist("1 Creator"))
        [result] = sf.related_tokens([uid(1)])["tokens"]
        assert result["id"] == uid(2)
    restart()
    assert sf.related_tokens([uid(1)]) == {"tokens": [result], "missing": []}
    assert sf.get_print(uid(1)) == source


def test_only_selected_search_result_is_saved(monkeypatch):
    def lookup(endpoint, **kwargs):
        if endpoint == uid(1):
            return card(1)
        assert endpoint == "search"
        return {"data": [card(2), card(3), card(4)]}

    with monkeypatch.context() as online:
        online.setattr(sf, "_request", lookup)
        page = sf.editions(uid(1), "en", 1)
        selected = page["cards"][1]["id"]
        sf.get_print(selected)
    assert {p.stem for p in sf.CACHE.glob("*.json")} == {uid(1), selected}
    restart()
    assert sf.get_print(selected) == card(3)


@pytest.mark.parametrize("bad", [
    b"{broken", b"null", json.dumps(card(2)).encode(),
    json.dumps(card(1, released_at=None)).encode(),
    json.dumps(card(1, oracle_id=["not a UUID"])).encode(),
    json.dumps(card(1, image_uris={"png": "file:///private.jpg"})).encode(),
    json.dumps(card(1, image_uris={"png": "https://example.org/image.png"})).encode(),
    json.dumps(card(1, all_parts=[dict(component="token", id="../other")])).encode(),
])
def test_corrupt_or_mismatched_metadata_is_replaced_from_server(monkeypatch, bad):
    sf.CACHE.mkdir()
    path = sf.CACHE / f"{uid(1)}.json"
    path.write_bytes(bad)
    correct = card(1, "Verified")
    with monkeypatch.context() as online:
        online.setattr(sf, "_request", lambda *a, **kw: correct)
        assert sf.get_print(uid(1)) == correct
    restart()
    assert sf.get_print(uid(1)) == correct
    assert list(sf.CACHE.iterdir()) == [path]


def test_cached_face_uses_only_local_uuid_and_known_side(tmp_path):
    (tmp_path / "outside-front.png").write_bytes(b"outside")
    sf.CACHE.mkdir()
    (sf.CACHE / f"{uid(1)}-unknown.png").write_bytes(b"wrong side")
    assert sf.cached_face("../outside", "front") is None
    assert sf.cached_face(uid(1), "unknown") is None
    assert sf.cached_face(uid(1), "front") is None
    assert sf.cached_face(uid(1), "../outside") is None
    assert not sf._prints


def test_cache_write_failure_keeps_online_lookup_available(monkeypatch):
    sf.CACHE.write_bytes(b"not a directory")
    monkeypatch.setattr(sf, "_request", lambda *a, **kw: card(1))
    assert sf.get_print(uid(1)) == card(1)
    assert sf.CACHE.read_bytes() == b"not a directory"
