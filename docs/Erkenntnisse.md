# Projekterkenntnisse: DuckDB vs. Apache Spark auf KV8-Verkehrsdaten

[Zur Startseite](../README.md) · [Architektur & Code-Erklärung](Architektur_und_Ablauf.md) · [Einrichtung](Start.md) · [Messplan](Messplan.md)

Dieses Dokument fasst die wichtigsten Ergebnisse unseres Projekts so zusammen, dass man auch **ohne Vorkenntnisse des Codes** sofort versteht, **worum es geht**, **was wir gemessen haben** und **ab wann sich Apache Spark gegenüber DuckDB wirklich lohnt**.

---

## 1. Worum geht es in 60 Sekunden?

Im öffentlichen Nahverkehr (Bus, Straßenbahn, Metro, Zug) melden Fahrzeuge laufend ihre erwartete Abfahrtszeit. Wir untersuchen anhand echter, archivierter Meldungen aus den Niederlanden (**KV8-Archiv**, CC BY 4.0) eine einfache Alltagsfrage:

> **Wenn ein Fahrzeug am Ende mindestens 5 Minuten zu spät abfährt – war diese Verspätung schon 30 Minuten oder 15 Minuten vor der geplanten Abfahrt in den Prognosen erkennbar?**

**Konkretes Beispiel (HTM Straßenbahn Linie 3, 15. Juli 2024, Halt 1122):**
- **Geplante Abfahrt:** `05:48:11`
- **Prognose 30 Min. vorher:** `05:48:39` (+28 s) → *keine Warnung* (Verspätung übersehen)
- **Prognose 15 Min. vorher:** `05:53:40` (+329 s) → **Warnung** (Verspätung rechtzeitig erkannt)
- **Tatsächlich registrierte Abfahrt:** `05:56:49` (+518 s, also 8 Min. 38 s zu spät)

Technisch vergleichen wir zwei sehr unterschiedliche Werkzeuge auf **denselben Daten** und mit **derselben SQL-Logik**:
- **DuckDB 2.0.1:** Eine schnelle, eingebettete SQL-Engine, die auf **einem einzelnen Rechner** läuft.
- **Apache Spark SQL 4.0.1:** Ein verteiltes Big-Data-Framework, das auf **mehreren Knoten im Cluster** laufen kann.

Beide Systeme müssen für jeden Betriebstag, jeden Betreiber, jede Linie und jedes Verkehrsmittel exakt dieselben Zähler liefern – erst wenn **alle 9.395 Profilzeilen zu 100 % übereinstimmen** (geprüft per SHA-256), vergleichen wir die Laufzeiten.

---

## 2. Warum ist das ein echtes Big-Data-Problem?

| Big-Data-Dimension | Konkrete Ausprägung im KV8-Projekt |
|---|---|
| **Volume (Datenmenge)** | **1 Woche:** 156,3 GB Rohtext (**350,95 Mio.** Meldungen) · **1 Jahr (2024):** 9,6 TB Rohtext · **6 Jahre (2020–2025):** **57,1 TB Rohtext** (2.142 Tagesarchive, 2,37 TB `.xz`-komprimiert). |
| **Variety (Struktur & Drift)** | Kein fertiger SQL-Dump, sondern blockweise `.xz`-komprimierte Text-Streams mit `\L`-Kopfzeilen, wechselnder Spaltenzahl zwischen Jahrgängen (65 Felder 2020–2023 vs. 76 Felder 2024), Betriebszeiten über 24 Uhr (`28:01:00`) und Sommer-/Winterzeitwechseln. |
| **Tagesübergreifende Ereignisse** | Archive wechseln gegen 04:00 Uhr morgens. Allein in einer Woche verteilten sich **199.473 Fahrthalte** auf mehrere Tagesdateien und mussten über Dateigrenzen hinweg zusammengeführt werden. |
| **Big-Data-ETL & Kompression** | Unsere Streaming-Aufbereitung ([`aufbereitung.py`](../Skalierung/aufbereitung.py)) entpackt `.xz` im Datenstrom, wählt 15 von 76 Feldern (+ Archivtag & Eingangszeit = 17 Spalten) und schreibt Zstd-Parquet: **156,3 GB Text schrumpfen auf 3,26 GB (−97,9 %)** – ohne eine einzige Meldung zu verlieren. |

---

## 3. Was wir gemessen haben: Alle drei Modi auf derselben Maschine

Am **15.12.2026** haben wir die komplette Testwoche (**14.–20. Juli 2024**, **350.946.303 Meldungen → 10.130.513 Fahrthalte → 9.395 Profilzeilen**) in allen drei Ressourcenmodi auf **exakt derselben Maschine** gemessen (**AMD Ryzen 7 5800X**, 8 Kerne / 16 Threads, Docker Desktop WSL 2 mit 16 vCPU / 15,6 GiB RAM, einmalige Aufbereitung separat 27 min 16 s; Download 16 min 22 s).

Jeder einzelne Lauf lieferte exakt dieselbe Profil-Prüfsumme (`439b47b8…`) wie die frühere Git-Referenz auf dem **AMD Ryzen 7 7800X3D** (`101,01 s` DuckDB vs. `850,63 s` Spark SQL im Modus `sparsam`):

| Modus | Container-Budget | DuckDB SQL | DuckDB inkl. Start | DuckDB Spill | Spark SQL | Spark inkl. Start | Spark Spill / Shuffle | Faktor (Spark / DuckDB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`sparsam`** | 1 × 2 vCPU, 3 GiB | **154,19 s** | 177,56 s | 546 MB | **1.100,66 s** | 1.144,20 s | 2.873 MB / 1.985 MB | **7,14×** |
| **`gross`** | 1 × 6 vCPU, 9 GiB | **77,78 s** | **105,16 s** | 2.668 MB | **506,32 s** | **586,84 s** | 3.083 MB / 2.150 MB | **6,51×** |
| **`verteilt`** | 3 × 2 vCPU, je 3 GiB *(+ Master bei Spark)* | **78,05 s** | 115,48 s | **0 MB** | **531,61 s** | 686,09 s | 2.789 MB / 2.150 MB | **6,81×** |

*Rohdaten im Repository unter [`Nachweis/woche-modi-2026-12-15/`](../Nachweis/woche-modi-2026-12-15/). Einzelmessungen (jeweils Runde 1).*

### Drei spannende Beobachtungen direkt aus dieser Messreihe

1. **Skalierung von 2 auf 6 vCPU (3× Ressourcen):**
   - **DuckDB:** `154,19 s` → `77,78 s` (**Speedup 1,98×**, Effizienz 66 %).
   - **Spark SQL:** `1.100,66 s` → `506,32 s` (**Speedup 2,17×**, Effizienz 72 %) – Spark skaliert prozentual also etwas besser als DuckDB, startet aber auf einem deutlich höheren Grundniveau.
2. **Warum `verteilt` bei DuckDB plötzlich 0 MB auf die SSD auslagert:**
   - Bei `gross` (6 Threads in einem Container) halten alle 6 Threads gleichzeitig Hash-Partitionen über alle 28 Tagesdateien im selben 5-GiB-Limit → DuckDB lagert **2.668 MB** aus (`74,27 s` in Phase 1).
   - Bei `verteilt` (3 getrennte Container mit je 1/3 der Dateien) sinkt der Speicherbedarf pro Container so weit, dass **0,0 MB** ausgelagert werden (`66,03 s` in Phase 1). Dafür kostet die anschließende Zusammenführung in Phase 2 (`12,02 s` statt `3,51 s`) die Ersparnis wieder auf – im Endergebnis liegen `gross` (`77,78 s`) und `verteilt` (`78,05 s`) praktisch gleichauf.
3. **Echter Cluster-Overhead auf einer einzelnen Maschine:**
   - Bei Spark braucht der 3-Worker-Standalone-Cluster (`verteilt`: Master + 3 Worker-Container) **154,5 s** für Container-/Cluster-Start und Koordination (`686,1 s` gesamt), während ein großer Einzelcontainer (`gross`, `local[6]`) nur **80,5 s** Overhead hat (`586,8 s` gesamt). **Ein Cluster auf einem einzigen PC lohnt sich also nicht** – Scale-Out bringt erst auf mehreren physischen Knoten Vorteile.

---

## 4. Überraschung: Warum war DuckDB 6,5× bis 8,4× schneller als Spark?

Intuitiv hätte man bei **351 Millionen Zeilen** vielleicht erwartet, dass Spark schneller ist. Ein Blick direkt in die gespeicherten Ausführungspläne ([`2024-07-15-plan.txt`](../Nachweis/woche-sparsam-r01/Teilstaende/block-0001/spark/prozess/2024-07-15-plan.txt) vs. [`2024-07-15-plan.json`](../Nachweis/woche-sparsam-r01/Teilstaende/block-0001/duck/prozess/2024-07-15-plan.json)) zeigt die **drei klaren technischen Ursachen**:

1. **Der Hauptgrund in Sparks Plan – `SortAggregate` statt `HashAggregate`:**
   - In [`teilstand.sql`](../Skalierung/teilstand.sql) aggregieren wir unter anderem `min(mode)`, `min(src)` und `max(src)` über **Textspalten (`STRING`)**.
   - Sparks schnelle Hash-Aggregation (`HashAggregate`) unterstützt im internen Speicherlayout nur primitive Fixbreiten-Typen (`INT`, `BIGINT`, `DOUBLE`). Sobald ein einziges `min(string)`/`max(string)` vorkommt, fällt Spark zwingend auf **`SortAggregate`** zurück: Spark muss **alle 58,7 Mio. Zeilen eines Werktags zweimal komplett nach dem 7-spaltigen Textschlüssel sortieren** ($O(N \log N)$), dazwischen ~2 GB über Shuffle-Dateien umverteilen und ~3 GB auf die SSD auslagern.
   - **DuckDB** dagegen führt ein vektorisiertes C++-**`HASH_GROUP_BY`** ($O(N)$) direkt auf Spaltenvektoren aus – ganz ohne Sortieren, ohne Shuffle und ohne JVM-/Garbage-Collection-Overhead.
2. **Tagweise Verarbeitung statt Mega-Query:**
   - Weil Phase 1 immer genau **einen Archivtag** verarbeitet (~300–560 MB Parquet), bleibt das Arbeitsset pro Query so klein, dass es problemlos in den Speicher einer einzelnen Maschine passt.
3. **Starke Datenreduktion (35:1) statt Join-Explosion:**
   - KV8 ist eine reine **`GROUP BY`-Aggregation** (351 Mio. Meldungen → 10,1 Mio. Halte → 9.395 Profilzeilen). Dafür sind moderne Single-Node-Engines wie DuckDB optimal gebaut.

---

## 5. Hochrechnung & Entscheidungsregel: Ab wann lohnt sich Spark wirklich?

### Hochrechnung auf größere KV8-Zeiträume (auf Basis von `woche gross`, 6 vCPU / 9 GiB, Ryzen 7 5800X)

Da jeder Archivtag einzeln verdichtet wird, wächst die Rechenzeit auf **einem PC** linear mit der Datenmenge:

| Zeitraum | Nutzbare Tage | Rohtext | Parquet (~) | Aufbereitung (1 Kern) | DuckDB SQL (6 vCPU) | Spark SQL (6 vCPU) |
|---|---:|---:|---:|---:|---:|---:|
| **1 Woche** *(gemessen)* | 7 | 156 GB | 3,26 GB | 27 Min. | **1,3 Min.** (`77,8 s`) | **8,4 Min.** (`506,3 s`) |
| **1 Monat** *(hochger.)* | 30 | 643 GB | ~13,4 GB | ~1,9 Std. | ~5,3 Min. | ~34,7 Min. |
| **1 Jahr 2024** *(hochger.)* | 366 | 9,6 TB | ~201 GB | ~28 Std. | ~1,3 Std. | ~8,7 Std. |
| **6 Jahre 2020–2025** *(hochger.)* | 2.142 | **57,1 TB** | **~1,19 TB** | **~7 Tage** *(1 Kern!)* | ~7,9 Std. | ~51,4 Std. *(auf 1 PC)* |

**Wichtige Erkenntnis:** Allein durch *mehr Tage* überholt Spark DuckDB auf **einem einzelnen Rechner** bei KV8-Aggregationen nicht. Der echte Kipppunkt entsteht erst über **vier konkrete Systemgrenzen**:

### Die 4 echten Kipppunkte zugunsten von Apache Spark

1. **Globale Joins & RAM-Grenze (schon auf 1 Maschine!):**
   - Bei einer reinen Tages-Aggregation schrumpfen die Daten. Bei einem **großen Zeitfenster-Self-Join** (wie in unserer früheren deutschen DB-Anschlussanalyse über 268 Mio. Halte → 732 Mio. Anschlusspaare) **explodiert** dagegen die Zwischenmenge.
   - Dort lag der Kipppunkt bereits bei **~1 bis 10 Monaten**: Bei 5 GiB Buffer-Limit stürzte DuckDB auf dem 10-Monats-Archiv **3/3-mal am Speicherlimit ab** (> 60 GiB Temp-Spill), während **Spark SQL in 255 s stabil durchlief** (16 GiB Spill). Selbst mit 7 GiB Limit musste DuckDB über **70 GiB** auslagern.
2. **Horizontaler Scale-Out über mehrere physische Knoten:**
   - DuckDB ist auf **einen Knoten** begrenzt. Sobald man z. B. **6 Jahre KV8 (57,1 TB Rohtext)** in kurzer Zeit aufbereiten und auswerten muss, braucht ein einzelner Aufbereitungskern **~7 Tage** – ein **Spark-Cluster auf 5–10 physischen Knoten** (40–80 Kerne) erledigt die 2.142 unabhängigen Tagesarchive parallel in **wenigen Stunden**.
   - Optimiert man das SQL für Spark (z. B. `mode`/`src` als Integer statt String → `HashAggregate` statt `SortAggregate`), sinkt Sparks Pro-Kern-Nachteil von ~6,5× auf ca. 2–3×; dann überholt ein Spark-Cluster eine Einzelmaschine bereits ab ca. **4–6 physischen Knoten**.
3. **Datenmenge > lokale SSD / verteilter Speicher (HDFS / S3):**
   - Spätestens im **Terabyte-Bereich** (6 Jahre KV8 = ~1,2 TB Parquet + Teilstände, oder europaweite ÖV-Daten mit 10–50 TB Parquet) liegen Daten in verteiltem Speicher (HDFS/S3). Spark liest und aggregiert parallel über die Netzwerk- und Disk-Bandbreite aller Knoten.
4. **Automatische Fehlertoleranz & Profilabruf im Betrieb:**
   - Im getaggten Vorgängerstand ([`kv8-dreitagesversuch-2026-12-12`](https://github.com/Mikey-18/ADE-Gruppe-4/tree/kv8-dreitagesversuch-2026-12-12)) haben wir live nachgewiesen:
     - **Spark-Worker-Ausfall:** Wird ein Worker mitten im Lauf gestoppt (`ExecutorLostFailure`), wiederholt Spark automatisch nur die verlorenen Partitionen auf einem anderen Worker und liefert das identische Profil. Bei DuckDB muss man Verteilung, Checkpointing und Wiederanlauf komplett selbst programmieren.
     - **Interaktiver Profilabruf (8 gleichzeitige Clients):** Für Millisekunden-Abfragen durch Endnutzer ist Spark SQL (`280,7 ms` Median) ungeeignet – hier gewinnen **Apache Cassandra** (`4,24 ms` Median, `9,92 ms` P95, bei Knotenausfall mit `LOCAL_ONE` 48/48 weiter verfügbar) und lokal **DuckDB** (`4,27 ms` Median, `49,64 ms` P95).

### Entscheidungsregel in 3 Sätzen (Fazit)

> **DuckDB** ist die erste Wahl (und 6–8× schneller) für tägliche/wöchentliche Pipelines, explorative Analysen und gut partitionierbare Aggregationen bis in den Bereich einiger hundert GB Parquet – solange jeder Rechenschritt in RAM und SSD **einer Maschine** passt.
>
> **Apache Spark** lohnt sich, sobald **(1)** globale Joins den Arbeitsspeicher eines Knotens sprengen, **(2)** Multi-TB-Bestände verteilt in HDFS/S3 liegen und auf **≥ 4–8 physischen Knoten** parallel verarbeitet werden sollen oder **(3)** **automatische Fehlertoleranz** bei mehrstündigen Cluster-Läufen benötigt wird.
>
> **Apache Cassandra** (oder lokal DuckDB) ergänzt die Architektur für schnelle, nebenläufige **Endnutzer-Abfragen** im Millisekundenbereich auf dem fertig berechneten Profil.

---

## 6. Fachliches Ergebnis für Fahrgäste (Testwoche 14.–20.07.2024)

Aus **10.130.513 Fahrthalten** (davon rund 8,1 Mio. mit vollständiger Prognose und registrierter Abfahrt) ergibt sich für Verspätungen **≥ 5 Minuten**:

| Vorlaufzeit vor Planabfahrt | Bewertbare Halte | Erkannte Verspätungen (TP) | Übersehene Verspätungen (FN) | Fehlalarme (FP) | **Erkennungsquote** | Präzision |
|---|---:|---:|---:|---:|---:|---:|
| **30 Minuten vorher** | 8.043.861 | 17.517 | 473.199 | 9.832 | **3,57 %** | 64,0 % |
| **15 Minuten vorher** | 8.164.677 | 67.023 | 427.174 | 18.049 | **13,56 %** | 78,8 % |

**Fazit aus den Verkehrsdaten:**
- **30 Minuten vor Planabfahrt** sind erst **3,57 %** der späteren 5-Minuten-Verspätungen in den offiziellen Echtzeitmeldungen sichtbar.
- **15 Minuten vorher** steigt die Erkennungsquote fast auf das Vierfache (**13,56 %**, also etwa jede siebte Verspätung), bei einer hohen Präzision von **78,8 %** (wenn gewarnt wird, stimmt die Warnung in fast vier von fünf Fällen).
- **Wichtige Einordnung:** Ein Großteil der Halte sind Busse; kurzfristige Störungen im Straßenverkehr entstehen oft erst weniger als 15 Minuten vor Abfahrt. Die Auswertung misst archivierte Systemmeldungen und erlaubt keinen Rückschluss auf das tatsächliche Fahrgastverhalten.
