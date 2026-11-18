import pytest

from push_contempt_mcp.connessione import verifica_tls


def test_i_certificati_si_verificano_di_base():
    assert verifica_tls() is True


@pytest.mark.parametrize("valore", ["0", "false", "FALSE", "no", " 0 "])
def test_si_spegne_solo_esplicitamente(monkeypatch, valore):
    monkeypatch.setenv("WP_VERIFY_TLS", valore)
    assert verifica_tls() is False


@pytest.mark.parametrize("valore", ["1", "true", "yes", ""])
def test_ogni_altro_valore_lascia_la_verifica(monkeypatch, valore):
    monkeypatch.setenv("WP_VERIFY_TLS", valore)
    assert verifica_tls() is True
