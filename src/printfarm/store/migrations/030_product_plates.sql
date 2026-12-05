-- Plates as variants of a product (M4 of the simplicity redesign): each sliced file of a SKU is a way to print it,
-- with its own number of pieces per print (Bambu Studio: Fill bed / Set number of copies, then Export plate sliced
-- file). An order of N pieces is printed with the fewest prints, then the fewest spare pieces (the coordinator's saga
-- chooses; spares go to the shelf). One variant per piece count, printer model and number of colours: a newer file
-- of the same kind replaces it. The product's own template (catalog.products.file_uri) is one of them.

CREATE TABLE catalog.product_plates (
    sku             TEXT        NOT NULL REFERENCES catalog.products (sku) ON DELETE CASCADE,
    file_sha256     TEXT        NOT NULL,
    file_uri        TEXT        NOT NULL,
    file_name       TEXT        NOT NULL DEFAULT '',
    pieces          INT         NOT NULL CHECK (pieces BETWEEN 1 AND 500),
    printer_model   TEXT,                          -- the slicer's printer_model_id (only that model prints it)
    filament_count  INT         NOT NULL DEFAULT 1,
    colors          JSONB       NOT NULL DEFAULT '[]',   -- the colours the file was sliced with ("#0086D6", ...)
    est_grams       DOUBLE PRECISION NOT NULL,
    est_minutes     DOUBLE PRECISION NOT NULL,
    max_z_mm        DOUBLE PRECISION,
    footprint_w     DOUBLE PRECISION NOT NULL,     -- the whole plate's parts
    footprint_d     DOUBLE PRECISION NOT NULL,
    piece_w         DOUBLE PRECISION,              -- one piece, when every object on the plate is alike
    piece_d         DOUBLE PRECISION,
    created_by      TEXT        NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (sku, file_sha256)
);
CREATE UNIQUE INDEX product_plates_kind ON catalog.product_plates (sku, pieces, COALESCE(printer_model, ''), filament_count);

-- The sliced templates already in the catalog are their products' first variants.
INSERT INTO catalog.product_plates (sku, file_sha256, file_uri, file_name, pieces, printer_model, filament_count,
                                    est_grams, est_minutes, max_z_mm, footprint_w, footprint_d, created_by)
SELECT sku, file_sha256, file_uri, file_name, pieces, printer_model, filament_count, est_grams, est_minutes, max_z_mm,
       footprint_w, footprint_d, updated_by
FROM catalog.products
WHERE sliced AND file_sha256 IS NOT NULL AND file_uri IS NOT NULL
ON CONFLICT DO NOTHING;
