"""Build the SQLite database data/cpr.db from the raw CSV files.

Run from the project root:  python -m cpr.data
"""

import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # src/cpr/data.py -> project root
RAW = ROOT / "data" / "raw"
MAPPING = ROOT / "data" / "mapping"
SQL = ROOT / "sql"
DB_PATH = ROOT / "data" / "cpr.db"

PREFIX = "lbbw_2025-12-31_cr6"


def _read_csv(path: Path) -> list[dict]:
    # utf-8-sig removes the BOM at the start of the EDAP export
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _parse_value(text: str) -> float:
    """'3.02%' -> 0.0302, '1334329421' -> 1334329421.0"""
    text = text.strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100
    return float(text)


def _xbrl_rows(template: str, path: Path) -> list[tuple]:
    return [(template, r["datapoint"], r.get("qEEA"), float(r["factValue"]))
            for r in _read_csv(path)]


def _export_rows(path: Path) -> list[tuple]:
    rows = []
    for r in _read_csv(path):
        if not r["Cell"]:            # header rows that only name the exposure classes
            continue
        if r["Template"] == "K_26.00.b":
            exposure_class = "Total"
        else:
            exposure_class = r["Open Key"].split(" = ", 1)[1].strip()
        rows.append((r["Template"], r["Row"].strip(), r["Row Name"].strip(),
                     r["Column"].strip(), r["Column Name"].strip(),
                     exposure_class, _parse_value(r["FactValue"])))
    return rows


def build_db(db_path: Path = DB_PATH) -> None:
    """Create the database from scratch (an existing file is replaced)."""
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


if __name__ == "__main__":
    build_db()
