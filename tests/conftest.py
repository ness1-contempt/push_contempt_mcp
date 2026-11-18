import pytest


@pytest.fixture(autouse=True)
def _senza_rete_per_le_categorie(monkeypatch):
    """La scansione delle cartelle confronta le categorie col sito: nei test non si
    chiama mai il sito vero. Ogni percorso risulta tutto da creare; i test che
    vogliono un'altra risposta sostituiscono questa funzione."""
    from push_contempt_mcp import product_tools

    def finta(percorsi):
        return {
            "percorsi": [
                {
                    "percorso": p,
                    "livelli": [
                        {
                            "nome": n,
                            "stato": "da_creare",
                            "id": None,
                            "percorso": " > ".join(p[: i + 1]),
                        }
                        for i, n in enumerate(p)
                    ],
                    "errori": [],
                }
                for p in percorsi
            ],
            "conflitti_tra_percorsi": [],
            "conflitti": [],
        }

    monkeypatch.setattr(product_tools, "verifica_categorie", finta)


@pytest.fixture(autouse=True)
def _lingua_inglese(monkeypatch):
    """The tests expect the default language (English) even if the developer's .env sets
    PUSH_CONTEMPT_LANG=it; the tests on Italian set it themselves."""
    monkeypatch.setenv("PUSH_CONTEMPT_LANG", "en")


@pytest.fixture(autouse=True)
def _verifica_tls_di_base(monkeypatch):
    """The developer's .env may turn TLS verification off locally: tests use the default."""
    monkeypatch.delenv("WP_VERIFY_TLS", raising=False)
