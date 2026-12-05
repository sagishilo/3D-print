-- Pieces per print (Instant Catalog): how many copies of the product one print of its sliced template makes, as the
-- slicer laid them out (Bambu Studio's plate_N.json: 3 x "Cube" on the plate = 3). 1 for an unsliced template, whose
-- parts the farm packs itself.

ALTER TABLE catalog.products
    ADD COLUMN pieces INT NOT NULL DEFAULT 1 CHECK (pieces BETWEEN 1 AND 500);
