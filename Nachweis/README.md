# Wochenreferenz vom 12. Dezember 2026

Der Lauf `woche-sparsam-r01` verarbeitet die sieben Archive vom 14. bis 20. Juli 2024 mit jeweils 2 vCPU und 3 GiB pro Rechencontainer. Die 350.946.303 Meldungszeilen wurden zu 10.130.513 Fahrthalten und 9.395 Profilzeilen zusammengeführt.

| Kennzahl | DuckDB 2.0.1 | Spark SQL 4.0.1 |
|---|---:|---:|
| Teilstände | 95,85 s | 806,63 s |
| Zusammenführung | 5,16 s | 44,00 s |
| SQL gesamt | 101,01 s | 850,63 s |
| Mit Containerstart | 104,32 s | 864,40 s |

Einzelmessung. [PDF-Bericht](../docs/ADE-KV8-Skalierung.pdf) · [Vollständiges Profil](woche-sparsam-r01/profil.csv) · [Ergebnis](woche-sparsam-r01/ergebnis.json) · [Zeitmessungen](woche-sparsam-r01/messungen.csv)

`python ade.py pruefen` im Projektordner liest die Originalergebnisse beider Systeme, prüft die sortierten Zeilen, die Zähler, den Datenumfang, die Blockzeiten und die archivierten Code-Hashes. Zusätzlich werden 2.334 unveränderte Profilzeilen aus zwei überlappenden Betriebstagen der früheren Messung kontrolliert.

```text
Profil SHA-256
439b47b84270f4250d0599c7cadda5ad326c9fa9458deeeb8d7691e8d90c2265
```

Die Dateien unter `Quellstand` gehören zur ursprünglichen Messung. Die beiden unveränderten Dateien `inventar.json` und `referenz.json` werden aus dem aktuellen Quellordner gelesen und anhand ihrer ursprünglichen Prüfsummen kontrolliert. Für neue Experimente ausschließlich den [aktuellen Einstieg](../README.md) benutzen.

`Kontrollen` enthält die früheren gedrosselten Funktionstests. Große Tagesarchive und rekonstruierbare Zwischenstände liegen außerhalb des Git-Repositorys. Die offline prüfbaren Messwerte ersetzen keinen erneuten Rechenlauf.
