"""Local web app. Web exports never mix files from a previous deck into a new one."""
import argparse
import json
import re
import webbrowser
from datetime import datetime
from pathlib import Path
from threading import Timer
from uuid import UUID
from http.client import HTTPConnection, HTTPException as ClientError
from zipfile import ZipFile

from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.serving import make_server

import moxfield
import scryfall
from count_deck import DECK_DIR, deck_images
from decklist import parse_decklist
from fetch_images import CARD_LIST_FILE, image_files
from generate_calibration_page import export_calibration
from generate_pdf import RESULTS_DIR, export_deck, load_config, page_layout
from library import library
from paths import HOME, resource

app = Flask(__name__, static_folder="static")
app.config.update(MAX_CONTENT_LENGTH=512_000, TRUSTED_HOSTS=["localhost", "127.0.0.1"])
app.config["LIBRARY_DB"] = HOME / "decks.sqlite3"
app.register_blueprint(library)
app.json.ensure_ascii = False

LIMITS = {
    "MARGIN_MM": (0, 50), "GAP_MM": (0, 25),
    "horizontal-back-offset": (-30, 30), "vertical-back-offset": (-30, 30),
    "border-mm": (0, 3.5), "back-oversize": (0, 10), "page-rotation-degrees": (-360, 360),
}
FLAGS = ("black-borders", "guided-lines", "cross-calibrator", "pages-intercalation", "blank-back")
MAX_CARDS = 1000
ALTERNATIVE = resource("resources/alternative-back-images/back.jpg")


@app.before_request
def check_request():
    if request.blueprint == "library":
        request.max_content_length = 4 * 1024 * 1024
    if request.method == "POST":
        if not request.is_json or request.headers.get("Origin", request.host_url.rstrip("/")) != request.host_url.rstrip("/"):
            return jsonify(error="Solo se aceptan solicitudes JSON desde esta aplicación."), 403


@app.errorhandler(HTTPException)
def http_error(exc):
    return jsonify(error="Solicitud demasiado grande." if exc.code == 413 else "Solicitud no válida."), exc.code


@app.errorhandler(ValueError)
def bad_input(exc):
    return jsonify(error=str(exc)), 400


@app.errorhandler(scryfall.ScryfallError)
def catalog_error(exc):
    return jsonify(error=str(exc)), 502


@app.errorhandler(OSError)
def file_error(exc):
    app.logger.error("File error: %s", exc)
    return jsonify(error="No se pudo leer o guardar el archivo. Revisá los permisos y el espacio disponible."), 500


def payload():
    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError("Se esperaba un objeto JSON.")
    return data


def language(value):
    if value not in scryfall.LANGUAGES:
        raise ValueError("Idioma no válido.")
    return value


def settings(options):
    if not isinstance(options, dict) or options.get("PAGE_SIZE", "A4") not in ("A4", "LETTER"):
        raise ValueError("Revisá el formato del papel.")
    for key, value in options.items():
        if key in LIMITS:
            low, high = LIMITS[key]
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"Revisá {key}. El valor debe estar entre {low} y {high}.")
        elif key in FLAGS:
            if not isinstance(value, bool):
                raise ValueError("Opción de impresión no válida.")
        elif key != "PAGE_SIZE":
            raise ValueError("Opción de impresión desconocida.")
    return load_config(options)


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/defaults")
def defaults():
    config = load_config()
    return jsonify(app="magic-deck-printer", desktop=app.config.get("DESKTOP", False),
                   options={k: config[k] for k in (*LIMITS, *FLAGS, "PAGE_SIZE")},
                   mode="fronts" if config["fronts-only"] else ("pdf" if config["pages-intercalation"] else "separate"),
                   language=config.get("language-default", "en"),
                   has_list=CARD_LIST_FILE.is_file(), has_alternative=ALTERNATIVE.is_file(),
                   has_local=any(face != "B" for _, face, _, _ in deck_images(DECK_DIR)))


@app.get("/api/source")
def source():
    return jsonify(text=CARD_LIST_FILE.read_text(encoding="utf-8-sig"))


@app.post("/api/moxfield")
def import_moxfield():
    url = payload().get("url")
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError("Ingresá un enlace de Moxfield.")
    return jsonify(moxfield.import_deck(url))


def card_uuid(value):
    if not isinstance(value, str):
        raise ValueError("Identificador de carta no válido.")
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise ValueError("Identificador de carta no válido.") from exc


def token_identifier(item):
    if isinstance(item, dict):
        if "id" in item:
            return {"id": card_uuid(item["id"])}
        code, number = item.get("set"), item.get("collector_number")
        if (isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9]{2,6}", code)
                and isinstance(number, str) and re.fullmatch(r"[\w★.-]{1,32}", number)):
            return {"set": code.lower(), "collector_number": number}
    raise ValueError("Identificador de token no válido.")


@app.post("/api/tokens")
def tokens():
    data = payload()
    cards, extra = data.get("ids"), data.get("extra", [])
    if (not isinstance(cards, list) or not isinstance(extra, list) or not cards
            or max(len(cards), len(extra)) > MAX_CARDS):
        raise ValueError("Revisá las cartas del mazo para buscar los tokens.")
    ids = list(dict.fromkeys(card_uuid(key) for key in cards))
    return jsonify(scryfall.related_tokens(ids, language(data.get("lang", "en")),
                                           [token_identifier(item) for item in extra]))


@app.post("/api/layout")
def layout():
    data = payload()
    config = settings(data.get("options", {}))
    count = data.get("count")
    front = data.get("front", True)
    cols, rows = config["GRID"]
    if type(count) is not int or not 0 <= count <= cols * rows or type(front) is not bool:
        raise ValueError("Revisá la cantidad de cartas en la hoja.")
    return jsonify(page_layout(config, count, front))


@app.get("/api/back/<kind>")
def back_image(kind):
    if kind not in ("default", "alternative"):
        raise ValueError("Dorso no disponible.")
    path = ALTERNATIVE if kind == "alternative" else Path(load_config().get("DEFAULT_BACK") or "")
    if not path.is_file() or path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise ValueError("No hay un dorso configurado.")
    return send_from_directory(path.parent, path.name)


@app.post("/api/count")
def count_list():
    text = payload().get("text")
    if not isinstance(text, str):
        raise ValueError("Pegá una lista en formato de texto.")
    return jsonify(count=sum(row["qty"] for row in parse_decklist(text) if not row.get("error")))


@app.post("/api/cached")
def cached_images():
    ids = payload().get("ids")
    if not isinstance(ids, list) or len(ids) > 2 * MAX_CARDS:
        raise ValueError("Revisá los identificadores de las cartas.")
    images = {}
    for key in dict.fromkeys(card_uuid(i) for i in ids):
        for side in ("front", "back"):
            if scryfall.cached_face(key, side):
                images.setdefault(key, {})[side] = url_for("cached_image", card_id=key, side=side)
    return jsonify(images=images)


@app.get("/api/cached/<uuid:card_id>/<any(front,back):side>")
def cached_image(card_id, side):
    path = scryfall.cached_face(str(card_id), side)
    if not path:
        return jsonify(error="Esta imagen aún no se descargó."), 404
    return send_from_directory(path.parent, path.name, max_age=86400)


@app.post("/api/resolve")
def resolve():
    data = payload()
    text = data.get("text")
    if not isinstance(text, str):
        raise ValueError("Pegá una lista en formato de texto.")
    if re.match(r"^(?:https?://|(?:www\.)?moxfield\.com/)", text.strip(), re.I):
        raise ValueError("Usá Importar → Enlace de Moxfield para cargar el mazo.")
    rows = parse_decklist(text)
    if not rows:
        raise ValueError("No hay cartas en la lista.")
    if len(rows) > MAX_CARDS or sum(r["qty"] for r in rows) > MAX_CARDS:
        raise ValueError(f"El límite por impresión es de {MAX_CARDS} cartas.")
    for row in rows:
        if len(row["name"]) > 250 or len(row["collector"] or "") > 32:
            row["error"] = "La línea es demasiado larga. Usá una línea por carta."
    return jsonify(rows=scryfall.resolve(rows, language(data.get("lang", "en"))))


@app.get("/api/editions/<uuid:card_id>")
def editions(card_id):
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= 100:
        raise ValueError("Número de página incorrecto.")
    return jsonify(scryfall.editions(str(card_id), language(request.args.get("lang", "en")), page))


def local_cards():
    files = list(deck_images(DECK_DIR))
    backs = {pair: Path(path) for _, face, pair, path in files if face == "B"}
    for qty, face, pair, filename in files:
        if face != "B":
            front = Path(filename)
            yield qty, front, backs.get(pair)


@app.get("/api/local")
def local():
    rows = []
    for qty, front, back in local_cards():
        name = re.sub(r"^(?:\d+\s+)?(?:F\d{2,}\s+)?(?:\[MDP \d+\] )?", "", front.stem)
        card = dict(id="local:" + front.name, name=name, set_name="Imagen local",
                    image=url_for("local_image", name=front.name),
                    back=url_for("local_image", name=back.name) if back else None)
        rows.append(dict(qty=qty, name=name, line=len(rows) + 1, card=card))
    return jsonify(rows=rows)


@app.get("/api/local/<name>")
def local_image(name):
    if not any(Path(path).name == name for *_, path in deck_images(DECK_DIR)):
        raise ValueError("Imagen no disponible.")
    return send_from_directory(DECK_DIR, name)


def files_response(paths):
    return {"files": [dict(name=p.name, url=url_for("result", name=p.name)) for p in paths]}


def result_path(name):
    if not isinstance(name, str):
        raise ValueError("Archivo de salida no válido.")
    if not re.fullmatch(r"(deck|calibration|images)_\d{8}_\d{6}_\d{6}(_fronts|_backs)?\.(pdf|zip)", name):
        raise ValueError("Archivo de salida no válido.")
    return RESULTS_DIR / name


@app.get("/results/<name>")
def result(name):
    path = result_path(name)
    return send_from_directory(path.parent, path.name, as_attachment=name.endswith(".zip"))


@app.post("/api/calibration")
def calibration():
    path = export_calibration(settings(payload().get("options", {})), RESULTS_DIR)
    return jsonify(files_response([path]))


def selection(items):
    if not isinstance(items, list) or not items:
        raise ValueError("Cargá el mazo antes de imprimir.")
    total = 0
    cards = []
    for item in items:
        if not isinstance(item, dict) or type(item.get("qty")) is not int or item["qty"] < 1:
            raise ValueError("Revisá las cantidades.")
        total += item["qty"]
        if total > MAX_CARDS:
            raise ValueError(f"Máximo de {MAX_CARDS} cartas por impresión.")
        key = item.get("id")
        if not isinstance(key, str):
            raise ValueError("Falta elegir una edición.")
        if not key.startswith("local:"):
            key = card_uuid(key)
        cards.append((key, item["qty"]))
    return cards


def package_images(items, paths):
    rows = []
    for key, qty in items:
        data = scryfall.get_print(key)
        rows.append({"qty": qty, "card": {**data, "collector": data["collector_number"]}})
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime("images_%Y%m%d_%H%M%S_%f.zip")
    path = RESULTS_DIR / name
    with ZipFile(path, "x") as archive:
        for filename, image in image_files(rows, paths):
            archive.write(image, filename)
    return path


def export_steps(items, config, mode):
    front_only = mode == "fronts"
    local = {"local:" + f.name: (f, b) for _, f, b in local_cards()} if items[0][0].startswith("local:") else {}
    if any(key.startswith("local:") for key, _ in items):
        if mode == "images" or not all(key in local for key, _ in items):
            raise ValueError("Las imágenes locales cambiaron. Volvé a cargar la carpeta.")
        paths = local
    else:
        paths = {}
        ids = set(key for key, _ in items)
        for key, pair in scryfall.downloads(ids, front_only):
            paths[key] = pair
            yield {"done": len(paths), "total": len(ids)}

    if mode == "images":
        files = [package_images(items, paths)]
    else:
        cards = []
        for key, qty in items:
            front, back = paths[key]
            if not back and not config["blank-back"] and not front_only:
                back = config.get("DEFAULT_BACK")
                if not back or not Path(back).is_file():
                    raise ValueError("Falta el dorso configurado. Elegí un dorso blanco u otro disponible.")
            cards.extend([{"front": str(front), "back": str(back) if back else None}] * qty)
        files = export_deck(cards, config, RESULTS_DIR, fronts_only=front_only)
    yield files_response(files)


@app.post("/api/export")
def export():
    data = payload()
    items = selection(data.get("items"))
    config = settings(data.get("options", {}))
    if data.get("alternative"):
        config["DEFAULT_BACK"] = str(ALTERNATIVE)
    mode = data.get("mode", "fronts" if config["fronts-only"] else "pdf")
    if mode not in ("pdf", "images", "fronts"):
        raise ValueError("Salida no válida.")

    def stream():
        try:
            for step in export_steps(items, config, mode):
                yield json.dumps(step) + "\n"
        except (scryfall.ScryfallError, ValueError) as exc:
            yield json.dumps({"error": str(exc)}) + "\n"
        except Exception:
            app.logger.exception("Export failed")
            yield json.dumps({"error": "No se pudo guardar el archivo. Revisá las imágenes y la carpeta results."}) + "\n"

    return Response(stream_with_context(stream()), mimetype="application/x-ndjson")


def already_running(port):
    """A second double-click should reopen this app instead of starting a second server."""
    connection = HTTPConnection("127.0.0.1", port, timeout=0.6)
    try:
        connection.request("GET", "/api/defaults")
        data = json.loads(connection.getresponse().read(4096))
        return isinstance(data, dict) and data.get("app") == "magic-deck-printer"
    except (OSError, ClientError, ValueError):
        return False
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Magic Deck Printer")
    parser.add_argument("--port", type=int, default=5177)
    parser.add_argument("--open", action="store_true", help="Abrir en el navegador")
    args = parser.parse_args()
    if args.open and already_running(args.port):
        webbrowser.open(f"http://127.0.0.1:{args.port}")
        raise SystemExit(0)
    server = make_server("127.0.0.1", args.port, app, threaded=True)
    address = f"http://127.0.0.1:{server.server_port}"
    print(f"Magic Deck Printer en {address}   |   Ctrl+C para salir", flush=True)
    if args.open:
        Timer(0.3, webbrowser.open, args=[address]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
