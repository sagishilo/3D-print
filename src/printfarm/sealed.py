"""Sealed boxes: a secret (a printer's LAN access code) encrypted to one recipient's public key, so only that recipient
can read it. The gateway seals what the owner types in Settings for telemetry, the only service that talks to printers;
the bus, the outboxes, the audit log and the database only ever hold the sealed text.

Each seal uses a fresh (ephemeral) X25519 key pair: the shared secret with the recipient's key goes through HKDF-SHA256
(bound to both public keys) to an AES-256-GCM key; a random 96-bit nonce; the version string is the associated data.
Sealed text: "pf1." + base64url(ephemeral public key ‖ nonce ‖ ciphertext and tag).
"""

from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = "pf1"
_INFO = b"printfarm sealed box v1"
_RAW = serialization.Encoding.Raw


class SealError(ValueError):
    """Not a sealed text, or not sealed for this key (or changed on the way)."""


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def new_private_key() -> bytes:
    """A new X25519 private key (32 raw bytes): keep it secret, on the recipient's own disk."""
    return X25519PrivateKey.generate().private_bytes(_RAW, serialization.PrivateFormat.Raw, serialization.NoEncryption())


def public_key(private: bytes) -> str:
    """The public key that goes with a private key, as text (base64url) others seal to."""
    return _b64e(X25519PrivateKey.from_private_bytes(private).public_key().public_bytes(_RAW, serialization.PublicFormat.Raw))


def _key(shared: bytes, eph: bytes, recipient: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_INFO + eph + recipient).derive(shared)


def seal(recipient_public: str, secret: str) -> str:
    """Encrypt `secret` so only the holder of the private key behind `recipient_public` can read it."""
    try:
        rpub = _b64d(recipient_public)
        recipient = X25519PublicKey.from_public_bytes(rpub)
    except ValueError as exc:
        raise SealError("not an X25519 public key") from exc
    eph_key = X25519PrivateKey.generate()
    eph = eph_key.public_key().public_bytes(_RAW, serialization.PublicFormat.Raw)
    nonce = os.urandom(12)
    ct = AESGCM(_key(eph_key.exchange(recipient), eph, rpub)).encrypt(nonce, secret.encode(), VERSION.encode())
    return f"{VERSION}.{_b64e(eph + nonce + ct)}"


def open_sealed(private: bytes, sealed: str) -> str:
    """The secret inside a sealed text; SealError when it is not one, is for another key, or was changed."""
    version, _, body = sealed.partition(".")
    if version != VERSION or not body:
        raise SealError("not a sealed text")
    try:
        raw = _b64d(body)
    except ValueError as exc:
        raise SealError("not a sealed text") from exc
    if len(raw) < 32 + 12 + 16:
        raise SealError("not a sealed text")
    eph, nonce, ct = raw[:32], raw[32:44], raw[44:]
    key = X25519PrivateKey.from_private_bytes(private)
    me = key.public_key().public_bytes(_RAW, serialization.PublicFormat.Raw)
    try:
        shared = key.exchange(X25519PublicKey.from_public_bytes(eph))
        return AESGCM(_key(shared, eph, me)).decrypt(nonce, ct, VERSION.encode()).decode()
    except (InvalidTag, ValueError) as exc:
        raise SealError("cannot open: sealed for another key, or changed on the way") from exc
