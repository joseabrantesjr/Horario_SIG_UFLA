import io
from pathlib import Path

import pytest

from sigagenda.storage.db import Database

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def db():
    d = Database(":memory:").open()
    yield d
    d.close()


@pytest.fixture
def html_ok():
    return (FIX / "horario_com_cabecalho.html").read_text(encoding="utf-8")


def call(app, method, path, form=None, files=None, cookie="", host="127.0.0.1:8000", remote="127.0.0.1", ctype=None, body=None):
    from urllib.parse import urlencode
    qs = ""
    if "?" in path:
        path, qs = path.split("?", 1)
    if files:
        b = "XXBOUNDARY"
        parts = []
        for k, v in (form or {}).items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (fn, data) in files.items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\nContent-Type: text/html\r\n\r\n'.encode() + data + b"\r\n")
        parts.append(f"--{b}--\r\n".encode())
        body, ctype = b"".join(parts), f"multipart/form-data; boundary={b}"
    elif form is not None:
        body, ctype = urlencode(form).encode(), "application/x-www-form-urlencoded"
    body = body or b""
    env = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": qs, "HTTP_HOST": host, "REMOTE_ADDR": remote,
           "CONTENT_LENGTH": str(len(body)), "CONTENT_TYPE": ctype or "", "wsgi.input": io.BytesIO(body), "HTTP_COOKIE": cookie}
    out = {}

    def sr(status, headers):
        out["status"], out["headers"] = status, headers

    data = b"".join(app(env, sr))
    return int(out["status"].split()[0]), dict((k, v) for k, v in out["headers"] if k != "Set-Cookie"), data, [v for k, v in out["headers"] if k == "Set-Cookie"]


class Client:
    def __init__(self, app, **kw):
        self.app, self.kw, self.cookie, self.csrf = app, kw, "", ""
        s, h, b, sc = call(app, "GET", "/", **kw)
        for c in sc:
            k, v = c.split(";")[0].split("=", 1)
            if k == "sigagenda_csrf":
                self.csrf = v
                self.cookie = f"sigagenda_csrf={v}"

    def get(self, path, **kw):
        return call(self.app, "GET", path, cookie=self.cookie, **{**self.kw, **kw})

    def post(self, path, form=None, **kw):
        form = dict(form or {})
        form.setdefault("csrf", self.csrf)
        return call(self.app, "POST", path, form=form, cookie=self.cookie, **{**self.kw, **kw})
