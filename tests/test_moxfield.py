"""Tests for public deck import using only synthetic Moxfield responses."""
import json
from uuid import UUID

import pytest
import requests

import moxfield
from decklist import parse_decklist


LINK = "https://www.moxfield.com/decks/Ab_12-X"


def entry(key, name, qty=1, code="m20", number="010"):
    return {"quantity": qty, "card": {
        "uniqueCardId": key, "name": name, "set": code, "cn": number,
    }}


def token(key, n, **fields):
    return dict(uniqueCardId=key, scryfall_id=str(UUID(int=n)), **fields)


def board(*entries):
    return {"cards": {str(i): item for i, item in enumerate(entries)}}


@pytest.fixture
def api(monkeypatch):
    class Session:
        status_code = 200
        content = b"{}"
        calls = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url, **kwargs):
            assert self.trust_env is False
            self.calls.append((url, kwargs))
            return self

        def iter_content(self, size):
            if isinstance(self.content, Exception):
                raise self.content
            yield self.content[:6]
            yield self.content[6:]

    session = Session()
    monkeypatch.setattr(moxfield.requests, "Session", lambda: session)
    return session


def test_public_deck_uses_only_id_and_preserves_editions(api):
    data = {"name": "Prueba", "boards": {
        "mainboard": board(entry("a", "Island", 2), entry("a", "Island", 1, "xln", 265),
                           entry("b", "Beast Within", 1, "plst", "BBD-190")),
        "commanders": board(entry("c", "Jodah, the Unifier")),
        "companions": board(entry("d", "Yorion, Sky Nomad")),
        "signatureSpells": board(entry("e", "Counterspell")),
        "sideboard": board(entry("f", "Birds of Paradise")),
        "maybeboard": board(entry("g", "Sol Ring")),
        "tokens": board(),
        "stickers": board(),
    }}
    api.content = json.dumps(data).encode()
    result = moxfield.import_deck(f" {LINK}/?utm_source=test#primer ")
    [(url, options)] = api.calls
    assert url == "https://api2.moxfield.com/v3/decks/all/Ab_12-X"
    assert not options["allow_redirects"] and options["stream"] and options["timeout"]
    assert options["headers"]["User-Agent"].startswith("MagicDeckPrinter/")
    assert options["headers"]["Accept"] == "application/json"
    assert result["name"] == "Prueba"
    boards = {b["key"]: b for b in result["boards"]}
    assert set(boards) == set(data["boards"]) - {"tokens", "stickers"}
    assert {k for k, b in boards.items() if b["default"]} == {
        "mainboard", "commanders", "companions", "signatureSpells",
    }
    assert boards["mainboard"]["count"] == 4
    assert boards["mainboard"]["text"] == (
        "2 Island (M20) 010\n1 Island (XLN) 265\n1 Beast Within (PLST) BBD-190"
    )
    rows = parse_decklist(boards["mainboard"]["text"])
    assert [(r["set"], r["collector"]) for r in rows] == [
        ("M20", "010"), ("XLN", "265"), ("PLST", "BBD-190"),
    ]


def test_only_real_tokens_match_their_source_zones(api):
    tokens = [
        token("soldier", 1, isToken=True),
        token("emblem", 2, layout="emblem"),
        token("treasure", 3, type_line="Token Artifact — Treasure"),
        token("related", 4, name="Forest", type_line="Basic Land — Forest"),
        token("not-a-token", 5, type_line="Legendary Planeswalker"),
        token("shared", 6, layout="double_faced_token"),
        token("unlinked", 7, layout="flip", type_line="Token Enchantment"),
        token("duplicate", 2, type_line="Emblem — Jace"),
    ]
    data = {
        "boards": {
            "mainboard": board(entry("A", "Island")),
            "sideboard": board(entry("B", "Forest")),
            "tokens": board(
                {"card": tokens[0]},
                {"card": dict(uniqueCardId="manual", isToken=True, set="TM20", cn="1a")},
            ),
        },
        "tokens": tokens,
        "tokensToCards": {
            "soldier": ["A"], "emblem": ["B"], "treasure": ["B"], "shared": ["A", "B"],
            "unlinked": ["unknown"],
        },
        "tokenMappings": {"soldier": token("custom", 8, layout="token")},
    }
    api.content = json.dumps(data).encode()
    result = moxfield.import_deck("moxfield.com/decks/A_B-9")
    main, side = result["boards"]
    assert main["tokens"] == [{"id": str(UUID(int=n))} for n in (8, 6)]
    assert side["tokens"] == [{"id": str(UUID(int=n))} for n in (2, 3, 6)]
    assert result["tokens"] == [
        {"id": str(UUID(int=7))}, {"set": "tm20", "collector_number": "1a"},
    ]


@pytest.mark.parametrize("url", [
    None, "", "https://evil.example/decks/Ab", "https://moxfield.com.example/decks/Ab",
    "https://user@moxfield.com/decks/Ab", "https://moxfield.com:8888/decks/Ab",
    "https://moxfield.com/decks/../admin", LINK + "%2Fother", LINK + "/foo",
])
def test_invalid_url_rejected_before_network(api, url):
    with pytest.raises(ValueError, match="enlace"):
        moxfield.import_deck(url)
    assert not api.calls


@pytest.mark.parametrize("status,content", [
    (302, b""), (403, b""), (404, b""), (429, b""), (500, b""),
    (200, requests.Timeout()), (200, b"html"), (200, b"{}"), (200, b'{"boards":{}}'),
])
def test_unavailable_deck_offers_manual_import(api, status, content):
    api.status_code = status
    api.content = content
    with pytest.raises(ValueError, match="exportar.*texto"):
        moxfield.import_deck(LINK)


def test_limit_applies_across_chunks(api, monkeypatch):
    monkeypatch.setattr(moxfield, "MAX_BYTES", 8)
    api.content = b'{"boards":{}}'
    with pytest.raises(ValueError, match="demasiado grande"):
        moxfield.import_deck(LINK)
