"""Scryfall lookups shared by the local server and command-line downloader."""
import json
import logging
import re
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from urllib.parse import quote, urlsplit
from uuid import UUID

import requests
from PIL import Image

from paths import ROOT

API = "https://api.scryfall.com/cards/"
CACHE = ROOT / "resources" / "cache"
HEADERS = {"User-Agent": "MagicDeckPrinter/2.0 (local desktop app)",
           "Accept": "application/json;q=0.9,*/*;q=0.8"}
LANGUAGES = ("en", "es", "fr", "de", "it", "pt", "ja", "ko", "ru", "zhs", "zht")
_session = requests.Session()
_api_lock = Lock()
_next_call = _next_search = 0
_prints = OrderedDict()
_prints_lock = Lock()


class ScryfallError(RuntimeError):
    pass


def _request(endpoint, *, params=None, identifiers=None):
    """Serialize metadata calls. Search, named and collection share a slower budget."""
    global _next_call, _next_search
    slow = endpoint in ("search", "named", "collection")
    with _api_lock:
        due = max(_next_call, _next_search if slow else 0)
        if due - time.monotonic() > 2:
            raise ScryfallError("Scryfall limitó las consultas. Esperá un minuto y reintentá.")
        time.sleep(max(0, due - time.monotonic()))
        _next_call = time.monotonic() + 0.12
        if slow:
            _next_search = time.monotonic() + 0.55
        try:
            kwargs = dict(headers=HEADERS, timeout=(5, 25))
            if identifiers is not None:
                response = _session.post(API + endpoint, json={"identifiers": identifiers}, **kwargs)
            else:
                response = _session.get(API + endpoint, params=params, **kwargs)
            if response.status_code == 404:
                return None
            if response.status_code == 429:
                _next_call = time.monotonic() + 60
                raise ScryfallError("Scryfall limitó las consultas. Esperá un minuto y reintentá.")
            if not response.ok:
                raise ScryfallError(f"Scryfall devolvió un error HTTP {response.status_code}.")
            return response.json()
        except requests.RequestException as exc:
            raise ScryfallError("No se pudo consultar Scryfall. Revisá la conexión e intentá de nuevo.") from exc


@lru_cache(maxsize=1024)
def _get(endpoint, **params):
    return _request(endpoint, params=params)


def _faces(data):
    if data.get("image_uris"):
        return [data["image_uris"]]
    return [face.get("image_uris", {}) for face in data.get("card_faces", [])[:2]]


def _printable(data):
    faces = _faces(data)
    return bool(faces) and all(f.get("large") or f.get("png") for f in faces)


def _image_url(url):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.netloc in {"cards.scryfall.io", "c1.scryfall.com"}


def cached_face(card_id, side):
    """Find a previously downloaded face without making any network request."""
    if side not in ("front", "back"):
        return None
    try:
        key = str(UUID(str(card_id)))
    except ValueError:
        return None
    for suffix in (".png", ".jpg"):
        path = CACHE / f"{key}-{side}{suffix}"
        if not path.is_symlink() and path.is_file():
            return path
    return None


def _cacheable(data):
    """Validate persisted API records before using any of their identifiers or URLs."""
    try:
        if str(UUID(data["id"])) != data["id"] or not _printable(data):
            return False
        required = ("name", "set", "set_name", "lang", "collector_number")
        if not all(isinstance(data[k], str) for k in required):
            return False
        if not isinstance(data.get("released_at", ""), str):
            return False
        if data.get("oracle_id") and str(UUID(data["oracle_id"])) != data["oracle_id"]:
            return False
        for part in data.get("all_parts") or []:
            if part.get("component") == "token" and str(UUID(part["id"])) != part["id"]:
                return False
        return all(_image_url(face[k]) for face in _faces(data)
                   for k in ("normal", "large", "png") if face.get(k))
    except (KeyError, ValueError, TypeError, AttributeError):
        return False


def _read_print(key):
    try:
        path = CACHE / f"{UUID(key)}.json"
        if path.is_symlink() or not path.is_file():
            return None
        data = json.loads(path.read_bytes())
        if _cacheable(data) and data["id"] == key:
            return data
    except (OSError, ValueError, RecursionError):
        pass  # An unreadable or damaged cache entry can be fetched again.
    return None


def _save_print(data):
    if not _cacheable(data):
        return
    path = CACHE / f"{data['id']}.json"
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        if path.is_symlink() or (path.is_file() and path.read_bytes() == raw):
            return
        temp = None
        try:
            with NamedTemporaryFile(dir=CACHE, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(raw)
            temp.replace(path)
        finally:
            if temp:
                temp.unlink(missing_ok=True)
    except OSError as exc:
        logging.getLogger(__name__).warning("No se pudo guardar la edición en caché: %s", exc)


def _type_label(data):
    kind = data.get("printed_type_line") or data.get("type_line") or ""
    if data.get("power") is not None and data.get("toughness") is not None:
        return f"{kind} {data['power']}/{data['toughness']}".strip()
    return kind


def _record(data, *, persist=False):
    if not _printable(data):
        return None
    faces = _faces(data)
    previews = [f.get("normal") or f.get("large") or f["png"] for f in faces]
    card = dict(id=data["id"], name=data["name"], printed=data.get("printed_name"),
                oracle_id=data.get("oracle_id"), type=_type_label(data),
                set=data["set"], set_name=data["set_name"], collector=data["collector_number"],
                lang=data["lang"], image=previews[0], back=previews[1] if len(faces) > 1 else None,
                year=data.get("released_at", "")[:4], quality=data.get("image_status"))
    with _prints_lock:
        _prints[card["id"]] = data
        _prints.move_to_end(card["id"])
        if len(_prints) > 4096:
            _prints.popitem(last=False)
    if persist:
        _save_print(data)
    return card


def get_print(card_id):
    # Only server-resolved UUIDs determine the download URL, never a client URL or path.
    key = str(UUID(str(card_id)))
    with _prints_lock:
        data = _prints.get(key)
    if not data:
        cached = _read_print(key)
        if cached:
            _record(cached)
            return cached
        data = _get(key)
    if not data or data.get("id") != key or not _record(data, persist=True):
        raise ScryfallError("La edición elegida ya no tiene imagen disponible.")
    return data


def _names(data):
    for face in [data, *data.get("card_faces", [])]:
        for field in ("name", "printed_name", "flavor_name"):
            if face.get(field):
                yield face[field].casefold()


def _matches(name, card):
    parts = re.split(r"\s+//?\s+", name.casefold())
    return any(part in set(_names(card)) for part in parts)


def _identifier(row):
    result = {}
    if row["set"]:
        result["set"] = row["set"].lower()
    if row["collector"]:
        result["collector_number"] = row["collector"]
    else:
        result["name"] = row["name"]
    return result


def _batch(rows):
    # Scryfall omits missing results, so a positional zip could assign the wrong art.
    identifiers = []
    for row in rows:
        item = _identifier(row)
        if item not in identifiers:
            identifiers.append(item)
    return _collection(identifiers)


def _collection(identifiers):
    results = []
    for start in range(0, len(identifiers), 75):
        data = _request("collection", identifiers=identifiers[start:start + 75])
        if data:
            results.extend(data["data"])
    return results


def _lookup(row, results):
    code = (row["set"] or "").lower()
    number = row["collector"]
    name = row["name"]
    for card in results:
        if code and card["set"] != code:
            continue
        if number and number.casefold() == card["collector_number"].casefold():
            return card
        if not number and _matches(name, card):
            return card
    if number:
        return _get(f"{code}/{quote(number, safe='')}")
    primary = re.split(r"\s+//?\s+", name)[0]
    options = {"set": code} if code else {}
    return _get("named", exact=primary, **options) or _get("named", fuzzy=primary, **options)


def _search(data, lang, page=1):
    oracle = data.get("oracle_id")
    if oracle:
        query = "oracleid:" + oracle
    else:
        query = '!"' + data["name"].replace('"', '') + '"'
    return _get("search", q=f"{query} lang:{lang}", unique="prints", order="released",
                dir="desc", include_extras="true", page=page)


def editions(card_id, lang, page):
    result = _search(get_print(card_id), lang, page) or {}
    cards = [_record(item) for item in result.get("data", [])]
    return {"cards": [c for c in cards if c], "more": result.get("has_more", False),
            "total": result.get("total_cards", 0)}


def _resolve_row(row, results, lang):
    card = _lookup(row, results)
    if not card:
        return {"error": "No se encontró esa carta o edición. Revisá el nombre, el set y el número."}
    notices = []
    if card["lang"] != lang:
        if row["set"]:
            number = quote(card["collector_number"], safe="")
            localized = _get(f"{card['set']}/{number}/{lang}")
        else:
            choices = _search(card, lang) or {}
            localized = next((c for c in choices.get("data", []) if _printable(c)), None)
        if localized and _printable(localized):
            card = localized
        if card["lang"] != lang:
            notices.append(f"No está en {lang.upper()}. Se usó {card['lang'].upper()}.")
    if not _matches(row["name"], card):
        notices.append(f'La búsqueda de “{row["name"]}” devolvió “{card["name"]}”.')
    if card.get("image_status") == "placeholder":
        notices.append("Scryfall todavía no tiene la imagen definitiva.")
    result = _record(card, persist=True)
    if not result:
        return {"error": "No hay imagen para esa edición. Probá con otra."}
    return {"card": result, "warning": " ".join(notices)}


def resolve(rows, lang="en"):
    """Keep line numbers, quantities, errors and multiple prints of the same card."""
    results = _batch([r for r in rows if not r.get("error")])
    output = []
    for row in rows:
        if not row.get("error"):
            row = {**row, **_resolve_row(row, results, lang)}
        output.append(row)
    return output


def _related_prints(keys):
    """Resolve UUIDs and (set, number) pairs, including uncached deck cards."""
    with _prints_lock:
        found = {k: _prints[k] for k in keys if k in _prints}
    for key in keys:
        if isinstance(key, str) and key not in found:
            card = _read_print(key)
            if card:
                found[key] = card
                _record(card)
    with _prints_lock:
        if any(isinstance(k, tuple) for k in keys):
            for card in _prints.values():
                key = (card["set"], card["collector_number"])
                if key in keys and card["lang"] == "en":
                    found[key] = card
    identifiers = [{"id": k} if isinstance(k, str) else {"set": k[0], "collector_number": k[1]}
                   for k in keys if k not in found]
    for card in _collection(identifiers):
        found[card["id"]] = card
        found[(card["set"], card["collector_number"])] = card
        _record(card, persist=True)
    return found


def _token_key(item):
    if not isinstance(item, dict):
        raise ValueError("Identificador de ficha no válido.")
    if item.get("id"):
        return str(UUID(str(item["id"])))
    code, number = item.get("set"), item.get("collector_number")
    if (not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9]{2,6}", code)
            or type(number) not in (int, str) or not 1 <= len(str(number).strip()) <= 32):
        raise ValueError("Revisá la edición y el número de la ficha.")
    return code.lower(), str(number).strip()


def _token_print(cards, lang):
    """Prefer explicit deck prints, then a localized version of the same token."""
    printable = [card for card in cards if _printable(card)]
    for card in printable:
        if card["lang"] == lang:
            return card
    first = cards[0]
    if first.get("oracle_id"):
        versions = _search(first, lang) or {}
        for card in versions.get("data", []):
            if card.get("oracle_id") == first["oracle_id"] and _printable(card):
                return card
    elif first["lang"] != lang:
        # A name search alone could return an unrelated token of the same name.
        number = quote(first["collector_number"], safe="")
        localized = _get(f"{first['set']}/{number}/{lang}")
        if localized and _printable(localized):
            return localized
    return printable[0] if printable else None


def related_tokens(card_ids, lang="en", extra=None):
    """Merge a deck's explicit tokens with Scryfall's direct token relationships.

    A token can have many printings and sources. Different tokens can share a
    name, so only merge identical print IDs or confirmed Oracle matches.
    """
    wanted, labels, missing = {}, {}, []
    for item in extra or []:
        key = _token_key(item)
        wanted[key] = []
        labels[key] = str(item.get("name") or (key if isinstance(key, str) else " ".join(key)))

    sources = dict.fromkeys(str(UUID(str(key))) for key in card_ids)
    deck = _related_prints(sources)
    for key in sources:
        source = deck.get(key)
        if not source:
            missing.append(key)
            continue
        for part in source.get("all_parts") or []:
            if part.get("component") != "token" or part.get("id") == key:
                continue
            if not part.get("id"):
                missing.append(part.get("name") or source["name"])
                continue
            token_id = part["id"]
            labels[token_id] = part.get("name") or token_id
            wanted.setdefault(token_id, []).append(source["name"])

    prints = _related_prints(wanted)
    groups = {}
    for key, names in wanted.items():
        card = prints.get(key)
        if not card:
            missing.append(labels[key])
            continue
        identity = card.get("oracle_id") or card["id"]
        choices, creators = groups.setdefault(identity, ([], []))
        choices.append(card)
        creators.extend(names)

    tokens = []
    for choices, creators in groups.values():
        card = _token_print(choices, lang)
        if card:
            tokens.append(dict(_record(card, persist=True), sources=list(dict.fromkeys(creators))))
        else:
            missing.append(choices[0]["name"])
    return {"tokens": tokens, "missing": list(dict.fromkeys(missing))}


def _download(card_id, side, urls):
    url = urls.get("png") or urls["large"]
    if not _image_url(url):
        raise ScryfallError("Scryfall devolvió una dirección de imagen no reconocida.")
    if side not in ("front", "back"):
        raise ScryfallError("Cara de carta no válida.")
    try:
        card_id = str(UUID(str(card_id)))
    except ValueError as exc:
        raise ScryfallError("Identificador de carta no válido.") from exc
    existing = cached_face(card_id, side)
    if existing:
        return existing
    CACHE.mkdir(parents=True, exist_ok=True)
    suffix = ".png" if urls.get("png") else ".jpg"
    path = CACHE / f"{card_id}-{side}{suffix}"
    temp = None
    try:
        response = requests.get(url, headers=HEADERS, timeout=(5, 35))
        response.raise_for_status()
        with NamedTemporaryFile(dir=CACHE, delete=False) as file:
            temp = Path(file.name)
            file.write(response.content)
        with Image.open(temp) as image:
            image.verify()
        temp.replace(path)
        return path
    except (requests.RequestException, OSError, SyntaxError) as exc:
        raise ScryfallError("No se pudo descargar o leer la imagen. Intentá nuevamente.") from exc
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def download_card(card_id, fronts_only=False):
    data = get_print(card_id)
    faces = _faces(data)
    try:
        front = _download(data["id"], "front", faces[0])
        back = _download(data["id"], "back", faces[1]) if len(faces) > 1 and not fronts_only else None
        return front, back
    except ScryfallError as exc:
        raise ScryfallError(f"{data['name']} ({data['set'].upper()}): {exc}") from exc


def downloads(ids, fronts_only=False):
    """Yield completed files for progress reporting, downloading each print only once."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        work = {pool.submit(download_card, key, fronts_only): key for key in dict.fromkeys(ids)}
        try:
            for task in as_completed(work):
                yield work[task], task.result()
        finally:
            for task in work:
                task.cancel()
