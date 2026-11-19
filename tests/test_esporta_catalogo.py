import json
from pathlib import Path

import pytest

from push_contempt_mcp import esporta_catalogo as ec


def _immagine(ordine, ruolo="principale", nome="foto.jpg", byte=3):
    return {
        "id_media": ordine,
        "ruolo": ruolo,
        "ordine": ordine,
        "url": f"http://x/{nome}",
        "nome_file": nome,
        "alt": "alt",
        "dimensione_byte": byte,
    }


def _prodotto(pid, nome, categorie, **extra):
    base = {
        "id": pid,
        "nome": nome,
        "stato": "publish",
        "tipo": "simple",
        "categorie": [{"id": i, "percorso": p} for i, p in enumerate(categorie, 1)],
        "descrizione_html": "<p>Ciao &amp; benvenuto</p><p>Seconda</p>",
        "descrizione_breve_html": "",
        "immagini": [_immagine(1)],
        "attributi": [],
        "data_modifica": "2026-01-01T10:00:00",
    }
    return {**base, **extra}


class Sito:
    """Finto plugin: pagine di prodotti e download delle immagini."""

    def __init__(self, prodotti):
        self.prodotti = prodotti
        self.scaricati = []
        self.falliscono = set()

    def pagina(self, dopo_id, max_px):
        resto = sorted((p for p in self.prodotti if p["id"] > dopo_id), key=lambda p: p["id"])
        pezzo = resto[:2]
        return {
            "prodotti": pezzo,
            "ultimo_id": pezzo[-1]["id"] if pezzo else dopo_id,
            "finito": len(resto) <= 2,
        }

    def scarica(self, url, destinazione):
        if url in self.falliscono:
            raise OSError("rete giu'")
        self.scaricati.append(url)
        Path(destinazione).parent.mkdir(parents=True, exist_ok=True)
        Path(destinazione).write_bytes(b"abc")


@pytest.fixture
def sito(monkeypatch):
    s = Sito([])
    monkeypatch.setattr(ec, "_pagina", s.pagina)
    monkeypatch.setattr(ec, "_scarica", s.scarica)
    return s


def test_nome_sicuro():
    assert ec.nome_sicuro('A/B: "C"?') == "A B C"
    assert ec.nome_sicuro("") == "senza nome"
    assert ec.nome_sicuro("CON") == "_CON"
    assert ec.nome_sicuro("fine.  ") == "fine"
    assert len(ec.nome_sicuro("x" * 300)) == 100


def test_testo_semplice():
    html = "<p>Uno &amp; due</p><ul><li>a</li><li>b</li></ul><p>Fine</p>"
    assert ec.testo_semplice(html) == "Uno & due\n\n- a\n- b\n\nFine"
    assert ec.testo_semplice(None) == ""


def test_riga_varianti_e_descrizione():
    p = _prodotto(
        1,
        "T",
        [["A"]],
        tipo="variable",
        descrizione_breve_html="<p>Breve</p>",
        attributi=[
            {"nome": "Colore", "valori": ["Nero", "Bianco"], "per_varianti": True},
            {"nome": "Memoria", "valori": ["256 GB"], "per_varianti": True},
            {"nome": "Materiale", "valori": ["x"], "per_varianti": False},
        ],
    )
    testo = ec.descrizione_txt(p)
    assert "Descrizione breve:\nBreve" in testo
    assert testo.endswith("varianti: Colore: Nero, Bianco | Memoria: 256 GB\n")
    p["attributi"][0]["valori"] = ["Nero, lucido"]
    assert ec.riga_varianti(p) is None


def test_max_px_da():
    assert ec.max_px_da("originale") == 0
    assert ec.max_px_da("max_1600") == 1600
    assert ec.max_px_da("grande") is None


def test_anteprima_non_scrive(sito, tmp_path):
    sito.prodotti = [_prodotto(1, "Maglia", [["Abiti", "Magliette"]])]
    r = ec.esporta_catalogo(str(tmp_path / "copia"), anteprima=True)
    assert r["nuovi"] == 1 and r["immagini_da_scaricare"] == 1 and r["completato"]
    assert not (tmp_path / "copia").exists()


def test_esporta_struttura_e_collegamenti(sito, tmp_path):
    sito.prodotti = [
        _prodotto(1, "Maglia", [["Abiti", "Magliette"], ["Saldi"]]),
        _prodotto(2, "Senza", []),
    ]
    r = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert r["completato"] and r["nuovi"] == 2 and r["immagini_scaricate"] == 2
    cartella = tmp_path / "Abiti" / "Magliette" / "Maglia"
    assert (cartella / "descrizione.txt").read_text().startswith("Ciao & benvenuto\n\nSeconda")
    dati = json.loads((cartella / "prodotto.json").read_text())
    assert dati["categorie"][0]["percorso"] == "Abiti/Magliette"
    assert dati["immagini"][0]["file"] == "01-principale.jpg"
    assert (cartella / "01-principale.jpg").read_bytes() == b"abc"
    link = json.loads((tmp_path / "Saldi" / "Maglia.collegamento.json").read_text())
    assert link["percorso"] == "Abiti/Magliette/Maglia" and link["id"] == 1
    assert (tmp_path / "Senza categoria" / "Senza" / "prodotto.json").is_file()
    assert not list(tmp_path.rglob("*.part"))


def test_secondo_giro_salta_il_gia_fatto(sito, tmp_path):
    sito.prodotti = [_prodotto(1, "Maglia", [["Abiti"]])]
    ec.esporta_catalogo(str(tmp_path), anteprima=False)
    sito.scaricati.clear()
    r = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert r["invariati"] == 1 and r["nuovi"] == 0 and sito.scaricati == []


def test_modificato_e_immagine_mancante_ripristinata(sito, tmp_path):
    sito.prodotti = [_prodotto(1, "Maglia", [["Abiti"]])]
    ec.esporta_catalogo(str(tmp_path), anteprima=False)
    (tmp_path / "Abiti" / "Maglia" / "01-principale.jpg").unlink()
    sito.prodotti[0]["descrizione_html"] = "<p>Nuova</p>"
    r = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert r["modificati"] == 1
    assert (tmp_path / "Abiti" / "Maglia" / "descrizione.txt").read_text() == "Nuova\n"
    assert (tmp_path / "Abiti" / "Maglia" / "01-principale.jpg").is_file()


def test_prodotto_spostato_di_categoria(sito, tmp_path):
    sito.prodotti = [_prodotto(1, "Maglia", [["Abiti"]], descrizione_html="<p>x</p>")]
    ec.esporta_catalogo(str(tmp_path), anteprima=False)
    sito.prodotti[0]["categorie"] = [{"id": 9, "percorso": ["Sport", "Corsa"]}]
    r = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert r["spostati"] == 1
    assert (tmp_path / "Sport" / "Corsa" / "Maglia" / "prodotto.json").is_file()
    assert not (tmp_path / "Abiti").exists()


def test_omonimi_nella_stessa_categoria(sito, tmp_path):
    sito.prodotti = [_prodotto(1, "Sedia", [["Casa"]]), _prodotto(2, "Sedia", [["Casa"]])]
    ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert (tmp_path / "Casa" / "Sedia" / "prodotto.json").is_file()
    assert (tmp_path / "Casa" / "Sedia (id 2)" / "prodotto.json").is_file()
    ec.esporta_catalogo(str(tmp_path), anteprima=False)  # stabile al secondo giro
    assert (tmp_path / "Casa" / "Sedia (id 2)").is_dir()


def test_rimosso_dal_sito_non_viene_cancellato(sito, tmp_path):
    sito.prodotti = [
        _prodotto(1, "Maglia", [["Abiti"]]),
        _prodotto(2, "Gonna", [["Abiti"], ["Saldi"]]),
    ]
    ec.esporta_catalogo(str(tmp_path), anteprima=False)
    sito.prodotti = [sito.prodotti[0]]
    r = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert r["rimossi"] == 1 and r["rimossi_dal_sito"] == ["Abiti/Gonna"]
    trovato = list((tmp_path / "_rimossi dal sito").rglob("prodotto.json"))
    assert len(trovato) == 1 and trovato[0].parent.name == "Gonna"
    assert not (tmp_path / "Saldi").exists()
    assert "2" not in json.loads((tmp_path / ".catalogo.json").read_text())["prodotti"]


def test_pausa_e_ripresa(sito, tmp_path, monkeypatch):
    sito.prodotti = [_prodotto(i, f"P{i}", [["Cat"]]) for i in range(1, 6)]
    orologio = iter([0, 0, 0, 100, 100, 100, 100, 100, 100, 100, 100, 100])
    monkeypatch.setattr(ec.time, "monotonic", lambda: next(orologio, 100))
    r1 = ec.esporta_catalogo(str(tmp_path), anteprima=False, budget_secondi=10)
    assert not r1["completato"] and 0 < r1["nuovi"] < 5 and "prossimo_passo" in r1
    monkeypatch.setattr(ec.time, "monotonic", lambda: 0)
    sito.scaricati.clear()
    r2 = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert r2["completato"] and r2["ripresa"]
    assert r1["nuovi"] + r2["nuovi"] == 5 and len(sito.scaricati) == 5 - r1["nuovi"]
    assert json.loads((tmp_path / ".catalogo.json").read_text())["corsa"] is None


def test_download_fallito_viene_ritentato(sito, tmp_path):
    sito.prodotti = [_prodotto(1, "Maglia", [["Abiti"]])]
    sito.falliscono = {"http://x/foto.jpg"}
    r = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert not r["completato"] and "image not downloaded" in r["errori"][0]
    sito.falliscono = set()
    r = ec.esporta_catalogo(str(tmp_path), anteprima=False)
    assert r["completato"] and (tmp_path / "Abiti" / "Maglia" / "01-principale.jpg").is_file()


def test_dimensione_non_valida(tmp_path):
    assert "errore" in ec.esporta_catalogo(str(tmp_path), dimensione_immagini="enorme")
