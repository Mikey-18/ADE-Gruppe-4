# HKA · Advanced Data Engineering · Gruppe 4 (Vorabgabe)

**Wie früh waren Abfahrtsverspätungen im Nahverkehr erkennbar – und ab wann lohnt sich Apache Spark gegenüber DuckDB?**

Wir verarbeiten echte Echtzeit-Verkehrsmeldungen aus den Niederlanden (**KV8-Archiv**, bis zu **57,1 TB Rohtext** über 6 Jahre; Testwoche: **350,95 Mio. Meldungen**). **DuckDB 2.0.1** und **Apache Spark SQL 4.0.1** berechnen auf denselben 17-Spalten-Parquet-Dateien exakt dasselbe Warnprofil (9.395 bitgenau identische Profilzeilen).

> **Empfohlener Einstieg (4 Seiten kompakt, inkl. Architektur, Messwerte & Fazit):**
> **[Vorabgabe_Ueberblick.pdf](Vorabgabe_Ueberblick.pdf)**

---

## Lokal ausführen – welche Datei soll ich starten?

**Voraussetzungen:** Python 3.9+ (nur Standardbibliothek) und [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows/macOS) bzw. Docker Engine (Linux). Keine GitHub-CLI-Anmeldung und keine manuellen Downloads nötig.

| Datei | Zweck | Dauer & Datenmenge |
|---|---|---|
| **[01_Messlauf_Kurz_Demo.cmd](01_Messlauf_Kurz_Demo.cmd)** *(Windows)*<br>**[01_messlauf_kurz_demo.sh](01_messlauf_kurz_demo.sh)** *(Linux/macOS)* | **Hiermit starten! (Vorabgabe-Demo):** Prüft 9.395 Referenzzeilen + 17 Tests, baut einmalig das Container-Image, lässt DuckDB & Spark SQL live auf echten Proben laufen und öffnet automatisch **`Ergebnisbericht.html`** im Browser. | **ca. 30–40 s** *(beim 1. Start einmalig ~3–5 Min. fürs Image)* · **kein Archivdownload** |
| **[02_Messlauf_Vollstaendig_Lang.cmd](02_Messlauf_Vollstaendig_Lang.cmd)** *(Windows)*<br>**[02_messlauf_vollstaendig_lang.sh](02_messlauf_vollstaendig_lang.sh)** *(Linux/macOS)* | **Nur für echte Großmessungen:** Woche, Monat, Jahr 2024 oder 6 Jahre mit Checkpointing, Stundenbudget und automatischer Aktualisierung von `Ergebnisbericht.html`. | **Achtung – sehr lange Laufzeit!** Lädt **6,1 GB bis 2,37 TB** echte Archive; läuft **~30 Min. bis viele Stunden / mehrere Nächte** |

```powershell
# Windows (PowerShell oder Doppelklick auf 01_Messlauf_Kurz_Demo.cmd)
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
.\01_Messlauf_Kurz_Demo.cmd
```

```bash
# Linux / macOS
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
./01_messlauf_kurz_demo.sh
```

*Ohne Docker (reine Offline-Prüfung in ~3 s):* `python ade.py demo --ohne-docker` · *Echter 3-Worker-Spark-Cluster live:* `python ade.py demo --modus verteilt` · *HTML-Bericht jederzeit öffnen:* `python ade.py bericht`

---

## Ergebnisse & Fazit auf einen Blick

**Testwoche 14.–20. Juli 2024 (350,95 Mio. Meldungen → 3,26 GB Parquet, −97,9 % → 9.395 identische Profilzeilen)**, alle drei Modi am 15.12.2026 auf derselben Maschine gemessen (**AMD Ryzen 7 5800X**, Docker WSL 2):

| Modus | Container-Budget | DuckDB SQL | Spark SQL | Faktor |
|---|---|---:|---:|---:|
| **`sparsam`** | 1 × 2 vCPU, 3 GiB | **154,19 s** *(Spill 546 MB)* | **1.100,66 s** *(Spill 2,9 GB)* | **7,14×** |
| **`gross`** | 1 × 6 vCPU, 9 GiB | **77,78 s** *(Spill 2,7 GB)* | **506,32 s** *(Spill 3,1 GB)* | **6,51×** |
| **`verteilt`** | 3 × 2 vCPU, je 3 GiB *(+ Master)* | **78,05 s** *(Spill 0 MB)* | **531,61 s** *(Spill 2,8 GB)* | **6,81×** |

*(Referenzlauf auf schnellerem Ryzen 7 7800X3D, `sparsam`: DuckDB `101,01 s` vs. Spark `850,63 s` · Faktor `8,42×`, identischer Profil-Hash `439b47b8…`.)*

### Wann DuckDB, wann Spark? (Kurz-Fazit)

* **Warum DuckDB auf 1 PC 6,5×–8,4× schneller war:** Wegen String-Aggregationen (`min(mode)`, `min(src)`) fällt Spark im Ausführungsplan von `HashAggregate` auf **`SortAggregate`** zurück (2× komplettes Sortieren über bis zu 59,9 Mio. Zeilen/Tag + ~2 GB Shuffle). DuckDB rechnet per vektorisiertem C++-`HASH_GROUP_BY` ohne Shuffle; zudem passt jeder einzelne Archivtag (~500 MB Parquet) auf einen Knoten.
* **Ab wann sich Apache Spark lohnt:** Sobald **(1)** globale Joins den Einzelmaschinen-RAM sprengen *(frühere DB-Anschlussanalyse: DuckDB brach bei 70 GiB Spill ab, Spark lief stabil durch)*, **(2)** Multi-TB-Archive verteilt in HDFS/S3 liegen und auf **≥ 4–8 physischen Knoten** parallel verarbeitet werden (6 Jahre KV8 = **57,1 TB Rohtext**, ~7 Tage auf 1 Aufbereitungskern vs. wenige Stunden im Cluster) oder **(3)** **automatische Fehlertoleranz** (Task-Retry bei Worker-Ausfall, im Dreitagesversuch belegt) zählt.
* **Fachliches Ergebnis:** Von allen Verspätungen ≥ 5 Min. waren **30 Min. vorher 3,57 %** erkennbar, **15 Min. vorher 13,56 %** (Präzision 78,8 %).

---

## Struktur & weiterführende Unterlagen

* **[Vorabgabe_Ueberblick.pdf](Vorabgabe_Ueberblick.pdf)** – Kompakter 4-Seiten-Gesamtüberblick (Idee, Architektur, Messwerte, Hochrechnung, Fazit)
* **`Skalierung/` & `docker/`** – Pipeline-Code (`aufbereitung.py`, `teilstand.sql`, `profil.sql`, `arbeit.py`, `demo.py`, `bericht.py`) und Dockerfiles
* **`Nachweis/` & `tests/`** – Verifizierte Messnachweise (`woche-sparsam-r01`, `woche-modi-2026-12-15`) und 17 automatisierte Offline-Tests
* **Detail-Doku unter `docs/`:** [Erkenntnisse & Hochrechnung](docs/Erkenntnisse.md) · [Architektur & Code-Erklärung](docs/Architektur_und_Ablauf.md) · [Einrichtung & Fehlerhilfe](docs/Start.md) · [Messmethode](docs/Methode.md) · [Messplan](docs/Messplan.md) · [Wochenbericht vom 12.12. (PDF)](docs/ADE-KV8-Skalierung.pdf)

*Datenquelle: [KV8-Tagesarchive](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) aus dem niederländischen ÖV-Archiv von Adriaan van Natijne & Simon Pellegrom ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).*
