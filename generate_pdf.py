"""Lay out card fronts and mirrored backs for duplex printing."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from reportlab import rl_config
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.pdfgen import canvas

from count_deck import DECK_DIR, deck_images
from paths import ROOT, resource

# Embed binary images directly. ASCII85 adds a slow extra pass over every scan.
rl_config.useA85 = 0

BASE_DIR = ROOT
CONFIG_FILE = resource('config.yml')
RESULTS_DIR = BASE_DIR / 'results'

PAGE_SIZES = {
    'A4': A4,
    'LETTER': LETTER,
}

CARD_WIDTH_MM = 63.5  # 2.5 inches
CARD_HEIGHT_MM = 88.9  # 3.5 inches


def mm_to_pt(mm: float) -> float:
    return mm * 72 / 25.4


def load_config(overrides=None):
    """Derive a fresh layout per request without modifying config.yml."""
    with open(CONFIG_FILE, encoding='utf-8') as f:
        cfg = yaml.safe_load(f) or {}
    cfg.update(overrides or {})
    if cfg.get('DEFAULT_BACK'):
        cfg['DEFAULT_BACK'] = str(resource(cfg['DEFAULT_BACK']))
    page_size = PAGE_SIZES.get(cfg.get('PAGE_SIZE', 'A4').upper(), A4)
    cfg['page_size'] = page_size
    cfg['margin_pt'] = mm_to_pt(cfg.get('MARGIN_MM', 0))
    cfg['gap_pt'] = mm_to_pt(cfg.get('GAP_MM', 0))
    cfg['card_width_pt'] = mm_to_pt(CARD_WIDTH_MM)
    cfg['card_height_pt'] = mm_to_pt(CARD_HEIGHT_MM)
    cfg.setdefault('fronts-only', False)
    cfg.setdefault('pages-intercalation', True)
    cfg['back_offset_pt'] = mm_to_pt(cfg.get('horizontal-back-offset', -2))
    cfg['vertical_back_offset_pt'] = mm_to_pt(cfg.get('vertical-back-offset', 0))
    cfg['back_oversize_pt'] = mm_to_pt(cfg.get('back-oversize', 0.2))
    cfg['page_rotation_deg'] = cfg.get('page-rotation-degrees', 0)
    cfg.setdefault('guided-lines', True)
    cfg.setdefault('cross-calibrator', False)
    cfg.setdefault('blank-back', False)
    cfg.setdefault('black-borders', False)
    border = cfg.setdefault('border-mm', 1.5)
    if type(border) not in (int, float) or not 0 <= border <= 3.5:
        raise ValueError('El borde debe medir entre 0 y 3,5 mm.')
    cfg['border_pt'] = mm_to_pt(border)
    cfg['GRID'] = compute_grid(cfg)
    return cfg


def parse_deck(config):
    entries = list(deck_images(DECK_DIR))
    backs = {pair: path for _, face, pair, path in entries if face == 'B'}
    default = None if config.get('blank-back') else config.get('DEFAULT_BACK')
    cards = []
    for qty, face, pair, path in entries:
        if face != 'B':
            back = backs.get(pair, default)
            cards.extend({'front': path, 'back': back} for _ in range(qty))
    return cards


def build_pages(cards, cols, rows):
    cards_per_page = cols * rows
    pages = []
    for i in range(0, len(cards), cards_per_page):
        pages.append(cards[i:i + cards_per_page])
    return pages


def compute_grid(config):
    page_width, page_height = config['page_size']
    margin = config['margin_pt']
    gap = config['gap_pt']
    card_w = config['card_width_pt']
    card_h = config['card_height_pt']

    def fit(length, card):
        # A perfect fit in millimetres may be just below an integer in points.
        capacity = (length - 2 * margin + gap) / (card + gap)
        return max(1, int(round(capacity, 10)))

    return fit(page_width, card_w), fit(page_height, card_h)


def _cuts(start, size, count, gap):
    """Each physical cut appears once, even where two cards share an edge."""
    yield start
    for index in range(count):
        edge = start + index * (size + gap)
        if index and gap:
            yield edge
        yield edge + size


def _mark_intervals(low, high, paper):
    """Keep 1 mm clear of the cards and half a millimetre inside the sheet."""
    length = mm_to_pt(3.5)
    clear = mm_to_pt(1)
    inset = mm_to_pt(0.5)
    before, after = low - clear, high + clear
    if before > inset:
        yield max(inset, before - length), before
    if after < paper - inset:
        yield after, min(paper - inset, after + length)


def _marks(config, left, top, count):
    page_width, page_height = config['page_size']
    cell_w = config['card_width_pt']
    cell_h = config['card_height_pt']
    gap = config['gap_pt']
    # Enclose only the occupied rows/columns, retaining the full grid's origin.
    cols = min(count, config['GRID'][0])
    rows = (count + cols - 1) // cols
    right = left + cols * cell_w + (cols - 1) * gap
    bottom = top - rows * cell_h - (rows - 1) * gap

    for y1, y2 in _mark_intervals(bottom, top, page_height):
        for x in _cuts(left, cell_w, cols, gap):
            yield x, y1, x, y2
    for x1, x2 in _mark_intervals(left, right, page_width):
        for y in _cuts(bottom, cell_h, rows, gap):
            yield x1, y, x2, y


def _crosses(config, x_offset, y_offset, free_margin):
    page_width, page_height = config['page_size']
    # Leave clear space along at least one axis on both sides of the sheet.
    # Offsets and rotation apply to cards and crosses together.
    radius = min(mm_to_pt(1.5), (free_margin - mm_to_pt(1.25)) / 2)
    if radius < mm_to_pt(0.5):
        return
    dist = min(mm_to_pt(4), free_margin - mm_to_pt(0.75) - radius)
    for cx in (dist + x_offset, page_width - dist + x_offset):
        for cy in (dist + y_offset, page_height - dist + y_offset):
            yield cx - radius, cy, cx + radius, cy
            yield cx, cy - radius, cx, cy + radius


def page_layout(config, count, front=True):
    """Geometry shared by the preview and PDF, in points before page rotation."""
    page_size = config['page_size']
    margin = config['margin_pt']
    gap = config['gap_pt']
    cols, rows = config['GRID']
    page_width, page_height = page_size
    cell_width = config['card_width_pt']
    cell_height = config['card_height_pt']
    # Normalize clockwise corrections without changing their direction.
    angle = float(config.get('page_rotation_deg', 0)) % 360 if not front else 0

    x_off = config.get('back_offset_pt', 0) if not front else 0
    y_off = config.get('vertical_back_offset_pt', 0) if not front else 0
    # Split the gap equally between adjacent backs, without shifting the centres.
    enlargement = config.get('back_oversize_pt', 0)
    if count > 1:
        enlargement = min(enlargement, gap)
    oversize = 0 if front else enlargement

    grid_w = cols * cell_width + (cols - 1) * gap
    grid_h = rows * cell_height + (rows - 1) * gap

    extra_x = max(0, page_width - 2 * margin - grid_w)
    extra_y = max(0, page_height - 2 * margin - grid_h)

    x_origin = margin + extra_x / 2
    y_top = page_height - margin - extra_y / 2

    cells = []
    for idx in range(count):
        row, col = divmod(idx, cols)
        if not front:
            col = cols - 1 - col
        x = x_origin + col * (cell_width + gap) + x_off - oversize / 2
        y = y_top - cell_height - row * (cell_height + gap) + y_off - oversize / 2
        cells.append((x, y, cell_width + oversize, cell_height + oversize))

    marks, crosses = [], []
    if front and count and config.get('guided-lines', True):
        marks = list(_marks(config, x_origin, y_top, count))
    if config.get('cross-calibrator'):
        free = max(x_origin, page_height - y_top) - enlargement / 2 if count else float('inf')
        crosses = list(_crosses(config, x_off, y_off, free))
    return dict(size=page_size, angle=angle, cells=cells, marks=marks, crosses=crosses)


def _draw_cards(c, placements, config):
    black = config.get('black-borders', False)
    if black and any(image for image, _ in placements):
        # One compound fill avoids white hairlines between touching cards.
        background = c.beginPath()
        for image, cell in placements:
            if image:
                background.rect(*cell)
        c.setFillColorRGB(0, 0, 0)
        c.drawPath(background, fill=1, stroke=0)
        border = config['border_pt']
        radius = max(0, mm_to_pt(3.2) - border)

    for image, (x, y, width, height) in placements:
        if not image:
            c.setFillColorRGB(1, 1, 1)
            c.rect(x, y, width, height, fill=1, stroke=0)
        elif black:
            c.saveState()
            window = c.beginPath()
            window.roundRect(x + border, y + border, width - 2 * border,
                             height - 2 * border, radius)
            c.clipPath(window, stroke=0, fill=0)
            # Crop the scan in place, preserving its scale and transparent corners.
            c.drawImage(str(image), x, y, width=width, height=height, mask='auto')
            c.restoreState()
        else:
            # Passing the filename lets ReportLab reuse an image across all pages.
            c.drawImage(str(image), x, y, width=width, height=height)


def _draw_single_page(canvas_obj, page, config, front):
    layout = page_layout(config, len(page), front)
    canvas_obj.saveState()
    if layout['angle']:
        width, height = layout['size']
        canvas_obj.translate(width / 2, height / 2)
        canvas_obj.rotate(layout['angle'])
        canvas_obj.translate(-width / 2, -height / 2)

    side = 'front' if front else 'back'
    placements = [(card[side], cell) for card, cell in zip(page, layout['cells'])]
    _draw_cards(canvas_obj, placements, config)
    if layout['marks']:
        canvas_obj.setStrokeGray(0.4)
        canvas_obj.setLineWidth(0.3)
        for line in layout['marks']:
            canvas_obj.line(*line)
    if layout['crosses']:
        canvas_obj.setStrokeColorRGB(0, 0, 0)
        canvas_obj.setLineWidth(0.25)
        for line in layout['crosses']:
            canvas_obj.line(*line)
    canvas_obj.restoreState()


def draw_pages(pdf_path, pages, config, front=True):
    c = canvas.Canvas(str(pdf_path), pagesize=config['page_size'])
    for page in pages:
        _draw_single_page(c, page, config, front)
        c.showPage()
    c.save()


def draw_pages_intercalated(pdf_path, pages, config):
    c = canvas.Canvas(str(pdf_path), pagesize=config['page_size'])
    for page in pages:
        _draw_single_page(c, page, config, front=True)
        c.showPage()
        _draw_single_page(c, page, config, front=False)
        c.showPage()
    c.save()


def export_deck(cards, config, output_dir=RESULTS_DIR, fronts_only=False):
    """Export an ordered, expanded deck and return the resulting PDF paths."""
    if not cards:
        raise ValueError('No hay cartas para imprimir. Cargá una lista o imágenes en resources/deck.')
    if any(not card.get('front') for card in cards):
        raise ValueError('Hay cartas sin imagen de frente.')
    pages = build_pages(cards, *config['GRID'])
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = datetime.now().strftime('deck_%Y%m%d_%H%M%S_%f')
    # Publish the files only once both sides have rendered successfully.
    with TemporaryDirectory(dir=output_dir) as temp:
        base = Path(temp)
        if fronts_only:
            files = [base / f'{stem}_fronts.pdf']
            draw_pages(files[0], pages, config)
        elif config.get('pages-intercalation', True):
            files = [base / f'{stem}.pdf']
            draw_pages_intercalated(files[0], pages, config)
        else:
            files = [base / f'{stem}_fronts.pdf', base / f'{stem}_backs.pdf']
            draw_pages(files[0], pages, config)
            draw_pages(files[1], pages, config, front=False)
        return [path.replace(output_dir / path.name) for path in files]


def main():
    try:
        config = load_config()
        for path in export_deck(parse_deck(config), config, fronts_only=config['fronts-only']):
            print(path)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise SystemExit(f'No se pudo generar el PDF. {exc}') from exc


if __name__ == '__main__':
    main()
