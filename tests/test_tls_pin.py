"""Certificate pinning (printfarm/tls_pin.py) against a real TLS server (the simulator's printer certificate): the
recorded certificate connects, any other is refused inside the handshake, before the client sends anything. Both
blocking sockets (MQTT, FTPS) and asyncio streams (the camera reader) are checked."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import socket
import ssl
import threading
from pathlib import Path

import pytest

from printfarm.tls_pin import PinMismatch, fingerprint, normalize, pinned_context

PEM = Path(__file__).parents[1] / "src/printfarm/simulator/assets/sim-printer.pem"


def sim_der() -> bytes:
    text = PEM.read_text()
    begin = text.index("-----BEGIN CERTIFICATE-----")
    end = text.index("-----END CERTIFICATE-----") + len("-----END CERTIFICATE-----")
    return ssl.PEM_cert_to_DER_cert(text[begin:end] + "\n")


def sim_fp() -> str:
    return fingerprint(sim_der())


class Server:
    """A TLS echo server with the simulator's certificate; records what clients sent."""

    def __init__(self):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(PEM)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]
        self.received: list[bytes] = []
        self.ctx = ctx
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with contextlib.suppress(OSError, ssl.SSLError), self.ctx.wrap_socket(conn, server_side=True) as s:
                data = s.recv(100)
                self.received.append(data)
                if data:
                    s.sendall(b"ok:" + data)

    def close(self):
        self.sock.close()


@pytest.fixture
def server():
    s = Server()
    yield s
    s.close()


def test_fingerprints_are_written_one_way():
    der = sim_der()
    fp = fingerprint(der)
    assert fp == normalize(hashlib.sha256(der).hexdigest().lower()) == normalize(fp.replace(":", ""))
    assert len(fp) == 95 and fp.count(":") == 31
    for bad in ("", "12:34", "ZZ" * 32):
        with pytest.raises(ValueError, match="64 hex digits"):
            normalize(bad)


def test_the_recorded_certificate_connects(server):
    with socket.create_connection(("127.0.0.1", server.port)) as raw, \
            pinned_context(sim_fp()).wrap_socket(raw, server_hostname="printer") as s:
        s.sendall(b"secret-code")
        assert s.recv(100) == b"ok:secret-code"


def test_another_certificate_is_refused_before_anything_is_sent(server):
    wrong = "AB:" * 31 + "AB"
    with socket.create_connection(("127.0.0.1", server.port)) as raw, pytest.raises(PinMismatch, match="changed"):
        pinned_context(wrong).wrap_socket(raw, server_hostname="printer")
    # handshake not finished on our side (do_handshake_on_connect=False): a write is refused too
    with socket.create_connection(("127.0.0.1", server.port)) as raw:
        s = pinned_context(wrong).wrap_socket(raw, server_hostname="printer", do_handshake_on_connect=False)
        with pytest.raises(PinMismatch):
            s.do_handshake()
        with pytest.raises((PinMismatch, ssl.SSLError, OSError)):
            s.sendall(b"secret-code")
    server.sock.settimeout(0.2)
    assert b"secret-code" not in b"".join(server.received)


async def test_asyncio_streams_are_pinned_too(server):
    r, w = await asyncio.open_connection("127.0.0.1", server.port, ssl=pinned_context(sim_fp()), server_hostname="printer")
    w.write(b"frame?")
    await w.drain()
    assert await r.read(100) == b"ok:frame?"
    w.close()
    with pytest.raises(PinMismatch):
        await asyncio.open_connection("127.0.0.1", server.port, ssl=pinned_context("CD" * 32), server_hostname="printer")


def test_without_a_fingerprint_it_still_encrypts(server):
    with socket.create_connection(("127.0.0.1", server.port)) as raw, \
            pinned_context("").wrap_socket(raw, server_hostname="printer") as s:
        assert s.version() is not None
        s.sendall(b"x")
        assert s.recv(10) == b"ok:x"


async def test_mqtt_never_sends_its_login_to_another_certificate(server):
    """aiomqtt / paho (the live printer connection): the CONNECT packet carries the access code as the password."""
    import aiomqtt

    async def login(fp: str) -> None:
        async with aiomqtt.Client("127.0.0.1", server.port, username="bblp", password="secret-code",
                                  tls_context=pinned_context(fp), timeout=2):
            pass

    with pytest.raises(Exception):                         # noqa: B017 - aiomqtt wraps the SSL error in MqttError
        await login("AB" * 32)
    await asyncio.sleep(0.3)
    assert not any(b"secret-code" in r for r in server.received)        # nothing reached the impostor
    with pytest.raises(Exception):                         # noqa: B017 - the echo server is no MQTT broker
        await login(sim_fp())
    await asyncio.sleep(0.3)
    sent = b"".join(server.received)
    assert sent[:1] == b"\x10" and b"secret-code" in sent                # the real printer gets CONNECT + password
