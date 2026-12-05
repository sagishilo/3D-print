-- Who controls each printer: the farm over the LAN ('farm': LAN Only Mode on, the scheduler sends it plates and
-- telemetry watches it) or the Bambu Handy app / Bambu Cloud ('cloud': LAN Only Mode off on the printer, which closes
-- local MQTT and FTPS; the farm leaves it alone and reports nothing about it as a fault). Switched in Printer Fleet.

ALTER TABLE fleet.printers
    ADD COLUMN op_mode          TEXT NOT NULL DEFAULT 'farm' CHECK (op_mode IN ('farm', 'cloud')),
    ADD COLUMN mode_changed_at  TIMESTAMPTZ,
    ADD COLUMN mode_changed_by  TEXT,
    ADD COLUMN link_problem     TEXT,           -- why a farm printer does not connect (telemetry's hint); NULL = none
    ADD COLUMN link_problem_at  TIMESTAMPTZ;

-- Telemetry's own copy of the modes (it owns its schema): which printers it connects to, also right after a restart.
CREATE TABLE telemetry.printer_modes (
    printer_id  TEXT        PRIMARY KEY,
    op_mode     TEXT        NOT NULL CHECK (op_mode IN ('farm', 'cloud')),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
