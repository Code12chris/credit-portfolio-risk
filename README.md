# credit-portfolio-risk

Kreditportfoliomodell (Vasicek-Ein-Faktor-Modell) angewendet auf ein echtes
Bankportfolio: die IRB-Unternehmenskredite der Landesbank Baden-Württemberg
(LBBW) aus ihrem Pillar-3-Offenlegungsbericht (Template EU CR6, Stichtag
31.12.2025).

Ziel: die Verlustverteilung des Portfolios simulieren, Expected Loss, Value at
Risk und Expected Shortfall zum Niveau 99,9 % berechnen, die Simulation gegen
die analytische Formel für große homogene Portfolios (LHP) validieren und das
Ergebnis mit dem aufsichtlichen IRB-Kapital vergleichen.

## Stand

| Teil | Status |
|---|---|
| Daten: Download, SQLite-Datenbank, Plausibilitätsprüfungen | fertig |
| Portfolio-Eingabe und Validierung | fertig |
| Monte-Carlo-Verlustsimulation, EL / VaR / ES | in Arbeit |
| Validierung gegen die LHP-Formel | geplant |
| Vergleich mit dem IRB-Kapital, Sensitivität bzgl. der Assetkorrelation | geplant |

## Daten

Quelle: EBA Pillar 3 Data Hub (EDAP), LBBW, Template EU CR6
„IRB approach – Credit risk exposures by exposure class and PD range“,
Stichtag 31.12.2025, Einreichung vom 30.10.2026.

| Datei | Inhalt |
|---|---|
| `data/raw/lbbw_2025-12-31_cr6_a_xbrl.csv` | offizielle XBRL-CSV-Werte (genau, nur über Codes identifiziert) |
| `data/raw/lbbw_2025-12-31_cr6_b_xbrl.csv` | offizielle Gesamtsummen über alle Exposure-Klassen |
| `data/raw/lbbw_2025-12-31_cr6_datapoints.csv` | EDAP-Export mit Beschriftungen (Prozentwerte gerundet) |
| `data/mapping/*.csv` | verbinden die Codes der offiziellen Dateien mit den Beschriftungen |

`python -m cpr.data` erzeugt aus diesen Dateien die Datenbank `data/cpr.db`
und führt `sql/checks.sql` aus:

- jeder genaue Wert passt zu seinem beschrifteten Export-Wert (861 Zellen)
- die fünf Exposure-Klassen ergeben die Gesamtsummen der Bank
- die feinsten PD-Bänder plus das Default-Band ergeben die Zwischensumme

Ein Befund in den Bankdaten ist als Warnung dokumentiert: Im PD-Band
20 % bis < 30 % (Corporates – Other) meldet die Bank eine durchschnittliche
PD von 9,14 %.

## Ausführen

```bash
python -m venv .venv
source .venv/Scripts/activate     # Windows, Git Bash
pip install -e ".[dev]"
python -m cpr.data                # Datenbank aufbauen + Prüfungen
pytest                            # Unit-Tests
```

## Struktur

```
data/raw/        Original-Downloads, werden nie verändert
data/mapping/    Zuordnung Code -> Beschriftung
sql/             schema.sql (Tabellen, View cr6), checks.sql
src/cpr/         data.py (Datenbank), portfolio.py (Eingabeprüfung, EL)
tests/           pytest
```
