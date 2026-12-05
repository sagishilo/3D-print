"""``printfarm probe <printer>``: prove one printer's connection before the farm relies on it.

It reads the printer from the fleet file (FLEET_CONFIG) and its access code from the environment (cameras.env), so it
runs inside the telemetry container, the only service that has both:

    docker compose run --rm --no-deps telemetry probe bambu-a1

Checks, in order (each one says what to fix when it fails):
  1. TLS on the MQTT port, and the certificate against tls_fingerprint (when one is recorded);
  2. MQTT login with the access code and the serial: waits for a full status report;
  3. FTPS login on port 990 (no file is written);
and prints what the farm will see: model, firmware, state, temperatures, AMS slots / external spool and the names the
scheduler will give their colours. Nothing is sent to the printer except the read-only status and version requests.
"""

from __future__ import annotations

import asyncio
import socket
import time

from printfarm.config import FleetCfg, PrinterCfg
from printfarm.filament import color_name, snapshot
from printfarm.tls_pin import PinMismatch, fingerprint, pinned_context

WAIT_S = 25.0


def _line(ok: bool | None, text: str) -> str:
    return f"  [{'OK ' if ok else 'FAIL' if ok is False else ' -- '}] {text}"


def cert_fingerprint(host: str, port: int, timeout: float = 6.0) -> str:
    """The SHA-256 fingerprint of the certificate a printer presents on host:port (no data is exchanged)."""
    ctx = pinned_context("")
    with socket.create_connection((host, port), timeout=timeout) as raw, ctx.wrap_socket(raw) as s:
        return fingerprint(s.getpeercert(binary_form=True) or b"")


def _ftps_login(cfg: PrinterCfg, timeout: float = 10.0) -> str:
    from printfarm.agents.telemetry.transfer import ImplicitFtpTls, printer_tls_context

    ftp = ImplicitFtpTls(context=printer_tls_context(cfg.ftp_tls_fingerprint or cfg.tls_fingerprint), timeout=timeout)
    try:
        ftp.connect(cfg.ftp_host or cfg.host, cfg.ftp_port, timeout=timeout)
        ftp.login("bblp", cfg.access_code())
        return ftp.getwelcome() or "logged in"
    finally:
        try:
            ftp.quit()
        except Exception:  # noqa: BLE001 - only closing
            ftp.close()


def no_report_hint(serial: str, stage: str, wait_s: float) -> str:
    """What to check when no status report came, by the step the MQTT session was stuck at (pure; tests)."""
    head = f"no status report in {wait_s:.0f} s"
    if stage.startswith("connecting"):
        return (f"{head}, stuck {stage}: the printer did not accept the MQTT connection. Check the access code, and "
                "that LAN Only Mode and Developer Mode are on; close Bambu Studio / Handy if they are connected")
    if stage.startswith("subscribing"):
        return (f"{head}, stuck {stage}: the login worked but the printer refused the report topic. Check the serial "
                f"({serial}): Settings > Device, all 15 characters")
    if stage.startswith("requesting") or stage.startswith("reading"):
        return (f"{head}, stuck {stage}: connected and subscribed, but the printer sent nothing. Check the serial "
                f"({serial}) and that Developer Mode is on")
    return f"{head}: check the serial ({serial}) and the access code; Developer Mode on (Settings > LAN Only Mode)?"


def summarize(raw: dict, firmware: str | None) -> list[str]:
    """What the farm will see from one report (pure; tests/test_probe.py)."""
    out = [f"  firmware {firmware or '?'} · state {raw.get('gcode_state', '?')} · nozzle {raw.get('nozzle_temper', '?')}°C"
           f" · bed {raw.get('bed_temper', '?')}°C · Wi-Fi {raw.get('wifi_signal', '?')}"]
    snap = snapshot(raw)
    if snap is None:
        out.append("  filament: the report did not say (it comes with the next full report)")
        return out
    slots, ext = snap
    for slot, material, color in slots:
        out.append(f"  AMS slot {slot + 1}: {material} {color_name(color)} ({color})")
    if ext:
        out.append(f"  external spool: {ext[1]} {color_name(ext[2])} ({ext[2]})")
    if not slots and not ext:
        out.append("  filament: nothing loaded")
    return out


async def probe(cfg: PrinterCfg, wait_s: float = WAIT_S) -> bool:
    from printfarm.agents.telemetry.adapters import make_adapter

    print(f"{cfg.id}: {cfg.model or cfg.vendor} at {cfg.host}")
    if cfg.vendor != "bambu":
        print(_line(None, "probe checks Bambu printers only"))
        return False
    ok = True
    if not cfg.access_code():
        print(_line(False, f"no access code: set {cfg.access_code_env or 'access_code_env'} in cameras.env"))
        return False
    if not cfg.tls:
        print(_line(None, f"MQTT on {cfg.port} without TLS: the simulator only (a real printer always uses TLS on 8883)"))
    else:
        try:
            fp = await asyncio.to_thread(cert_fingerprint, cfg.host, cfg.port)
        except OSError as exc:
            print(_line(False, f"{cfg.host} does not answer on {cfg.port} ({type(exc).__name__}): the printer is not on "
                               "the network now. Is it on and awake, on Wi-Fi, still at this IP (Settings > Network)? "
                               "A DHCP reservation in the router keeps its IP fixed"))
            return False
        if cfg.tls_fingerprint and fp != cfg.tls_fingerprint:
            print(_line(False, f"certificate {fp[:23]}… is not the recorded {cfg.tls_fingerprint[:23]}…: another "
                               "device answers on this address, or the printer was reset (record it again only if "
                               "you are sure)"))
            return False
        print(_line(True, f"TLS on {cfg.port}, certificate {fp[:23]}…"
                          + (" matches the recorded one" if cfg.tls_fingerprint else " (not pinned yet)")))

    first: asyncio.Future = asyncio.get_running_loop().create_future()

    async def on_state(s):
        if not first.done() and adapter.raw.get("gcode_state") is not None:
            first.set_result(s)

    async def on_connection(up):
        return None

    adapter = make_adapter(cfg, on_state=on_state, on_connection=on_connection)
    task = asyncio.create_task(adapter.run())
    t0 = time.monotonic()
    try:
        await asyncio.wait_for(first, wait_s)
        print(_line(True, f"MQTT login and a status report in {time.monotonic() - t0:.1f} s"))
        await asyncio.sleep(2)                        # the version reply and the rest of the full report
        for line in summarize(adapter.raw, adapter.firmware):
            print(line)
    except TimeoutError:
        ok = False
        print(_line(False, no_report_hint(cfg.serial, getattr(adapter, "stage", ""), wait_s)))
    except PinMismatch as exc:
        ok = False
        print(_line(False, str(exc)))
    finally:
        task.cancel()
        try:
            await task
        except BaseException:  # noqa: BLE001 - only stopping the adapter
            pass
    try:
        welcome = await asyncio.to_thread(_ftps_login, cfg)
        print(_line(True, f"FTPS login on {cfg.ftp_port} ({welcome[:40]})"))
    except PinMismatch as exc:
        ok = False
        msg = exc.args[0] if exc.args and isinstance(exc.args[0], str) else str(exc)
        print(_line(False, f"FTPS on {cfg.ftp_port}: {msg}"))
    except Exception as exc:  # noqa: BLE001 - reported, not raised
        ok = False
        print(_line(False, f"FTPS login on {cfg.ftp_port} failed ({type(exc).__name__}: {str(exc)[:80]}): plate uploads "
                           "will fail"))
    print(f"{cfg.id}: {'ALL CHECKS PASSED' if ok else 'NOT READY'}")
    return ok


async def run(fleet_file: str, printer_ids: list[str], wait_s: float = WAIT_S) -> bool:
    fleet = FleetCfg.load(fleet_file)
    known = {p.id: p for p in fleet.printers}
    ids = printer_ids or [p.id for p in fleet.printers if p.vendor == "bambu" and not p.simulated]
    if not ids:
        print(f"no real Bambu printer in {fleet_file}")
        return False
    ok = True
    for pid in ids:
        if pid not in known:
            print(f"{pid}: not in {fleet_file} (printers: {', '.join(known) or 'none'})")
            ok = False
            continue
        ok = await probe(known[pid], wait_s) and ok
        print()
    return ok
