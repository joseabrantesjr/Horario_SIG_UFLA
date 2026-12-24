"""Google Agenda via API (F4-E9). Opcional: pip install 'sigagenda[google]'.

Escopo minimo (calendar.events), eventId deterministico (idempotencia) e propriedade privada
sigagendaBatch para localizar e excluir todo o lote. Nao testado contra o Google real nesta entrega.
"""
from __future__ import annotations
import hashlib
import time
from typing import Callable, Optional, Sequence

from ..domain.models import Occurrence
from .base import Provider, Result

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
TZ = "America/Sao_Paulo"


def event_id(uid: str) -> str:
    return hashlib.sha1(uid.encode("utf-8")).hexdigest()  # 0-9a-f e valido para eventId


def event_body(o: Occurrence, batch_id: str) -> dict:
    return {"id": event_id(o.uid), "summary": o.title, "location": o.room, "description": o.description,
            "start": {"dateTime": f"{o.date}T{o.start}:00", "timeZone": TZ},
            "end": {"dateTime": f"{o.date}T{o.end}:00", "timeZone": TZ},
            "extendedProperties": {"private": {"sigagendaBatch": batch_id}}}


def _status(exc: Exception) -> Optional[int]:
    resp = getattr(exc, "resp", None)
    return getattr(resp, "status", None) or getattr(exc, "status_code", None)


def _retry(fn: Callable, tries: int = 3, sleep=time.sleep):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            st = _status(e)
            if st in (429, 500, 502, 503, 504) and i < tries - 1:
                sleep(2 ** i)
                continue
            raise


def build_service(client_id: str, client_secret: str):  # pragma: no cover - requer rede e navegador
    import keyring
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    import json
    raw = keyring.get_password("sigagenda", "google_token")
    creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPES) if raw else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        conf = {"installed": {"client_id": client_id, "client_secret": client_secret,
                              "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                              "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": ["http://localhost"]}}
        creds = InstalledAppFlow.from_client_config(conf, SCOPES).run_local_server(port=0)
    keyring.set_password("sigagenda", "google_token", creds.to_json())
    return build("calendar", "v3", credentials=creds)


class GoogleProvider(Provider):
    name = "google"
    can_delete_remote = True

    def __init__(self, service, calendar_id: str = "primary", sleep=time.sleep):
        self.svc, self.cal, self.sleep = service, calendar_id, sleep

    def export(self, batch_id, occs: Sequence[Occurrence]) -> Result:
        errors, n = [], 0
        for o in occs:
            body = event_body(o, batch_id)
            try:
                try:
                    _retry(lambda: self.svc.events().insert(calendarId=self.cal, body=body).execute(), sleep=self.sleep)
                except Exception as e:  # noqa: BLE001
                    if _status(e) == 409:  # ja existe: atualiza (idempotente)
                        _retry(lambda: self.svc.events().update(calendarId=self.cal, eventId=body["id"], body=body).execute(), sleep=self.sleep)
                    else:
                        raise
                n += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"{o.title} {o.date}: {e}")
        return Result(not errors, n, errors, remote_ref=self.cal)

    def delete(self, batch_id, occs=(), remote_ref=None) -> Result:
        errors, n, token = [], 0, None
        cal = remote_ref or self.cal
        while True:
            resp = _retry(lambda: self.svc.events().list(calendarId=cal, privateExtendedProperty=f"sigagendaBatch={batch_id}",
                                                         pageToken=token, maxResults=250).execute(), sleep=self.sleep)
            for ev in resp.get("items", []):
                try:
                    _retry(lambda ev=ev: self.svc.events().delete(calendarId=cal, eventId=ev["id"]).execute(), sleep=self.sleep)
                    n += 1
                except Exception as e:  # noqa: BLE001
                    errors.append(str(e))
            token = resp.get("nextPageToken")
            if not token:
                break
        return Result(not errors, n, errors)
