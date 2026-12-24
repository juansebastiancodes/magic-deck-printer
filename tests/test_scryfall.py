"""Offline integration tests at the Scryfall API and image boundaries."""
from collections import OrderedDict
from io import BytesIO
from types import SimpleNamespace
from uuid import UUID

from PIL import Image
import pytest

from decklist import parse_decklist
import scryfall as sf


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def unexpected(*args, **kwargs):
        pytest.fail(f"Unexpected network call: {args!r}")

    monkeypatch.setattr(sf, "_session", SimpleNamespace(get=unexpected, post=unexpected))
    monkeypatch.setattr(sf.requests, "get", unexpected)
    monkeypatch.setattr(sf, "_prints", OrderedDict())
    monkeypatch.setattr(sf, "_next_call", 0)
    monkeypatch.setattr(sf, "_next_search", 0)
    monkeypatch.setattr(sf, "CACHE", tmp_path)
    sf._get.cache_clear()
    yield
    sf._get.cache_clear()


def replies(monkeypatch, *responses):
    calls = []
    answers = iter(responses)

    def request(endpoint, **kwargs):
        calls.append((endpoint, kwargs))
        return next(answers)

    monkeypatch.setattr(sf, "_request", request)
    return calls


def printing(index=1, **changes):
    card = dict(id=str(UUID(int=index)), name="Island", set="abc", set_name="Example",
                oracle_id=str(UUID(int=10)), collector_number=str(index), lang="en",
                image_uris={"normal": "preview", "png": "https://cards.scryfall.io/image.png"})
    card.update(changes)
    return card


def test_batch_preserves_variants_order_duplicates_and_errors(monkeypatch):
    rows = parse_decklist("2 Island (ABC) 2\n1 Missing (ERR) 3\n0 Plains\nIsland (ABC) 1\nIsland (ABC) 2")
    calls = replies(monkeypatch, {"data": [printing(1), printing(2)]}, None)
    result = sf.resolve(rows)
    assert len(calls[0][1]["identifiers"]) == 3
    assert calls[1][0] == "err/3"
    assert result[1]["error"] and result[2] == rows[2]
    assert [(r["line"], r["qty"], r["card"]["collector"]) for r in result if "card" in r] == [
        (1, 2, "2"), (4, 1, "1"), (5, 1, "2"),
    ]


def test_large_collection_is_split_at_75(monkeypatch):
    calls = replies(monkeypatch, {"data": []}, {"data": []})
    sf._batch(parse_decklist("\n".join(f"Island (ABC) {n}" for n in range(100))))
    assert [len(args["identifiers"]) for endpoint, args in calls if endpoint == "collection"] == [75, 25]


def test_named_fuzzy_fallback_warns_and_retains_set(monkeypatch):
    calls = replies(monkeypatch, {"data": []}, None, printing())
    [row] = sf.resolve(parse_decklist("Islnd [ABC]"))
    assert row["card"]["name"] == "Island" and row["warning"]
    assert calls[1:] == [
        ("named", {"params": {"exact": "Islnd", "set": "abc"}}),
        ("named", {"params": {"fuzzy": "Islnd", "set": "abc"}}),
    ]


def test_localize_selected_print_and_fall_back_to_english(monkeypatch):
    source = printing(1, collector_number="TD0-A80")
    spanish = printing(3, collector_number="TD0-A80", lang="es", printed_name="Isla")
    calls = replies(monkeypatch, {"data": [source, printing(2)]}, spanish, None)
    first, second = sf.resolve(parse_decklist("Island (ABC) TD0-A80\nIsland (ABC) 2"), "es")
    assert [key for key, _ in calls[1:]] == ["abc/TD0-A80/es", "abc/2/es"]
    assert first["card"]["printed"] == "Isla" and not first["warning"]
    assert second["card"]["lang"] == "en" and second["warning"]


def test_choose_localized_edition_and_paginate_other_prints(monkeypatch):
    spanish = printing(2, lang="es", set="xyz", printed_name="Isla")
    calls = replies(monkeypatch, {"data": [printing()]}, {"data": [spanish]},
                    {"data": [printing(3), printing(4, image_uris={})],
                     "total_cards": 400, "has_more": True})
    [row] = sf.resolve(parse_decklist("Island"), "es")
    assert row["card"]["set"] == "xyz"
    assert "lang:es" in calls[1][1]["params"]["q"]
    page = sf.editions(row["card"]["id"], "en", 2)
    params = calls[2][1]["params"]
    assert params["q"] == f"oracleid:{spanish['oracle_id']} lang:en"
    assert params["unique"] == "prints" and params["page"] == 2
    assert [c["collector"] for c in page["cards"]] == ["3"]
    assert page["more"] and page["total"] == 400


def test_double_face_previews_download_and_cache(monkeypatch):
    front = "https://cards.scryfall.io/front.png"
    back = "https://cards.scryfall.io/back.jpg"
    card = printing(name="Day // Night", image_uris=None, card_faces=[
        {"name": "Day", "image_uris": {"normal": "day", "png": front}},
        {"name": "Night", "image_uris": {"normal": "night", "large": back}},
    ])
    replies(monkeypatch, {"data": [card]})
    [row] = sf.resolve(parse_decklist("Day // Night"))
    assert row["card"]["image"] == "day" and row["card"]["back"] == "night"
    assert not row["warning"]
    hits = []

    def download(url, **kwargs):
        hits.append(url)
        data = BytesIO()
        Image.new("RGB", (4, 4)).save(data, "PNG" if url == front else "JPEG")
        return SimpleNamespace(content=data.getvalue(), raise_for_status=lambda: None)

    monkeypatch.setattr(sf.requests, "get", download)
    key = card["id"]
    path, other = sf.download_card(key, fronts_only=True)
    assert path.is_file() and other is None and hits == [front]
    [(identifier, pair)] = sf.downloads([key, key])
    assert identifier == key and pair[0] == path and pair[1].is_file()
    assert hits == [front, back]


def test_invalid_image_is_never_cached(monkeypatch, tmp_path):
    with pytest.raises(sf.ScryfallError):
        sf._download("id", "front", {"png": "https://example.com/image.png"})
    monkeypatch.setattr(sf.requests, "get", lambda *a, **kw: SimpleNamespace(
        content=b"Not an image", raise_for_status=lambda: None))
    with pytest.raises(sf.ScryfallError):
        sf._download("id", "front", printing()["image_uris"])
    assert not list(tmp_path.iterdir())


def test_http_throttle_and_cooldown(monkeypatch):
    now = 100.0
    times = []
    statuses = iter([200, 404, 503, 429])

    def sleep(seconds):
        nonlocal now
        now += seconds

    def request(url, **kwargs):
        times.append(now)
        assert kwargs["headers"]["User-Agent"] and kwargs["headers"]["Accept"]
        assert kwargs["timeout"]
        code = next(statuses)
        return SimpleNamespace(status_code=code, ok=code == 200, json=lambda: {"data": []})

    monkeypatch.setattr(sf, "time", SimpleNamespace(monotonic=lambda: now, sleep=sleep))
    monkeypatch.setattr(sf, "_session", SimpleNamespace(get=request, post=request))
    assert sf._request("collection", identifiers=[{"name": "Island"}]) == {"data": []}
    assert sf._request("abc/1") is None
    with pytest.raises(sf.ScryfallError, match="503"):
        sf._request("search")
    with pytest.raises(sf.ScryfallError):
        sf._request("named")
    # A second attempt during the cooldown must not hit the API.
    with pytest.raises(sf.ScryfallError):
        sf._request("abc/2")
    assert len(times) == 4
    assert times[1] - times[0] >= 0.1
    assert times[2] - times[0] >= 0.5
    assert times[3] - times[2] >= 0.5
