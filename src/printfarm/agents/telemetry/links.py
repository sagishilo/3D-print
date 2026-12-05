"""A printer's address and access code from Settings (M3 of the simplicity redesign): telemetry's key pair, the stored
overrides (telemetry.printer_links) applied over the fleet file, and the camera file bambu-cam reads.

The access code is sealed by the gateway to telemetry's public key (printfarm/sealed.py). The private key is a file on
telemetry's own volume (LINK_KEY_FILE), never in the database or on the bus, so a database backup alone cannot open
the codes. The camera reader (bambu-cam) needs the code in clear to log in to port 6000: telemetry writes it, with the
address and the camera's certificate, to LINK_CAMERAS_FILE on a volume only the two of them mount, as cameras.env holds
it today.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import os
from pathlib import Path

from printfarm.config import PrinterCfg
from printfarm.sealed import SealError, new_private_key, open_sealed

log = logging.getLogger(__name__)

KEY_FILE = os.getenv("LINK_KEY_FILE", "/app/var/keys/link.key")
CAMERAS_FILE = os.getenv("LINK_CAMERAS_FILE", "/app/var/links/cameras.json")


def load_or_create_key(path: str | None = None) -> bytes:
    """Telemetry's private key: read from ``path``, or made on first start and written there (0600). When the file
    cannot be written, the key lives in memory only: codes typed in Settings then last until the next restart."""
    p = Path(path or KEY_FILE)
    try:
        data = p.read_bytes()
        if len(data) == 32:
            return data
        log.error("%s is not a key (%d bytes): making a new one; codes saved in Settings must be typed again", p,
                  len(data))
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.error("cannot read %s (%s): making a new key", p, exc)
    key = new_private_key()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        os.replace(tmp, p)
    except OSError as exc:
        log.warning("cannot keep the link key in %s (%s): codes typed in Settings last until the next restart", p, exc)
    return key


def files_changed(cfg: PrinterCfg, row: dict) -> bool:
    """The fleet file was edited since the row was saved (scripts/connect_printers.py again): the files win."""
    return row.get("config_host", "") != cfg.host or row.get("config_fingerprint", "") != cfg.tls_fingerprint


def apply(cfg: PrinterCfg, row: dict | None, private_key: bytes) -> tuple[PrinterCfg, str]:
    """``cfg`` with a Settings override ``row`` (telemetry.printer_links) applied, and a note when it could not be.
    Pure apart from opening the sealed code (tests/test_printer_links.py)."""
    if row is None or row.get("source") != "settings":
        return cfg, ""
    if files_changed(cfg, row):
        return cfg, "the fleet file changed since the address was saved in Settings: using the file"
    code, note = "", ""
    if row.get("code_sealed"):
        try:
            code = open_sealed(private_key, row["code_sealed"])
        except SealError:
            note = "the access code saved in Settings cannot be opened (a new key?): using cameras.env; type it again"
    return dataclasses.replace(cfg, host=row["host"], code=code,
                               tls_fingerprint=row.get("tls_fingerprint") or cfg.tls_fingerprint,
                               ftp_tls_fingerprint=row.get("ftp_tls_fingerprint", "") if row.get("tls_fingerprint")
                               else cfg.ftp_tls_fingerprint), note


def camera_entries(cfgs: dict[str, PrinterCfg], rows: dict[str, dict]) -> dict[str, dict]:
    """What bambu-cam needs for each real Bambu printer whose address or code came from Settings (it reads the rest
    from cameras.env): address, port, access code and the camera's certificate."""
    out = {}
    for pid, cfg in sorted(cfgs.items()):
        row = rows.get(pid)
        if cfg.vendor != "bambu" or cfg.simulated or not row or row.get("source") != "settings" or not cfg.access_code():
            continue
        out[pid] = {"host": cfg.host, "port": cfg.camera_port, "code": cfg.access_code(),
                    "fingerprint": row.get("camera_fingerprint", "")}
    return out


def write_cameras(entries: dict[str, dict], path: str | None = None) -> bool:
    """Replace the camera file at once (bambu-cam re-reads it when it changes). False when it cannot be written."""
    p = Path(path or CAMERAS_FILE)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)   # bambu-cam runs as another user
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f)
        os.replace(tmp, p)
        return True
    except OSError as exc:
        log.warning("cannot write the camera file %s (%s): the camera keeps cameras.env", p, exc)
        return False
