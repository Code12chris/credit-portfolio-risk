-- Schema for the CR6 data (LBBW, 31.12.2025).
-- Raw tables are loaded 1:1 from data/raw and data/mapping;
-- the view cr6 combines them into one readable table.

-- Official XBRL-CSV values (full precision). qeea is NULL for K_26.00.b (totals).
CREATE TABLE xbrl_values (
    template   TEXT NOT NULL,
    datapoint  TEXT NOT NULL,
    qeea       TEXT,
    value      REAL NOT NULL
);

-- EDAP export: labels plus rounded values (used for checks only).
CREATE TABLE export_values (
    template        TEXT NOT NULL,
    row_code        TEXT NOT NULL,
    row_name        TEXT NOT NULL,
    col_code        TEXT NOT NULL,
    col_name        TEXT NOT NULL,
    exposure_class  TEXT NOT NULL,
    value           REAL NOT NULL
);

-- Mapping: datapoint code -> cell of the template.
CREATE TABLE dp_map (
    datapoint  TEXT PRIMARY KEY,
    template   TEXT NOT NULL,
    row_code   TEXT NOT NULL,
    col_code   TEXT NOT NULL
);

-- Mapping: qEEA code -> exposure class.
CREATE TABLE class_map (
    qeea            TEXT PRIMARY KEY,
    exposure_class  TEXT NOT NULL
);

-- Readable view with exact values: one row per (class, band, measure).
-- K_26.00.b has no exposure class; it is labelled 'Total'.
CREATE VIEW cr6 AS
SELECT
    x.template,
    COALESCE(c.exposure_class, 'Total')  AS exposure_class,
    m.row_code,
    e.row_name,
    m.col_code,
    e.col_name,
    x.value,
    e.value                              AS export_value
FROM xbrl_values AS x
JOIN dp_map         AS m ON m.datapoint = x.datapoint
LEFT JOIN class_map AS c ON c.qeea = x.qeea
LEFT JOIN export_values AS e
       ON e.template = x.template
      AND e.row_code = m.row_code
      AND e.col_code = m.col_code
      AND e.exposure_class = COALESCE(c.exposure_class, 'Total');
