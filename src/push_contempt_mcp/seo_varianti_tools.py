"""SEO of a variable product's variations: thin client of the push_contempt
plugin's REST API (see includes/Rest/SeoVariantiController.php), same pattern as
alt_tools.py, plus the check of a variable product's texts.

I/O and checks only: what to write in the descriptions is decided by whoever
calls the tool. A variation has no address of its own: the page that ranks is the
parent's, so the variations' texts serve the page and the structured data (which
the plugin generates by itself, without a tool).
"""

import re

from push_contempt_mcp import rest


def leggi_seo_varianti(prodotto_id: int) -> dict:
    """Attributes and variations of a variable product (price, SKU, image,
    description) with the SEO problems found by the plugin."""
    risposta = rest.get(
        "seo/varianti",
        params={"id": prodotto_id},
        timeout=15,
    )
    if risposta.status_code in (400, 404):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    return risposta.json()


def aggiorna_seo_varianti(
    prodotto_id: int, varianti: list[dict], solo_anteprima: bool = False
) -> dict:
    """Rewrite the description and/or SKU of the given variations, each
    `{"id": int, "descrizione": str, "sku": str}` (descrizione and sku are
    optional; the ids come from leggi_seo_varianti). If a variation is not the
    product's or an SKU is already in use nothing is written. Returns
    before/after for each changed field."""
    for variante in varianti:
        if not isinstance(variante.get("id"), int):
            return {"errore": 'Give each variation as {"id": number, "descrizione": text}.'}
        if "descrizione" not in variante and "sku" not in variante:
            return {
                "errore": f"Variation {variante['id']} has nothing to write: "
                "`descrizione` and/or `sku` are required."
            }
        for campo in ("descrizione", "sku"):
            if campo in variante and not isinstance(variante[campo], str):
                return {"errore": f"`{campo}` of variation {variante['id']} must be a text."}
    risposta = rest.post(
        "seo/varianti",
        json={"id": prodotto_id, "varianti": varianti, "solo_anteprima": solo_anteprima},
        timeout=30,
    )
    if risposta.status_code in (400, 404, 409):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    return {"stato": "anteprima" if solo_anteprima else "aggiornato", **risposta.json()}


def _contiene_parola(testo: str, valore: str) -> bool:
    """The value as a whole word ("L" is not in "wool"), ignoring case."""
    return (
        re.search(r"(?<![\w])" + re.escape(valore.strip()) + r"(?![\w])", testo, re.IGNORECASE)
        is not None
    )


def valida_testi_variabile(
    descrizione: str,
    titolo_seo: str,
    frase_chiave_focus: str,
    attributi: list[dict],
) -> list[str]:
    """Warnings about a variable product's texts before creating it: the same two
    problems the plugin later reports on the live product (values that do not
    appear in the description; SEO title or keyword that name a single
    variation). `attributi` is `[{"nome": "Colore", "valori": ["Nero", "Bianco"]}]`.
    Empty list if all is well."""
    avvisi: list[str] = []
    testo = re.sub(r"<[^>]+>", " ", descrizione)

    mancano = [
        f"{a['nome']}: {valore}"
        for a in attributi
        for valore in a["valori"]
        if valore.strip() and not _contiene_parola(testo, valore)
    ]
    if mancano:
        avvisi.append(
            "Variation values that do not appear in the description ("
            + "; ".join(mancano)
            + "): people searching for them find no matching words. Mention them naturally."
        )

    for nome_campo, campo in (
        ("The SEO title", titolo_seo),
        ("The focus keyword", frase_chiave_focus),
    ):
        citati = [
            valore.strip().lower()
            for a in attributi
            if len(a["valori"]) > 1
            for valore in a["valori"]
            if valore.strip() and _contiene_parola(campo, valore)
        ]
        if citati:
            avvisi.append(
                f"{nome_campo} names only one variation ({', '.join(citati)}): there is a single "
                "page for all the variations, that text would make it look like only that one."
            )
    return avvisi
