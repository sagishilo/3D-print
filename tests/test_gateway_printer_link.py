"""M3 at the gateway: POST /commands/printers.link.update seals the typed access code to telemetry's public key before
anything else sees it. The bus carries only the sealed text, the audit log not even that, and no answer echoes the
code. Only the owner may send it, an address off the local network is refused, and GET /printers/{id}/link says where
the printer is and how a check went, never the code."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("jwt")
pytest.importorskip("argon2")
pytest.importorskip("pydantic_settings")

from fastapi import HTTPException  # noqa: E402
from gateway_support import csrf, gateway_client, login  # noqa: E402

from printfarm.sealed import new_private_key, open_sealed, public_key  # noqa: E402

CODE = "a1B2c3D4"
URL = "/api/v1/commands/printers.link.update"


@pytest.fixture
def client():
    with gateway_client() as c:
        login(c)
        yield c


def post(client, body, key="linkcheck0001"):
    return client.post(URL, json=body, headers={**csrf(client), "Idempotency-Key": key})


def test_the_code_is_sealed_for_telemetry_and_never_kept_in_clear(client):
    db = client.app.state.db
    key = new_private_key()
    db.rows["telemetry.link_key"] = [{"public_key": public_key(key)}]
    r = post(client, {"printer_id": "bambu-a1", "host": "10.0.0.9", "access_code": f" {CODE} ", "trust_new_certificate": True})
    assert r.status_code == 202 and CODE not in r.text
    subject, sent = client.app.state.bus.js.published[-1]
    assert subject == "cmd.telemetry.update_link" and CODE not in json.dumps(sent)
    data = sent["data"]
    assert open_sealed(key, data["code_sealed"]) == CODE
    assert (data["printer_id"], data["host"], data["check_id"], data["requested_by"], data["trust_new_certificate"]) == \
        ("bambu-a1", "10.0.0.9", "linkcheck0001", "admin", True)
    audit = db.audit["linkcheck0001"]
    assert audit["payload"]["code_sealed"] == "(a new access code)" and audit["outcome"] == "published"
    assert data["code_sealed"] not in json.dumps(audit["payload"]) and CODE not in json.dumps(audit["payload"])


@pytest.mark.parametrize("body, status", [
    ({}, 422),                                                    # nothing to change
    ({"access_code": "12 34"}, 422),                              # not a printer's code
    ({"access_code": 12345678}, 422),
    ({"host": "8.8.8.8"}, 422),                                   # not on the local network
    ({"host": "127.0.0.1"}, 422),
    ({"host": "10.0.0.9; rm -rf /"}, 422),
])
def test_refused(client, body, status):
    client.app.state.db.rows["telemetry.link_key"] = [{"public_key": public_key(new_private_key())}]
    r = post(client, {"printer_id": "bambu-a1", **body})
    assert r.status_code == status, r.text
    assert not client.app.state.bus.js.published


def test_no_key_yet_means_try_again_later(client):
    r = post(client, {"printer_id": "bambu-a1", "access_code": CODE})
    assert r.status_code == 503 and CODE not in r.text
    r = post(client, {"printer_id": "bambu-a1", "host": "10.1.2.3"}, key="linkcheck0002")      # an address alone
    assert r.status_code == 202
    assert client.app.state.bus.js.published[-1][1]["data"].get("code_sealed", "") == ""


def test_only_the_owner_changes_a_printers_address():
    from app.commands import COMMANDS

    assert COMMANDS["printers.link.update"].min_role == "owner"


async def test_seal_link_keeps_nothing_it_was_not_asked_for():
    from app.printers import seal_link

    class KeyDb:
        async def fetchrow(self, sql, params=()):
            return {"public_key": public_key(key)}

    key = new_private_key()
    body = await seal_link(KeyDb(), {"printer_id": "bambu-a1", "access_code": CODE, "code_sealed": "forged"})
    assert "access_code" not in body and open_sealed(key, body["code_sealed"]) == CODE
    with pytest.raises(HTTPException):
        await seal_link(KeyDb(), {"printer_id": "bambu-a1", "access_code": ""})


def test_where_the_printer_is_and_how_the_check_went_never_the_code(client):
    db = client.app.state.db
    db.rows["FROM telemetry.printer_links"] = [{"host": "10.0.0.9", "source": "settings", "code_saved": True,
                                                "pinned": True, "updated_by": "admin", "updated_at": "2026-12-05T10:00:00Z"}]
    db.rows["FROM telemetry.link_checks"] = [{
        "check_id": "linkcheck0001", "printer_id": "bambu-a1", "status": "saved", "host": "10.0.0.9", "code_changed": True,
        "steps": [{"step": "network", "ok": True, "detail": "", "error": ""}], "message": "Saved", "requested_by": "admin",
        "started_at": "2026-12-05T10:00:00Z", "finished_at": "2026-12-05T10:00:20Z"}]
    body = client.get("/api/v1/printers/bambu-a1/link?check=linkcheck0001").json()
    assert body["host"] == "10.0.0.9" and body["code_saved"] is True and body["check"]["status"] == "saved"
    assert "code_sealed" not in json.dumps(body)
    assert client.get("/api/v1/printers/bambu-a1/link?check=bad id").status_code == 400
