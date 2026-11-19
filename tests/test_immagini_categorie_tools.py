import pytest
import requests

from push_contempt_mcp import blog_tools
from push_contempt_mcp.immagini_categorie_tools import (
    aggiorna_alt_immagine_categoria,
    imposta_immagine_categoria,
    lista_immagini_categorie,
    rimuovi_immagine_categoria,
)

BASE = "https://localhost/wp-json/push-contempt/v1"


class _Risposta:
    def __init__(self, dati, status_code=200):
        self._dati = dati
        self.status_code = status_code
        self.text = str(dati)

    def raise_for_status(self):
        pass

    def json(self):
        return self._dati


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("WP_SITE_URL", "https://localhost")
    monkeypatch.setenv("WP_APP_USER", "admin")
    monkeypatch.setenv("WP_APP_PASSWORD", "segreto")


def _finti(monkeypatch, get=None, post=None):
    chiamate = []

    def get_finto(url, auth, verify, timeout, **kw):
        chiamate.append(("GET", url, kw.get("params")))
        return get

    def post_finto(url, auth, verify, timeout, json=None, **kw):
        chiamate.append(("POST", url, json))
        return post

    monkeypatch.setattr(requests, "get", get_finto)
    monkeypatch.setattr(requests, "post", post_finto)
    return chiamate


def test_lista_chiede_solo_quelle_senza_immagine(monkeypatch):
    righe = [{"id": 5, "percorso": "Indumenti", "immagine": None, "alt_mancante": False}]
    chiamate = _finti(monkeypatch, get=_Risposta(righe))
    assert lista_immagini_categorie(solo_senza_immagine=True) == righe
    assert chiamate == [("GET", f"{BASE}/categorie/immagini", {"solo_senza_immagine": "true"})]


def test_imposta_con_allegato_in_anteprima(monkeypatch):
    chiamate = _finti(monkeypatch, post=_Risposta({"solo_anteprima": True, "avvisi": []}))
    esito = imposta_immagine_categoria(7, allegato_id=50, alt="Magliette colorate")
    assert chiamate == [
        (
            "POST",
            f"{BASE}/categorie/immagine",
            {"id": 7, "allegato_id": 50, "solo_anteprima": True, "alt": "Magliette colorate"},
        )
    ]
    assert "Nothing has been changed" in esito["prossimo_passo"]


def test_imposta_senza_alt_non_lo_manda(monkeypatch):
    chiamate = _finti(monkeypatch, post=_Risposta({"applicata": True}))
    imposta_immagine_categoria(7, allegato_id=50, anteprima=False)
    assert "alt" not in chiamate[0][2]
    assert chiamate[0][2]["solo_anteprima"] is False


def test_imposta_vuole_una_sola_origine(monkeypatch):
    _finti(monkeypatch)
    assert "errore" in imposta_immagine_categoria(7)
    assert "errore" in imposta_immagine_categoria(7, percorso_file="/x.png", allegato_id=3)


def test_file_inesistente(monkeypatch):
    _finti(monkeypatch)
    assert (
        "not found"
        in imposta_immagine_categoria(7, percorso_file="/non/c/e.png", alt="a")["errore"]
    )


def test_file_senza_alt_e_rifiutato(monkeypatch, tmp_path):
    file = tmp_path / "a.png"
    file.write_bytes(b"x")
    _finti(monkeypatch)
    assert "ALT" in imposta_immagine_categoria(7, percorso_file=str(file), alt="  ")["errore"]


def test_anteprima_del_file_non_carica_niente(monkeypatch, tmp_path):
    file = tmp_path / "magliette.png"
    file.write_bytes(b"x")
    riga = {
        "id": 7,
        "percorso": "Indumenti > Magliette",
        "immagine": {"allegato_id": 40, "url": "u", "file": "vecchia.png", "alt": "v"},
    }
    chiamate = _finti(monkeypatch, get=_Risposta([riga]))
    esito = imposta_immagine_categoria(7, percorso_file=str(file), alt="Magliette")
    assert esito["solo_anteprima"] is True
    assert esito["dopo"]["file"] == "magliette.png"
    assert "40" in esito["avvisi"][0]
    assert all(c[0] == "GET" for c in chiamate)  # nessun upload, nessuna scrittura


def test_applicare_il_file_lo_carica_e_poi_lo_imposta(monkeypatch, tmp_path):
    file = tmp_path / "magliette.png"
    file.write_bytes(b"x")
    caricamenti = []

    def carica(percorso, alt):
        caricamenti.append((percorso, alt))
        return {"id": 99, "url": "u", "alt": alt}

    monkeypatch.setattr(blog_tools, "carica_immagine_blog", carica)
    chiamate = _finti(monkeypatch, post=_Risposta({"applicata": True}))
    esito = imposta_immagine_categoria(7, percorso_file=str(file), alt="Magliette", anteprima=False)
    assert caricamenti == [(str(file), "Magliette")]
    assert chiamate[0][2] == {
        "id": 7,
        "allegato_id": 99,
        "alt": "Magliette",
        "solo_anteprima": False,
    }
    assert esito["applicata"] is True


def test_se_il_plugin_rifiuta_dopo_il_caricamento_lo_dice(monkeypatch, tmp_path):
    file = tmp_path / "m.png"
    file.write_bytes(b"x")
    monkeypatch.setattr(blog_tools, "carica_immagine_blog", lambda p, a: {"id": 99})
    _finti(monkeypatch, post=_Risposta({"message": "No category"}, status_code=404))
    esito = imposta_immagine_categoria(7, percorso_file=str(file), alt="a", anteprima=False)
    assert "errore" in esito
    assert "99" in esito["nota"]


def test_un_errore_del_caricamento_si_ferma_li(monkeypatch, tmp_path):
    file = tmp_path / "m.png"
    file.write_bytes(b"x")
    monkeypatch.setattr(blog_tools, "carica_immagine_blog", lambda p, a: {"errore": "boom"})
    chiamate = _finti(monkeypatch)
    assert imposta_immagine_categoria(7, percorso_file=str(file), alt="a", anteprima=False) == {
        "errore": "boom"
    }
    assert chiamate == []


def test_rimuovi(monkeypatch):
    chiamate = _finti(monkeypatch, post=_Risposta({"solo_anteprima": True}))
    rimuovi_immagine_categoria(7)
    assert chiamate[0][2] == {"id": 7, "rimuovi": True, "solo_anteprima": True}


def test_solo_alt_e_gli_errori_del_plugin(monkeypatch):
    chiamate = _finti(monkeypatch, post=_Risposta({"message": "The category has no image"}, 409))
    esito = aggiorna_alt_immagine_categoria(7, "Nuovo", anteprima=False)
    assert chiamate[0][2] == {"id": 7, "alt": "Nuovo", "solo_anteprima": False}
    assert "errore" in esito
