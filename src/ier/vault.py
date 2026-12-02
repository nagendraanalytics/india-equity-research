"""Encrypts customers' broker keys before they are stored. The key lives in IER_VAULT_KEY (never in the database)."""
from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken


class VaultError(RuntimeError):
    pass


def _fernet() -> Fernet:
    key = os.environ.get("IER_VAULT_KEY", "").strip()
    if not key:
        raise VaultError("IER_VAULT_KEY is not set")
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError):
        raise VaultError("IER_VAULT_KEY is not a valid key") from None


def configured() -> bool:
    try:
        _fernet()
    except VaultError:
        return False
    return True


def seal(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def unseal(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise VaultError("stored value cannot be read with this key") from None
