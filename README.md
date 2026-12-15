# HKA · Advanced Data Engineering · Gruppe 4 (Vorabgabe)

**Wie früh war eine Abfahrtsverspätung von mindestens fünf Minuten im öffentlichen Nahverkehr erkennbar – und wann lohnt sich Apache Spark gegenüber DuckDB?**

Dieses Repository enthält die reproduzierbare, containerisierte Datenpipeline, die SQL-Implementierungen für **DuckDB 2.0.1** und **Apache Spark SQL 4.0.1**, automatisierte Korrektheits- und Wiederanlauftests sowie den vollständig verifizierbaren Nachweis unseres 1-Wochen-Referenzlaufs (**350,95 Mio. Meldungen**).

[Architektur & Code-Erklärung](docs/Architektur_und_Ablauf.md) · [Einrichtung & Fehlerhilfe](docs/Start.md) · [Messmethode](docs/Methode.md) · [Offene Skalierungsläufe](docs/Messplan.md) · [Versuchsbericht (PDF)](docs/ADE-KV8-Skalierung.pdf)

---

## Schnellstart – welche Datei soll ich starten?

**Voraussetzungen:** Python 3.9+ (nur Standardbibliothek auf dem Host) und [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows/macOS) bzw. Docker Engine (Linux). Eine GitHub-CLI-Anmeldung oder manuelle Paketdownloads sind **nicht erforderlich**.

| Datei | Zweck | Dauer & Datenmenge | Wann nutzen? |
|---|---|---|---|
| **[01_Messlauf_Kurz_Demo.cmd](01_Messlauf_Kurz_Demo.cmd)** *(Windows)*<br>**[01_messlauf_kurz_demo.sh](01_messlauf_kurz_demo.sh)** *(Linux/macOS)* | **Schnelltest & Vorabgabe-Demo** (Offline-Prüfung, automatisches Docker-Setup, Live-Vergleich DuckDB vs. Spark SQL auf echten Proben + `Ergebnisbericht.html`) | **ca. 30–40 s** *(beim allerersten Start einmalig ~3–5 Min. für das Docker-Image)* · **kein Archivdownload** | **Hiermit starten!** Empfohlen für Vorführung, Prüfung & schnellen Funktionstest |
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

### Was genau passiert bei diesem einen Befehl?

1. **Offline-Prüfung (ca. 3 s):** Prüft alle **9.395 archivierten Profilzeilen** der Referenzwoche gegen SHA-256, verifiziert die unveränderten Code-Hashes der fachlichen Berechnungsdateien und führt alle Unit-Tests (inkl. simuliertem Abbruch und Wiederanlauf) aus.
2. **Automatisches Container-Setup (einmalig ca. 2–5 Min., danach sofort gecacht):** Prüft Docker (startet Docker Desktop unter Windows bei Bedarf automatisch) und baut das Linux-Image mit den exakt fixierten Versionen (`Ubuntu 24.04`, `Python 3.12`, `Java 17`, `DuckDB 2.0.1`, `PySpark 4.0.1`, `PyArrow 20.0.0`, `xz`).
3. **Live-Lauf beider Systeme auf echten KV8-Proben:**
   - **Aufbereitung (`aufbereitung.py`):** Entpackt echte KV8-Rohdaten beider historischen Schemavarianten (2020: 65 Felder, 2024: 76 Felder) im Container und schreibt 17-Spalten-Parquet (Zstd).
   - **Berechnung & Abgleich (`teilstand.sql` → `profil.sql`):** DuckDB und Spark SQL berechnen nacheinander alle vier Prüfdatensätze (**70.422 echte Meldungen → 802 Profilzeilen**, 8 echte Kontrollhalte inkl. HTM Tram 3, 10 synthetische Grenzfälle, 7 Zeitumstellungs-/Nachtfälle) und prüfen jedes Ergebnis **zeilenweise und per SHA-256**.
4. **Übersichtliche Ausgabe & automatischer HTML-Bericht:** Erzeugt direkt im Hauptordner die Datei **`Ergebnisbericht.html`** und öffnet sie automatisch im Browser (mit Live-Ergebnissen, Laufzeitbalken, Verkehrsmittel-Auswertung, interaktiver Liniensuche und Direktlinks zu den erzeugten SQLs & Ausführungsplänen). Mit `--kein-browser` wird der Bericht ohne Browserstart erzeugt.

### Weitere nützliche Einzeiler

| Ziel | Befehl |
|---|---|
| **Nur Offline-Prüfung ohne Docker (ca. 3 s)** | `python ade.py demo --ohne-docker` (oder `python ade.py pruefen`) |
| **HTML-Ergebnisbericht jederzeit neu erzeugen & öffnen** | `python ade.py bericht` |
| **Echten 3-Worker-Spark-Cluster live testen** | `python ade.py demo --modus verteilt` *(benötigt ca. 8 vCPU / 12 GiB in Docker)* |
| **Datenmengen & freien Speicher planen (kein Download)** | `python ade.py plan` |
| **Volle Wochenmessung (1 großer Container) starten** | `python ade.py lauf woche gross --stunden 8` *(oder interaktiv per [02_Messlauf_Vollstaendig_Lang.cmd](02_Messlauf_Vollstaendig_Lang.cmd) – Achtung: langer Lauf + Download)* |
| **Fortschritt eines Laufs live verfolgen** | `python ade.py status --live` |

---

## Projektidee & Big-Data-Bezug

Grundlage sind die archivierten Echtzeitmeldungen des niederländischen Nahverkehrs ([KV8-Tagesarchive](https://trein.fwrite.org/idx/dedup_KV8passtimes.html), CC BY 4.0). Jede Fahrt erzeugt an jeder Haltestelle eine fortlaufende Serie von Prognose-Updates bis zur tatsächlich registrierten Abfahrt.

- **Volumen:** Ein einzelner Archivtag umfasst bis zu **45,56 GB** unkomprimierten Rohtext; eine Woche (14.–20.07.2024) umfasst **156,30 GB** Rohtext (**350.946.303 Meldungen**); der sechsjährige Bestand (2020–2025, 2.142 nutzbare Tage) umfasst **57,13 TB** Rohtext (**2,37 TB** `.xz`-komprimiert).
- **Semi-strukturierter Ereignisstrom & Schema-Drift:** Nachrichtenblöcke mit variierender Feldanzahl (65 Felder in 2020–2023 vs. 76 Felder in 2024), Betriebszeiten > 24:00 Uhr (`28:01:00` = 04:01 Uhr Folgetag), Zeitzonenwechseln (`Europe/Amsterdam`) und Halten, deren Meldungen sich über mehrere Archivtage erstrecken (**199.473 Halte** allein in der Testwoche).
- **Forschungsfrage:** Beide Systeme – **DuckDB** (eingebettete, vektorisierte Single-Node-SQL-Engine) und **Apache Spark SQL** (verteiltes Big-Data-Framework) – erhalten **dieselben 17-Spalten-Parquet-Dateien** und **dieselbe SQL-Fachlogik**. Erst nach 100 % zeilenweiser Übereinstimmung werden Laufzeit, Speicher, Spilling/Shuffling und Skalierung verglichen.

---

## Architektur & Datenfluss

![Zielarchitektur: Vom KV8-Archiv zum Warnprofil](docs/ADE-KV8-Flowchart.png)

```mermaid
flowchart TD
    A["KV8-Tagesarchiv (.xz)"] --> B["Aufbereitung: Python + PyArrow (aufbereitung.py)"]
    B --> C["17 Spalten in Parquet (Zstd, ~97,9 % kleiner als Text)"]
    C --> D1["Phase 1: Teilstände je Archivtag (teilstand.sql + zeit.py)"]
    D1 --> D2["Phase 2: Zusammenführung je Betriebstag (profil.sql)"]
    D2 --> V["Zeilenweiser Abgleich: 4 Schlüssel + 12 Zähler (start.py)"]
    V --> R["Geprüftes Warnprofil + SQL-Pläne + Ressourcenmetriken"]
```

### Aufbau des Repositories (wo passiert was?)

| Pfad | Aufgabe |
|---|---|
| [01_Messlauf_Kurz_Demo.cmd](01_Messlauf_Kurz_Demo.cmd) / [01_messlauf_kurz_demo.sh](01_messlauf_kurz_demo.sh) | **Schnellstart:** Offline-Prüfung, automatisches Setup, Live-Demo & `Ergebnisbericht.html` |
| [02_Messlauf_Vollstaendig_Lang.cmd](02_Messlauf_Vollstaendig_Lang.cmd) / [02_messlauf_vollstaendig_lang.sh](02_messlauf_vollstaendig_lang.sh) | **Langzeit-Messläufe:** Interaktiver Start für Woche / Monat / Jahr / 6 Jahre (große Downloads, mehrstündig) |
| [ade.py](ade.py) | Zentrales CLI für alle Befehle (`demo`, `bericht`, `pruefen`, `plan`, `einrichten`, `test`, `messlauf`, `lauf`, `status`, `vergleich`, `export`) |
| [Skalierung/demo.py](Skalierung/demo.py) | Ein-Befehl-Ablauf für die Vorabgabe (Prüfung → Setup → Live-Lauf → Zusammenfassung) |
| [docker/Dockerfile.standard](docker/Dockerfile.standard) & [docker/Dockerfile](docker/Dockerfile) | Reproduzierbare Linux-Laufzeit (Python 3.12, Java 17, DuckDB 2.0.1, Spark 4.0.1, PyArrow 20.0.0) |
| [Skalierung/aufbereitung.py](Skalierung/aufbereitung.py) & [bereit.py](Skalierung/bereit.py) | Streaming-Entpacken (`.xz`) und Projektion 76 → 17 Spalten in Zstd-Parquet ohne Rohtext auf Disk |
| [Skalierung/teilstand.sql](Skalierung/teilstand.sql) & [zeit.py](Skalierung/zeit.py) | **Phase 1:** Zeitstempel-Umrechnung (`Europe/Amsterdam`), Stichtage (−30 / −15 Min.) und Konflikt-Kodierung |
| [Skalierung/profil.sql](Skalierung/profil.sql) | **Phase 2:** Tagesübergreifendes Zusammenführen der Teilstände und Zählen von `tp`, `fp`, `fn`, `n` |
| [Skalierung/arbeit.py](Skalierung/arbeit.py) & [dockerjobs.py](Skalierung/dockerjobs.py) | Ausführung in Docker-Containern (inkl. 3-Worker-Spark-Standalone-Cluster), cgroup- & Event-Log-Metriken |
| [Skalierung/start.py](Skalierung/start.py) & [nachpruefen.py](Skalierung/nachpruefen.py) | Block-Orchestrierung, Checkpointing/Wiederanlauf, zeilenweiser Abgleich & Offline-Verifikation |
| [tests/test_team.py](tests/test_team.py) & [Skalierung/selbsttest.py](Skalierung/selbsttest.py) | Automatisierte Offline-Tests (CLI, Budgets, Locks, Export, 65/76-Spalten-Parser, Wiederanlauf nach Abbruch) |
| [Nachweis/woche-sparsam-r01/](Nachweis/woche-sparsam-r01/) | Vollständiger, offline verifizierbarer Messnachweis der Referenzwoche (Profil, Pläne, Code-Hashes) |

Eine ausführliche Schritt-für-Schritt-Erklärung der SQL-Logik (inkl. des `4 * t_us`-Tricks zur Konflikterkennung ohne teure Window-Sorts), der DuckDB-/Spark-Konfiguration und der Fehlertoleranz-Nachweise steht in **[docs/Architektur_und_Ablauf.md](docs/Architektur_und_Ablauf.md)**.

---

## Verifizierte Ergebnisse (Stand Vorabgabe)

### 1. Wochenlauf auf der Parquet/SQL-Pipeline (`woche-sparsam-r01`)

Verarbeitet wurden die sieben vollständigen Archive vom **14. bis 20. Juli 2024** auf jeweils **1 × 2 vCPU und 3 GiB RAM** (Einzelmessung, 100 % zeilenidentisches Profil mit **9.395 Profilzeilen**, SHA-256 `439b47b8…`):

| Kennzahl | DuckDB 2.0.1 | Spark SQL 4.0.1 |
|---|---:|---:|
| Meldungen / Fahrthalte / Profilzeilen | 350.946.303 / 10.130.513 / 9.395 | identisch (100 % zeilen- & hashgleich) |
| Phase 1: Teilstände (`teilstand.sql`) | 95,85 s | 806,63 s |
| Phase 2: Profil (`profil.sql`) | 5,16 s | 44,00 s |
| **SQL-Zeit gesamt** | **101,01 s** | **850,63 s** *(Faktor 8,42)* |
| Mit Containerstart | 104,32 s | 864,40 s |
| Peak anonymer RAM / kumuliertes Spilling | 1,66 GiB / 568,13 MB | 2,10 GiB / 2.873,03 MB *(+ 1.984,8 MB Shuffle)* |

*Die einmalige gemeinsame Aufbereitung (6,14 GB XZ / 156,30 GB Text → 3,26 GB Parquet) dauerte 19 min 55 s und wird separat ausgewiesen.*

**Fachliches Ergebnis der Testwoche (Verspätung ≥ 5 Min.):**
- **30 Minuten vor Planabfahrt:** 17.517 erkannt, 473.199 übersehen, 9.832 Fehlalarme → **3,57 % Erkennungsquote** (8.043.861 bewertbare Halte).
- **15 Minuten vor Planabfahrt:** 67.023 erkannt, 427.174 übersehen, 18.049 Fehlalarme → **13,56 % Erkennungsquote** (8.164.677 bewertbare Halte).

### 2. Früherer Dreitagesversuch: Multi-Worker, Cassandra & Fehlertoleranz

Im getaggten Vorgängerstand ([`kv8-dreitagesversuch-2026-12-12`](https://github.com/Mikey-18/ADE-Gruppe-4/tree/kv8-dreitagesversuch-2026-12-12), 14.–16.07.2024, 151,25 Mio. Meldungen, 3 Runden, gemeinsame C++-Dekodierung) wurden zusätzlich **Multi-Worker-Skalierung**, **Profilabruf** und **Ausfallverhalten** nachgewiesen:
- **Skalierung (1 vs. 3 Worker, Mediane):** DuckDB `65,71 s` → `49,79 s` (−24,2 %); Spark `141,27 s` → `66,24 s` (−53,1 %). Bei identischem Gesamtbudget (6 vCPU / 9 GiB) war ein großer Einzel-DuckDB-Worker (`28,07 s`, 0 MB Spill) schneller als drei kleine (`38,73 s`, 782,9 MB Spill).
- **Profilabruf (4.209 Zeilen, 8 Clients):** Cassandra 5.0.9 (`4,24 ms` Median, `9,92 ms` P95) und DuckDB (`4,27 ms` Median, `49,64 ms` P95) schlagen Spark SQL (`280,66 ms` Median) deutlich.
- **Fehlertoleranz:** Nach Stopp von Spark-Worker 2 im laufenden Betrieb wiederholte Spark die 2 abgebrochenen Tasks automatisch auf Worker 3 mit identischem Profil. Im 3-Knoten-Cassandra-Cluster (Replikationsfaktor 2) blieben nach Ausfall von Knoten 3 alle 48/48 Abfragen mit `LOCAL_ONE` und 22/48 mit `LOCAL_QUORUM` erfolgreich.

---

## Status & nächste Schritte bis zur Endabgabe

Die Pipeline, die Verifikation und der Referenzlauf `woche / sparsam` sind fertiggestellt. Für die Endabgabe folgen die noch offenen Skalierungs- und Wiederholungsmessungen auf der neuen Parquet-Pipeline (Details und genaue Aufrufe in [docs/Messplan.md](docs/Messplan.md)):

| Archivzeitraum | Nutzbare Tage | XZ-Download¹ | `sparsam` | `gross` | `verteilt` |
|---|---:|---:|---|---|---|
| 14.–20. Juli 2024 (`woche`) | 7 / 7 | 6,14 GB | [gemessen](Nachweis/woche-sparsam-r01/ergebnis.json) | [offen](docs/Messplan.md#woche) | [offen](docs/Messplan.md#woche) |
| 14. Juli–12. August 2024 (`monat`) | 30 / 30 | 24,67 GB | [offen](docs/Messplan.md#monat) | [offen](docs/Messplan.md#monat) | [offen](docs/Messplan.md#monat) |
| Kalenderjahr 2024 (`jahr`) | 366 / 366 | 393,47 GB | [offen](docs/Messplan.md#jahr) | [offen](docs/Messplan.md#jahr) | [offen](docs/Messplan.md#jahr) |
| 2020–2025 (`sechs`) | 2.142 / 2.192 | 2.366,68 GB | [offen](docs/Messplan.md#sechs) | [offen](docs/Messplan.md#sechs) | [offen](docs/Messplan.md#sechs) |

¹ Maximaler Download beim ersten Lauf; vorhandene geprüfte Eingaben werden wiederverwendet.

---

## Datenquelle & Rechte

[KV8-Tagesarchive](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) aus dem [Samengesteld archief reisinformatie Nederlands Openbaar Vervoer](https://trein.fwrite.org/idx.html) von Adriaan van Natijne und Simon Pellegrom ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Das Repository enthält kleine ausgewählte Proben, daraus abgeleitete Prüfsätze, synthetische Grenzfälle und das aggregierte Wochenprofil ([Inventar](Skalierung/inventar.json)).
