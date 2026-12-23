-- Plausibility checks for the CR6 data in data/cpr.db.
-- Each query returns one or more rows: check name, status, detail.
-- Status: OK = passed, FAIL = data or mapping is wrong, WARN = noticed, but accepted.
-- Run with:  python -m cpr.data   (builds the db, then runs these checks)


-- 1) Mapping: every exact value matches the rounded export value.
--    Tolerance: 0.005 percentage points (rounding of the export) plus a tiny
--    relative tolerance for amounts. A wrong mapping would show up here.
SELECT 'mapping matches export' AS check_name,
       CASE WHEN SUM(ABS(value - export_value) > 0.00005 + 1e-9 * ABS(value)) = 0
            THEN 'OK' ELSE 'FAIL' END AS status,
       COUNT(*) || ' cells compared, '
       || SUM(ABS(value - export_value) > 0.00005 + 1e-9 * ABS(value)) || ' mismatches' AS detail
FROM cr6;


-- 2) Completeness: the only unmapped values are the maturity column (all 2.5 years).
SELECT 'unmapped values are maturity only' AS check_name,
       CASE WHEN SUM(x.value <> 2.5) = 0 THEN 'OK' ELSE 'FAIL' END AS status,
       COUNT(*) || ' unmapped values, ' || SUM(x.value <> 2.5) || ' not equal to 2.5' AS detail
FROM xbrl_values AS x
LEFT JOIN dp_map AS m ON m.datapoint = x.datapoint
WHERE m.datapoint IS NULL;


-- 3) Totals: subtotals of the 5 exposure classes add up to the bank total (part b).
--    Column 0040 = exposure value (EAD), column 0060 = number of obligors.
--    Relative tolerance 1e-9: the bank total in part b is rounded to 100 EUR.
WITH sub AS (
    SELECT col_code, SUM(value) AS sum_classes
    FROM cr6
    WHERE template = 'K_26.00.a' AND row_code = '0180' AND col_code IN ('0040', '0060')
    GROUP BY col_code
),
tot AS (
    SELECT col_code, value AS bank_total
    FROM cr6
    WHERE template = 'K_26.00.b' AND col_code IN ('0040', '0060')
)
SELECT 'classes add up to total (col ' || sub.col_code || ')' AS check_name,
       CASE WHEN ABS(sum_classes - bank_total) <= 1e-9 * bank_total + 1 THEN 'OK' ELSE 'FAIL' END AS status,
       printf('sum of classes %.0f, bank total %.0f', sum_classes, bank_total) AS detail
FROM sub JOIN tot USING (col_code);


-- 4) Band hierarchy: for Corporates - Other, the 12 finest PD bands plus the
--    default band add up to the subtotal (EAD and obligors).
WITH corp AS (
    SELECT * FROM cr6 WHERE exposure_class LIKE 'Corporates - Other%'
),
parts AS (
    SELECT col_code, SUM(value) AS sum_bands
    FROM corp
    WHERE col_code IN ('0040', '0060')
      AND row_code IN ('0020', '0030', '0040', '0050', '0060', '0080', '0090',
                       '0110', '0120', '0140', '0150', '0160', '0170')
    GROUP BY col_code
)
SELECT 'finest bands + default = subtotal (col ' || parts.col_code || ')' AS check_name,
       CASE WHEN ABS(sum_bands - corp.value) < 1 THEN 'OK' ELSE 'FAIL' END AS status,
       printf('sum of bands %.2f, subtotal %.2f', sum_bands, corp.value) AS detail
FROM parts JOIN corp ON corp.col_code = parts.col_code AND corp.row_code = '0180';


-- 5) Average PD lies inside its band (Corporates - Other).
--    Band limits are read from the row name, e.g. '20 to <30' -> [0.20, 0.30).
--    A violation is a WARN, not a FAIL, because it can be correct: the band
--    is assigned by the obligor's own PD without guarantees, while the average
--    is weighted with exposures after credit risk mitigation. A good guarantor
--    can therefore pull the average below the band (likely, not confirmed).
WITH bands AS (
    SELECT row_code, row_name, value AS pd,
           CAST(TRIM(SUBSTR(row_name, 1, INSTR(row_name, ' to') - 1)) AS REAL) / 100 AS lower_pd,
           CAST(TRIM(SUBSTR(row_name, INSTR(row_name, '<') + 1)) AS REAL) / 100 AS upper_pd
    FROM cr6
    WHERE exposure_class LIKE 'Corporates - Other%'
      AND col_code = '0050'
      AND row_name LIKE '%to <%'
)
SELECT 'PD inside band (row ' || row_code || ', ' || row_name || ')' AS check_name,
       'WARN' AS status,
       printf('average PD %.2f %% outside [%.2f %%, %.2f %%)', 100 * pd, 100 * lower_pd, 100 * upper_pd) AS detail
FROM bands
WHERE pd < lower_pd OR pd >= upper_pd;

