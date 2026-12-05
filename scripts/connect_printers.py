"""Connect the real printers: Bambu Lab A1 (+ AMS Lite) and A1 mini. Run it on the farm PC, on the same network as the
printers, with each printer in front of you (README: "Connecting the real printers").

    python scripts\\connect_printers.py              (asks for each printer's IP, serial and access code)
    python scripts\\connect_printers.py --dry-run    (shows what it would write, writes nothing)

For each printer it checks MQTT (8883), FTPS (990) and the camera (6000), and records the certificate each one presents
(SHA-256): from then on the farm talks only to that exact printer, and never sends the access code to another device
on the Wi-Fi (src/printfarm/tls_pin.py). Then it writes, all of them ignored by git:

  config/fleet.local.toml  the fleet file with your two printers filled in (IP, serial, fingerprints, live filament)
  cameras.env              the access codes, the camera addresses and fingerprints (merged: other lines are kept)
  .env                     FLEET_FILE=fleet.local.toml (only that line changes)

and switches the two camera streams on in infra/go2rtc/go2rtc.yaml (no address or secret is written there).
Standard library only; the access code is typed hidden and is written only to cameras.env.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import ipaddress
import os
import re
import socket
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 5


@dataclass(frozen=True)
class Printer:
    key: str             # the block name in config/fleet.toml and the printer id
    label: str
    code_env: str


PRINTERS = (Printer("bambu-a1", "Bambu Lab A1 (with AMS Lite)", "BAMBU_CODE_BAMBU_A1"),
            Printer("bambu-a1-mini", "Bambu Lab A1 mini", "BAMBU_CODE_BAMBU_A1_MINI"))


@dataclass
class Found:
    printer: Printer
    host: str
    serial: str
    code: str
    mqtt_fp: str = ""
    ftp_fp: str = ""
    cam_fp: str = ""


# ---------------------------------------------------------------- checks (pure)

def check_ip(text: str) -> str:
    try:
        ip = ipaddress.IPv4Address(text.strip())
    except ValueError:
        raise ValueError("an IPv4 address like 192.168.1.41 (printer screen: Settings > Network)") from None
    if not ip.is_private:
        raise ValueError("that is not a home-network address: the printers must be on your LAN, never the internet")
    return str(ip)


def check_serial(text: str) -> str:
    s = text.strip().upper()
    if not re.fullmatch(r"[0-9A-Z]{10,20}", s):
        raise ValueError("the serial is letters and digits, usually 15 (Settings > Device)")
    return s


def check_code(text: str) -> str:
    c = text.strip()
    if not re.fullmatch(r"[0-9A-Za-z]{8}", c):
        raise ValueError("the access code has 8 characters (Settings > LAN Only Mode > Access code)")
    return c


def fp_of(der: bytes) -> str:
    h = hashlib.sha256(der).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, 64, 2))


# ---------------------------------------------------------------- the files (pure)

def fill_block(template: str, key: str, values: dict[str, str]) -> str:
    """The commented ``# >>> key`` ... ``# <<< key`` block of config/fleet.toml, uncommented, the <...> placeholders
    replaced, and ``extra`` lines added: what a filled-in printer looks like."""
    m = re.search(rf"^# >>> {re.escape(key)}\n(.*?)^# <<< {re.escape(key)}\n", template, re.S | re.M)
    if not m:
        raise ValueError(f"config/fleet.toml has no '# >>> {key}' block")
    out = []
    for line in m.group(1).splitlines():
        if line.startswith("# # ") or line.strip() == "#":
            out.append(line[2:] if line.startswith("# # ") else "")       # a comment inside the block stays a comment
            continue
        line = line[2:] if line.startswith("# ") else line
        field = line.split("=", 1)[0].strip()
        if field in values and "<" in line:
            line = re.sub(r'"<[^"]*>"', f'"{values[field]}"', line)
        out.append(line)
    have = {ln.split("=", 1)[0].strip() for ln in out if "=" in ln and not ln.startswith("#")}
    extra = [f'{k} = {v}' for k, v in values.items() if k in ("tls_fingerprint", "ftp_tls_fingerprint", "filament_from_printer")
             and v and k not in have]
    return f"# >>> {key}\n" + "\n".join(out + extra) + f"\n# <<< {key}\n"


HEADER = ("# Your farm's fleet file, written by scripts/connect_printers.py (ignored by git: it holds your printers'\n"
          "# addresses, serials and certificate fingerprints). Edit freely; run the script again after a printer reset.\n\n")


def render_fleet(template: str, found: list[Found], existing: str | None = None) -> str:
    """The fleet file with the given printers' blocks filled in from the template. Built on the existing
    config/fleet.local.toml when there is one, so a printer skipped this time keeps its entry (and your edits, such as
    [[materials]], stay); otherwise on config/fleet.toml."""
    text = existing[len(HEADER):] if existing and existing.startswith(HEADER) else (existing or template)
    for f in found:
        values = {"host": f.host, "serial": f.serial, "filament_from_printer": "true",
                  "tls_fingerprint": f'"{f.mqtt_fp}"' if f.mqtt_fp else "",
                  "ftp_tls_fingerprint": f'"{f.ftp_fp}"' if f.ftp_fp and f.ftp_fp != f.mqtt_fp else ""}
        block = fill_block(template, f.printer.key, values)
        marker = rf"^# >>> {re.escape(f.printer.key)}\n.*?^# <<< {re.escape(f.printer.key)}\n"
        if not re.search(marker, text, flags=re.S | re.M):
            raise ValueError(f"the fleet file has no '# >>> {f.printer.key}' block: restore it from config/fleet.toml")
        text = re.sub(marker, lambda _m, b=block: b, text, count=1, flags=re.S | re.M)
    return HEADER + text


def merge_env(text: str, updates: dict[str, str]) -> str:
    """KEY=value lines set (replacing an existing line, also a commented-out one), everything else kept."""
    lines = text.splitlines()
    done = set()
    for i, line in enumerate(lines):
        m = re.match(r"^\s*#?\s*([A-Z][A-Z0-9_]*)\s*=", line)
        if m and m.group(1) in updates and m.group(1) not in done:
            lines[i] = f"{m.group(1)}={updates[m.group(1)]}"
            done.add(m.group(1))
    lines += [f"{k}={v}" for k, v in updates.items() if k not in done]
    return "\n".join(lines) + "\n"


def camera_env(found: list[Found], existing: str) -> dict[str, str]:
    cams = dict(re.findall(r"([a-z0-9-]+)=([^,\s]+)", next(
        (m.group(1) for m in re.finditer(r"^BAMBU_CAMS=(.*)$", existing, re.M)), "")))
    out: dict[str, str] = {}
    for f in found:
        cams[f.printer.key] = f.host
        key = f.printer.key.replace("-", "_").upper()
        out[f"BAMBU_CODE_{key}"] = f.code
        if f.cam_fp:
            out[f"BAMBU_FP_{key}"] = f.cam_fp
    out["BAMBU_CAMS"] = ",".join(f"{k}={v}" for k, v in cams.items())
    return out


def enable_streams(go2rtc: str, keys: list[str]) -> str:
    for k in keys:
        go2rtc = re.sub(rf"^(\s*)# ({re.escape(k)}: http://bambu-cam:8090/{re.escape(k)}\.mjpeg)[ \t]*$", r"\1\2", go2rtc, flags=re.M)
    return go2rtc


# ---------------------------------------------------------------- the network

def peer_fp(host: str, port: int) -> str:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE                     # we are reading the certificate in order to pin it
    with socket.create_connection((host, port), timeout=TIMEOUT) as raw, ctx.wrap_socket(raw) as s:
        return fp_of(s.getpeercert(binary_form=True) or b"")


def probe_ports(f: Found, say=print) -> bool:
    ok = True
    for port, what, attr in ((8883, "MQTT (status, control)", "mqtt_fp"), (990, "FTPS (plate uploads)", "ftp_fp"),
                             (6000, "camera", "cam_fp")):
        try:
            setattr(f, attr, peer_fp(f.host, port))
            say(f"  [OK ] {what} on {port}: certificate {getattr(f, attr)[:23]}…")
        except OSError as exc:
            ok = ok and port == 6000                    # the camera is optional; MQTT and FTPS are not
            say(f"  [{'--' if port == 6000 else 'FAIL'}] {what} on {port}: {type(exc).__name__} {exc}")
    return ok


# ---------------------------------------------------------------- main

def ask(prompt: str, check, secret: bool = False) -> str:
    while True:
        raw = getpass.getpass(prompt) if secret else input(prompt)
        if not raw.strip():
            return ""
        try:
            return check(raw)
        except ValueError as exc:
            print(f"  {exc}")


def write(path: Path, text: str, dry: bool) -> None:
    if dry:
        print(f"--- would write {path.relative_to(ROOT)} ({len(text.splitlines())} lines)")
        return
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    print(f"  wrote {path.relative_to(ROOT)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="show what would be written; write nothing")
    args = ap.parse_args(argv)
    found: list[Found] = []
    print("Connect your Bambu printers. Press Enter on the IP to skip a printer.\n")
    for p in PRINTERS:
        print(f"{p.label}")
        host = ask("  IP address: ", check_ip)
        if not host:
            print("  skipped\n")
            continue
        serial = ask("  Serial number: ", check_serial)
        code = ask("  Access code (hidden while you type): ", check_code, secret=True)
        if not (serial and code):
            print("  skipped: serial and access code are both needed\n")
            continue
        f = Found(p, host, serial, code)
        if not probe_ports(f):
            print("  Not reachable: printer on, LAN Only Mode on, same network as this PC? Skipped.\n")
            continue
        print("  These fingerprints are now trusted for this printer: the farm will talk to no other device at this "
              "address.\n")
        found.append(f)
    if not found:
        print("Nothing to write.")
        return 1
    template = (ROOT / "config/fleet.toml").read_text(encoding="utf-8")
    local = ROOT / "config/fleet.local.toml"
    previous = local.read_text(encoding="utf-8") if local.exists() else None
    write(local, render_fleet(template, found, previous), args.dry_run)
    cam_path = ROOT / "cameras.env"
    existing = cam_path.read_text(encoding="utf-8") if cam_path.exists() else (ROOT / "cameras.env.example").read_text("utf-8")
    write(cam_path, merge_env(existing, camera_env(found, existing)), args.dry_run)
    env_path = ROOT / ".env"
    if env_path.exists():
        write(env_path, merge_env(env_path.read_text(encoding="utf-8"), {"FLEET_FILE": "fleet.local.toml"}), args.dry_run)
    else:
        print("  .env not found: run scripts/init_env.py first, then this script again")
    g = ROOT / "infra/go2rtc/go2rtc.yaml"
    write(g, enable_streams(g.read_text(encoding="utf-8"), [f.printer.key for f in found]), args.dry_run)
    print("\nNext (README: Connecting the real printers):\n"
          "  docker compose --profile sim down\n"
          "  docker compose --profile p1a1 up -d --build\n"
          "  docker compose run --rm --no-deps telemetry probe      # expect ALL CHECKS PASSED per printer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
