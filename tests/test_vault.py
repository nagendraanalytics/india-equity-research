import pytest
from cryptography.fernet import Fernet

from ier import vault


def test_round_trip_and_the_stored_text_is_not_the_secret(monkeypatch):
    monkeypatch.setenv("IER_VAULT_KEY", Fernet.generate_key().decode())
    token = vault.seal("my-kite-secret")
    assert "my-kite-secret" not in token
    assert vault.unseal(token) == "my-kite-secret"


def test_not_configured_without_a_key(monkeypatch):
    monkeypatch.delenv("IER_VAULT_KEY", raising=False)
    assert vault.configured() is False
    with pytest.raises(vault.VaultError):
        vault.seal("x")


def test_a_bad_key_is_reported_as_not_configured(monkeypatch):
    monkeypatch.setenv("IER_VAULT_KEY", "not-a-key")
    assert vault.configured() is False


def test_a_token_sealed_with_another_key_cannot_be_read(monkeypatch):
    monkeypatch.setenv("IER_VAULT_KEY", Fernet.generate_key().decode())
    token = vault.seal("abc")
    monkeypatch.setenv("IER_VAULT_KEY", Fernet.generate_key().decode())
    with pytest.raises(vault.VaultError):
        vault.unseal(token)
