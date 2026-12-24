"""Fabricas dos provedores opcionais (importacao tardia: so exigem pacotes extras se usados)."""
from __future__ import annotations
from ..providers.caldav_provider import CaldavProvider, open_calendar
from ..providers.google import GoogleProvider, build_service


def make_factories(settings):
    def google(form):
        if not (settings.google_client_id and settings.google_client_secret):
            raise RuntimeError("Defina SIGAGENDA_GOOGLE_CLIENT_ID e SIGAGENDA_GOOGLE_CLIENT_SECRET (veja o README).")
        return GoogleProvider(build_service(settings.google_client_id, settings.google_client_secret))

    def caldav(form):
        url, user, pwd = form.get("url", ""), form.get("user", ""), form.get("password", "")
        if not (url.startswith("https://") and user and pwd):
            raise RuntimeError("Informe servidor (https), usuário e senha de app.")
        return CaldavProvider(open_calendar(url, user, pwd))

    return {"google": google, "caldav": caldav}
