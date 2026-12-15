# HKA · Advanced Data Engineering · Gruppe 4 (Vorabgabe)

**Wie früh war eine Abfahrtsverspätung im öffentlichen Nahverkehr erkennbar – und ab wann lohnt sich Apache Spark gegenüber DuckDB?**

Wir verarbeiten echte Echtzeit-Verkehrsmeldungen aus dem niederländischen Nahverkehr (**KV8-Archiv**, bis zu **57,1 TB Rohtext** über 6 Jahre; Testwoche: **350,95 Mio. Meldungen**). Sowohl **DuckDB 2.0.1** (Single-Node-SQL-Engine) als auch **Apache Spark SQL 4.0.1** (verteiltes Big-Data-Framework) berechnen auf **denselben 17-Spalten-Parquet-Daten** exakt dasselbe Warnprofil. Erst wenn alle **9.395 Profilzeilen zu 100 % identisch** sind (SHA-256), vergleichen wir Laufzeit, Speicher, Spilling und Skalierung.

**[Erkenntnisse & Entscheidungsregel](docs/Erkenntnisse.md)** · **[Architektur & Code-Erklärung](docs/Architektur_und_Ablauf.md)** · [Einrichtung & Fehlerhilfe](docs/Start.md) · [Messmethode](docs/Methode.md) · [Messplan](docs/Messplan.md) · [Versuchsbericht (PDF)](docs/ADE-KV8-Skalierung.pdf)

---

## Unsere wichtigsten Erkenntnisse auf einen Blick

1. **Datenkompression durch Streaming-ETL (−97,9 %):** Unsere Python/PyArrow-Aufbereitung entpackt `.xz`-Tagesarchive direkt als Datenstrom (kein Rohtext auf Disk) und projiziert 15 von 76 Feldern (+ Archivtag & Eingangszeit) nach Zstd-Parquet: **156,3 GB Rohtext der Testwoche schrumpfen auf 3,26 GB Parquet** – alle 350,95 Mio. Meldungen bleiben erhalten.
2. **DuckDB schlägt Spark auf einem Rechner um Faktor 6,5× bis 8,4× – und der Ausführungsplan zeigt genau warum:** Wegen String-Aggregationen (`min(mode)`, `min(src)`) fällt Spark von `HashAggregate` auf langsames **`SortAggregate`** zurück (2× Sortieren über bis zu 59,9 Mio. Zeilen/Tag + ~2 GB Shuffle + ~3 GB Spill). DuckDB nutzt vektorisiertes C++-`HASH_GROUP_BY` ohne Shuffle.
3. **Skalierung auf derselben Hardware (2 → 6 vCPU, 15.12.2026):** Spark skaliert prozentual leicht besser (**2,17×** von `sparsam` auf `gross`) als DuckDB (**1,98×**). Auf einem einzelnen PC ist ein großer Einzelcontainer (`gross`, 1×6 vCPU) schneller als 3 Worker (`verteilt`, 3×2 vCPU), weil der Cluster-Start-Overhead entfällt.
4. **Klare Entscheidungsregel (Wann DuckDB, wann Spark?):**
   - **DuckDB reicht aus** (und ist deutlich schneller) für tägliche/wöchentliche Pipelines und gut partitionierbare Aggregationen, solange ein Arbeitsschritt in RAM & SSD **eines Knotens** passt (bei KV8 sogar 1 ganzes Jahr = 9,6 TB Rohtext in ~1,3 Std. SQL auf 6 vCPU).
   - **Spark lohnt sich**, sobald **(a)** globale Joins den Einzelmaschinen-RAM sprengen *(in unserer früheren DB-Anschlussanalyse brach DuckDB bei 70 GiB Spill ab, Spark lief stabil durch)*, **(b)** Multi-TB-Archive verteilt in HDFS/S3 liegen und auf **≥ 4–8 physischen Knoten** parallel verarbeitet werden (z. B. 6 Jahre KV8 mit **57,1 TB Rohtext** = ~7 Tage auf 1 Aufbereitungskern vs. wenige Stunden im Cluster) oder **(c)** **automatische Fehlertoleranz** im Betrieb zählt.
5. **Fachliches Ergebnis:** Von allen realen Verspätungen ≥ 5 Minuten waren in der Testwoche **30 Min. vorher nur 3,57 %** erkennbar, **15 Min. vorher bereits 13,56 %** (bei 78,8 % Präzision).

→ Ausführlich und leicht verständlich erklärt (inkl. Hochrechnung für 1 Woche / 1 Monat / 1 Jahr / 6 Jahre): **[docs/Erkenntnisse.md](docs/Erkenntnisse.md)**

---

## Schnellstart – welche Datei soll ich starten?

**Voraussetzungen:** Python 3.9+ (nur Standardbibliothek auf dem Host) und [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows/macOS) bzw. Docker Engine (Linux). Eine GitHub-CLI-Anmeldung oder manuelle Paketdownloads sind **nicht erforderlich**.

| Datei | Zweck | Dauer & Datenmenge | Wann nutzen? |
|---|---|---|---|
| **[01_Messlauf_Kurz_Demo.cmd](01_Messlauf_Kurz_Demo.cmd)** *(Windows)*<br>**[01_messlauf_kurz_demo.sh](01_messlauf_kurz_demo.sh)** *(Linux/macOS)* | **Schnelltest & Vorabgabe-Demo** (Offline-Prüfung, automatisches Docker-Setup, Live-Vergleich DuckDB vs. Spark SQL auf echten Proben + **`Ergebnisbericht.html`**) | **ca. 30–40 s** *(beim allerersten Start einmalig ~3–5 Min. für das Docker-Image)* · **kein Archivdownload** | **Hiermit starten!** Empfohlen für Vorführung, Prüfung & schnellen Funktionstest |
| **[02_Messlauf_Vollstaendig_Lang.cmd](02_Messlauf_Vollstaendig_Lang.cmd)** *(Windows)*<br>**[02_messlauf_vollstaendig_lang.sh](02_messlauf_vollstaendig_lang.sh)** *(Linux/macOS)* | **Vollständiger Langzeit-Messlauf** (Woche, Monat, Jahr 2024 oder 6 Jahre mit Zeitbudget, Checkpointing & Standby-Schutz) | **Achtung – extrem lange Laufzeit!** Lädt echte Archive (**6,1 GB bis 2,37 TB**) und läuft **~30 Min. (1 Woche) bis viele Stunden / mehrere Nächte** (Monat/Jahr/6 Jahre) | Nur wenn bewusst ein kompletter Skalierungs-Benchmark gemessen werden soll |

### Windows (PowerShell oder Doppelklick – empfohlen)

```powershell
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
.\01_Messlauf_Kurz_Demo.cmd
```

*(Alternativ direkt im Terminal: `python ade.py demo`)*

### Linux / macOS

```bash
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
./01_messlauf_kurz_demo.sh
```

*(Alternativ direkt im Terminal: `python3 ade.py demo`)*

### Was passiert bei `01_Messlauf_Kurz_Demo` automatisch?

1. **Offline-Prüfung (~2 s):** Prüft alle **9.395 archivierten Profilzeilen** (SHA-256), die unveränderten Code-Hashes der fachlichen Berechnungsdateien und alle **17 Unit-Tests** (inkl. Wiederanlauf-Simulation).
2. **Automatisches Container-Setup (einmalig ~3–5 Min., danach sofort gecacht):** Prüft Docker (startet Docker Desktop unter Windows bei Bedarf selbst) und baut das Linux-Image mit exakt fixierten Versionen (`Ubuntu 24.04`, `Python 3.12`, `Java 17`, `DuckDB 2.0.1`, `PySpark 4.0.1`, `PyArrow 20.0.0`, `xz`).
3. **Live-Lauf beider Systeme auf echten KV8-Proben:**
   - **Aufbereitung (`aufbereitung.py`):** Entpackt echte KV8-Rohdaten (2020er 65-Spalten- & 2024er 76-Spalten-Format) im Container nach 17-Spalten-Parquet.
   - **Berechnung & Abgleich (`teilstand.sql` → `profil.sql`):** DuckDB und Spark SQL berechnen nacheinander alle 4 Prüfdatensätze (**70.422 echte Meldungen → 802 Zeilen**, 8 reale Kontrollhalte inkl. HTM Tram 3, 10 Grenzfälle, 7 Zeitumstellungsfälle) und prüfen jedes Ergebnis **zeilenweise & per SHA-256**.
4. **Automatischer HTML-Bericht:** Erzeugt direkt im Hauptordner **`Ergebnisbericht.html`** und öffnet ihn im Browser (mit Live-Ergebnissen, 3-Modi-Benchmark, Kernerkenntnissen, Verkehrsmittel-Auswertung, interaktiver Liniensuche und Direktlinks zu SQL & Ausführungsplänen).

### Weitere nützliche Befehle

| Ziel | Befehl |
|---|---|
| **Nur Offline-Prüfung ohne Docker (~3 s)** | `python ade.py demo --ohne-docker` (oder `python ade.py pruefen`) |
| **HTML-Ergebnisbericht jederzeit neu erzeugen & öffnen** | `python ade.py bericht` |
| **Echten 3-Worker-Spark-Cluster live testen** | `python ade.py demo --modus verteilt` *(benötigt ca. 8 vCPU / 12 GiB in Docker)* |
| **Datenmengen & freien Speicher planen (kein Download)** | `python ade.py plan` |
| **Fortschritt eines laufenden Messlaufs verfolgen** | `python ade.py status --live` |

---

## Verifizierte Messergebnisse (Testwoche 14.–20.07.2024 · 350,95 Mio. Meldungen)

### 1. Alle drei Modi auf derselben Hardware (15.12.2026 · AMD Ryzen 7 5800X · 16 vCPU / 15,6 GiB)

Alle drei Modi lieferten **exakt dieselben 9.395 Profilzeilen** (SHA-256 `439b47b84270f4250d0599c7cadda5ad326c9fa9458deeeb8d7691e8d90c2265`). Nachweise liegen im Repo unter [`Nachweis/woche-modi-2026-12-15/`](Nachweis/woche-modi-2026-12-15/):

| Modus | Container-Budget | DuckDB SQL | DuckDB inkl. Start | DuckDB Spill | Spark SQL | Spark inkl. Start | Spark Spill / Shuffle | Faktor |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`sparsam`** | 1 × 2 vCPU, 3 GiB | **154,19 s** | 177,56 s | 546 MB | **1.100,66 s** | 1.144,20 s | 2.873 / 1.985 MB | **7,14×** |
| **`gross`** | 1 × 6 vCPU, 9 GiB | **77,78 s** | **105,16 s** | 2.668 MB | **506,32 s** | **586,84 s** | 3.083 / 2.150 MB | **6,51×** |
| **`verteilt`** | 3 × 2 vCPU, je 3 GiB *(+ Master bei Spark)* | **78,05 s** | 115,48 s | **0 MB** | **531,61 s** | 686,09 s | 2.789 / 2.150 MB | **6,81×** |

### 2. Git-Referenzmessung (12.12.2026 · AMD Ryzen 7 7800X3D · Modus `sparsam`)

Vollständig offline prüfbar inkl. aller Ausführungspläne unter [`Nachweis/woche-sparsam-r01/`](Nachweis/woche-sparsam-r01/):
- **DuckDB 2.0.1:** `101,01 s` SQL (`95,85 s` Teilstände + `5,16 s` Profil; `104,32 s` inkl. Start; `1,66 GiB` Peak RAM; `568 MB` Spill)
- **Spark SQL 4.0.1:** `850,63 s` SQL (`806,63 s` Teilstände + `44,00 s` Profil; `864,40 s` inkl. Start; `2,10 GiB` Peak RAM; `2.873 MB` Spill; `1.985 MB` Shuffle; Faktor **8,42×**)

### 3. Früherer Dreitagesversuch: Profilabruf (Cassandra) & echte Ausfalltests

Im getaggten Vorgängerstand ([`kv8-dreitagesversuch-2026-12-12`](https://github.com/Mikey-18/ADE-Gruppe-4/tree/kv8-dreitagesversuch-2026-12-12), 151,25 Mio. Meldungen, 3 Runden):
- **Profilabruf (8 gleichzeitige Clients):** Apache Cassandra 5.0.9 (`4,24 ms` Median, `9,92 ms` P95) und DuckDB (`4,27 ms` Median, `49,64 ms` P95) schlagen Spark SQL (`280,66 ms` Median) deutlich.
- **Fehlertoleranz live belegt:** Nach Stopp von Spark-Worker 2 wiederholte Spark die 2 abgebrochenen Tasks automatisch auf Worker 3 mit identischem Profil. Im 3-Knoten-Cassandra-Cluster (RF=2) blieben nach Ausfall von Knoten 3 alle 48/48 Abfragen mit `LOCAL_ONE` und 22/48 mit `LOCAL_QUORUM` erfolgreich.

---

## Architektur & Aufbau des Repositories

![Zielarchitektur: Vom KV8-Archiv zum Warnprofil](docs/ADE-KV8-Flowchart.png)

| Pfad | Aufgabe |
|---|---|
| [01_Messlauf_Kurz_Demo.cmd](01_Messlauf_Kurz_Demo.cmd) / [01_messlauf_kurz_demo.sh](01_messlauf_kurz_demo.sh) | **Schnellstart:** Offline-Prüfung, automatisches Setup, Live-Demo & `Ergebnisbericht.html` |
| [02_Messlauf_Vollstaendig_Lang.cmd](02_Messlauf_Vollstaendig_Lang.cmd) / [02_messlauf_vollstaendig_lang.sh](02_messlauf_vollstaendig_lang.sh) | **Langzeit-Messläufe:** Interaktiver Start für Woche / Monat / Jahr / 6 Jahre (große Downloads, mehrstündig) |
| [ade.py](ade.py) | Zentrales CLI für alle Befehle (`demo`, `bericht`, `pruefen`, `plan`, `einrichten`, `test`, `messlauf`, `lauf`, `status`, `vergleich`, `export`) |
| [docs/Erkenntnisse.md](docs/Erkenntnisse.md) | Leicht verständliche Auswertung, Hochrechnung & Entscheidungsregel *„Wann DuckDB, wann Spark?“* |
| [docs/Architektur_und_Ablauf.md](docs/Architektur_und_Ablauf.md) | Technische Schritt-für-Schritt-Erklärung der Code-Kette, SQL-Logik (`4 * t_us`) & Big-Data-Aspekte |
| [Skalierung/demo.py](Skalierung/demo.py) & [Skalierung/bericht.py](Skalierung/bericht.py) | Ein-Befehl-Demo und Generator für den interaktiven `Ergebnisbericht.html` |
| [docker/Dockerfile.standard](docker/Dockerfile.standard) & [docker/Dockerfile](docker/Dockerfile) | Reproduzierbare Linux-Laufzeit (Python 3.12, Java 17, DuckDB 2.0.1, Spark 4.0.1, PyArrow 20.0.0) |
| [Skalierung/aufbereitung.py](Skalierung/aufbereitung.py), [teilstand.sql](Skalierung/teilstand.sql), [zeit.py](Skalierung/zeit.py), [profil.sql](Skalierung/profil.sql) | Fachliche Kernpipeline (Streaming-Parquet-Projektion + 2-Phasen-SQL, SHA-256-verifiziert) |
| [Skalierung/arbeit.py](Skalierung/arbeit.py), [dockerjobs.py](Skalierung/dockerjobs.py), [start.py](Skalierung/start.py) | Container-Ausführung (inkl. 3-Worker-Spark-Cluster), Checkpointing, Wiederanlauf & Zeilenabgleich |
| [Nachweis/](Nachweis/) & [tests/test_team.py](tests/test_team.py) | Archivierte Messnachweise (Referenz + 3-Modi-Messreihe) und 17 automatisierte Offline-Tests |

---

## Status & nächste Schritte bis zur Endabgabe

Alle drei Modi der **Testwoche** (`sparsam`, `gross`, `verteilt`) sind jetzt vollständig gemessen und bitgenau verifiziert. Für die Endabgabe folgen größere Zeiträume sowie Wiederholungsrunden für Mediane (Aufrufe in [docs/Messplan.md](docs/Messplan.md)):

| Archivzeitraum | Nutzbare Tage | XZ-Download¹ | `sparsam` | `gross` | `verteilt` |
|---|---:|---:|---|---|---|
| 14.–20. Juli 2024 (`woche`) | 7 / 7 | 6,14 GB | [gemessen](Nachweis/woche-sparsam-r01/ergebnis.json) · [5800X](Nachweis/woche-modi-2026-12-15/woche-sparsam-r01-ergebnis.json) | [gemessen](Nachweis/woche-modi-2026-12-15/woche-gross-r01-ergebnis.json) | [gemessen](Nachweis/woche-modi-2026-12-15/woche-verteilt-r01-ergebnis.json) |
| 14. Juli–12. August 2024 (`monat`) | 30 / 30 | 24,67 GB | [offen](docs/Messplan.md#monat) | [offen](docs/Messplan.md#monat) | [offen](docs/Messplan.md#monat) |
| Kalenderjahr 2024 (`jahr`) | 366 / 366 | 393,47 GB | [offen](docs/Messplan.md#jahr) | [offen](docs/Messplan.md#jahr) | [offen](docs/Messplan.md#jahr) |
| 2020–2025 (`sechs`) | 2.142 / 2.192 | 2.366,68 GB | [offen](docs/Messplan.md#sechs) | [offen](docs/Messplan.md#sechs) | [offen](docs/Messplan.md#sechs) |

¹ Maximaler Download beim ersten Lauf; vorhandene geprüfte Eingaben werden wiederverwendet.

---

## Datenquelle & Rechte

[KV8-Tagesarchive](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) aus dem [Samengesteld archief reisinformatie Nederlands Openbaar Vervoer](https://trein.fwrite.org/idx.html) von Adriaan van Natijne und Simon Pellegrom ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Das Repository enthält kleine ausgewählte Proben, daraus abgeleitete Prüfsätze, synthetische Grenzfälle und die aggregierten Wochenprofile ([Inventar](Skalierung/inventar.json)).
