"""Stock alerts: thin client of the push_contempt plugin's REST API.

The logic (threshold, what counts as "out of stock", whether stock
management is on or not) lives in the PHP plugin
(push_contempt/includes/Rest/ScorteController.php), which uses WooCommerce's
native API and the WordPress DB without needing the DB to be reachable from
outside. This module just calls that REST API via Application Password - no
business logic here, to avoid maintaining it twice in two languages.
"""

from push_contempt_mcp import rest


def prodotti_sotto_scorta(soglia: float = 5) -> list[dict]:
    """Published products out of stock or with stock below `soglia` (only those
    with stock management on in WooCommerce), via the push_contempt plugin's
    REST API. Out-of-stock first, then by increasing stock.
    """
    risposta = rest.get(
        "scorte",
        params={"soglia": soglia},
        timeout=10,
    )
    risposta.raise_for_status()
    return risposta.json()
