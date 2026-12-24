"""Offline HTTP tests exercising the UI contract through actual PDF/ZIP downloads."""
from collections import OrderedDict
from io import BytesIO
import json
import re
from uuid import UUID
from zipfile import ZipFile

from PIL import Image
import pytest

import app as web
import scryfall as sf


ORIGINAL = str(UUID(int=1))
ALTERNATE = str(UUID(int=2))


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setitem(web.app.config, "TESTING", True)
    monkeypatch.setattr(web, "DECK_DIR", tmp_path / "deck")
    monkeypatch.setattr(web, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(web, "CARD_LIST_FILE", tmp_path / "list.txt")
    monkeypatch.setattr(sf, "_prints", OrderedDict())
    monkeypatch.setattr(sf, "CACHE", tmp_path / "cache")
    sf._get.cache_clear()

    def metadata(endpoint, **kwargs):
        printing = dict(id=ORIGINAL, name="Island", lang="en", set="abc", set_name="Example",
                        collector_number="1", image_uris={"png": "front.png"})
        if endpoint == "collection":
            return {"data": [printing]}
        if endpoint == "search":
            other = dict(printing, id=ALTERNATE, set="xyz", collector_number="2",
                         image_uris={"png": "alternate.png"})
            return {"data": [other], "total_cards": 1}
        if endpoint == ORIGINAL:
            return printing
        if endpoint == "err/3":
            return None
        pytest.fail(f"Unexpected Scryfall lookup: {endpoint}")

    def image(key, side, urls):
        path = tmp_path / urls["png"]
        Image.new("RGB", (16, 20), "blue" if key == ORIGINAL else "green").save(path)
        return path

    monkeypatch.setattr(sf, "_request", metadata)
    monkeypatch.setattr(sf, "_download", image)
    yield web.app.test_client()
    sf._get.cache_clear()


def export(client, items, **params):
    # Consume the full stream without a request context supplied by the test.
    with client.post("/api/export", json={"items": items, **params}) as response:
        assert response.status_code == 200
        assert response.mimetype == "application/x-ndjson"
        return [json.loads(line) for line in response.data.splitlines()]


def download(client, url):
    with client.get(url) as response:
        assert response.status_code == 200
        return response.data


def test_resolve_change_edition_and_download_images(client):
    deck = "Deck\n2 Island (ABC) 1 *F*\n1 Missing (ERR) 3\n0 Island"
    web.CARD_LIST_FILE.write_text(deck, encoding="utf-8-sig")
    source = client.get("/api/source").json
    good, missing, invalid = client.post("/api/resolve", json=source).json["rows"]
    assert good["qty"] == 2 and good["card"]["id"] == ORIGINAL
    assert missing["error"] and missing["line"] == 3
    assert invalid["error"] and invalid["line"] == 4
    [choice] = client.get(f"/api/editions/{ORIGINAL}?lang=en&page=1").json["cards"]
    assert choice["image"] == "alternate.png" and choice["id"] == ALTERNATE
    progress, result = export(client, [{"id": choice["id"], "qty": 2}], mode="images")
    assert progress == {"done": 1, "total": 1}
    [file] = result["files"]
    with ZipFile(BytesIO(download(client, file["url"]))) as archive:
        [name] = archive.namelist()
        assert name.startswith("2 ") and "(XYZ) 2" in name
        with Image.open(BytesIO(archive.read(name))) as img:
            assert img.getpixel((0, 0)) == (0, 128, 0)


def test_default_export_is_nine_fronts_on_one_a4_page(client, monkeypatch):
    from reportlab.pdfgen.canvas import Canvas

    defaults = client.get("/api/defaults").json
    assert defaults["mode"] == "fronts"
    expected = {"PAGE_SIZE": "A4", "MARGIN_MM": 5, "GAP_MM": 0,
                "black-borders": True, "border-mm": 1.5,
                "guided-lines": True, "cross-calibrator": False}
    assert expected.items() <= defaults["options"].items()

    # Repeated copies share a single PDF image object, so count placements.
    positions = set()
    draw = Canvas.drawImage

    def record(canvas, image, x, y, *args, **kwargs):
        positions.add((x, y))
        return draw(canvas, image, x, y, *args, **kwargs)

    monkeypatch.setattr(Canvas, "drawImage", record)
    _, result = export(client, [{"id": ORIGINAL, "qty": 9}])
    [file] = result["files"]
    pdf = download(client, file["url"])
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1
    assert len(positions) == 9


@pytest.mark.parametrize("mode,interleave,pages", [
    ("pdf", True, [4]), ("pdf", False, [2, 2]), ("fronts", True, [2]),
])
def test_export_selected_prints_and_paper_size(client, mode, interleave, pages):
    # At this margin Letter holds six cards per sheet. Two rows share one download.
    options = {"PAGE_SIZE": "LETTER", "MARGIN_MM": 10, "GAP_MM": 1,
               "pages-intercalation": interleave, "blank-back": True}
    items = [{"id": ORIGINAL, "qty": qty} for qty in (4, 3)]
    progress, result = export(client, items, mode=mode, options=options)
    assert progress == {"done": 1, "total": 1}
    assert len(result["files"]) == len(pages)
    for file, expected in zip(result["files"], pages):
        pdf = download(client, file["url"])
        assert pdf.startswith(b"%PDF-")
        assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == expected


def test_calibration_without_deck(client):
    options = {"page-rotation-degrees": -0.4, "horizontal-back-offset": 1}
    [file] = client.post("/api/calibration", json={"options": options}).json["files"]
    pdf = download(client, file["url"])
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 2
    assert b"/Subtype /Image" not in pdf


def test_local_pair_previews_and_export(client):
    web.DECK_DIR.mkdir()
    front, back = web.DECK_DIR / "2 F101 Día.png", web.DECK_DIR / "B101 Noche.png"
    Image.new("RGB", (16, 20), "red").save(front)
    Image.new("RGB", (16, 20), "blue").save(back)
    assert client.get("/api/defaults").json["has_local"]
    [row] = client.get("/api/local").json["rows"]
    assert row["qty"] == 2 and row["name"] == "Día"
    assert download(client, row["card"]["image"]) == front.read_bytes()
    assert download(client, row["card"]["back"]) == back.read_bytes()
    [result] = export(client, [{"id": row["card"]["id"], "qty": 2}], mode="pdf",
                      options={"blank-back": True, "pages-intercalation": True})
    pdf = download(client, result["files"][0]["url"])
    assert pdf.count(b"/Subtype /Image") == 2


@pytest.mark.parametrize("item", [
    {"id": "https://example.net/card.png", "qty": 1},
    {"id": "../card.png", "qty": 1},
    {"id": ORIGINAL, "qty": True},
    {"id": ORIGINAL, "qty": web.MAX_CARDS + 1},
])
def test_invalid_selection_is_rejected(client, item):
    response = client.post("/api/export", json={"items": [item]})
    assert response.status_code == 400 and response.json["error"]
    assert not web.RESULTS_DIR.exists()


def test_local_paths_and_unknown_options_disallowed(client):
    [result] = export(client, [{"id": "local:../secret.png", "qty": 1}])
    assert result["error"]
    response = client.post("/api/calibration", json={"options": {"DEFAULT_BACK": "custom.png"}})
    assert response.status_code == 400
    assert client.get("/results/config.yml").status_code == 400
    assert not web.RESULTS_DIR.exists()
def test_preview_uses_print_layout_with_only_outside_marks(client):
    options = {"black-borders": True, "border-mm": 0, "GAP_MM": 0, "guided-lines": True}
    request = {"options": options, "count": 9}
    front = client.post("/api/layout", json=request)
    assert front.status_code == 200
    assert len(front.json["marks"]) == 16
    back = client.post("/api/layout", json={**request, "front": False}).json
    assert not back["marks"]
    assert back["cells"][0][0] > back["cells"][2][0]
    assert back["cells"][0][2:] == front.json["cells"][0][2:]
    assert client.post("/api/layout", json={**request, "count": 10}).status_code == 400
    assert client.post("/api/layout", json={"count": 1, "options": {"border-mm": 4}}).status_code == 400
    assert client.get("/api/back/untrusted").status_code == 400


def test_zero_gap_border_export(client):
    items = [{"id": ORIGINAL, "qty": 9}]
    options = {"black-borders": True, "border-mm": 1.5, "GAP_MM": 0, "guided-lines": True}
    _, result = export(client, items, mode="fronts", options=options)
    assert download(client, result["files"][0]["url"]).startswith(b"%PDF-")


def test_moxfield_and_tokens_endpoints(client, monkeypatch):
    deck = {"name": "Example", "boards": [{"text": "2 Island (ABC) 1"}], "tokens": [{"id": ALTERNATE}]}
    monkeypatch.setattr(web.moxfield, "import_deck", lambda url: deck)
    link = "https://moxfield.com/decks/example"
    assert client.post("/api/resolve", json={"text": link}).status_code == 400
    result = client.post("/api/moxfield", json={"url": link}).json
    cards = client.post("/api/resolve", json=result["boards"][0]).json["rows"]
    def tokens(ids, lang, extra):
        assert ids == [ORIGINAL] and lang == "es" and extra == deck["tokens"]
        return {"tokens": [dict(id=ALTERNATE, name="Spirit")], "missing": []}
    monkeypatch.setattr(sf, "related_tokens", tokens)
    query = {"ids": [cards[0]["card"]["id"]] * 2, "lang": "es", "extra": result["tokens"]}
    assert client.post("/api/tokens", json=query).json["tokens"][0]["id"] == ALTERNATE
    for bad in ({"ids": [None]}, {"extra": [{"id": "../../"}]}, {"lang": "bad"}):
        assert client.post("/api/tokens", json=query | bad).status_code == 400
