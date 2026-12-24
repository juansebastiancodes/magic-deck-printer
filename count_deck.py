#!/usr/bin/env python3
"""Count the printable cards in a local image deck."""
import re
from pathlib import Path

from paths import ROOT

DECK_DIR = ROOT / 'resources' / 'deck'
CARD_PATTERN = re.compile(
    r'^(?:(\d+)\s+)?(?:([FB])(\d{2,})\s+)?(.+)\.(?:jpe?g|png)$',
    re.IGNORECASE,
)


def deck_images(path=DECK_DIR):
    """Yield quantity, face, pair ID and path, using the CLI naming convention."""
    folder = Path(path)
    if not folder.is_dir():
        return
    for image in sorted(folder.iterdir()):
        match = CARD_PATTERN.fullmatch(image.name)
        if not match or image.name.startswith('.') or not image.is_file():
            continue
        qty, face, pair_id, _ = match.groups()
        yield int(qty or 1), (face or '').upper(), pair_id, str(image)


def count_deck(path=DECK_DIR):
    return sum(qty for qty, face, _, _ in deck_images(path) if face != 'B')


if __name__ == '__main__':
    print(count_deck())
