"""Read/write the ALT text of a product's images (featured and gallery): thin
client of the push_contempt plugin's REST API (see
includes/Rest/AltImmaginiController.php), same pattern as seo_tools.py.

I/O only: which ALT to write is decided by whoever calls the tool. The plugin
rejects attachments that do not belong to the product.
"""

from push_contempt_mcp import rest


def leggi_alt_immagini_prodotto(prodotto_id: int) -> dict:
    """The product's featured image and gallery, each with ALT, file and
    URL, plus the Yoast focus keyword (it normally goes in the ALT)."""
    risposta = rest.get(
        "alt/prodotto",
        params={"id": prodotto_id},
        timeout=10,
    )
    if risposta.status_code == 404:
        return {"errore": f"No product with id {prodotto_id}"}
    risposta.raise_for_status()
    return risposta.json()


def aggiorna_alt_immagini_prodotto(prodotto_id: int, immagini: list[dict]) -> dict:
    """Rewrite the ALT of the given images, each `{"allegato_id": int, "alt": str}`
    (the ids are read with leggi_alt_immagini_prodotto). Empty ALT = removes it.
    If an attachment is not the product's nothing is written. Returns the ALT
    before/after for each image."""
    for immagine in immagini:
        if not isinstance(immagine.get("allegato_id"), int) or not isinstance(
            immagine.get("alt"), str
        ):
            return {"errore": 'Each image must be given as {"allegato_id": number, "alt": text}.'}
    risposta = rest.post(
        "alt/prodotto",
        json={"id": prodotto_id, "immagini": immagini},
        timeout=15,
    )
    if risposta.status_code in (400, 404):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    return {"stato": "aggiornato", **risposta.json()}
