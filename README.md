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
| Monte-Carlo-Verlustsimulation (Vasicek), getestet an Testportfolios | fertig |
| Risikokennzahlen EL, VaR, ES und UL | fertig |
| Validierung gegen die LHP-Formel | als Nächstes |
| Rechnung für das LBBW-Portfolio, Notebook mit Grafiken | geplant |
| Vergleich mit dem IRB-Kapital, Sensitivität bzgl. der Assetkorrelation | geplant |

## Modell

Jeder Schuldner i hat eine Bonitätsvariable

    A_i = sqrt(rho_i) * Z + sqrt(1 - rho_i) * eps_i

mit der Konjunktur Z (für alle Schuldner gleich) und dem Einzelrisiko eps_i,
beide standardnormalverteilt und unabhängig. Der Schuldner fällt aus, wenn A_i
unter der Schwelle Phi^-1(PD_i) liegt. Der Verlust eines Szenarios ist die
Summe von EAD_i * LGD_i über alle ausgefallenen Schuldner.

| Kennzahl | Bedeutung |
|---|---|
| EL | mittlerer Verlust |
| VaR 99,9 % | Verlust, der nur mit Wahrscheinlichkeit 0,1 % überschritten wird |
| ES 99,9 % | mittlerer Verlust in den Szenarien ab dem VaR |
| UL | VaR - EL, durch Eigenkapital zu decken |

Das Niveau 99,9 % entspricht der aufsichtlichen IRB-Formel.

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

Eine Auffälligkeit ist als Warnung dokumentiert: Im PD-Band 20 % bis < 30 %
(Corporates – Other) meldet die Bank eine durchschnittliche PD von 9,14 %.
Eine wahrscheinliche Erklärung sind Garantien: Das Band richtet sich nach der
PD des Schuldners ohne Absicherung, der Durchschnitt wird mit den Beträgen
nach Absicherung gewichtet. Aus den veröffentlichten Daten lässt sich das
nicht sicher bestätigen.

### Warum drei SQL-Dateien?

Anlegen, Prüfen und Ansehen sind getrennte Aufgaben. So bleibt der Aufbau der
Datenbank automatisch und reproduzierbar, und die Daten lassen sich jederzeit
ansehen, ohne etwas zu verändern.

| Datei | Aufgabe | Wird gestartet von |
|---|---|---|
| `sql/schema.sql` | **legt** die leeren Tabellen und die View `cr6` **an** | `data.py`, vor dem Laden der Daten |
| `sql/checks.sql` | **prüft** die geladenen Daten (OK / WARN / FAIL) | `data.py`, nach dem Laden |
| `sql/explore.sql` | **zeigt** die Daten: Übersicht, Herkunft jedes Werts (Data Lineage), Portfolio je PD-Band | von Hand, z. B. mit einer SQLite-Erweiterung |

`schema.sql` nicht von Hand auf der fertigen Datenbank ausführen: Die Tabellen
existieren dann schon, und SQLite meldet einen Fehler. Zum Neuaufbau genügt
`python -m cpr.data`.

## Tests

`pytest` prüft die Rechenlogik an Fällen mit bekanntem Ergebnis, zum Beispiel:

- der mittlere simulierte Verlust entspricht dem EL (Toleranz: 4 Standardfehler)
- bei rho = 0 ist die Zahl der Ausfälle binomialverteilt
- bei rho = 1 fallen im homogenen Portfolio alle Schuldner aus oder keiner
- VaR und ES stimmen mit den Formeln der Normalverteilung überein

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
sql/             schema.sql (anlegen), checks.sql (prüfen), explore.sql (ansehen)
src/cpr/
  data.py            Datenbank aufbauen und prüfen
  portfolio.py       Portfolio prüfen, homogenes Testportfolio, EL
  simulation.py      Monte-Carlo-Verlustsimulation
  risk_measures.py   EL, VaR, ES, UL, Streuung über Blöcke
tests/           je eine Testdatei für portfolio, simulation, risk_measures
```
