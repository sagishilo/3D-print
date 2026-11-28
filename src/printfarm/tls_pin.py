"""Certificate pinning for the printers' TLS services (MQTT 8883, FTPS 990, camera 6000).

A Bambu printer presents its own certificate, which no public authority signs, so a normal check cannot tell the
real printer from another device on the Wi-Fi that answers on its address. Without a check, the LAN access code
(sent at every MQTT, FTPS and camera login) would go to whoever answers. Pinning closes that: the first time the
printer is connected (scripts/connect_printers.py, on the LAN, with the printer in front of you) its certificate's
SHA-256 fingerprint is recorded, and every later TLS handshake must present exactly that certificate. The check runs
inside the handshake, before a single byte of the session (and so before the access code) is sent; a different
certificate fails with PinMismatch and the connection is closed.

``pinned_context("")`` (no fingerprint recorded) keeps the old behaviour: encrypted, but the printer is not verified.
"""

from __future__ import annotations

import hashlib
import re
import ssl

_HEX = re.compile(r"^[0-9A-F]{64}$")


class PinMismatch(ssl.SSLError):
    """The peer's certificate is not the one recorded for this printer: refuse to talk to it."""


def normalize(fp: str) -> str:
    """'ab:cd:...' / 'ABCD...' -> 'AB:CD:...' (64 hex digits). Raises ValueError for anything else."""
    raw = re.sub(r"[\s:]", "", fp or "").upper()
    if not _HEX.match(raw):
        raise ValueError("a certificate fingerprint is 64 hex digits (SHA-256), e.g. AB:CD:...")
    return ":".join(raw[i:i + 2] for i in range(0, 64, 2))


def fingerprint(der: bytes) -> str:
    """The SHA-256 fingerprint of a DER certificate, as 'AB:CD:...'."""
    return normalize(hashlib.sha256(der).hexdigest())


def _check(ctx: ssl.SSLContext, der: bytes | None) -> None:
    want = getattr(ctx, "pin", "")
    if not want:
        return
    got = fingerprint(der) if der else "none"
    if got != want:
        raise PinMismatch(f"the printer's certificate changed (expected {want[:17]}…, got {got[:17]}…): not "
                          "connecting. If the printer was reset or replaced, record it again on the LAN "
                          "(python scripts/connect_printers.py)")


class _PinnedSocket(ssl.SSLSocket):
    """Blocking sockets (paho-mqtt, ftplib): checked right after the handshake, and before any write."""

    _pin_ok = False

    def do_handshake(self, *args, **kwargs):
        super().do_handshake(*args, **kwargs)
        self._verify_pin()

    def _verify_pin(self) -> None:
        if not self._pin_ok:
            _check(self.context, self.getpeercert(binary_form=True))
            self._pin_ok = True

    def send(self, *args, **kwargs):
        self._verify_pin()
        return super().send(*args, **kwargs)

    def sendall(self, *args, **kwargs):
        self._verify_pin()
        return super().sendall(*args, **kwargs)

    def write(self, *args, **kwargs):
        self._verify_pin()
        return super().write(*args, **kwargs)


class _PinnedObject(ssl.SSLObject):
    """asyncio connections (the camera reader): checked right after the handshake, and before any write."""

    _pin_ok = False

    def do_handshake(self):
        super().do_handshake()
        self._verify_pin()

    def _verify_pin(self) -> None:
        if not self._pin_ok:
            _check(self.context, self.getpeercert(binary_form=True))
            self._pin_ok = True

    def write(self, data):
        self._verify_pin()
        return super().write(data)


class PinnedContext(ssl.SSLContext):
    sslsocket_class = _PinnedSocket
    sslobject_class = _PinnedObject
    pin = ""


def pinned_context(fp: str = "", *, max_tls12: bool = False) -> ssl.SSLContext:
    """A client context for a printer: TLS always; the printer verified by its recorded fingerprint when there is one
    (its certificate is self-issued, so the usual chain and host-name checks cannot apply)."""
    ctx = PinnedContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    if max_tls12:
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    ctx.pin = normalize(fp) if fp else ""
    return ctx
