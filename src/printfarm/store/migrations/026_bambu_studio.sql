-- Bambu Studio on this PC (printfarm/studio.py), owned by the personalization agent:
--   studio_presets: the printer and filament presets it found (read-only mount of Bambu Studio's preset folders),
--                   refreshed when they change; the dashboard lists them.
--   studio_imports: every sliced file seen in the watched folder (imports/sliced) and what became of it, once per
--                   file content (sha256): added as a draft, updated a product, or skipped with the reason.

CREATE TABLE catalog.studio_presets (
    kind        TEXT        NOT NULL CHECK (kind IN ('printer', 'filament')),
    name        TEXT        NOT NULL,
    data        JSONB       NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, name)
);

CREATE TABLE catalog.studio_imports (
    sha256      TEXT        PRIMARY KEY,
    file_name   TEXT        NOT NULL,
    bytes       BIGINT      NOT NULL,
    sku         TEXT,
    action      TEXT        NOT NULL CHECK (action IN ('added', 'updated', 'skipped', 'failed')),
    message     TEXT        NOT NULL DEFAULT '',
    details     JSONB       NOT NULL DEFAULT '{}',     -- printer model, filament, grams, minutes, presets used
    seen_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX studio_imports_seen ON catalog.studio_imports (seen_at DESC);
