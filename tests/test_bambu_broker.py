"""The Bambu adapter against a broker that behaves like a Bambu printer's (A1 / A1 mini in LAN Only + Developer Mode):
MQTT 3.1.1 over TLS, CONNACK and SUBACK as usual, a status report in answer to ``pushall``, and **no PUBACK** for
QoS 1 publishes. Our simulator runs on Mosquitto, which always acknowledges, so it could not show that waiting for a
PUBACK dropped every real session after 10 s ("Operation timed out") before the first report."""

from __future__ import annotations

import asyncio
import json
import struct

import pytest
from test_tls_pin import sim_fp

from printfarm.config import printer_cfg
from printfarm.simulator.assets import server_tls_context

SERIAL = "03919D521701988"
REPORT = {"print": {"command": "push_status", "gcode_state": "IDLE", "mc_percent": 0, "nozzle_temper": 24.5,
                    "bed_temper": 23.0, "ams": {"ams": [{"id": "0", "tray": [
                        {"id": "0", "tray_type": "PLA", "tray_color": "000000FF", "remain": 90}]}]}}}


def _packet(kind: int, body: bytes) -> bytes:
    n, length = len(body), bytearray()
    while True:
        byte, n = n % 128, n // 128
        length.append(byte | (0x80 if n else 0))
        if not n:
            return bytes([kind]) + bytes(length) + body


def _publish(topic: str, payload: bytes) -> bytes:
    t = topic.encode()
    return _packet(0x30, struct.pack(">H", len(t)) + t + payload)


class BambuLikeBroker:
    def __init__(self):
        self.requests: list[tuple[int, dict]] = []      # (qos, body) of what the client published
        self.pubacks_sent = 0

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._client, "127.0.0.1", 0, ssl=server_tls_context())
        return self.server.sockets[0].getsockname()[1]

    async def _read(self, r: asyncio.StreamReader) -> tuple[int, bytes]:
        head = (await r.readexactly(1))[0]
        mult, length = 1, 0
        while True:
            b = (await r.readexactly(1))[0]
            length += (b & 0x7F) * mult
            mult *= 128
            if not b & 0x80:
                break
        return head, await r.readexactly(length)

    async def _client(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            while True:
                head, body = await self._read(r)
                kind = head >> 4
                if kind == 1:                                   # CONNECT
                    w.write(_packet(0x20, b"\x00\x00"))
                elif kind == 8:                                 # SUBSCRIBE
                    w.write(_packet(0x90, body[:2] + b"\x00"))
                elif kind == 3:                                 # PUBLISH: never acknowledged, as on the printers
                    qos = (head >> 1) & 3
                    tlen = struct.unpack(">H", body[:2])[0]
                    payload = body[2 + tlen + (2 if qos else 0):]
                    req = json.loads(payload)
                    self.requests.append((qos, req))
                    if req.get("pushing", {}).get("command") == "pushall":
                        w.write(_publish(f"device/{SERIAL}/report", json.dumps(REPORT).encode()))
                elif kind == 12:                                # PINGREQ
                    w.write(b"\xd0\x00")
                elif kind == 14:                                # DISCONNECT
                    break
                await w.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            w.close()


async def test_the_adapter_reads_reports_from_a_broker_that_never_sends_puback(monkeypatch):
    from printfarm.agents.telemetry.adapters import make_adapter

    broker = BambuLikeBroker()
    port = await broker.start()
    monkeypatch.setenv("BAMBU_CODE_TEST", "12345678")
    cfg = printer_cfg({"id": "bambu-a1", "vendor": "bambu", "model": "a1", "host": "127.0.0.1", "port": port,
                       "serial": SERIAL, "access_code_env": "BAMBU_CODE_TEST", "nozzle_mm": 0.4, "ams_slots": 4,
                       "ams_filaments": ["PLA/black"], "tls_fingerprint": sim_fp()})
    states, links = [], []

    async def on_state(s):
        states.append(s)

    async def on_connection(up):
        links.append(up)

    adapter = make_adapter(cfg, on_state=on_state, on_connection=on_connection)
    task = asyncio.create_task(adapter.run())
    try:
        for _ in range(100):                                    # 5 s: the old code needed 10 s just to fail
            if states:
                break
            await asyncio.sleep(0.05)
        assert states, f"no status report; the session was stuck {adapter.stage!r}"
        assert adapter.stage == "reading reports" and links == [True]
        assert states[-1].nozzle_temp == 24.5 and adapter.raw["gcode_state"] == "IDLE"
        assert [q for q, _ in broker.requests] == [0, 0]       # pushall and get_version, both QoS 0
        assert broker.requests[0][1]["pushing"]["command"] == "pushall"
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        broker.server.close()
