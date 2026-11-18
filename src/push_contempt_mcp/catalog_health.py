"""Catalog health check: thin client of the push_contempt plugin's REST API
(see includes/Rest/SaluteCatalogoController.php and
includes/CatalogHealth.php) - same principle as inventory_tools.py.
"""

from push_contempt_mcp import rest


def controllo_salute_catalogo(soglia_descrizione: int = 50) -> list[dict]:
    """Published products with at least one of these problems: no featured
    image, no category, missing/zero/invalid price (simple products only),
    description shorter than `soglia_descrizione` characters (HTML tags not
    counted), via the push_contempt plugin's REST API.
    """
    risposta = rest.get(
        "salute-catalogo",
        params={"soglia_descrizione": soglia_descrizione},
        timeout=10,
    )
    risposta.raise_for_status()
    return risposta.json()
