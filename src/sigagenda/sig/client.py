"""Cliente opcional de login no SIG (F4-E4). TLS verificado; senha nunca e gravada."""
from __future__ import annotations
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


class AuthError(Exception):
    pass


class SigUnavailable(Exception):
    pass


def fetch_schedule_html(login: str, password: str, base_url: str = "https://sig.ufla.br",
                        session: "requests.Session | None" = None, timeout=(5, 20)) -> str:
    s = session or requests.Session()
    login_url = base_url.rstrip("/") + "/modulos/login/index.php"
    schedule_url = base_url.rstrip("/") + "/modulos/alunos/utilidades/horario.php"
    try:
        page = s.get(login_url, timeout=timeout)
        if page.status_code != 200:
            raise SigUnavailable(f"O SIG respondeu HTTP {page.status_code}.")
        form = BeautifulSoup(page.text, "html.parser").find("form")
        if form is None:
            raise SigUnavailable("Não encontrei o formulário de login. Use o modo 'HTML salvo'.")
        data = {i.get("name"): i.get("value") for i in form.find_all("input") if i.get("name")}
        data["login"], data["senha"] = login, password
        resp = s.post(urljoin(login_url, form.get("action", "")), data=data, timeout=timeout)
        if resp.url.rstrip("/") == login_url.rstrip("/"):
            raise AuthError("Login ou senha inválidos (ou o SIG exigiu verificação extra).")
        out = s.get(schedule_url, timeout=timeout)
        return out.text
    except requests.exceptions.SSLError as e:
        raise SigUnavailable("Falha na verificação do certificado TLS do SIG. Por segurança o app não "
                             "desliga essa verificação; use o modo 'HTML salvo'.") from e
    except requests.exceptions.RequestException as e:
        raise SigUnavailable("Não consegui falar com o SIG (rede/tempo esgotado). "
                             "Use o modo 'HTML salvo'.") from e
    finally:
        password = ""  # noqa: F841
