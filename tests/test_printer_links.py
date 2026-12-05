"""M3: a printer's address and access code from Settings. The code is sealed by the gateway to telemetry's public key
(printfarm/sealed.py) and never appears in clear on the bus, in the audit log, in events or in API answers; an address
off the local network is refused; a printer with another certificate is refused unless the owner is next to it; and
nothing is saved unless every step of the check passes. The Postgres part runs when TEST_DATABASE_URL is set."""

from __future__ import annotations

import asyncio
import json
import os
from types import SimpleNamespace

import pytest

from printfarm.agents.telemetry import link, links
from printfarm.config import PrinterCfg
from printfarm.sealed import SealError, new_private_key, open_sealed, public_key, seal

DB_URL = os.getenv("TEST_DATABASE_URL")
CODE = "a1B2c3D4"


def cfg(**kw) -> PrinterCfg:
    base = dict(id="bambu-a1", vendor="bambu", bed_mm=(256, 256), nozzle_mm=0.4, material="PLA", color="black",
                host="10.0.0.8", serial="0309DA000000001", access_code_env="NO_SUCH_ENV_FOR_TESTS",
                tls_fingerprint="aa" * 32)
    return PrinterCfg(**{**base, **kw})


# ---------------------------------------------------------------- sealing


def test_a_sealed_code_opens_only_with_telemetrys_key():
    key = new_private_key()
    sealed = seal(public_key(key), CODE)
    assert sealed.startswith("pf1.") and CODE not in sealed
    assert open_sealed(key, sealed) == CODE
    assert seal(public_key(key), CODE) != sealed                       # a fresh key pair each time: nothing repeats
    with pytest.raises(SealError):
        open_sealed(new_private_key(), sealed)                           # another key
    tampered = sealed[:-2] + ("A" if sealed[-2] != "A" else "B") + sealed[-1]
    with pytest.raises(SealError):
        open_sealed(key, tampered)
    with pytest.raises(SealError):
        open_sealed(key, "pf0." + sealed[4:])


def test_the_code_typed_in_settings_wins_and_is_never_printed():
    c = cfg(code=CODE)
    assert c.access_code() == CODE and CODE not in repr(c)
    assert cfg().access_code() == ""


# ---------------------------------------------------------------- overrides over the fleet file


def settings_row(key: bytes, **kw) -> dict:
    return {"source": "settings", "host": "10.0.0.9", "code_sealed": seal(public_key(key), CODE),
            "tls_fingerprint": "bb" * 32, "ftp_tls_fingerprint": "", "config_host": "10.0.0.8",
            "config_fingerprint": "aa" * 32, "camera_fingerprint": "cc" * 32, **kw}


def test_an_address_saved_in_settings_is_used_until_the_fleet_file_changes():
    key = new_private_key()
    c = cfg()
    assert links.apply(c, None, key) == (c, "")
    assert links.apply(c, {"source": "config", "host": "x"}, key) == (c, "")
    applied, note = links.apply(c, settings_row(key), key)
    assert (applied.host, applied.access_code(), applied.tls_fingerprint, note) == ("10.0.0.9", CODE, "bb" * 32, "")
    # scripts/connect_printers.py ran again (a new IP or certificate in the file): the file wins
    moved, note = links.apply(cfg(host="10.0.0.20"), settings_row(key), key)
    assert moved.host == "10.0.0.20" and "fleet file changed" in note
    # the key was lost (a new volume): the address still applies, the code falls back to cameras.env
    other, note = links.apply(c, settings_row(new_private_key()), key)
    assert other.host == "10.0.0.9" and other.access_code() == "" and "cannot be opened" in note


def test_the_camera_file_holds_only_printers_saved_in_settings(tmp_path):
    key = new_private_key()
    applied, _ = links.apply(cfg(), settings_row(key), key)
    cfgs = {"bambu-a1": applied, "bambu-a1-mini": cfg(id="bambu-a1-mini"), "sim": cfg(id="sim", simulated=True)}
    entries = links.camera_entries(cfgs, {"bambu-a1": settings_row(key), "sim": settings_row(key)})
    assert entries == {"bambu-a1": {"host": "10.0.0.9", "port": 6000, "code": CODE, "fingerprint": "cc" * 32}}
    path = tmp_path / "links" / "cameras.json"
    assert links.write_cameras(entries, str(path))
    assert json.loads(path.read_text()) == entries


def test_the_key_is_made_once_and_kept(tmp_path):
    path = tmp_path / "keys" / "link.key"
    first = links.load_or_create_key(str(path))
    assert len(first) == 32 and path.read_bytes() == first
    assert links.load_or_create_key(str(path)) == first
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0                          # only telemetry's user reads it


# ---------------------------------------------------------------- the check


class FakeAdapter:
    """A Bambu session that logs in (or is refused) and reports once."""

    def __init__(self, cfg, on_state, on_connection, refuse=False):
        self.cfg, self.on_state, self.on_connection, self.refuse = cfg, on_state, on_connection, refuse
        self.raw, self.stage, self.on_problem = {}, "", None

    async def run(self):
        if self.refuse:
            await self.on_problem("connecting (TCP, TLS, MQTT login)", "MqttConnectError('Not authorized')")
            await asyncio.Event().wait()
        await self.on_connection(True)
        self.raw = {"gcode_state": "IDLE"}
        await self.on_state(None)
        await asyncio.Event().wait()


@pytest.fixture
def printer(monkeypatch):
    """check_link against a fake printer: its certificates, MQTT session, FTPS login and camera."""
    from printfarm import probe
    from printfarm.agents.telemetry import adapters

    state = SimpleNamespace(certs={8883: "aa" * 32, 990: "aa" * 32, 6000: "cc" * 32}, mqtt_refuses=False,
                            ftp_code=CODE, camera=True, logins=[])

    def cert(host, port, timeout=6.0):
        if port == 6000 and not state.camera:
            raise OSError("camera off")
        return state.certs[port]

    def ftps(c, timeout=10.0):
        state.logins.append(c.access_code())
        if c.access_code() != state.ftp_code:
            raise Exception("530 Login incorrect.")
        return "230"

    monkeypatch.setattr(probe, "cert_fingerprint", cert)
    monkeypatch.setattr(probe, "_ftps_login", ftps)
    monkeypatch.setattr(adapters, "make_adapter",
                        lambda c, on_state, on_connection: FakeAdapter(c, on_state, on_connection, state.mqtt_refuses))
    return state


def steps(result):
    return [(s.step, s.ok) for s in result.steps]


async def test_the_right_code_passes_every_step(printer):
    from printfarm.probe import check_link

    heard = []

    async def on_step(s):
        heard.append(s.step)

    result = await check_link(cfg(code=CODE), wait_s=2, on_step=on_step)
    assert result.ok and heard == list(link.STEPS)
    assert steps(result) == [("network", True), ("code", True), ("report", True), ("files", True), ("camera", True)]
    assert (result.tls_fingerprint, result.ftp_tls_fingerprint, result.camera_fingerprint) == ("aa" * 32, "", "cc" * 32)
    assert all(CODE not in (s.detail + s.error) for s in result.steps)


async def test_a_wrong_code_is_not_saved_and_says_so(printer):
    from printfarm.probe import check_link

    printer.mqtt_refuses = True
    result = await check_link(cfg(code="wrong123"), wait_s=2)
    assert not result.ok and steps(result)[:2] == [("network", True), ("code", False)]
    assert result.steps[1].detail == link.WRONG_CODE and [s.ok for s in result.steps[2:]] == [None, None, None]
    # the simulator lets any MQTT login in: then the FTPS login is where a wrong code shows
    printer.mqtt_refuses = False
    result = await check_link(cfg(code="wrong123"), wait_s=2)
    assert steps(result)[3] == ("files", False) and result.steps[3].detail == link.FILES_REFUSED and not result.ok


async def test_another_certificate_needs_the_owner_next_to_the_printer(printer):
    from printfarm.probe import check_link

    printer.certs = {8883: "dd" * 32, 990: "dd" * 32, 6000: "ee" * 32}             # reset or replaced
    refused = await check_link(cfg(code=CODE), wait_s=2)
    assert refused.new_certificate and not refused.ok and steps(refused)[0] == ("network", False)
    assert refused.steps[0].detail == link.NEW_CERTIFICATE and printer.logins == []   # no code sent to it
    trusted = await check_link(cfg(code=CODE), trust_new_certificate=True, wait_s=2)
    assert trusted.ok and trusted.tls_fingerprint == "dd" * 32


async def test_no_camera_does_not_stop_saving(printer):
    from printfarm.probe import check_link

    printer.camera = False
    result = await check_link(cfg(code=CODE), wait_s=2)
    assert result.ok and steps(result)[4] == ("camera", None) and result.steps[4].detail == link.NO_CAMERA


async def test_nothing_answering_stops_at_the_first_step(printer, monkeypatch):
    from printfarm import probe

    def gone(host, port, timeout=6.0):
        raise OSError("timed out")

    monkeypatch.setattr(probe, "cert_fingerprint", gone)
    result = await probe.check_link(cfg(code=CODE), wait_s=2)
    assert steps(result) == [("network", False), ("code", None), ("report", None), ("files", None), ("camera", None)]
    assert result.steps[0].detail == link.NOT_FOUND


# ---------------------------------------------------------------- telemetry on a real Postgres

pg = pytest.mark.skipif(not DB_URL, reason="needs TEST_DATABASE_URL")
P = "pg-link-a1"


@pytest.fixture
async def telemetry(tmp_path, monkeypatch):
    from printfarm.agents.telemetry.agent import TelemetryAgent
    from printfarm.config import FleetCfg, Settings
    from printfarm.store.db import Database

    db = Database(DB_URL)
    await db.open()
    await db.migrate()
    async with db.tx() as conn:
        await conn.execute("DELETE FROM telemetry.printer_links WHERE printer_id = %s", (P,))
        await conn.execute("DELETE FROM telemetry.link_checks WHERE printer_id = %s", (P,))
        await conn.execute("DELETE FROM messaging.outbox WHERE producer = 'telemetry'")
    monkeypatch.setattr(links, "KEY_FILE", str(tmp_path / "keys" / "link.key"))
    monkeypatch.setattr(links, "CAMERAS_FILE", str(tmp_path / "links" / "cameras.json"))
    fleet = FleetCfg(printers=[cfg(id=P)], materials=[], spools=[])
    t = TelemetryAgent(None, db, Settings(database_url=DB_URL), fleet)
    t.cfgs, t.adapters, t._runs, t.last, t._starting, t._calibrating = {P: fleet.printers[0]}, {}, {}, {}, {}, {}
    t._link_checking, t.modes, t._problem = set(), {P: "cloud"}, {}       # cloud: no adapter is started here
    await t._load_links()
    yield t, db, tmp_path
    await db.close()


async def rows(db, sql, *params):
    async with db.tx() as conn:
        return await (await conn.execute(sql, params)).fetchall()


@pg
async def test_telemetry_checks_saves_and_reloads_a_new_code_and_address(telemetry, monkeypatch):
    from printfarm.agents.telemetry import agent as agent_mod
    from printfarm.contracts import new_message
    from printfarm.contracts.messages import UpdatePrinterLink
    from printfarm.probe import LinkCheck, LinkStep

    t, db, tmp = telemetry
    key = (await rows(db, "SELECT public_key FROM telemetry.link_key"))[0]["public_key"]
    assert key == public_key(t._link_key)
    row = (await rows(db, "SELECT host, source, code_sealed FROM telemetry.printer_links WHERE printer_id = %s", P))[0]
    assert row == {"host": "10.0.0.8", "source": "config", "code_sealed": None}

    seen = []

    async def fake_check(c, *, trust_new_certificate=False, wait_s=25, on_step=None):
        seen.append(c)
        out = LinkCheck(tls_fingerprint="aa" * 32, camera_fingerprint="cc" * 32)
        for s in link.STEPS:
            step = LinkStep(s, c.access_code() == CODE or s == "network", "" if c.access_code() == CODE else link.WRONG_CODE)
            out.steps.append(step)
            await on_step(step)
        return out

    monkeypatch.setattr(agent_mod, "check_link", fake_check)

    async def update(check_id, **kw):
        cmd = UpdatePrinterLink(printer_id=P, check_id=check_id, requested_by="owner", **kw)
        env = new_message(cmd, source="/test")
        async with db.tx() as conn:
            await t.update_link(env, cmd, conn)            # outside a handler: the check starts at once
        await asyncio.gather(*list(t._tasks))

    # a wrong code: nothing saved
    await update("check-wrong-1", host="10.0.0.9", code_sealed=seal(key, "wrong123"))
    assert (await rows(db, "SELECT source FROM telemetry.printer_links WHERE printer_id = %s", P))[0]["source"] == "config"
    assert t.cfgs[P].host == "10.0.0.8"
    # the right one: saved, used now and after a restart
    await update("check-right-1", host="10.0.0.9", code_sealed=seal(key, CODE))
    assert seen[-1].host == "10.0.0.9" and seen[-1].access_code() == CODE
    saved = (await rows(db, "SELECT host, source, code_sealed, config_host FROM telemetry.printer_links "
                            "WHERE printer_id = %s", P))[0]
    assert (saved["host"], saved["source"], saved["config_host"]) == ("10.0.0.9", "settings", "10.0.0.8")
    assert CODE not in saved["code_sealed"] and open_sealed(t._link_key, saved["code_sealed"]) == CODE
    assert t.cfgs[P].access_code() == CODE
    checks = await rows(db, "SELECT check_id, status, steps FROM telemetry.link_checks WHERE printer_id = %s "
                            "ORDER BY started_at", P)
    assert [(c["check_id"], c["status"]) for c in checks] == [("check-wrong-1", "failed"), ("check-right-1", "saved")]
    assert [s["ok"] for s in checks[1]["steps"]] == [True] * 5
    # the code never in an event (nor sealed), nor in the camera file of a simulated or unknown printer
    out = await rows(db, "SELECT envelope::text AS e FROM messaging.outbox WHERE producer = 'telemetry'")
    assert out and all(CODE not in o["e"] and "code_sealed" not in o["e"] and "wrong123" not in o["e"] for o in out)
    assert json.loads((tmp / "links" / "cameras.json").read_text())[P]["code"] == CODE
    # a restart: the saved address and code apply over the fleet file
    t.cfgs = {P: t.fleet.printers[0]}
    await t._load_links()
    assert (t.cfgs[P].host, t.cfgs[P].access_code()) == ("10.0.0.9", CODE)
    # the same command again does nothing; a second check while one runs is refused
    cmd = UpdatePrinterLink(printer_id=P, check_id="check-right-1", requested_by="owner", host="10.0.0.9")
    async with db.tx() as conn:
        await t.update_link(new_message(cmd, source="/test"), cmd, conn)
    t._link_checking.add(P)
    cmd = UpdatePrinterLink(printer_id=P, check_id="check-busy-1", requested_by="owner", host="10.0.0.9")
    async with db.tx() as conn:
        await t.update_link(new_message(cmd, source="/test"), cmd, conn)
    busy = (await rows(db, "SELECT status, message FROM telemetry.link_checks WHERE check_id = 'check-busy-1'"))[0]
    assert busy == {"status": "failed", "message": link.CHECK_RUNNING}
