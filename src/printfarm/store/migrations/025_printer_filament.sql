-- Filament from the printer itself (fleet.toml filament_from_printer): when the printer last reported what its AMS
-- slots or external spool hold. Once set, a restart of the fleet agent keeps the reported filament instead of putting
-- fleet.toml's starting values back.

ALTER TABLE fleet.printers ADD COLUMN filament_reported_at TIMESTAMPTZ;
