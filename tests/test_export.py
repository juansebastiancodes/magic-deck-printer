from pathlib import Path
import re

from PIL import Image
import pytest

from count_deck import count_deck
from generate_calibration_page import export_calibration
import generate_pdf as gp


def test_config_is_relative_to_project(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    cfg = gp.load_config({
        'PAGE_SIZE': 'LETTER', 'MARGIN_MM': 10, 'GAP_MM': 1,
        'DEFAULT_BACK': 'resources/back.jpg',
    })
    assert cfg['GRID'] == (3, 2)
    assert Path(cfg['DEFAULT_BACK']) == gp.BASE_DIR / 'resources' / 'back.jpg'
    assert gp.load_config({'PAGE_SIZE': 'A4', 'MARGIN_MM': 5, 'GAP_MM': 1})['GRID'] == (3, 3)


def test_exact_fit_does_not_lose_a_row():
    # LETTER height is 279.4 mm = 2 × 5.35 + 3 × 88.9 + 2 × 1.
    cfg = gp.load_config({'PAGE_SIZE': 'LETTER', 'MARGIN_MM': 5.35, 'GAP_MM': 1})
    assert cfg['GRID'] == (3, 3)


def test_count_only_printable_faces(monkeypatch, tmp_path):
    monkeypatch.setattr(gp, 'DECK_DIR', tmp_path)
    assert count_deck(tmp_path / 'missing') == 0
    for name in ['2 F100 Day.png', 'B100 Night.jpg', 'B02 Orphan.png', '3 Island.jpeg',
                 '.DS_Store', '.hidden.png', 'readme.txt']:
        (tmp_path / name).touch()
    (tmp_path / 'folder.jpg').mkdir()
    cards = gp.parse_deck({'blank-back': True})
    assert count_deck(tmp_path) == len(cards) == 5
    assert [c['back'] for c in cards].count(str(tmp_path / 'B100 Night.jpg')) == 2
    assert [c['back'] for c in cards].count(None) == 3


def test_no_empty_pdf(tmp_path):
    for invalid in [[], [{'front': None, 'back': None}]]:
        with pytest.raises(ValueError):
            gp.export_deck(invalid, gp.load_config(), tmp_path)
    assert not list(tmp_path.iterdir())


def check_pdf(path, pages):
    data = path.read_bytes()
    assert data.startswith(b'%PDF-')
    assert len(re.findall(rb'/Type\s*/Page\b', data)) == pages


@pytest.mark.parametrize('interleave, fronts_only, expected', [
    (True, False, [4]), (False, False, [2, 2]), (True, True, [2]),
])
def test_export_modes(tmp_path, interleave, fronts_only, expected):
    front = tmp_path / 'front.png'
    Image.new('RGB', (16, 20), 'blue').save(front)
    cards = [{'front': str(front), 'back': None}] * 10
    cfg = gp.load_config({
        'PAGE_SIZE': 'A4', 'MARGIN_MM': 5, 'GAP_MM': 1, 'pages-intercalation': interleave,
    })
    files = gp.export_deck(cards, cfg, tmp_path / 'results', fronts_only=fronts_only)
    assert len(files) == len(expected)
    for path, pages in zip(files, expected):
        check_pdf(path, pages)
    # Multiple copies on different pages share one image object in the PDF.
    assert files[0].read_bytes().count(b'/Subtype /Image') == 1


def test_no_partial_export_on_invalid_back(tmp_path):
    front = tmp_path / 'front.jpg'
    Image.new('RGB', (16, 20), 'blue').save(front)
    cards = [{'front': str(front), 'back': str(tmp_path / 'missing.png')}]
    cfg = gp.load_config({'pages-intercalation': False})
    folder = tmp_path / 'results'
    with pytest.raises(OSError):
        gp.export_deck(cards, cfg, folder)
    assert not list(folder.iterdir())
    files = gp.export_deck(cards, cfg, folder, fronts_only=True)
    check_pdf(files[0], 1)


def test_calibration_duplex_preserves_settings(tmp_path):
    cfg = gp.load_config({'page-rotation-degrees': -1, 'cross-calibrator': False})
    original = cfg.copy()
    check_pdf(export_calibration(cfg, tmp_path), 2)
    assert cfg == original
