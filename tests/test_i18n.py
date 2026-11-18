import ast
from pathlib import Path

import pytest

from push_contempt_mcp import i18n, seo_scorecard
from push_contempt_mcp.i18n import CATALOGO_IT, lingua, tr

PACCHETTO = Path(i18n.__file__).parent


def _modelli_usati() -> set[str]:
    """The constant first argument of every tr(...) call in the package."""
    modelli = set()
    for file in PACCHETTO.glob("*.py"):
        for nodo in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if (
                isinstance(nodo, ast.Call)
                and isinstance(nodo.func, ast.Name)
                and nodo.func.id == "tr"
                and nodo.args
                and isinstance(nodo.args[0], ast.Constant)
            ):
                modelli.add(nodo.args[0].value)
    return modelli


def test_ogni_testo_tradotto_ha_la_versione_italiana():
    # Plain names that are the same in both languages need no entry.
    stessi = {"HTTPS", "sitemap"}
    mancanti = _modelli_usati() - set(CATALOGO_IT) - stessi
    assert not mancanti


def test_testi_del_dizionario_significato_e_limiti_nel_catalogo():
    for testo in [*seo_scorecard.SIGNIFICATO.values(), seo_scorecard.LIMITI]:
        assert testo in CATALOGO_IT


def test_segnaposto_uguali_nelle_due_lingue():
    import string

    def nomi(modello):
        return sorted(n for _, n, _, _ in string.Formatter().parse(modello) if n)

    for inglese, italiano in CATALOGO_IT.items():
        assert nomi(inglese) == nomi(italiano), inglese


@pytest.mark.parametrize(
    ("valore", "attesa"),
    [("it", "it"), ("IT", "it"), ("it_IT", "it"), ("en", "en"), ("", "en"), ("fr", "en")],
)
def test_lingua_dalla_variabile(monkeypatch, valore, attesa):
    monkeypatch.setenv("PUSH_CONTEMPT_LANG", valore)
    assert lingua() == attesa


def test_inglese_di_base_e_italiano_a_richiesta(monkeypatch):
    modello = "distinct titles: {x} out of {n}"
    assert tr(modello, x=3, n=9) == "distinct titles: 3 out of 9"
    monkeypatch.setenv("PUSH_CONTEMPT_LANG", "it")
    assert tr(modello, x=3, n=9) == "titoli distinti: 3 su 9"
    assert tr("a text with no translation") == "a text with no translation"


def test_la_valutazione_in_italiano_e_quella_di_prima(monkeypatch):
    monkeypatch.setenv("PUSH_CONTEMPT_LANG", "it")
    pagina = {
        "tipo": "home",
        "titolo": "",
        "meta_description": "",
        "h1": [],
        "h2": [],
        "n_h3": 0,
        "dati_strutturati": [],
        "dati_prodotto": {},
        "immagini": 0,
        "immagini_senza_alt": 0,
        "lingua": "",
        "canonical": "",
        "meta_robots": "",
        "open_graph": {},
        "parole_proprie": 0,
        "righe_scheda": 0,
        "struttura": {"tabelle_o_liste_specifiche": 0},
    }
    risultato = seo_scorecard.valuta([pagina], False, True)

    assert risultato["affidabilita"] == "bassa"
    assert risultato["significato"] == (
        "Campione troppo piccolo per un punteggio complessivo: 1 pagine, "
        "nessuna scheda prodotto o categoria."
    )
    criteri = {c["criterio"]: c["evidenza"] for c in risultato["aree"]["tecnico"]["criteri"]}
    assert criteri["sitemap"] == "nessuna sitemap trovata"
    assert criteri["indirizzo canonico"] == "pagine con canonical: 0 su 1"
