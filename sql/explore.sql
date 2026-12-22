-- =============================================================================
-- explore.sql: look at the data and follow how it was combined
-- =============================================================================
-- The sql folder has three files with separate tasks:
--
--   schema.sql   CREATES the empty tables and the view cr6.
--                Run by data.py only. Shows no data: when it runs, the tables
--                are still empty. Running it by hand on the finished database
--                gives the error "table xbrl_values already exists".
--
--   checks.sql   TESTS the loaded data and reports OK / WARN / FAIL.
--                Run by data.py after loading, so every build is checked.
--
--   explore.sql  SHOWS the data (this file).
--                Run by hand when somebody wants to see the numbers. No
--                Python code depends on it.
--
-- Why a separate file: checks.sql only says THAT the data fits together,
-- here one can see HOW. For every value, query 2 shows the code in the
-- official file, the assigned row, column and exposure class, and the exact
-- value next to the rounded export value (data lineage).
--
-- How to run: build the database first (python -m cpr.data), then run the
-- queries on data/cpr.db, e.g. with the SQLite extension in VS Code.
-- All queries are SELECT statements, they never change the database.
-- =============================================================================


-- 1) Overview: number of rows per table.
SELECT 'xbrl_values' AS table_name, COUNT(*) AS n_rows FROM xbrl_values
UNION ALL SELECT 'export_values', COUNT(*) FROM export_values
UNION ALL SELECT 'dp_map',        COUNT(*) FROM dp_map
UNION ALL SELECT 'class_map',     COUNT(*) FROM class_map
UNION ALL SELECT 'cr6 (view)',    COUNT(*) FROM cr6;


-- 2) Data lineage: how one PD band of our portfolio is put together.
--    Codes and exact value come from the official file, row and column from
--    dp_map, the class from class_map, labels and rounded value from the export.
--    Other bands: change row_code (e.g. '0150' = 20 to <30).
SELECT x.datapoint,
       x.qeea,
       m.row_code,
       m.col_code,
       c.exposure_class,
       e.row_name,
       e.col_name,
       x.value  AS exact_value,
       e.value  AS export_value
FROM xbrl_values   AS x
JOIN dp_map        AS m ON m.datapoint = x.datapoint
JOIN class_map     AS c ON c.qeea = x.qeea
JOIN export_values AS e ON e.template = x.template
                       AND e.row_code = m.row_code
                       AND e.col_code = m.col_code
                       AND e.exposure_class = c.exposure_class
WHERE x.qeea = 'eba_qAE:qx2012'
  AND m.row_code = '0120'
ORDER BY m.col_code;


-- 3) Result: our portfolio, one row per PD band (Corporates - Other).
--    Only the 12 finest bands, without the default band (0170).
SELECT row_code,
       row_name                                         AS pd_band,
       MAX(CASE WHEN col_code = '0040' THEN value END)  AS ead,
       MAX(CASE WHEN col_code = '0060' THEN value END)  AS n_obligors,
       MAX(CASE WHEN col_code = '0050' THEN value END)  AS avg_pd,
       MAX(CASE WHEN col_code = '0070' THEN value END)  AS avg_lgd
FROM cr6
WHERE exposure_class LIKE 'Corporates - Other%'
  AND row_code IN ('0020', '0030', '0040', '0050', '0060', '0080',
                   '0090', '0110', '0120', '0140', '0150', '0160')
GROUP BY row_code, row_name
ORDER BY row_code;
