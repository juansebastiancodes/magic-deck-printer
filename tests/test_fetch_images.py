from pathlib import Path

import pytest

import fetch_images as fi
import generate_pdf
from count_deck import count_deck


def test_parse_card_list_extended(tmp_path):
    path = tmp_path / "cards.txt"
    assert fi.parse_card_list(path) == []
    path.write_text(
        "1 Arcane Signet (FIC) 335 *F*\n2 Swamp\n"
        "1 Beast Within (PLST) BBD-190\n1 Beast [tfdn]\n",
        encoding="utf-8-sig",
    )
    assert fi.parse_card_list(str(path)) == [
        (1, "Arcane Signet", "FIC", "335"),
        (2, "Swamp", None, None),
        (1, "Beast Within", "PLST", "BBD-190"),
        (1, "Beast", "tfdn", None),
    ]


def test_sanitize_filename():
    assert fi.sanitize_filename("Summon: Ixion") == "Summon Ixion"
    assert fi.sanitize_filename('../A  B\\C?\0*') == "A BC"


def card(code="m20", name="Island", number="265"):
    return dict(id=code, name=name, set=code, collector=number, lang="en")


def test_image_files_keep_editions_and_duplicate_rows():
    rows = [{"qty": 1, "card": card(code)} for code in ("m20", "m20", "xln")]
    files = list(fi.image_files(rows, {
        "m20": (Path("a.png"), None), "xln": (Path("b.jpg"), None),
    }))
    assert len(set(name for name, _ in files)) == 3
    assert "(M20) 265 en.png" in files[0][0]
    assert "(XLN) 265 en.jpg" in files[-1][0]


@pytest.fixture
def deck(tmp_path, monkeypatch):
    folder = tmp_path / "deck"
    folder.mkdir()
    monkeypatch.setattr(fi, "DECK_DIR", folder)
    monkeypatch.setattr(generate_pdf, "DECK_DIR", folder)
    monkeypatch.setattr(fi, "CARD_LIST_FILE", tmp_path / "cards.txt")
    monkeypatch.setattr(fi, "load_config", lambda: {"language-default": "es"})
    return folder


def test_fetch_images_and_refresh(deck, monkeypatch, tmp_path, capsys):
    fi.CARD_LIST_FILE.write_text("2 Island (M20) 265\n1x Island\n")
    (deck / "3 Forest.jpg").write_bytes(b"manual")
    source = tmp_path / "cache.png"
    source.write_bytes(b"cache")
    calls = []

    def resolve(rows, lang):
        assert lang == "es"
        return [dict(row, card=dict(card(), printed="Isla", lang=lang),
                     warning="Aviso") for row in rows]

    def download(card_id, fronts_only=False):
        calls.append(card_id)
        return source, None

    monkeypatch.setattr(fi.scryfall, "resolve", resolve)
    monkeypatch.setattr(fi.scryfall, "download_card", download)
    fi.fetch_images()
    assert calls == ["m20"]
    assert len(list(deck.glob("*Isla*es.png"))) == 2
    assert "Aviso" in capsys.readouterr().out
    assert count_deck(deck) == 6
    fi.CARD_LIST_FILE.write_text("1 Island\n")
    fi.fetch_images()
    assert count_deck(deck) == 4
    assert (deck / "3 Forest.jpg").read_bytes() == b"manual"


def test_double_faces_skip_existing_pairs_and_preserve_counts(deck, tmp_path):
    (deck / "F01 Other.jpg").write_bytes(b"manual front")
    (deck / "B01 Other.jpg").write_bytes(b"manual back")
    front = tmp_path / "a.png"
    back = tmp_path / "b.jpg"
    front.write_bytes(b"front")
    back.write_bytes(b"back")
    rows = [{"qty": 3, "card": card("isd", "Delver of Secrets // Insectile Aberration", "51")}]
    fi._save_deck(rows, {"isd": (front, back)}, deck)
    cards = generate_pdf.parse_deck({})
    assert len(cards) == count_deck(deck) == 4
    selected = [r for r in cards if "Delver" in r["front"]]
    assert len(selected) == 3
    assert all(Path(r["front"]).name.startswith("3 F02 ") for r in selected)
    assert all(Path(r["back"]).name.startswith("B02 ") for r in selected)
    assert all(Path(r["back"]).read_bytes() == b"back" for r in selected)


def test_manually_edited_file_is_protected(deck, tmp_path):
    source = tmp_path / "a.png"
    source.write_bytes(b"original")
    rows = [{"qty": 1, "card": card()}]
    paths = {"m20": (source, None)}
    fi._save_deck(rows, paths, deck)
    local = next(deck.glob("*.png"))
    local.write_bytes(b"edited")
    with pytest.raises(ValueError, match="archivo local"):
        fi._save_deck(rows, paths, deck)
    assert local.read_bytes() == b"edited"


def test_bad_row_leaves_deck_intact(deck, monkeypatch):
    fi.CARD_LIST_FILE.write_text("0 Plains\n")
    existing = deck / "1 Forest.jpg"
    existing.write_bytes(b"old")
    with pytest.raises(ValueError, match="Línea 1"):
        fi.fetch_images()
    assert existing.read_bytes() == b"old"
