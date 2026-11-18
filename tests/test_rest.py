import pytest
import requests

from push_contempt_mcp import rest


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("WP_SITE_URL", "https://negozio.it")
    monkeypatch.setenv("WP_APP_USER", "admin")
    monkeypatch.setenv("WP_APP_PASSWORD", "segreto")


def test_indirizzi_del_plugin_e_di_wordpress():
    assert rest.url("seo/stato") == "https://negozio.it/wp-json/push-contempt/v1/seo/stato"
    assert rest.url("/media", "wp/v2") == "https://negozio.it/wp-json/wp/v2/media"


def test_ogni_chiamata_ha_credenziali_verifica_tls_e_timeout(monkeypatch):
    chiamate = []
    monkeypatch.setattr(requests, "post", lambda url, **kw: chiamate.append((url, kw)) or "ok")

    assert rest.post("prodotti", json={"a": 1}, timeout=60) == "ok"
    url, kw = chiamate[0]
    assert url.endswith("/push-contempt/v1/prodotti")
    assert kw == {"auth": ("admin", "segreto"), "verify": True, "timeout": 60, "json": {"a": 1}}


def test_verifica_tls_spenta_solo_con_la_variabile(monkeypatch):
    chiamate = []
    monkeypatch.setattr(requests, "get", lambda url, **kw: chiamate.append(kw))
    monkeypatch.setenv("WP_VERIFY_TLS", "0")

    rest.get("scorte")
    assert chiamate[0]["verify"] is False
    assert chiamate[0]["timeout"] == rest.TIMEOUT_SECONDI


class _Risposta:
    def __init__(self, status, dati=None, testo=""):
        self.status_code, self._dati, self.text = status, dati, testo

    def json(self):
        if self._dati is None:
            raise ValueError("non JSON")
        return self._dati


def test_messaggio_e_dettaglio_di_un_errore():
    assert rest.messaggio(_Risposta(404, {"message": "Nessun prodotto"})) == "Nessun prodotto"
    assert rest.messaggio(_Risposta(500, None, "<html>errore</html>")) == "<html>errore</html>"
    errore = requests.HTTPError("400 Client Error")
    errore.response = _Risposta(400, {"message": "Parametro non valido"})
    assert rest.dettaglio(errore) == "HTTP 400: Parametro non valido"
    assert rest.dettaglio(requests.ConnectionError("rete giu'")) == "rete giu'"
