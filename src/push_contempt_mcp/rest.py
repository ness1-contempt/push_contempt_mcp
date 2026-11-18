"""Client of the WordPress REST API, shared by all the tools that talk to the site.

Everything that is the same for every call lives here: the address (`WP_SITE_URL`), the
Application Password (`WP_APP_USER` / `WP_APP_PASSWORD`), the TLS verification
(`connessione.verifica_tls`) and how WordPress's error message is read. The tool modules keep
only their own logic (which route, which parameters, which statuses become an `errore`).
"""

import os

import requests
from dotenv import load_dotenv

from push_contempt_mcp.connessione import verifica_tls

load_dotenv()

NAMESPACE = "push-contempt/v1"
TIMEOUT_SECONDI = 30


def url(percorso: str, namespace: str = NAMESPACE) -> str:
    """Full address of a route, e.g. url("seo/stato") or url("media", "wp/v2")."""
    return f"{os.environ['WP_SITE_URL']}/wp-json/{namespace}/{percorso.lstrip('/')}"


def auth() -> tuple[str, str]:
    return (os.environ["WP_APP_USER"], os.environ["WP_APP_PASSWORD"])


def chiama(
    metodo: str,
    percorso: str,
    *,
    namespace: str = NAMESPACE,
    timeout: float = TIMEOUT_SECONDI,
    **richiesta,
) -> requests.Response:
    """One authenticated call (`metodo` is get, post or delete). Returns the response as it is:
    the caller decides which statuses are errors to report."""
    funzione = getattr(requests, metodo.lower())
    return funzione(
        url(percorso, namespace),
        auth=auth(),
        verify=verifica_tls(),
        timeout=timeout,
        **richiesta,
    )


def get(percorso: str, **opzioni) -> requests.Response:
    return chiama("get", percorso, **opzioni)


def post(percorso: str, **opzioni) -> requests.Response:
    return chiama("post", percorso, **opzioni)


def delete(percorso: str, **opzioni) -> requests.Response:
    return chiama("delete", percorso, **opzioni)


def messaggio(risposta: requests.Response) -> str:
    """WordPress's error message (`message` of the JSON), or the raw text."""
    try:
        return risposta.json().get("message", risposta.text)
    except (ValueError, AttributeError):
        return risposta.text


def dettaglio(errore: requests.RequestException) -> str:
    """Status and message sent by WordPress, not just "400 Client Error"."""
    risposta = getattr(errore, "response", None)
    if risposta is None:
        return str(errore)
    return f"HTTP {risposta.status_code}: {messaggio(risposta)}"
