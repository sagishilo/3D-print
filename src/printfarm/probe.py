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
import dataclasses
import socket
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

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


# ------------------------------------------------------------------ the check behind Settings > Address & access code


@dataclass
class LinkStep:
    step: str                 # link.STEPS
    ok: bool | None           # None: not checked (an earlier step failed) or optional and missing
    detail: str = ""          # what to do (link.py's sentences); "" when it passed
    error: str = ""           # the error itself, for Expert mode (never holds the code)


@dataclass
class LinkCheck:
    steps: list[LinkStep] = field(default_factory=list)
    tls_fingerprint: str = ""          # the certificate seen on the MQTT port ("" without TLS)
    ftp_tls_fingerprint: str = ""      # the one on the FTPS port when it is another; "" = the same
    camera_fingerprint: str = ""       # the camera's own certificate (port 6000), for bambu-cam
    new_certificate: bool = False      # another certificate than the pinned one answered

    @property
    def ok(self) -> bool:
        """Saved only when the printer took the code everywhere the farm needs it (the camera is optional)."""
        need = [s for s in self.steps if s.step != "camera"]
        return len(need) == 4 and all(s.ok for s in need)


def _err(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {str(exc)[:160]}"


def _reachable(host: str, port: int, timeout: float = 6.0) -> None:
    socket.create_connection((host, port), timeout=timeout).close()


async def check_link(cfg: PrinterCfg, *, trust_new_certificate: bool = False, wait_s: float = WAIT_S,
                     on_step: Callable[[LinkStep], Awaitable[None]] | None = None) -> LinkCheck:
    """Check a Bambu printer's address and access code, step by step (link.STEPS), before the farm saves them.

    ``cfg`` carries the new host and code. The pinned certificate must answer, unless ``trust_new_certificate`` (the
    owner is next to the printer): then the one that answers is recorded. Read-only: only the status and version
    requests are sent, and the FTPS check logs in without writing a file. ``on_step`` hears each step as it ends.
    """
    from printfarm.agents.telemetry import link
    from printfarm.agents.telemetry.adapters import make_adapter

    out = LinkCheck()
    was_pinned = bool(cfg.tls_fingerprint)

    async def done(step: str, ok: bool | None, detail: str = "", error: str = "") -> bool:
        s = LinkStep(step, ok, detail, error)
        out.steps.append(s)
        if on_step is not None:
            await on_step(s)
        return bool(ok)

    async def skip_rest(after: str) -> LinkCheck:
        for step in link.STEPS[link.STEPS.index(after) + 1:]:
            await done(step, None)
        return out

    # 1. network: the printer answers at this address, with the certificate the farm knows
    if cfg.tls:
        try:
            fp = await asyncio.to_thread(cert_fingerprint, cfg.host, cfg.port)
        except OSError as exc:
            await done("network", False, link.NOT_FOUND, _err(exc))
            return await skip_rest("network")
        out.tls_fingerprint = fp
        if cfg.tls_fingerprint and fp != cfg.tls_fingerprint:
            out.new_certificate = True
            if not trust_new_certificate:
                await done("network", False, link.NEW_CERTIFICATE, f"certificate {fp[:23]}…")
                return await skip_rest("network")
        cfg = dataclasses.replace(cfg, tls_fingerprint=fp)
    else:
        try:
            await asyncio.to_thread(_reachable, cfg.host, cfg.port)
        except OSError as exc:
            await done("network", False, link.NOT_FOUND, _err(exc))
            return await skip_rest("network")
    await done("network", True)

    # 2. code (the MQTT login) and 3. report (a full status report on the serial's topic)
    first: asyncio.Future = asyncio.get_running_loop().create_future()
    up: asyncio.Future = asyncio.get_running_loop().create_future()
    problems: list[tuple[str, str]] = []

    async def on_state(_s):
        if not first.done() and adapter.raw.get("gcode_state") is not None:
            first.set_result(True)

    async def on_connection(online):
        if online and not up.done():
            up.set_result(True)

    async def on_problem(stage: str, error: str):
        problems.append((stage, error))

    adapter = make_adapter(cfg, on_state=on_state, on_connection=on_connection)
    adapter.on_problem = on_problem
    task = asyncio.create_task(adapter.run())
    deadline = time.monotonic() + wait_s
    try:
        while not up.done() and time.monotonic() < deadline:
            if problems and link.link_hint(*problems[-1]) in (link.CODE_REFUSED, link.CERT_CHANGED):
                break
            await asyncio.sleep(0.2)
        if not up.done():
            stage, error = problems[-1] if problems else (getattr(adapter, "stage", ""), "no answer")
            hint = link.link_hint(stage, error)
            detail = (link.WRONG_CODE if hint == link.CODE_REFUSED else link.NEW_CERTIFICATE if hint == link.CERT_CHANGED
                      else link.NOT_FOUND if hint == link.NO_ANSWER else link.NO_REPORT)
            await done("code", False, detail, f"{stage}: {error}"[:200])
            return await skip_rest("code")
        await done("code", True)
        try:
            await asyncio.wait_for(first, max(1.0, deadline - time.monotonic()))
            await done("report", True)
        except TimeoutError:
            await done("report", False, link.NO_REPORT, no_report_hint(cfg.serial, getattr(adapter, "stage", ""), wait_s))
            return await skip_rest("report")
    finally:
        task.cancel()
        try:
            await task
        except BaseException:  # noqa: BLE001 - only stopping the adapter
            pass

    # 4. files: FTPS login with the same code (the certificate there may differ: recorded separately)
    ftp_host = cfg.ftp_host or cfg.host
    if cfg.tls:
        try:
            ftp_fp = await asyncio.to_thread(cert_fingerprint, ftp_host, cfg.ftp_port)
        except OSError as exc:
            await done("files", False, link.FILES_FAILED, _err(exc))
            return await skip_rest("files")
        if ftp_fp != (cfg.ftp_tls_fingerprint or out.tls_fingerprint) and was_pinned and not trust_new_certificate:
            out.new_certificate = True
            await done("files", False, link.NEW_CERTIFICATE, f"certificate {ftp_fp[:23]}…")
            return await skip_rest("files")
        out.ftp_tls_fingerprint = "" if ftp_fp == out.tls_fingerprint else ftp_fp
        cfg = dataclasses.replace(cfg, ftp_tls_fingerprint=ftp_fp)
    try:
        await asyncio.to_thread(_ftps_login, cfg)
        await done("files", True)
    except Exception as exc:  # noqa: BLE001 - reported, not raised
        e = repr(exc).lower()
        refused = "530" in e or "login incorrect" in e
        await done("files", False, link.FILES_REFUSED if refused else link.FILES_FAILED, _err(exc))
        return await skip_rest("files")

    # 5. camera (optional: the P1/A1 JPEG stream on 6000, TLS); the simulator serves it next to its FTPS
    try:
        if cfg.tls:
            out.camera_fingerprint = await asyncio.to_thread(cert_fingerprint, cfg.host, cfg.camera_port)
        else:
            await asyncio.to_thread(_reachable, ftp_host, cfg.camera_port)
        await done("camera", True)
    except OSError as exc:
        await done("camera", None, link.NO_CAMERA, _err(exc))
    return out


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
