-- Mixing colours in one print (M5 of the simplicity redesign). A prepared plate says which filament each of its
-- pieces is printed with (read from the plate's G-code: the tool in use while each labelled object prints); a plate
-- of single-colour pieces in several filaments is a colour mix. A queued job of such a plate, and its start, carry the
-- colour of each filament id, so the AMS feeds each from a slot holding that colour.
ALTER TABLE catalog.product_plates ADD COLUMN piece_filaments JSONB NOT NULL DEFAULT '[]';
ALTER TABLE fleet.jobs ADD COLUMN colors JSONB NOT NULL DEFAULT '[]';
ALTER TABLE telemetry.plate_starts ADD COLUMN colors JSONB NOT NULL DEFAULT '[]';
