"""Encryption of access record values: an envelope over AES-256-GCM.

The guarantee in one sentence, and it must not be stretched: encryption makes a database copy, a
dump or a backup useless when it leaves **without** the master key. It does not protect from
someone who got the working application or the machine — the application is the key's
legitimate holder.

The envelope: every record has its own data key, wrapped by the master key and kept in the
record's own row. Rotating the master key rewraps the short keys and **does not touch the values**,
and a compromised data key costs one record.

The value format in the column is ``v1.<key version>.<base64url(nonce ‖ ciphertext ‖ tag)>``. The
prefix doubles as the «encrypted» mark: values without it are read as plaintext, so encryption is
switched on over a live database without a data migration.

The binding (AAD) is ``core_connectors_access | record id | field key | key version``: moving a
value to another record or another field breaks the tag check. Fernet won't do for this — it has
no associated data at all, which was checked against its source.

The master key's version is derived from the key itself (the first bytes of SHA-256), so a swapped
key shows at once and gives the status «not decryptable» instead of garbage. Rotation with overlap
(the old key next to the new one) rests on the same derivation — today an installation holds one
key, and ``_master_keys`` returns a dictionary of one entry.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from src.core.config import get_config
from src.modules.core_connectors.errors import AccessUndecryptable

CIPHER_VERSION = "v1"
TABLE = "core_connectors_access"

_NONCE_BYTES = 12
_KEY_BYTES = 32
_VERSION_CHARS = 8
_DATA_KEY_FIELD = "__data_key__"  # the envelope's «field»: the record's key is bound by it too


def _decode_key(raw: str) -> bytes:
    """The master key from the environment. A malformed key is «not decryptable» too: the record
    gets a status and a reason instead of failing the request — otherwise a typo in ``.env`` would
    take down the whole page."""
    try:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    except (binascii.Error, ValueError) as exc:
        raise AccessUndecryptable(f"SECRETS_KEY does not read as base64url: {exc}") from exc
    if len(key) != _KEY_BYTES:
        raise AccessUndecryptable(
            f"SECRETS_KEY: expected {_KEY_BYTES} bytes in base64url, got {len(key)}"
        )
    return key


def _key_version(key: bytes) -> str:
    return hashlib.sha256(key).hexdigest()[:_VERSION_CHARS]


def configured_master_key() -> str:
    """The installation's master key as a string — the layer's only link to the configuration.

    A separate function, because replacing it in a test is the only honest way to say «no key»:
    ``Config`` has ``env_ignore_empty`` on, and an empty environment variable does not override the
    value but falls back to the line from ``.env``.
    """
    return get_config().secrets_key.strip()


def _master_keys() -> dict[str, bytes]:
    """The installation's master keys, ``version → key``. Empty = encryption off."""
    raw = configured_master_key()
    if not raw:
        return {}
    key = _decode_key(raw)
    return {_key_version(key): key}


def encryption_enabled() -> bool:
    """Whether a master key is set. Empty is a legitimate state, not a startup error."""
    return bool(configured_master_key())


def master_key_version() -> str:
    """The current master key's version — the only thing about it that may go to the log."""
    keys = _master_keys()
    return next(iter(keys), "")


def generate_master_key() -> str:
    """A new master key in the form it is put into ``.env``."""
    return base64.urlsafe_b64encode(os.urandom(_KEY_BYTES)).decode().rstrip("=")


def _current_master() -> tuple[str, bytes]:
    keys = _master_keys()
    if not keys:
        raise AccessUndecryptable("The master key is not set (SECRETS_KEY is empty)")
    version = next(iter(keys))
    return version, keys[version]


def _master_by_version(version: str) -> bytes:
    key = _master_keys().get(version)
    if key is None:
        raise AccessUndecryptable(
            f"The master key of version {version!r} is unavailable: no key, or another one"
        )
    return key


def _aad(access_id: int, field_key: str, key_version: str) -> bytes:
    return f"{TABLE}|{access_id}|{field_key}|{key_version}".encode()


def _seal(key: bytes, plain: str, aad: bytes, key_version: str) -> str:
    nonce = os.urandom(_NONCE_BYTES)
    sealed = nonce + AESGCM(key).encrypt(nonce, plain.encode(), aad)
    payload = base64.urlsafe_b64encode(sealed).decode().rstrip("=")
    return f"{CIPHER_VERSION}.{key_version}.{payload}"


def _open(key: bytes, stored: str, aad: bytes) -> str:
    _, _, payload = stored.split(".", 2)
    sealed = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
    nonce, ciphertext = sealed[:_NONCE_BYTES], sealed[_NONCE_BYTES:]
    return AESGCM(key).decrypt(nonce, ciphertext, aad).decode()


def is_encrypted(stored: str) -> bool:
    """Whether a value is encrypted (by the format's prefix); anything else is plaintext."""
    return stored.startswith(f"{CIPHER_VERSION}.")


def stored_key_version(stored: str) -> str:
    """The master key version a value was sealed with."""
    return stored.split(".", 2)[1]


def new_data_key() -> tuple[str, str]:
    """The data key of a new record: wrapped by the master key + that master key's version."""
    version, master = _current_master()
    data_key = os.urandom(_KEY_BYTES)
    aad = f"{TABLE}|{_DATA_KEY_FIELD}|{version}".encode()
    return _seal(master, base64.urlsafe_b64encode(data_key).decode(), aad, version), version


def unwrap_data_key(wrapped: str, key_version: str) -> bytes:
    """Unwrap a record's key with its master key. Any failure is ``AccessUndecryptable``."""
    master = _master_by_version(key_version)
    aad = f"{TABLE}|{_DATA_KEY_FIELD}|{key_version}".encode()
    try:
        return base64.urlsafe_b64decode(_open(master, wrapped, aad))
    except (InvalidTag, ValueError, IndexError) as exc:
        raise AccessUndecryptable(f"The record's key does not unwrap: {exc}") from exc


def encrypt_value(
    plain: str, *, data_key: bytes, access_id: int, field_key: str, key_version: str
) -> str:
    """Seal the value of a record's field. An empty string stays empty — there is nothing to seal."""
    if not plain:
        return ""
    return _seal(data_key, plain, _aad(access_id, field_key, key_version), key_version)


def decrypt_value(stored: str, *, data_key: bytes, access_id: int, field_key: str) -> str:
    """Unseal the value of a field. Plaintext (no prefix) is returned as it is — that is how
    encryption is switched on over a live database without a data migration.

    The version for the binding is taken from **the value itself**, not from the record's row:
    rotating the master key rewraps the record's key and changes its ``key_version``, while the
    values stay sealed with the same data key and with their own version in the associated data.
    """
    if not stored or not is_encrypted(stored):
        return stored
    try:
        return _open(data_key, stored, _aad(access_id, field_key, stored_key_version(stored)))
    except (InvalidTag, ValueError, IndexError) as exc:
        raise AccessUndecryptable(f"The value {field_key!r} does not decrypt: {exc}") from exc


__all__ = [
    "CIPHER_VERSION",
    "configured_master_key",
    "encryption_enabled",
    "master_key_version",
    "generate_master_key",
    "is_encrypted",
    "stored_key_version",
    "new_data_key",
    "unwrap_data_key",
    "encrypt_value",
    "decrypt_value",
]
