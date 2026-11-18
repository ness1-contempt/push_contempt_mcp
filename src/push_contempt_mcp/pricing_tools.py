"""Bulk price update: thin client of the push_contempt plugin's REST API
(see includes/Rest/PrezziController.php) - same principle as
inventory_tools.py.

The write goes through WooCommerce's native API (set_regular_price()->save())
on the plugin side, which keeps _price, the active sale and the lookup table
consistent by itself. The object cache
(WooCommerce internal data) updates itself through the native hooks, BUT the
page cache (already rendered HTML, served to visitors) does not: verified live
that without cache_tools.purga_cache() the frontend keeps showing the old price
even with the DB already correct - server.py always calls the purge after this
tool, and it must stay that way.
"""

from push_contempt_mcp import rest


def calcola_aggiornamento_prezzi(
    categoria: str, percentuale: float | None = None, delta: float | None = None
) -> dict:
    """Simple products of a category (slug) with their current price and the
    calculated one (percentage, e.g. 10/-15, or a fixed delta in currency,
    e.g. -5: specify only one). Read-only - to be reviewed by the user
    before calling applica_aggiornamento_prezzi. The category's variable
    products are listed separately, excluded from the calculation.
    """
    risposta = rest.get(
        "prezzi/calcola",
        params={"categoria": categoria, "percentuale": percentuale, "delta": delta},
        timeout=10,
    )
    risposta.raise_for_status()
    return risposta.json()


def applica_aggiornamento_prezzi(aggiornamenti: list[dict]) -> dict:
    """Write the new prices (approved list, same shape as the output of
    calcola_aggiornamento_prezzi: each element needs `id` and
    `prezzo_regolare_nuovo`).
    """
    risposta = rest.post(
        "prezzi/applica",
        json={"aggiornamenti": aggiornamenti},
        timeout=30,
    )
    risposta.raise_for_status()
    return risposta.json()
