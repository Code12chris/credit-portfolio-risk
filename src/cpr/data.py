"""Build the SQLite database data/cpr.db from the raw CSV files.

Run from the project root:  python -m cpr.data

Data sources (data/raw, never edited by hand)
---------------------------------------------
LBBW Pillar 3 disclosure, template EU CR6 (IRB exposures by PD range),
reference date 31.12.2025, downloaded from the EBA Pillar 3 Data Hub (EDAP).

* lbbw_..._cr6_a_xbrl.csv / ..._b_xbrl.csv
  Official XBRL-CSV files. Exact values, but no labels: each value is
  identified only by codes.
    - datapoint (e.g. dp3528249) = one cell of the template (row x column)
    - qEEA (e.g. eba_qAE:qx2012) = the exposure class (only in part a)
* lbbw_..._cr6_datapoints.csv
  Export of the EDAP "Data Points Report". Readable labels (PD band,
  column name, exposure class), but percentages are rounded to two
  decimals (a PD of 0.0147 % appears as "0.01 %"), so it is not precise
  enough for modelling.

Why the two mapping files (data/mapping) are needed
---------------------------------------------------
We want exact values AND labels. The mapping files connect the codes
of the official files to the labels of the export:

* cr6_exposure_classes.csv : qEEA code -> exposure class (5 rows)
  e.g. eba_qAE:qx2012 -> "Corporates - Other ..." (our portfolio)
* cr6_datapoints.csv       : datapoint code -> template, row, column
  e.g. dp3528249 -> K_26.00.a, row 0180 (subtotal), column 0040 (EAD)

How they were created (one-off, then committed)
-----------------------------------------------
Every value of the labelled export was searched in the official file.
A datapoint code was accepted only if it matched in all exposure
classes that report the cell and no other code was left.
Column 0080 (maturity) is not mapped: all its values are 2.5 years
(fixed under F-IRB), so the codes cannot be told apart by value. It is
not needed for the model.

How they are verified
---------------------
The view cr6 (sql/schema.sql) shows the exact value next to the rounded
export value for every cell, and sql/checks.sql compares both. This
finds damaged or swapped files. It is no independent proof, because the
mapping was created by matching values. The sums in checks 3 and 4
support it as well.
"""

import csv
import sqlite3
from pathlib import Path


# =============================================================================
# Paths
# -----------------------------------------------------------------------------
# All paths are built relative to this file, not to the current working
# directory. data.py lives in src/cpr/, so the project root is two folders
# up (parents[2]). This way the script finds data/, sql/ and the mapping
# files no matter from which folder it is started.
#
# PREFIX is the common start of the three raw file names
# (bank_referencedate_template). A second bank or reference date would
# only need a different prefix.
# =============================================================================
ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
MAPPING = ROOT / "data" / "mapping"
SQL = ROOT / "sql"
DB_PATH = ROOT / "data" / "cpr.db"

PREFIX = "lbbw_2025-12-31_cr6"


# =============================================================================
# _read_csv
# -----------------------------------------------------------------------------
# Reads a CSV file and returns a list of dictionaries, one per line,
# with the column names as keys, e.g. {"datapoint": "dp3291781", ...}.
#
# encoding="utf-8-sig" removes the BOM (an invisible marker) at the start
# of the EDAP export. Without it, the first column name would not be
# "Entity Code" but "\ufeffEntity Code" and the lookup would fail.
# The other files have no BOM, utf-8-sig reads them unchanged.
# =============================================================================
def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# =============================================================================
# _parse_value
# -----------------------------------------------------------------------------
# The EDAP export stores numbers as text, percentages with a "%" sign:
#   "3.02%"       -> 0.0302      (same unit as in the XBRL files: decimal)
#   "1334329421"  -> 1334329421.0
# Only needed for the export, the XBRL files contain plain numbers.
# =============================================================================
def _parse_value(text: str) -> float:
    text = text.strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100
    return float(text)


# =============================================================================
# _xbrl_rows
# -----------------------------------------------------------------------------
# Turns one official XBRL-CSV file into rows for the table xbrl_values:
#   (template, datapoint, qeea, value)
#
# Part a has three columns (datapoint, factValue, qEEA). Part b contains
# only the bank totals over all exposure classes and therefore has no
# qEEA column. r.get("qEEA") returns None in that case, which is stored
# as NULL in the database.
# =============================================================================
def _xbrl_rows(template: str, path: Path) -> list[tuple]:
    return [(template, r["datapoint"], r.get("qEEA"), float(r["factValue"]))
            for r in _read_csv(path)]


# =============================================================================
# _export_rows
# -----------------------------------------------------------------------------
# Turns the EDAP export into rows for the table export_values:
#   (template, row_code, row_name, col_code, col_name, exposure_class, value)
#
# Three details of the export file:
# * The first five lines only list the names of the exposure classes and
#   have no cell ("Cell" is empty). They are skipped.
# * In part a the exposure class is part of the column "Open Key":
#   "Exposure class by approach ... = Corporates - Other without ..."
#   We keep the text after " = ".
# * Part b covers all exposure classes together. It has no class name in
#   the file, "Total" is our own label for it.
# Labels are stripped of leading/trailing spaces (the export contains some).
# =============================================================================
def _export_rows(path: Path) -> list[tuple]:
    rows = []
    for r in _read_csv(path):
        if not r["Cell"]:
            continue
        if r["Template"] == "K_26.00.b":
            exposure_class = "Total"
        else:
            exposure_class = r["Open Key"].split(" = ", 1)[1].strip()
        rows.append((r["Template"], r["Row"].strip(), r["Row Name"].strip(),
                     r["Column"].strip(), r["Column Name"].strip(),
                     exposure_class, _parse_value(r["FactValue"])))
    return rows


# =============================================================================
# build_db
# -----------------------------------------------------------------------------
# Creates the database from scratch:
#   1. delete an existing cpr.db (the db is always rebuilt, never edited,
#      so the result depends only on data/raw and data/mapping)
#   2. create tables and the view cr6 from sql/schema.sql
#   3. load the official values (part a + b)        -> xbrl_values
#   4. load the labelled export                     -> export_values
#   5. load the two mapping files                   -> dp_map, class_map
#
# executemany() inserts a whole list of rows with one statement; the "?"
# are placeholders that sqlite fills in safely. try/finally makes sure the
# connection is closed even if an error occurs.
# =============================================================================
def build_db(db_path: Path = DB_PATH) -> None:
    db_path.unlink(missing_ok=True)
    con = sqlite3.connect(db_path)
    try:
        con.executescript((SQL / "schema.sql").read_text(encoding="utf-8"))

        xbrl = (_xbrl_rows("K_26.00.a", RAW / f"{PREFIX}_a_xbrl.csv")
                + _xbrl_rows("K_26.00.b", RAW / f"{PREFIX}_b_xbrl.csv"))
        con.executemany("INSERT INTO xbrl_values VALUES (?, ?, ?, ?)", xbrl)

        export = _export_rows(RAW / f"{PREFIX}_datapoints.csv")
        con.executemany("INSERT INTO export_values VALUES (?, ?, ?, ?, ?, ?, ?)", export)

        dp_map = [(r["datapoint"], r["template"], r["row_code"], r["col_code"])
                  for r in _read_csv(MAPPING / "cr6_datapoints.csv")]
        con.executemany("INSERT INTO dp_map VALUES (?, ?, ?, ?)", dp_map)

        class_map = [(r["qeea"], r["exposure_class"])
                     for r in _read_csv(MAPPING / "cr6_exposure_classes.csv")]
        con.executemany("INSERT INTO class_map VALUES (?, ?)", class_map)

        con.commit()
    finally:
        con.close()
    print(f"{db_path.name}: {len(xbrl)} xbrl values, {len(export)} export values, "
          f"{len(dp_map)} datapoints mapped")


# =============================================================================
# run_checks
# -----------------------------------------------------------------------------
# Runs all checks in sql/checks.sql and prints one line per result:
#   [OK  ] / [WARN] / [FAIL]  check name: detail
#
# The file is split at every ";" into single queries, which are executed
# one after another. Therefore checks.sql must not contain a ";" inside
# comments. Each query returns rows of (check_name, status, detail).
#
# Returns False if at least one check has the status FAIL, otherwise True.
# WARN does not count as a failure: it marks findings in the bank data
# that we accept and document (e.g. an average PD outside its band).
# =============================================================================
def run_checks(db_path: Path = DB_PATH) -> bool:
    statements = (SQL / "checks.sql").read_text(encoding="utf-8").split(";")
    con = sqlite3.connect(db_path)
    all_ok = True
    try:
        for statement in statements:
            if not statement.strip():
                continue
            for check_name, status, detail in con.execute(statement):
                print(f"[{status:4}] {check_name}: {detail}")
                all_ok = all_ok and status != "FAIL"
    finally:
        con.close()
    return all_ok


if __name__ == "__main__":
    build_db()
    run_checks()
