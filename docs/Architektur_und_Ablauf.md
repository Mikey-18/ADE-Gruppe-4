# Architektur, Code-Ablauf & Erklär-Leitfaden

[Zur Startseite](../README.md) · [Erkenntnisse & Entscheidungsregel](Erkenntnisse.md) · [Einrichtung & Fehlerhilfe](Start.md) · [Messmethode](Methode.md) · [Messplan](Messplan.md)

Dieses Dokument erklärt Schritt für Schritt, **wie die Anwendung aufgebaut ist**, **was intern bei jedem Schritt passiert** und **wie sich die zentralen Big-Data-Fragen (Skalierung, Partitionierung, Spilling, Fehlertoleranz)** anhand des Codes und der Messwerte nachvollziehen lassen.

---

## 1. Gesamtbild: Von der `.xz`-Datei bis zum geprüften Profil

![Zielarchitektur: Vom KV8-Archiv zum Warnprofil](ADE-KV8-Flowchart.png)

Die Verarbeitung teilt sich strikt in drei klar getrennte Stufen:

1. **Einmalige Aufbereitung (`Skalierung/bereit.py` → `Skalierung/aufbereitung.py`):**
   - Lädt ein KV8-Tagesarchiv (`.csv.xz`, fortsetzbar via `curl --continue-at -`) und prüft Dateigröße, XZ-Header und SHA-256.
   - Startet `xz -dc` im Container als Datenstrom – **der bis zu 45 GB große Rohtext landet niemals auf der SSD**.
   - Liest dynamisch die KV8-Kopfzeile (`\L...`), ordnet **15 von 76 Fachfeldern** per Name zu (robust gegenüber dem 65-Felder-Format von 2020–2023 und dem 76-Felder-Format von 2024) und ergänzt `ArchiveDay` + `ArchiveReceipt`.
   - Schreibt Blöcke à 131.072 Zeilen mit **PyArrow** direkt als **Zstd-komprimiertes Parquet (Stufe 3)** mit Dictionary-Encoding.
   - **Effekt in der Testwoche (14.–20.07.2024):** `156,30 GB` Rohtext (`6,14 GB` XZ) schrumpfen auf **`3,26 GB` Parquet** (−97,9 % gegenüber Text, −46,9 % gegenüber XZ) – **ohne eine einzige Meldungszeile zu verlieren** (alle 350.946.303 Updates bleiben erhalten).

2. **Zwei-Phasen-SQL-Berechnung (`Skalierung/dockerjobs.py` → `Skalierung/arbeit.py`):**
   - DuckDB und Spark SQL lesen **dieselben geprüften Parquet-Dateien** nacheinander in isolierten Docker-Containern (`--network none`, `--read-only`, feste CPU-/RAM-Limits, eigenes `/scratch`-Volume für Auslagerung).
   - **Phase 1 – Teilstände (`teilstand.sql` + `zeit.py`):** Verdichtet jeden Archivtag auf genau **eine zusammenführbare Zeile je Fahrthalt** (`7-teiliger Schlüssel`) und partitioniert die Ausgabe nach Betriebstag (`PARTITION_BY (partday)`).
   - **Phase 2 – Profil (`profil.sql`):** Liest pro Betriebstag die Teilstände aus allen beteiligten Archivtagen (und ggf. mehreren Workern), vereinigt sie endgültig je Fahrthalt und aggregiert die **12 Profilzähler** je `(opday, owner, line, mode)`.

3. **Automatische Verifikation (`Skalierung/start.py` / `Skalierung/kontrolle.py` / `Skalierung/nachpruefen.py`):**
   - Vergleicht jedes berechnete Profil **zeilenweise** zwischen DuckDB und Spark SQL (4 Schlüssel + 12 Zähler, keine Duplikate, Zähler-Invarianten wie `tp + fp + fn <= n <= stops`, SHA-256).
   - Nur bei 100 % Übereinstimmung wird ein Messlauf als `profil_gleich: true` abgeschlossen.

---

## 2. Aufrufkette im Code (wer ruft wen?)

```text
01_Messlauf_Kurz_Demo.cmd / 01_messlauf_kurz_demo.sh / python ade.py <befehl>
├── ade.py demo         → Skalierung/demo.py
│                         ├── nachpruefen.py (prüft Nachweis/woche-sparsam-r01 + SHA-256)
│                         ├── unittest discover -s tests (inkl. selbsttest.py Wiederanlauf)
│                         ├── einrichtung.py (baut/prüft Docker-Image falls nötig)
│                         └── kontrolle.py (Live-Lauf: Parser + DuckDB + Spark SQL auf Proben)
│
├── ade.py einrichten   → Skalierung/einrichtung.py (Image bauen + Selbstprobe im Container)
├── ade.py test <modus> → Skalierung/kontrolle.py   (Live-Funktionstest: sparsam/gross/verteilt)
└── ade.py lauf ...     → Skalierung/nacht.py → Skalierung/start.py
                          ├── quellen.py      (Inventar, Zeitfenster, fortsetzbare Downloads)
                          ├── bereit.py       (startet aufbereitung.py im Container, SHA-256-Cache)
                          ├── dockerjobs.py   (Container-Budget, Volumes, 3-Worker-Spark-Cluster)
                          ├── arbeit.py       (läuft IM Container: DuckDB / PySpark + cgroup/Events)
                          └── start.py        (Zeilenabgleich, Checkpointing, ergebnis.json/CSV)
```

---

## 3. Wie die SQL-Logik funktioniert (einfach erklärt)

### Warum zwei Phasen (`teilstand.sql` → `profil.sql`)?
Ein KV8-Archivtag wechselt gegen 04:00 Uhr morgens. Fahrten über Mitternacht erscheinen daher in **mehreren Tagesdateien** (in der Testwoche betraf das **199.473 Fahrthalte**). Würde man jeden Tag isoliert zählen, würden Halte doppelt gezählt oder späte Abfahrten vom Plan getrennt.
Phase 1 verdichtet daher jeden Archivtag auf eine assoziative Zwischenzeile je Fahrthalt (`partday = OperationDate`), und Phase 2 führt alle Zwischenzeilen desselben Betriebstags zusammen.

### Der `4 * t_us + 1 ± warnung`-Trick (ohne teure Window-Functions!)
Fachlich zählt für jede Frist (30 bzw. 15 Min. vor Planabfahrt) die **zuletzt im Archiv eingegangene Meldung** bis zum Stichtag (`t_us <= (plan_utc - 900) * 1000000`). Ein naives `ROW_NUMBER() OVER (PARTITION BY ... ORDER BY t_us DESC)` würde eine vollständige Sortierung aller 351 Mio. Zeilen erzwingen und ließe sich nicht mehr leicht über Archivgrenzen hinweg zweistufig aggregieren.

Stattdessen kodiert `teilstand.sql` den Zustand `warnung ∈ {-1, 0, +1}` direkt in die untersten zwei Bits der Mikrosekunden-Zeit `t_us`:

- `hi15 = max(4 * t_us + 1 + warnung)` → Rest mod 4 ist `0` (unbrauchbar), `1` (keine Warnung) oder `2` (Warnung).
- `lo15 = max(4 * t_us + 1 - warnung)` → Rest mod 4 ist gegenläufig (`2`, `1` oder `0`).

**Vorteile:**
1. **`max(...)` ist assoziativ und kommutativ:** Phase 1 kann lokal pro Archivtag oder pro Worker voraggregieren, Phase 2 bildet einfach erneut `max(hi15)` und `max(lo15)` über alle Teilstände – das Ergebnis ist mathematisch identisch zur globalen Auswertung!
2. **Automatische Konflikterkennung:** Gab es zum exakt selben Mikrosekunden-Zeitstempel zwei widersprüchliche Meldungen (z. B. `0` und `1`), liefert `hi15 % 4 = 2` und `lo15 % 4 = 1`, also `hi15 % 4 + lo15 % 4 = 3 != 2` → `profil.sql` erkennt den Konflikt und schließt den unklaren Fall sauber aus (`NULL`).
3. **Keine unbrauchbare Meldung „übersehen“:** Eine als ungenau markierte spätere Meldung (`warnung = -1`) hat ein größeres `t_us` als eine ältere Warnung und überschreibt sie gezielt mit Rest `0` statt herausgefiltert zu werden.

### Zeitzonen und Betriebszeiten > 24:00 Uhr (`Skalierung/zeit.py`)
- ÖV-Betriebszeiten wie `28:01:00` bedeuten 04:01 Uhr am Folgetag des Betriebstags `OperationDate`.
- `zeit.py` berechnet für jeden vorkommenden Betriebstag die exakten UTC-Offsets in `Europe/Amsterdam` (inkl. Sommer-/Winterzeitumstellung) und setzt sie als `CASE`-Ausdruck in `teilstand.sql` ein. Uneindeutige (doppelte) oder entfallene Ortsstunden beim Zeitwechsel werden explizit `NULL` gesetzt, damit keine falsche Zuordnung entsteht.

### Konkretes Kontrollbeispiel (HTM Tram 3, 15.07.2024)
Fahrt `30001`, Haltposition `27`, Haltestelle `1122`, geplante Abfahrt **`05:48:11`**:

| Stichtag | Letzter Archiv-Eingang | Prognose / Ist | Abweichung | Wirkung im Profil |
|---|---|---|---:|---|
| 30 Min. vorher (`05:18:11`) | `05:17:54,954` | `05:48:39` | `+28 s` | `fn30 + 1` (übersehen) |
| 15 Min. vorher (`05:33:11`) | `05:33:04,565` | `05:53:40` | `+329 s` | `tp15 + 1` (rechtzeitig erkannt) |
| Registrierte Abfahrt (`PASSED`) | – | `05:56:49` | `+518 s` | Tatsächlich ≥ 5 Min. verspätet |

Dieser reale Halt ist Teil des mitgelieferten Prüfdatensatzes `kontrolle` und wird bei jedem `python ade.py demo` live durch beide Engines berechnet und geprüft.

---

## 4. Konfiguration & Engine-Vergleich (DuckDB vs. Spark SQL)

Beide Engines erhalten in `Skalierung/arbeit.py` dieselben Hardware-Grenzen:

| Modus | Container-Budget | DuckDB 2.0.1 | Spark SQL 4.0.1 |
|---|---|---|---|
| `sparsam` | 1 × 2 vCPU, 3 GiB RAM | `threads=2`, `memory_limit=1664MiB`, `preserve_insertion_order=false`, `temp_directory=/scratch/spill` (max 24 GiB) | `local[2]`, `1664m` Heap, 32 Shuffle-Partitionen, AQE aktiviert, Zstd-Parquet |
| `gross` | 1 × 6 vCPU, 9 GiB RAM | `threads=6`, `memory_limit=4992MiB`, Spill bis 24 GiB | `local[6]`, `4992m` Heap, 96 Shuffle-Partitionen, AQE |
| `verteilt` | 3 × 2 vCPU, je 3 GiB RAM | 3 parallele Container (Dateien reihum verteilt) + 1 Merge-Container | Echtes **Spark Standalone**: 1 Master/Driver (`master`) + 3 Worker (`arbeit1..3`) im isolierten Docker-Netz |

### Warum war DuckDB im Wochenlauf 6,5× bis 8,4× schneller?
- **Ausführungsplan-Beweis (`SortAggregate` vs. `HASH_GROUP_BY`):** In [`2024-07-15-plan.txt`](../Nachweis/woche-sparsam-r01/Teilstaende/block-0001/spark/prozess/2024-07-15-plan.txt) wählt Spark SQL wegen der String-Aggregationen `min(mode)`, `min(src)` und `max(src)` kein `HashAggregate`, sondern **`SortAggregate` mit zwei vollständigen Sortierläufen** über bis zu 59,9 Mio. Zeilen/Tag + ~2 GB Shuffle + ~3 GB Disk-Spill. DuckDB führt dagegen in [`2024-07-15-plan.json`](../Nachweis/woche-sparsam-r01/Teilstaende/block-0001/duck/prozess/2024-07-15-plan.json) ein vektorisiertes C++-`HASH_GROUP_BY` ohne Shuffle aus.
- **Skalierung auf derselben Hardware (15.12.2026, Ryzen 7 5800X):** Von `sparsam` (2 vCPU) auf `gross` (6 vCPU) skaliert **Spark (2,17×: 1.100,7 s → 506,3 s)** prozentual etwas besser als **DuckDB (1,98×: 154,2 s → 77,8 s)**. Bei `verteilt` (3 × 2 vCPU) spart DuckDB durch kleinere Dateiblöcke pro Container das komplette SSD-Spilling (0 MB statt 2.668 MB bei `gross`), während bei Spark der 3-Worker-Cluster-Start auf einem PC mehr Overhead verursacht (`686,1 s` inkl. Start vs. `586,8 s` bei `gross`).
- **Konfiguration gegen Abstürze (Hinweis aus dem Projektgespräch):** Durch `preserve_insertion_order=false`, explizites `memory_limit` und `temp_directory` auf SSD stürzt DuckDB bei knappem RAM nicht ab, sondern lagert kontrolliert aus (`546–568 MB` bei `sparsam`, `2.668 MB` bei `gross`).
- **Wann kippt der Vorteil Richtung Spark?** Eine vollständige Analyse mit Hochrechnung (1 Woche bis 6 Jahre / 57,1 TB) und allen 4 Kipppunkten (inkl. globaler Joins aus der DB-Anschlussanalyse, Scale-Out auf physische Knoten, HDFS/S3 und Fehlertoleranz) steht in **[Erkenntnisse.md](Erkenntnisse.md)**.

---

## 5. Skalierung, Fehlertoleranz & Reproduzierbarkeit

- **Blockweises Checkpointing & Wiederanlauf (`start.py`):** Große Zeiträume (Monat, Jahr, 6 Jahre) werden in 7-Tages-Blöcke zerlegt. Jeder fertige Tag und jeder fertige Block schreibt atomare Prüfdateien (`ok.json`, `index.json`, `fertig.json`). Bei Abbruch (Stromausfall, Zeitbudget `--stunden`, `PAUSE`-Datei) setzt derselbe Befehl exakt am letzten Prüfpunkt fort – verifiziert im automatisierten Absturztest `Skalierung/selbsttest.py::test_rollierend`.
- **Rollierende Speicherfreigabe (`--rollierend`):** Für 366 Tage oder 6 Jahre (2,37 TB XZ) können neue Tageskopien nach erfolgreicher Prüfung der Teilstände blockweise wieder freigegeben werden, sodass der Datenbestand auch auf einer 500-GB-SSD verarbeitbar bleibt.
- **Echte Ausfalltests (Tag [`kv8-dreitagesversuch-2026-12-12`](https://github.com/Mikey-18/ADE-Gruppe-4/tree/kv8-dreitagesversuch-2026-12-12)):**
  - *Spark-Worker-Ausfall:* Stoppen von Worker 2 während der Verarbeitung → `ExecutorLostFailure` auf 2 Partitionen → automatische Neuausführung auf Worker 3 → identisches Profil.
  - *Cassandra-Knotenausfall (RF=2):* Stoppen von Knoten 3 → `LOCAL_ONE` liefert 48/48 Partitionen weiter aus, `LOCAL_QUORUM` 22/48 (genau die nicht betroffenen Replikatpaare).
- **Kryptografische Nachweisbarkeit:** `tests/test_team.py::test_semantics_unchanged` prüft bei jedem Lauf, dass die 6 fachlichen Kerndateien (`arbeit.py`, `aufbereitung.py`, `zeit.py`, `teilstand.sql`, `profil.sql`, `inventar.json`) bytegleich zur dokumentierten Wochenreferenz sind.
