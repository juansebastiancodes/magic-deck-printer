#!/usr/bin/env python3
"""Download the CLI deck, sharing parsing and Scryfall resolution with the UI."""
import hashlib
import json
import re
import shutil
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

import scryfall
from count_deck import DECK_DIR, deck_images
from decklist import parse_decklist
from generate_pdf import load_config

from paths import ROOT

CARD_LIST_FILE = ROOT / "card-list.txt"
MANIFEST = ".magic-deck-printer.json"


def parse_card_list(path=CARD_LIST_FILE):
    """Keep the original tuple API for scripts that import this module."""
    path = Path(path)
    if not path.exists():
        return []
    rows = parse_decklist(path.read_text(encoding="utf-8-sig"))
    return [(r["qty"], r["name"], r["set"], r["collector"]) for r in rows if not r.get("error")]


def sanitize_filename(name: str) -> str:
    name = " ".join(name.split())
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    return clean.strip(". ")


def image_files(rows, paths, reserved_pairs=()):
    """Yield unique names and source paths for either a ZIP or the image deck."""
    pairs = (f"{i:02d}" for i in count(1) if f"{i:02d}" not in reserved_pairs)
    for index, row in enumerate(rows, 1):
        card = row["card"]
        front, back = paths[card["id"]]
        label = card.get("printed") or card["name"]
        face, _, other_face = label.partition(" // ")
        edition = sanitize_filename(f"({card['set'].upper()}) {card['collector']} {card['lang']}")
        marker = f"[MDP {index:03d}]"
        # A pair describes the whole row. The quantity goes on the front only.
        prefix = f"{int(row['qty'])} "
        if back:
            pair = next(pairs)
            prefix += f"F{pair} "
        else:
            face = label
        yield f"{prefix}{marker} {sanitize_filename(face)[:100]} {edition}{front.suffix}", front
        if back:
            label = sanitize_filename(other_face or face)[:100]
            yield f"B{pair} {marker} {label} {edition}{back.suffix}", back


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _save_deck(rows, paths, folder):
    """Only replace files written by a previous run and unchanged since."""
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / MANIFEST
    if manifest.is_symlink():
        raise ValueError(f"No se puede actualizar el enlace {manifest}.")
    previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    if not isinstance(previous, dict):
        raise ValueError(f"Formato de manifiesto desconocido en {manifest}.")
    known, reserved = {}, set()
    # Enumerate real files instead of accepting paths from the manifest.
    for _, _, pair, filename in deck_images(folder):
        path = Path(filename)
        if (path.name in previous and "[MDP " in path.name and not path.is_symlink()
                and previous[path.name] == _digest(path)):
            known[path] = pair
        elif pair:
            reserved.add(pair)
    # An edited face turns the entire pair into a manually maintained card.
    managed = {path for path, pair in known.items() if pair not in reserved}

    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)
        current = {}
        for name, source in image_files(rows, paths, reserved):
            dest = folder / name
            if (dest.exists() or dest.is_symlink()) and dest not in managed:
                raise ValueError(f"No se sobrescribió el archivo local {name}. Renombralo y volvé a intentar.")
            shutil.copyfile(source, stage / name)
            current[name] = _digest(stage / name)

        (stage / MANIFEST).write_text(json.dumps(current, indent=2), encoding="utf-8")
        for name in current:
            (stage / name).replace(folder / name)
            managed.discard(folder / name)
        for stale in managed:
            stale.unlink()
        (stage / MANIFEST).replace(manifest)


def fetch_images():
    rows = parse_decklist(Path(CARD_LIST_FILE).read_text(encoding="utf-8-sig"))
    if not rows:
        raise ValueError("No hay cartas en card-list.txt.")
    rows = scryfall.resolve(rows, load_config().get("language-default", "en"))
    errors = []
    for row in rows:
        label = f"Línea {row['line']} ({row['name']})"
        if row.get("error"):
            errors.append(f"{label}: {row['error']}")
        elif row.get("warning"):
            print(f"{label}: {row['warning']}")
    if errors:
        raise ValueError("\n".join(errors))

    ids = [row["card"]["id"] for row in rows]
    paths = dict(scryfall.downloads(ids))
    _save_deck(rows, paths, Path(DECK_DIR))
    print(f"{sum(r['qty'] for r in rows)} cartas descargadas en {DECK_DIR}")


if __name__ == "__main__":
    try:
        fetch_images()
    except (OSError, ValueError, scryfall.ScryfallError, yaml.YAMLError) as exc:
        raise SystemExit(f"No se pudo descargar el mazo. {exc}") from exc
