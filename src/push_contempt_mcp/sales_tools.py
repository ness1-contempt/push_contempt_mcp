"""Sales report by product: thin client of the push_contempt plugin's REST API
(see includes/Rest/VenditeController.php) - same principle as
inventory_tools.py: the logic lives in the PHP plugin, not here.
"""

from push_contempt_mcp import rest


def report_vendite_prodotti(periodo: str = "1_mese") -> dict:
    """Sales report by product for one of the preset periods
    (1_mese/3_mesi/6_mesi/1_anno), via the push_contempt plugin's REST API:
    best sellers with quantity and net revenue, plus the published products
    never sold (over the shop's whole history).
    """
    risposta = rest.get(
        "vendite",
        params={"periodo": periodo},
        timeout=10,
    )
    risposta.raise_for_status()
    return risposta.json()
