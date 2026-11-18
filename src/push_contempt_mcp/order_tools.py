"""WooCommerce order lookup: thin client of the push_contempt plugin's REST API
(see includes/Rest/OrdiniController.php). Read-only.

Same approach as sales_tools.py/inventory_tools.py: filters, statuses and data
format live in the PHP plugin, here the endpoint is just called.
"""

from push_contempt_mcp import rest


def _get(percorso: str, params: dict | None = None) -> dict:
    risposta = rest.get(percorso, params=params, timeout=15)
    # On 400/404 the plugin explains the reason (e.g. the list of valid statuses):
    # it is passed on as it is, not the generic "400 Client Error".
    if risposta.status_code in (400, 404):
        raise ValueError(rest.messaggio(risposta))
    risposta.raise_for_status()
    return risposta.json()


def lista_ordini(
    stato: str = "",
    ultime_ore: int | None = None,
    piu_vecchi_di_ore: int | None = None,
    da: str | None = None,
    a: str | None = None,
    ordina: str = "desc",
    limite: int = 50,
) -> dict:
    """List of WooCommerce orders, filterable by status and time window.

    `stato`: one or more WooCommerce statuses separated by commas, with the native
    slug (there is no "fulfilled" status): pending (awaiting payment),
    processing, on-hold, completed, cancelled, refunded, failed. Empty = all
    statuses.
    `ultime_ore`: only orders created in the last N hours (24 = last day).
    `piu_vecchi_di_ore`: only orders created more than N hours ago.
    `da`/`a`: bounds (YYYY-MM-DD or YYYY-MM-DDTHH:MM, site time zone); `a` with a
    date only includes the whole day. Date filters combine (intersection).
    `ordina`: "desc" (most recent first) or "asc".

    Returns totale_trovati (also beyond `limite`, maximum 200) and, for each
    order, number, status, date, total, payment, city and products: no personal
    data other than the city. For the details of an order use dettaglio_ordine.
    """
    return _get(
        "ordini",
        {
            "stato": stato,
            "ultime_ore": ultime_ore,
            "piu_vecchi_di_ore": piu_vecchi_di_ore,
            "da": da,
            "a": a,
            "ordina": ordina,
            "limite": limite,
        },
    )


def dettaglio_ordine(ordine_id: int) -> dict:
    """Complete detail of an order: lines with product id, amounts (subtotal,
    discount, shipping, taxes), payment and completion dates, shipping method,
    customer note and the customer's PERSONAL DATA (name, email, phone,
    addresses). Use it only when really needed.
    """
    return _get(f"ordini/{int(ordine_id)}")
