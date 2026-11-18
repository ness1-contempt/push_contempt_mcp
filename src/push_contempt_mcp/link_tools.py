"""Links in a product's description: thin client of the push_contempt plugin's
REST API (see includes/Rest/LinkProdottoController.php), same pattern as
seo_tools.py. Read-only: the plugin knows the site's domain and splits the links
into internal, external and other.
"""

import requests

from push_contempt_mcp import rest


def _get(percorso: str, params: dict) -> requests.Response:
    return rest.get(percorso, params=params, timeout=60)


def analizza_link_prodotti(stato: str = "publish", solo_senza_link_in_uscita: bool = False) -> dict:
    """Summary of the links of all products in a single call: for each one the
    totals (interni, esterni, ha_link_in_uscita), not the addresses. At the top
    how many products were analyzed, how many without outgoing links and how many
    without internal links. `stato`: publish, draft or any."""
    if stato not in ("publish", "draft", "any"):
        return {"errore": 'The status must be one of "publish", "draft" and "any".'}
    risposta = _get(
        "link/prodotti",
        # requests would send "True"/"False", which the plugin does not read as a boolean.
        {
            "stato": stato,
            "solo_senza_link_in_uscita": "true" if solo_senza_link_in_uscita else "false",
        },
    )
    if risposta.status_code == 501:
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    return risposta.json()


def analizza_link_prodotto(prodotto_id: int) -> dict:
    """Links in a product's long description, split into internal (same
    domain as the site, or relative), external (other domain) and other (anchors,
    mailto, tel), with the totals and `ha_link_in_uscita`."""
    risposta = _get("link/prodotto", {"id": prodotto_id})
    if risposta.status_code in (404, 501):
        return {"errore": rest.messaggio(risposta)}
    risposta.raise_for_status()
    return risposta.json()
