-- The colour a plate was scheduled in (M4 of the simplicity redesign: the Print dialog chooses a colour loaded on a
-- printer). Kept with the start, so a start resumed after a restart still feeds a one-colour file from that colour's
-- AMS slot. '' = the file's own colours.
ALTER TABLE telemetry.plate_starts ADD COLUMN color TEXT NOT NULL DEFAULT '';
