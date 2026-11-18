"""Read/write the description of WooCommerce products: thin client of the
push_contempt plugin's REST API (see
includes/Rest/DescrizioneProdottoController.php), same pattern as seo_tools.py.

I/O only: the text is written by whoever calls the tool. For each product the
plugin keeps the base (state before the first intervention) and the previous
one, and passes the HTML through wp_kses_post.
"""

from push_contempt_mcp import rest

CAMPI = ("descrizione", "descrizione_breve")


def leggi_descrizione_prodotto(prodotto_id: int) -> dict:
    """Current long and short description, with the versions kept by the plugin."""
    risposta = rest.get(
        "descrizione/prodotto",
        params={"id": prodotto_id},
        timeout=10,
    )
    if risposta.status_code == 404:
        return {"errore": f"No product with id {prodotto_id}"}
    risposta.raise_for_status()
    return risposta.json()


def aggiorna_descrizione_prodotto(
    prodotto_id: int,
    descrizione_html: str,
    descrizione_breve: str | None = None,
    origine: str = "",
) -> dict:
    """Write a product's description (and, if given, the short one).

    Overwrites the existing values; `descrizione_breve` missing = the short one
    stays as it is. Returns before/after: the effect is public. The plugin keeps
    base and previous, they are put back with ripristina_descrizione_prodotti.
    """
    prima = leggi_descrizione_prodotto(prodotto_id)
    if "errore" in prima:
        return prima

    corpo = {"id": prodotto_id, "descrizione": descrizione_html}
    if descrizione_breve is not None:
        corpo["descrizione_breve"] = descrizione_breve
    if origine:
        corpo["origine"] = origine
    risposta = rest.post(
        "descrizione/prodotto",
        json=corpo,
        timeout=10,
    )
    risposta.raise_for_status()

    return {
        "stato": "aggiornato",
        "prodotto_id": prodotto_id,
        "prima": {campo: prima[campo] for campo in CAMPI},
        "dopo": risposta.json(),
    }


def ripristina_descrizione_prodotti(prodotto_ids: list[int], versione: str = "base") -> dict:
    """Put back the description and short description as in the version chosen
    among those kept by the plugin: "base" or "precedente". The version being
    left becomes the "precedente". Returns the outcome for each id:
    "ripristinato", "gia_in_uso", "nessuno_snapshot" (never modified via the
    plugin, not touched) or "non_trovato"."""
    if versione not in ("base", "precedente"):
        return {"errore": 'The version must be one of "base" and "precedente".'}
    risposta = rest.post(
        "descrizione/ripristina",
        json={"ids": prodotto_ids, "versione": versione},
        timeout=30,
    )
    risposta.raise_for_status()
    return risposta.json()
