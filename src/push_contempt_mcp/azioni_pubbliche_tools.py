"""Actions that change the site in a way visible to everyone - publishing product
drafts and moving a category under another: thin client of the push_contempt
plugin's REST API (see includes/Rest/PubblicaProdottiController.php and
CategorieController.php).

They are always done in two steps. The preview (the default) changes nothing, says
what would happen and returns a `codice_conferma` tied to the exact state the
user sees. The real action is accepted only with that code, and the plugin refuses
it if something has changed in the meantime. The code guarantees that one acts on
what was shown; that the user said yes must be enforced by the assistant (see the
server instructions).
"""

from push_contempt_mcp import rest

_PASSO_PUBBLICA = (
    "No product has been published. Show the user the `da_pubblicare` list with each one's "
    "`avvisi` and the `non_pubblicabili` with their reasons, then explicitly ask them whether "
    "they want to publish THESE products and wait for their yes. Only then call again with "
    "anteprima=False and the `codice_conferma` of this response."
)
_PASSO_SPOSTA = (
    "No category has been moved. Show the user `percorso_prima` and `percorso_dopo`, "
    "the addresses (`url_prima` and `url_dopo`), the `sottocategorie`, the `prodotti_nel_ramo` "
    "and the `avvisi`, then explicitly ask them whether they want to move it and wait for "
    "their yes. Only then call again with anteprima=False and the `codice_conferma` of this "
    "response."
)


def _manca_il_codice(anteprima: bool, codice_conferma: str | None) -> dict | None:
    """Error if the real action is requested without the preview's code."""
    if not anteprima and not codice_conferma:
        return {
            "errore": "To act for real the `codice_conferma` from the preview is needed: first "
            "make the preview (anteprima=True), show it to the user and wait for their yes.",
        }
    return None


def lista_categorie_prodotti() -> list[dict] | dict:
    """The product categories with id, path, level, number of (published)
    products and address, sorted by path."""
    risposta = rest.get("categorie", timeout=15)
    risposta.raise_for_status()
    return risposta.json()


def crea_categoria_prodotti(nome: str, madre_id: int = 0, anteprima: bool = True) -> dict:
    """Create a category on its own, at the root (`madre_id=0`) or under another one.
    Preview by default. An empty category is visible to no one, so the confirmation
    code is not needed here."""
    if not isinstance(nome, str) or not nome.strip():
        return {"errore": "The category name is empty."}
    corpo = {"nome": nome, "madre": madre_id, "solo_anteprima": anteprima}
    risposta = rest.post("categorie", json=corpo, timeout=30)
    if risposta.status_code in (400, 404, 409, 500):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    dati = risposta.json()
    if anteprima:
        dati["prossimo_passo"] = (
            "No category has been created. Show the user `percorso_dopo` and ask whether "
            "it is what they want; then call again with anteprima=False."
        )
    return dati


def sposta_categoria_prodotti(
    categoria_id: int,
    nuova_madre_id: int,
    anteprima: bool = True,
    codice_conferma: str | None = None,
) -> dict:
    """Move a category (with its subcategories) under another one, or to the
    root with `nuova_madre_id=0`. Preview by default: it moves nothing."""
    if errore := _manca_il_codice(anteprima, codice_conferma):
        return errore
    corpo = {
        "id": categoria_id,
        "nuova_madre": nuova_madre_id,
        "solo_anteprima": anteprima,
        "codice_conferma": codice_conferma or "",
    }
    risposta = rest.post("categorie/sposta", json=corpo, timeout=30)
    if risposta.status_code in (400, 404, 409, 500):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    dati = risposta.json()
    if anteprima:
        dati["prossimo_passo"] = _PASSO_SPOSTA
    return dati


def pubblica_prodotti(
    prodotto_ids: list[int],
    anteprima: bool = True,
    codice_conferma: str | None = None,
) -> dict:
    """Publish product drafts. Preview by default: it publishes nothing."""
    if not prodotto_ids or not all(isinstance(i, int) for i in prodotto_ids):
        return {"errore": "Give the product ids as a list of numbers."}
    if errore := _manca_il_codice(anteprima, codice_conferma):
        return errore
    corpo = {
        "ids": prodotto_ids,
        "solo_anteprima": anteprima,
        "codice_conferma": codice_conferma or "",
    }
    risposta = rest.post("prodotti/pubblica", json=corpo, timeout=60)
    if risposta.status_code in (400, 409):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    dati = risposta.json()
    if anteprima:
        dati["prossimo_passo"] = (
            _PASSO_PUBBLICA
            if dati.get("codice_conferma")
            else "None of the given products can be published: report the reasons to the user."
        )
    return dati
