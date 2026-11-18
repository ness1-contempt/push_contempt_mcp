"""WooCommerce product creation: thin client of the push_contempt plugin's REST
API (see includes/Rest/ProdottiController.php) - same principle as
inventory_tools.py and pricing_tools.py.

The product is always born as a DRAFT (status=draft): creation publishes
nothing, it stays to be reviewed and published from wp-admin (or, at the user's
explicit request and with their confirmation, with `pubblica_prodotti`).
`prodotti_in_bozza` reads that list (the "draft" status itself is the persistent
reminder, no separate tracking).
"""

import mimetypes
from pathlib import Path

import requests

from push_contempt_mcp import rest, seo_tools, seo_varianti_tools, varianti


def _carica_immagine(percorso: str) -> int:
    """Upload an image to /wp/v2/media (WordPress's native endpoint) and return
    the attachment ID.
    """
    file_path = Path(percorso)
    mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    risposta = rest.post(
        "media",
        namespace="wp/v2",
        headers={
            "Content-Disposition": f'attachment; filename="{file_path.name}"',
            "Content-Type": mime_type,
        },
        data=file_path.read_bytes(),
        timeout=30,
    )
    risposta.raise_for_status()
    return risposta.json()["id"]


def crea_prodotto(
    titolo: str,
    descrizione: str,
    prezzo_regolare: str,
    categoria: str,
    percorsi_immagini: list[str],
    alt_immagini: list[str],
    frase_chiave_focus: str,
    titolo_seo: str,
    meta_description: str,
    percorso_categoria: list[str] | None = None,
) -> dict:
    """Create a WooCommerce product AS A DRAFT (title, description, price,
    category, images), with SEO and image ALT already set: it only remains to
    review and publish it from wp-admin or with `pubblica_prodotti` (see
    `prodotti_in_bozza`).

    `percorsi_immagini[0]` becomes the featured image, the others go in the
    gallery. `alt_immagini` must have one element for each image (same order as
    percorsi_immagini). The price must be written with a dot as the decimal
    separator. The response includes `avvisi_seo`: if not empty, the description
    does not yet respect the focus keyword density, the subheadings or the
    internal links - to be fixed before publishing.
    """
    if len(alt_immagini) != len(percorsi_immagini):
        raise ValueError(
            f"alt_immagini ({len(alt_immagini)} elements) must have the same "
            f"length as percorsi_immagini ({len(percorsi_immagini)} elements): "
            "one ALT per image, same order."
        )

    attachment_ids, errore = _carica_immagini(percorsi_immagini)
    if errore:
        return errore

    corpo = {
        "titolo": titolo,
        "descrizione": descrizione,
        "prezzo_regolare": prezzo_regolare,
        "categoria": categoria,
        **_percorso(percorso_categoria),
        "galleria_ids": attachment_ids[1:],
        "alt_immagini": dict(zip(attachment_ids, alt_immagini, strict=True)),
        "titolo_seo": titolo_seo,
        "meta_description": meta_description,
        "parola_chiave_focus": frase_chiave_focus,
    }
    if attachment_ids:
        # Without images the key must not be sent: a null is not an integer (400 from the plugin).
        corpo["immagine_evidenza_id"] = attachment_ids[0]

    risultato = _invia_creazione(corpo)
    if "errore" not in risultato:
        risultato["avvisi_seo"] = seo_tools.valida_contenuto_seo(descrizione, frase_chiave_focus)
    return risultato


def _percorso(percorso_categoria: list[str] | None) -> dict:
    """The category path (from the root to the product's category) to send to the
    plugin, or nothing if there is none: then the usual single category applies."""
    return {"percorso_categoria": list(percorso_categoria)} if percorso_categoria else {}


def verifica_categorie(percorsi: list[list[str]]) -> dict:
    """Ask the plugin what it would do with these category paths with respect to the
    site's tree: for each one the levels (esiste / da_creare / conflitto) and the
    errors, plus the names that appear in different places. Read-only: it creates nothing."""
    risposta = rest.post(
        "categorie/verifica",
        json={"percorsi": percorsi},
        timeout=30,
    )
    risposta.raise_for_status()
    return risposta.json()


def _carica_immagini(percorsi: list[str]) -> tuple[list[int], dict | None]:
    """Upload the images and return their ids, or a readable error."""
    try:
        return [_carica_immagine(percorso) for percorso in percorsi], None
    except FileNotFoundError as errore:
        return [], {
            "errore": f"Image not found: {errore.filename}. Paths must be given "
            "as they are on the computer where the MCP server runs.",
            "creato": False,
        }
    except requests.RequestException as errore:
        return [], {
            "errore": f"Uploading an image failed: {rest.dettaglio(errore)}",
            "creato": False,
        }


def _invia_creazione(corpo: dict) -> dict:
    """Send the creation request to the plugin: the response, or an error with
    WordPress's real message instead of a generic exception."""
    try:
        risposta = rest.post(
            "prodotti",
            json=corpo,
            timeout=60,
        )
        risposta.raise_for_status()
    except requests.RequestException as errore:
        return {
            "errore": f"Product creation failed: {rest.dettaglio(errore)}",
            "creato": False,
        }
    return risposta.json()


def crea_prodotto_variabile(
    titolo: str,
    descrizione: str,
    prezzo_regolare: str,
    categoria: str,
    percorsi_immagini: list[str],
    alt_immagini: list[str],
    frase_chiave_focus: str,
    titolo_seo: str,
    meta_description: str,
    attributi: dict[str, list[str]] | None = None,
    riga_varianti: str | None = None,
    anteprima: bool = True,
    percorso_categoria: list[str] | None = None,
) -> dict:
    """Create a VARIABLE WooCommerce product as a draft, with one variation for each
    combination of the attribute values, all at the same `prezzo_regolare` and
    without stock management. The attributes arrive in one of two ways (exactly
    one): `riga_varianti`, the text file's line read as it is, or `attributi`, a
    name -> values dictionary worked out by the assistant.

    With `anteprima=True` (default) NOTHING is written, not even images or
    category: the list of variations that would be created is returned. With
    `anteprima=False` it is really created.
    """
    if (attributi is None) == (riga_varianti is None):
        return {
            "errore": "Give the attributes in only one of the two ways: "
            "`attributi` or `riga_varianti`.",
            "creato": False,
        }
    if len(alt_immagini) != len(percorsi_immagini):
        return {
            "errore": f"alt_immagini ({len(alt_immagini)} elements) must be the same length "
            f"as percorsi_immagini ({len(percorsi_immagini)} elements).",
            "creato": False,
        }

    if riga_varianti is not None:
        letti = varianti.analizza_riga_varianti(riga_varianti)
        if letti["errori"]:
            return {
                "errore": "The variations line is not written in the expected format: "
                + " ".join(letti["errori"]),
                "formato": "varianti: Colore: Nero, Bianco | Memoria: 256 GB, 512 GB",
                "creato": False,
            }
        elenco = letti["attributi"]
        modalita = "riga"
    else:
        elenco = [{"nome": nome, "valori": valori} for nome, valori in attributi.items()]
        modalita = "attributi"

    corpo = {
        "tipo": "variable",
        "titolo": titolo,
        "descrizione": descrizione,
        "prezzo_regolare": prezzo_regolare,
        "categoria": categoria,
        "attributi": elenco,
        **_percorso(percorso_categoria),
        "titolo_seo": titolo_seo,
        "meta_description": meta_description,
        "parola_chiave_focus": frase_chiave_focus,
    }

    if anteprima:
        mancanti = [percorso for percorso in percorsi_immagini if not Path(percorso).is_file()]
        if mancanti:
            return {
                "errore": f"Image not found: {mancanti[0]}. Paths must be given "
                "as they are on the computer where the MCP server runs.",
                "creato": False,
            }
        risultato = _invia_creazione({**corpo, "solo_anteprima": True})
        if "errore" not in risultato:
            risultato["modalita"] = modalita
            risultato["immagini"] = len(percorsi_immagini)
            risultato["avvisi_seo"] = seo_tools.valida_contenuto_seo(
                descrizione, frase_chiave_focus
            ) + seo_varianti_tools.valida_testi_variabile(
                descrizione, titolo_seo, frase_chiave_focus, elenco
            )
            risultato["prossimo_passo"] = (
                "No product created. Show the user these variations. "
                "If you worked them out yourself from the text, wait for their ok; "
                "then call again with anteprima=False."
            )
        return risultato

    attachment_ids, errore = _carica_immagini(percorsi_immagini)
    if errore:
        return errore
    corpo["galleria_ids"] = attachment_ids[1:]
    corpo["alt_immagini"] = dict(zip(attachment_ids, alt_immagini, strict=True))
    if attachment_ids:
        corpo["immagine_evidenza_id"] = attachment_ids[0]
    risultato = _invia_creazione(corpo)
    if "errore" not in risultato:
        risultato["avvisi_seo"] = seo_tools.valida_contenuto_seo(
            descrizione, frase_chiave_focus
        ) + seo_varianti_tools.valida_testi_variabile(
            descrizione, titolo_seo, frase_chiave_focus, elenco
        )
    return risultato


def prodotti_in_bozza() -> list[dict]:
    """Products created as drafts, awaiting review/publication from
    wp-admin (most recent first)."""
    risposta = rest.get(
        "prodotti/bozze",
        timeout=10,
    )
    risposta.raise_for_status()
    return risposta.json()


def elenco_prodotti(ricerca: str = "", limite: int = 20) -> list[dict]:
    """WooCommerce catalog (title, sku, price, stock) via the push_contempt
    plugin's REST API (see includes/Rest/ProdottiController.php), so it also works
    where the DB is not reachable from outside (a customer's shared hosting, e.g.
    Altervista).

    `ricerca` filters by title (substring, case-insensitive); empty =
    all. Negative `limite` = no limit.
    """
    risposta = rest.get(
        "prodotti",
        params={"ricerca": ricerca, "limite": limite},
        timeout=10,
    )
    risposta.raise_for_status()
    return risposta.json()
