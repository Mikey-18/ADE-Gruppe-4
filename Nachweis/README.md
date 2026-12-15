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

---

## Vollständiger 3-Modi-Wochenvergleich vom 15. Dezember 2026

Unter [`woche-modi-2026-12-15/`](woche-modi-2026-12-15/) liegen die Ergebnisdateien und die Vergleichstabelle aller drei Ressourcenmodi auf **derselben Maschine** (**AMD Ryzen 7 5800X**, Docker Desktop WSL 2 mit 16 vCPU / 15,6 GiB RAM, Kernel `5.15.167.4-microsoft-standard-WSL2`):

| Modus | Container-Budget | DuckDB SQL | Spark SQL | Faktor | Profil SHA-256 |
|---|---|---:|---:|---:|---|
| `sparsam` | 1 × 2 vCPU, 3 GiB | 154,19 s | 1.100,66 s | 7,14× | `439b47b8…` (9.395 Zeilen) |
| `gross` | 1 × 6 vCPU, 9 GiB | 77,78 s | 506,32 s | 6,51× | `439b47b8…` (9.395 Zeilen) |
| `verteilt` | 3 × 2 vCPU, je 3 GiB (+ Master) | 78,05 s | 531,61 s | 6,81× | `439b47b8…` (9.395 Zeilen) |

*Technischer Hinweis zu cgroup-Zählern:* Unter dem älteren WSL-2-Kernel `5.15` wird im Container cgroup v1 statt cgroup v2 eingehängt (`/sys/fs/cgroup/cpu.stat` fehlt), sodass `arbeit.py` für `container_cpu_s` und `peak_anon_B` wie vorgesehen `0` protokolliert. Die SQL-/Wall-Zeiten sowie die engine-eigenen Spill- und Shuffle-Zähler sind davon unberührt; die cgroup-v2-Speicherwerte stehen in der obigen Referenz `woche-sparsam-r01` (WSL-2-Kernel `6.18.58.1`).
