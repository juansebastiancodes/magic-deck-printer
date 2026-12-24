"""Import public Moxfield decks as independently selectable text lists."""
import json
import re
from uuid import UUID

import requests


DECK_LINK = re.compile(
    r"(?:https?://)?(?:www\.)?moxfield\.com/decks/([a-z0-9_-]{1,64})/?(?:[?#]\S*)?",
    re.IGNORECASE | re.ASCII,
)
MAX_BYTES = 16 * 1024 * 1024
FALLBACK = "También podés exportar la lista de Moxfield en texto y pegarla acá."
BOARD_LABELS = {
    "mainboard": "Mazo principal",
    "commanders": "Comandantes",
    "companions": "Compañeros",
    "signatureSpells": "Hechizos distintivos",
    "sideboard": "Banquillo",
    "maybeboard": "En consideración",
    "attractions": "Atracciones",
    "stickers": "Pegatinas",
    "contraptions": "Artilugios",
    "planes": "Planos",
    "schemes": "Planes",
}
DEFAULT_BOARDS = {"mainboard", "commanders", "companions", "signatureSpells"}


def _fetch(deck_id):
    endpoint = f"https://api2.moxfield.com/v3/decks/all/{deck_id}"
    headers = {
        "User-Agent": "MagicDeckPrinter/2.1 (local app for reading decklists)",
        "Accept": "application/json",
    }
    try:
        with requests.Session() as session:
            session.trust_env = False  # No implicit credentials from .netrc.
            with session.get(endpoint, headers=headers, allow_redirects=False,
                             timeout=(5, 20), stream=True) as result:
                if result.status_code != 200:
                    raise ValueError(
                        f"Moxfield no permitió abrir el mazo (HTTP {result.status_code}). "
                        f"Verificá el enlace y que el mazo sea público. {FALLBACK}"
                    )
                body = bytearray()
                for chunk in result.iter_content(65536):
                    if len(body) + len(chunk) > MAX_BYTES:
                        raise ValueError(f"La respuesta de Moxfield es demasiado grande. {FALLBACK}")
                    body.extend(chunk)
    except requests.RequestException as exc:
        raise ValueError(f"No se pudo conectar con Moxfield. {FALLBACK}") from exc
    try:
        return json.loads(body)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Moxfield no devolvió los datos del mazo. {FALLBACK}") from exc


def _printing(card):
    code = card.get("set")
    number = card.get("cn", card.get("collector_number"))
    if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9]{2,6}", code):
        if type(number) in (str, int) and re.fullmatch(r"[^\s\[\]()]{1,32}", str(number)):
            return {"set": code.lower(), "collector_number": str(number)}
    return None


def _token_id(card):
    # Moxfield also lists cards related to the deck that aren't printable tokens.
    if not (card.get("isToken") is True
            or card.get("layout") in ("token", "double_faced_token", "emblem")
            or re.search(r"\b(token|emblem)\b", card.get("type_line") or "", re.I)):
        return None
    try:
        return {"id": str(UUID(str(card.get("scryfall_id"))))}
    except ValueError:
        printing = _printing(card)
        if printing and re.fullmatch(r"[\w★.-]{1,32}", printing["collector_number"]):
            return printing
        return None


def _tokens(deck, owners):
    """Resolve custom prints first, then associate each token with its source boards."""
    tokens = {}

    def add(card, key=None):
        identifier = _token_id(card)
        if identifier:
            token = key or card.get("uniqueCardId") or tuple(identifier.items())
            tokens[token] = identifier

    for card in deck.get("tokens") or []:
        add(card)
    token_board = deck["boards"].get("tokens") or {}
    for entry in (token_board.get("cards") or {}).values():
        add(entry["card"])
    for key, card in (deck.get("tokenMappings") or {}).items():
        if card:
            add(card, key)

    relations = deck.get("tokensToCards") or {}
    # Different Moxfield IDs can point to the same print. Merge their owners
    # before deciding whether a token is global or belongs only to a sideboard.
    by_print = {}
    for key, identifier in tokens.items():
        zones = by_print.setdefault(tuple(identifier.items()), set())
        for source in relations.get(key) or []:
            zones.update(owners.get(source, ()))
    return [(dict(identifier), zones) for identifier, zones in by_print.items()]


def _format_deck(deck):
    boards, owners = [], {}
    for key, board in deck["boards"].items():
        if key == "tokens" or not board or not board.get("cards"):
            continue
        lines, count = [], 0
        for entry in board["cards"].values():
            card, qty = entry["card"], entry["quantity"]
            name = " ".join(card["name"].split())
            if not name or type(qty) is not int or not 1 <= qty <= 999_999_999:
                raise ValueError(f"Hay un nombre o una cantidad inválida en el mazo. {FALLBACK}")
            line = f"{qty} {name}"
            printing = _printing(card)
            if printing:
                line += f" ({printing['set'].upper()}) {printing['collector_number']}"
            lines.append(line)
            count += qty
            if card.get("uniqueCardId"):
                owners.setdefault(card["uniqueCardId"], set()).add(key)
        boards.append(dict(key=key, label=BOARD_LABELS.get(key, f"Otras cartas ({key})"),
                           text="\n".join(lines), count=count, default=key in DEFAULT_BOARDS,
                           tokens=[]))

    if not boards:
        raise ValueError(f"El mazo no tiene cartas para importar. {FALLBACK}")
    global_tokens = []
    for identifier, zones in _tokens(deck, owners):
        if not zones:
            global_tokens.append(identifier)
        for board in boards:
            if board["key"] in zones:
                board["tokens"].append(identifier)
    return {"name": (deck.get("name") or "").strip() or "Mazo de Moxfield",
            "boards": boards, "tokens": global_tokens}


def import_deck(url: str) -> dict:
    """Only the public ID from a deck URL is forwarded to the fixed API host."""
    link = DECK_LINK.fullmatch(url.strip()) if isinstance(url, str) else None
    if not link:
        raise ValueError("Pegá un enlace de mazo como https://moxfield.com/decks/ID.")
    data = _fetch(link.group(1))
    try:
        return _format_deck(data)
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError(f"No se reconoce el formato del mazo de Moxfield. {FALLBACK}") from exc
