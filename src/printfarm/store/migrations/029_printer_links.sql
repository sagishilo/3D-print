-- A printer's address and access code, changed from Settings (M3 of the simplicity redesign). Telemetry owns all
-- three tables: it is the only service that talks to printers.
--
-- The access code never crosses the bus in clear: the gateway seals it (printfarm/sealed.py) to telemetry's public key
-- below, and only telemetry holds the private key (a file on its own volume, never in the database). The audit log
-- records that a code was changed, never the sealed text.

-- Telemetry's public key (one row): what the gateway seals access codes to.
CREATE TABLE telemetry.link_key (
    id          SMALLINT    PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    public_key  TEXT        NOT NULL,          -- X25519, base64url
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Each Bambu printer's address as the farm uses it. source 'config': from the fleet file (and cameras.env) as is;
-- 'settings': typed in Settings and checked, which wins over the files until they change (config_host /
-- config_fingerprint: what the files said when it was saved; another value there means the files were edited since).
CREATE TABLE telemetry.printer_links (
    printer_id          TEXT        PRIMARY KEY,
    host                TEXT        NOT NULL,
    source              TEXT        NOT NULL DEFAULT 'config' CHECK (source IN ('config', 'settings')),
    code_sealed         TEXT,                   -- sealed to telemetry.link_key; NULL = the code in cameras.env
    tls_fingerprint     TEXT        NOT NULL DEFAULT '',
    ftp_tls_fingerprint TEXT        NOT NULL DEFAULT '',
    camera_fingerprint  TEXT        NOT NULL DEFAULT '',   -- the camera's own certificate (port 6000)
    config_host         TEXT        NOT NULL DEFAULT '',
    config_fingerprint  TEXT        NOT NULL DEFAULT '',
    updated_by          TEXT,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Each check from Settings, step by step as it runs (the dashboard polls it): steps = [{step, ok, detail, error}].
CREATE TABLE telemetry.link_checks (
    check_id      TEXT        PRIMARY KEY,
    printer_id    TEXT        NOT NULL,
    status        TEXT        NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'saved', 'failed')),
    host          TEXT        NOT NULL DEFAULT '',
    code_changed  BOOLEAN     NOT NULL DEFAULT false,
    steps         JSONB       NOT NULL DEFAULT '[]',
    message       TEXT        NOT NULL DEFAULT '',
    requested_by  TEXT        NOT NULL DEFAULT '',
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ
);
CREATE INDEX link_checks_printer ON telemetry.link_checks (printer_id, started_at DESC);
