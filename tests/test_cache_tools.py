import subprocess

import pytest
import requests

from push_contempt_mcp import cache_tools


class _Risposta:
    def __init__(self, dati, status=200):
        self._dati, self.status_code, self.text = dati, status, ""

    def json(self):
        return self._dati

    def raise_for_status(self):
        if self.status_code >= 400:
            errore = requests.HTTPError(f"{self.status_code}")
            errore.response = self
            raise errore


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("WP_SITE_URL", "https://negozio.it")
    monkeypatch.setenv("WP_APP_USER", "admin")
    monkeypatch.setenv("WP_APP_PASSWORD", "segreto")
    monkeypatch.delenv("PUSH_CONTEMPT_CACHE_DOCKER", raising=False)


def _plugin(monkeypatch, risposta):
    chiamate = []
    monkeypatch.setattr(requests, "post", lambda url, **kw: chiamate.append(url) or risposta)
    return chiamate


def test_su_un_sito_vero_svuota_solo_dal_plugin_senza_docker(monkeypatch):
    chiamate = _plugin(monkeypatch, _Risposta({"svuotata": True, "cache": ["object_cache"]}))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("docker non va usato"))

    assert cache_tools.purga_cache() == {"cache_purgata": True, "cache_svuotate": ["object_cache"]}
    assert chiamate == ["https://negozio.it/wp-json/push-contempt/v1/cache/svuota"]


def test_in_sviluppo_dopo_il_plugin_redis_poi_cache_su_disco(monkeypatch):
    _plugin(monkeypatch, _Risposta({"svuotata": True, "cache": ["object_cache", "litespeed"]}))
    monkeypatch.setenv("PUSH_CONTEMPT_CACHE_DOCKER", "1")
    comandi = []
    monkeypatch.setattr(subprocess, "run", lambda comando, **k: comandi.append(comando))

    risultato = cache_tools.purga_cache()

    assert risultato["cache_svuotate"] == ["object_cache", "litespeed", "docker_ols"]
    assert comandi[0][3:5] == ["redis-cli", "FLUSHALL"]
    assert "rm -rf" in comandi[1][-1]
    assert comandi[2][:2] == ["docker", "restart"]


def test_un_errore_del_plugin_non_lancia_eccezioni(monkeypatch):
    _plugin(monkeypatch, _Risposta({"code": "rest_no_route", "message": "Nessuna rotta"}, 404))

    risultato = cache_tools.purga_cache()

    assert risultato == {"cache_purgata": False, "errore_cache": "HTTP 404: Nessuna rotta"}


def test_un_errore_di_docker_non_lancia_eccezioni(monkeypatch):
    _plugin(monkeypatch, _Risposta({"svuotata": True, "cache": ["object_cache"]}))
    monkeypatch.setenv("PUSH_CONTEMPT_CACHE_DOCKER", "1")

    def fallisce(*a, **k):
        raise subprocess.CalledProcessError(1, "docker")

    monkeypatch.setattr(subprocess, "run", fallisce)

    risultato = cache_tools.purga_cache()

    assert risultato["cache_purgata"] is False
    assert risultato["cache_svuotate"] == ["object_cache"]
    assert "errore_cache" in risultato
