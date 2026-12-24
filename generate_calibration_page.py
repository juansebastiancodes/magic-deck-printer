"""Create a two-page calibration sheet using the same alignment as deck printing."""
from datetime import datetime
from pathlib import Path

from generate_pdf import RESULTS_DIR, draw_pages_intercalated, load_config


def draw_calibration(pdf_path, config):
    settings = {**config, 'guided-lines': False, 'cross-calibrator': True}
    draw_pages_intercalated(pdf_path, [[]], settings)


def export_calibration(config, output_dir=RESULTS_DIR):
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    path = folder / f'calibration_{timestamp}.pdf'
    draw_calibration(path, config)
    return path


if __name__ == '__main__':
    print(export_calibration(load_config()))
