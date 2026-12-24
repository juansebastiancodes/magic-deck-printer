"""Run the same local app in a dedicated Microsoft Edge WebView2 window."""
import logging
import os
import sys
from threading import Thread

from flask import jsonify
from werkzeug.serving import make_server

from app import app, payload, result_path
from generate_pdf import RESULTS_DIR
from paths import HOME


def open_output():
    data = payload()
    path = RESULTS_DIR if data.get("folder") is True else result_path(data.get("name"))
    if path.is_symlink() or not path.exists() or (path != RESULTS_DIR and not path.is_file()):
        raise ValueError("Ya no se encuentra este archivo. Volvé a generarlo.")
    os.startfile(str(path))
    return jsonify(ok=True)


def main():
    import webview

    HOME.mkdir(parents=True, exist_ok=True)
    if sys.stderr is None:
        # PyInstaller's windowed bootloader has no console.
        logging.getLogger("werkzeug").disabled = True

    app.config["DESKTOP"] = True
    app.add_url_rule("/api/open-output", view_func=open_output, methods=["POST"])
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window(
            "Magic Deck Printer", f"http://127.0.0.1:{server.server_port}/",
            width=1280, height=840, min_size=(850, 600),
        )
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(HOME / "WebView2"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
