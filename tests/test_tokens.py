"""Offline tests for token discovery and selection."""
from collections import OrderedDict
from uuid import UUID

import pytest

import scryfall as sf


def uid(index):
    return str(UUID(int=index))


def card(index, name="Spirit", **values):
    return dict(dict(id=uid(index), name=name, lang="en", set="tabc", set_name="Example",
                     type_line="Token Creature — Spirit", power="1", toughness="1",
                     collector_number=str(index), image_uris={"png": f"{index}.png"}), **values)


def part(index, name="Spirit", component="token"):
    return dict(id=uid(index), component=component, name=name)


@pytest.fixture(autouse=True)
def catalog(monkeypatch):
    """Fake collection deliberately omits missing cards and returns reverse order."""
    cards, calls = {}, []

    def request(endpoint, *, identifiers=None, params=None):
        calls.append((endpoint, identifiers or params))
        if endpoint == "collection":
            found = []
            for item in reversed(identifiers):
                key = item.get("id") or (item["set"], item["collector_number"])
                if key in cards:
                    found.append(cards[key])
            return {"data": found}
        if endpoint == "search":
            return cards[params["q"]]
        return cards[endpoint]

    monkeypatch.setattr(sf, "_prints", OrderedDict())
    monkeypatch.setattr(sf, "_request", request)
    sf._get.cache_clear()
    yield cards, calls
    sf._get.cache_clear()


def test_group_only_same_oracle_and_collect_source_names(catalog):
    cards, calls = catalog
    sf._record(card(1, "Creator", all_parts=[
        part(1), part(53, component="combo_piece"), part(10), part(12),
    ]))
    sf._record(card(2, "Another", all_parts=[part(11), part(10), part(13, "Clue")]))
    cards[uid(10)] = card(10, oracle_id=uid(100))
    cards[uid(11)] = card(11, oracle_id=uid(100))
    cards[uid(12)] = card(12, oracle_id=uid(101), power="2", toughness="2")
    result = sf.related_tokens([uid(1), uid(1), uid(2)])
    [small, big] = result["tokens"]
    assert (small["id"], small["oracle_id"]) == (uid(10), uid(100))
    assert small["sources"] == ["Creator", "Another"] and "1/1" in small["type"]
    assert big["id"] == uid(12) and "2/2" in big["type"]
    assert big["sources"] == ["Creator"]
    assert result["missing"] == ["Clue"]
    assert calls == [("collection", [{"id": uid(i)} for i in (10, 12, 11, 13)])]


def test_explicit_and_discovered_prints_share_cache_and_support_editions(catalog):
    cards, calls = catalog
    cards[uid(1)] = card(1, "Creator", all_parts=[part(3)])
    cards["tabc", "2"] = card(2, oracle_id=uid(100))
    cards[uid(3)] = card(3, oracle_id=uid(100))
    cards[uid(4)] = card(4, "Treasure")
    extra = [{"set": "TABC", "collector_number": 2}, {"id": uid(4)}]
    result = sf.related_tokens([uid(1)], extra=extra)
    [spirit, treasure] = result["tokens"]
    assert spirit["id"] == uid(2) and spirit["sources"] == ["Creator"]
    assert treasure["sources"] == []
    assert result == sf.related_tokens([uid(1)], extra=extra)
    assert len(calls) == 2  # One collection for the uncached deck, another for all tokens.
    cards[f"oracleid:{uid(100)} lang:en"] = {"data": [cards[uid(3)]]}
    [alternative] = sf.editions(spirit["id"], "en", 1)["cards"]
    assert alternative["id"] == uid(3) and alternative["oracle_id"] == uid(100)
    assert sf.get_print(alternative["id"])["image_uris"]["png"] == "3.png"


def test_localization_preserves_identity_and_uses_printable_fallback(catalog):
    cards, _ = catalog
    cards[uid(2)] = card(2, oracle_id=uid(100))
    cards[uid(3)] = card(3, oracle_id=uid(101))
    cards[f"oracleid:{uid(100)} lang:es"] = {"data": [
        card(4, lang="es", oracle_id=uid(101)),
        card(5, lang="es", oracle_id=uid(100), image_uris={}),
        card(6, lang="es", oracle_id=uid(100), printed_name="Espíritu"),
    ]}
    cards[f"oracleid:{uid(101)} lang:es"] = None
    result = sf.related_tokens([], "es", extra=[{"id": uid(2)}, {"id": uid(3)}])
    [localized, fallback] = result["tokens"]
    assert localized["id"] == uid(6) and localized["printed"] == "Espíritu"
    assert fallback["id"] == uid(3) and fallback["lang"] == "en"


def test_no_oracle_does_not_merge_by_name_and_missing_print_is_reported(catalog):
    cards, _ = catalog
    cards[uid(1)] = card(1, "Creator", all_parts=[part(2), part(3), part(4, "Copy")])
    cards[uid(2)] = card(2)
    cards[uid(3)] = card(3)
    cards[uid(4)] = card(4, "Copy", image_uris={})
    result = sf.related_tokens([uid(1)])
    assert [token["id"] for token in result["tokens"]] == [uid(2), uid(3)]
    assert result["missing"] == ["Copy"]


def test_empty_deck_and_large_batches(catalog):
    cards, calls = catalog
    assert sf.related_tokens([]) == {"tokens": [], "missing": []}
    assert not calls
    extras = [{"id": uid(i)} for i in range(100)]
    for i in range(100):
        cards[uid(i)] = card(i)
    assert len(sf.related_tokens([], extra=extras)["tokens"]) == 100
    assert [len(identifiers) for _, identifiers in calls] == [75, 25]


@pytest.mark.parametrize("extra", [None, {}, {"id": "bad"}, {"set": "tabc", "collector_number": []}])
def test_invalid_identifiers_are_rejected_before_lookup(catalog, extra):
    _, calls = catalog
    with pytest.raises(ValueError):
        sf.related_tokens([], extra=[extra])
    assert not calls
