"""Ponto de entrada: python -m sigagenda [--lan] [--port N] [--no-browser]."""
from __future__ import annotations
import argparse
import secrets
import socket
import threading
import time
import webbrowser
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from .config import Settings
from .logging_setup import setup as setup_logging
from .storage.db import Database
from .web.app import App
from .web.factories import make_factories


class _Quiet(WSGIRequestHandler):
    def log_message(self, *a):  # sem IP/URL no console
        pass


class _Threaded(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="sigagenda", description="SIG Agenda UFLA (100%% local)")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--lan", action="store_true", help="libera acesso pelo celular na mesma rede por 15 min")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    st = Settings()
    st.ensure_dirs()
    setup_logging(st.data_dir, st.log_level).info("iniciando")
    db = Database(st.db_path).open()
    token = secrets.token_urlsafe(16) if a.lan else None
    expires = time.time() + 15 * 60 if a.lan else None
    app = App(db, st, token, expires, make_factories(st))
    host = "0.0.0.0" if a.lan else "127.0.0.1"  # noqa: S104 - somente com --lan e token
    srv = make_server(host, a.port if a.port is not None else st.port, app, server_class=_Threaded, handler_class=_Quiet)
    port = srv.server_port
    url = f"http://127.0.0.1:{port}/"
    print(f"SIG Agenda UFLA rodando em {url}  (Ctrl+C para sair)")
    if a.lan:
        lan_url = f"http://{lan_ip()}:{port}/?t={token}"
        print(f"Acesso pelo celular (15 min, mesma rede Wi-Fi): {lan_url}")
        try:
            import qrcode
            q = qrcode.QRCode(border=1)
            q.add_data(lan_url)
            q.print_ascii(invert=True)
        except ImportError:
            print("(instale 'qrcode' para exibir o QR code: pip install qrcode)")
        threading.Timer(15 * 60, srv.shutdown).start()
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        db.close()


if __name__ == "__main__":
    main()
