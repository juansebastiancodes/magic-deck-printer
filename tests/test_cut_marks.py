"""Geometry checks use the same unrotated PDF coordinates as the live preview."""
from itertools import combinations
from unittest.mock import Mock

import pytest

import generate_pdf as gp
from generate_pdf import mm_to_pt as mm


def layout_config(**overrides):
    return gp.load_config({
        'PAGE_SIZE': 'A4', 'MARGIN_MM': 5, 'GAP_MM': 1,
        'guided-lines': True, 'cross-calibrator': False, 'black-borders': False,
        **overrides,
    })


@pytest.mark.parametrize('gap,count,expected', [
    (0, 1, 8), (0, 2, 10), (0, 4, 14), (0, 9, 16), (1, 4, 20), (1, 9, 24),
])
def test_marks_align_to_occupied_grid_only(gap, count, expected):
    cfg = layout_config(GAP_MM=gap)
    layout = gp.page_layout(cfg, count)
    marks = layout['marks']
    assert len(marks) == len(set(marks)) == expected
    xs = {round(v, 6) for x, y, w, h in layout['cells'] for v in (x, x + w)}
    ys = {round(v, 6) for x, y, w, h in layout['cells'] for v in (y, y + h)}
    vertical = [(x, a, b) for x, a, x2, b in marks if x == x2]
    horizontal = [(y, a, b) for a, y, b, y2 in marks if y == y2]
    for lines, edges, span in [(vertical, xs, ys), (horizontal, ys, xs)]:
        assert {round(pos, 6) for pos, a, b in lines} == edges
        assert len(lines) == 2 * len(edges)
        for _, start, end in lines:
            assert end - start == pytest.approx(mm(3.5))
            assert max(start - max(span), min(span) - end) == pytest.approx(mm(1))
    assert not gp.page_layout(cfg, count, front=False)['marks']


@pytest.mark.parametrize('paper,gap', [
    ('A4', 0), ('A4', 0.25), ('A4', 8), ('A4', 9.75),
    ('LETTER', 3.5), ('LETTER', 6.35), ('LETTER', 12.7),
])
def test_tight_layouts_keep_marks_crosses_and_backs_clear(paper, gap):
    cfg = layout_config(**{
        'PAGE_SIZE': paper, 'MARGIN_MM': 0, 'GAP_MM': gap, 'back-oversize': 10,
        'horizontal-back-offset': -2.1, 'vertical-back-offset': 1.3,
        'page-rotation-degrees': -0.5, 'cross-calibrator': True,
    })
    cols, rows = cfg['GRID']
    for count in range(1, cols * rows + 1):
        for front in (True, False):
            layout = gp.page_layout(cfg, count, front)
            assert layout['angle'] == (0 if front else 359.5)
            width, height = layout['size']
            for x1, y1, x2, y2 in layout['marks']:
                assert -1e-7 <= x1 <= x2 <= width + 1e-7
                assert -1e-7 <= y1 <= y2 <= height + 1e-7
                assert 0 < x2 - x1 + y2 - y1 <= mm(3.5) + 1e-7
            for x, y, w, h in layout['cells']:
                for x1, y1, x2, y2 in layout['marks'] + layout['crosses']:
                    clearance = max(x1 - x - w, x - x2, y1 - y - h, y - y2)
                    assert clearance >= mm(0.75) - 1e-7
            for (x, y, w, h), (u, v, a, b) in combinations(layout['cells'], 2):
                assert max(x - u - a, u - x - w, y - v - b, v - y - h) >= -1e-7


def test_calibration_without_cards_and_disabled_marks():
    cfg = layout_config(**{'guided-lines': False, 'cross-calibrator': True})
    for count in (0, 9):
        for front in (True, False):
            layout = gp.page_layout(cfg, count, front)
            assert not layout['marks'] and len(layout['crosses']) == 8


@pytest.mark.parametrize('border', [0, 1.5, 3.5])
def test_black_border_clips_without_rescaling_or_painting_blank_backs(border):
    cfg = layout_config(**{'black-borders': True, 'border-mm': border, 'GAP_MM': 0})
    page = [{'front': 'day', 'back': 'night'}, {'front': 'forest', 'back': None}]
    for front in (True, False):
        c = Mock()
        cells = gp.page_layout(cfg, 2, front)['cells']
        gp._draw_single_page(c, page, cfg, front)
        images = list(cells if front else cells[:1])
        assert c.drawPath.call_count == 1
        assert c.clipPath.call_count == len(images)
        assert [call.args for call in c.beginPath.return_value.rect.call_args_list] == images
        for i, (x, y, w, h) in enumerate(images):
            drawn = c.drawImage.call_args_list[i]
            assert drawn.args[1:] == (x, y)
            assert (drawn.kwargs['width'], drawn.kwargs['height']) == (w, h)
            clip = c.beginPath.return_value.roundRect.call_args_list[i]
            assert clip.args == pytest.approx((
                x + mm(border), y + mm(border), w - 2 * mm(border),
                h - 2 * mm(border), mm(max(0, 3.2 - border)),
            ))
        if not front:
            c.rect.assert_called_once_with(*cells[1], fill=1, stroke=0)
            c.setFillColorRGB.assert_called_with(1, 1, 1)


def test_border_off_preserves_original_and_configuration_is_bounded():
    c = Mock()
    gp._draw_single_page(c, [{'front': 'day'}], layout_config(), True)
    c.clipPath.assert_not_called()
    c.drawPath.assert_not_called()
    for value in (-1, 3.51, None, True):
        with pytest.raises(ValueError):
            layout_config(**{'border-mm': value})
