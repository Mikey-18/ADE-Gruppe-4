# Verspätungswarnungen im niederländischen Nahverkehr

**ADE · Gruppe 4 · Docker Desktop mit WSL 2 · 12. Dezember 2026**

Jede der vier Varianten verarbeitete alle drei KV8-Archive vom **14. bis 16. Juli 2024**. Die zwölf regulären Berechnungen ergaben jeweils **151.254.522 Meldungszeilen, 4.346.839 Fahrthalte und 4.209 identische Profilzeilen**. Alle vier Schlüsselspalten und alle zwölf Zähler je Zeile stimmen mit der unabhängigen Kontrolle überein.

- **Rechenzeit.** DuckDB · 3 Worker erreichte mit 49,79 s den niedrigsten Median der Hauptreihe. Bei gleichem Gesamtbudget war ein einzelner großer DuckDB-Worker mit 28,07 s in der Zusatzmessung schneller als drei kleine mit 38,73 s. Die erste Bereitstellung dauerte separat 369,0 s.
- **Nutzen der Warnungen.** Bei 15 Minuten Vorlauf erkannte die Regel 13,06 % der Verspätungen ab fünf Minuten. Bei 30 Minuten waren es 3,32 %. Für diesen Vergleich zählt jeder Fahrthalt nur einmal und ist zu beiden Zeitpunkten auswertbar.
- **Betriebsverhalten.** Spark wiederholte 2 unterbrochene Aufgaben auf einem anderen Worker. Bei Cassandra entschied neben der Replikation auch die verlangte Zahl an Antworten über die Verfügbarkeit.

Die Messung betrifft die drei vollständigen Tagesdateien auf einem PC. Sie belegt weder einen Lauf über 2020–2025 noch eine Rechenzeit von 18 oder 24 Stunden auf einem Worker.

## 1. Was wir berechnet haben

Wie oft war eine später registrierte Abfahrtsverspätung von mindestens fünf Minuten schon 30 oder 15 Minuten vor der geplanten Abfahrt erkennbar? Grundlage sind archivierte Meldungen. Wir prüfen, was bis zum Stichtag im Archiv eingetroffen war. Ob ein bestimmter Fahrgast diese Information gesehen hat, bleibt offen.

| Archivdatum | XZ in GB | Rohdaten in GB | Teile | Meldungszeilen |
| --- | ---: | ---: | ---: | ---: |
| 2024-07-14 | 0,493 | 14,752 | 14 | 32.671.882 |
| 2024-07-15 | 1,054 | 26,093 | 25 | 58.686.725 |
| 2024-07-16 | 1,086 | 26,627 | 25 | 59.895.915 |
| Gesamt | 2,634 | 67,472 | 64 | 151.254.522 |

Eine Meldung ist eine Aktualisierung eines Halts. Der gemeinsame C++-Decoder identifiziert den Halt über Betreiber, Betriebstag, interne Linie, Fahrt, Verstärker, Haltposition und Haltcode. Die Systeme führen die Teilstände auch über Archivgrenzen zusammen. 75.380 Halte kamen in mehreren Dateien vor. Die Profile gruppieren nach Betriebstag, Betreiber, interner Linie und Verkehrsmittel.

Für jede Vorlaufzeit `h` betrachten wir die letzte bis einschließlich `Plan − h` eingegangene Meldung. Eine Warnung liegt vor, wenn `ExpectedDepartureTime − TargetDepartureTime ≥ 300 s`. Die registrierte Abfahrt mit Status `PASSED` bestimmt über `RecordedDepartureTime − TargetDepartureTime ≥ 300 s`, ob der Halt tatsächlich als verspätet zählt. Bei geänderten Planzeiten, Ausfällen, fehlenden oder widersprüchlichen Werten wird der Fall für die betroffene Auswertung ausgeschlossen. Als ungenau gekennzeichnete Vorhersagen zählen ebenfalls nicht. Ein bereits gemeldeter Planwert kann als „keine Warnung“ zählen.

**Beispiel HTM-Tram 3 am 15. Juli.** Fahrt 30001, Haltposition 27, Code 1122. Die geplante Abfahrt war um 05:48:11 Uhr. 30 Minuten vorher lag die letzte erwartete Abfahrt bei 05:48:39 Uhr (+28 s). 15 Minuten vorher war es 05:53:40 Uhr (+329 s). Registriert wurde 05:56:49 Uhr (+518 s). Die Regel warnte erst beim zweiten Stichtag.

### Treffer und Fehlalarme an denselben Halten

| Fenster und Vorlauf | Halte | Treffer | Fehlalarm | Übersehen | Erkannt | Präzision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Archivfenster · 30 min | 3.620.515 | 6.818 | 4.352 | 198.389 | 3,32 % | 61,04 % |
| Archivfenster · 15 min | 3.620.515 | 26.803 | 7.883 | 178.404 | 13,06 % | 77,27 % |
| 15. Juli · 30 min | 1.417.695 | 2.259 | 1.833 | 71.984 | 3,04 % | 55,21 % |
| 15. Juli · 15 min | 1.417.695 | 9.174 | 3.228 | 65.069 | 12,36 % | 73,97 % |

**Erkennungsrate** = Treffer / (Treffer + übersehene Verspätungen). **Präzision** = Treffer / (Treffer + Fehlalarme). Bei 20.716 von 205.207 verspäteten Halten lag nur am späteren der beiden Stichtage eine Warnung vor. In 731 Fällen verschwand eine zuvor richtige Warnung.

Für beide Stichtage gemeinsam sind 3.620.515 von 4.346.839 Halten bewertbar (83,29 %). Die normalen Profilzähler haben je einen eigenen Nenner mit 3.620.779 bzw. 3.623.249 Halten. Den direkten Vergleich haben wir deshalb zusätzlich aus den 64 Zwischendateien berechnet und gegen eine unabhängige Python-Auswertung geprüft.

Die Archive wechseln um etwa 04:00 Uhr. Enthalten sind auch Teile der Betriebstage 13. und 17. Juli. Die letzte gespeicherte Meldung des dritten Archivs stammt vom 17. Juli um 03:52:16 Uhr Ortszeit. Alle Dateien wurden bis zum Ende gelesen. Vollständige Abdeckung aller Fahrten folgt daraus nicht. Der 15. Juli liegt im Inneren des Fensters. Unter seinen gemeinsam bewertbaren Halten entfallen 88,94 % auf Busse. Aussagen ausschließlich über Züge wären irreführend.

## 2. Aufbau und Messgrenzen

```text
Windows-PC · Python steuert und prüft
└── Docker Desktop · eine gemeinsame WSL-2-VM · 8 vCPU · bis 12 GiB RAM
    ├── Gateway · 2 vCPU · 3 GiB
    ├── Profilaufbau · je nach Lauf ein oder drei Worker à 2 vCPU und 3 GiB
    ├── Alternative für den Profilabruf · drei Cassandra-Knoten à 2 vCPU und 3 GiB
    └── SSD E · Eingaben und Zwischenstände gemeinsam, Auslagerung je Container
```

DuckDB 2.0.1 und Spark 4.0.1 arbeiten nacheinander. Beide nutzen dieselben 64 Eingabeteile und denselben C++-Decoder. DuckDB mit drei Workern nutzt drei extern koordinierte Prozesse. Jeder verdichtet seinen Anteil. Das Gateway vereint die Ergebnisse mit einer abschließenden SQL-Abfrage. Spark verteilt die Arbeit über seinen Scheduler und führt die Teilstände mit Spark SQL zusammen. Die Cassandra-Knoten starten erst nach dem Stopp der Rechenworker.

Der Wechsel von einem auf drei Worker erhöht auch das verfügbare CPU- und RAM-Budget. Die Container teilen sich CPU, Kernel und SSD eines einzigen PCs. Das begrenzt die Aussagekraft für physisch getrennte Server.

### Hauptmessung mit drei Durchläufen je Variante

| Profilaufbau | 1 in s | 2 in s | 3 in s | Median in s | MB/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| DuckDB · 1 Worker | 92,06 | 65,71 | 64,10 | 65,71 | 1.027 |
| DuckDB · 3 Worker | 56,00 | 40,09 | 49,79 | 49,79 | 1.355 |
| Spark · 1 Worker | 204,81 | 141,27 | 118,58 | 141,27 | 478 |
| Spark · 3 Worker | 88,95 | 66,24 | 63,15 | 66,24 | 1.019 |

Ein Durchlauf umfasst den Programmstart bei bereiten Diensten, Dekodierung, Schreiben der Zwischenstände, Zusammenführung und Ausgabe des Profils. Der Durchsatz ist die entpackte Eingabegröße geteilt durch den Median. Der Wechsel auf drei Worker senkte die Zeit von DuckDB um 24,2 % (Faktor 1,32) und von Spark um 53,1 % (Faktor 2,13).

Die Reihenfolge war in Runde 1 DuckDB 1, Spark 1, DuckDB 3, Spark 3. Runde 2 kehrte sie um. Runde 3 verwendete Spark 1, DuckDB 1, Spark 3, DuckDB 3. Dateibezogene Linux-Hinweise bitten um Freigabe des Caches. Ein vollständig kalter Cache ist nicht garantiert. Die Ausfall- und Zusatzmessungen gehen in keinen Median dieser Tabelle ein.

**Bereitstellung.** Die erstmalige Übertragung der lokalen Archive, das Entpacken und Prüfen dauerten 369,0 s. Die Wiederverwendung mit erneuter Datei- und Hashprüfung dauerte 138,8 s. Der Download ist jeweils ausgeschlossen. Ein separater Einzeltest erfasste den Dienststart samt Compose- und Bereitschaftsprüfung aus gestopptem Zustand. Das Image war bereits vorhanden.

| Dienststart | DuckDB 1 | DuckDB 3 | Spark 1 | Spark 3 |
| --- | ---: | ---: | ---: | ---: |
| Dauer in s | 1,42 | 1,80 | 4,36 | 11,68 |

### Kontrolle mit gleichem gesamten Workerbudget

| 6 vCPU und 9 GiB | 1 in s | 2 in s | 3 in s | Median in s | CPU-s | RAM¹ in GiB | Spill³ in MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 × 6 vCPU | 28,64 | 28,07 | 26,00 | 28,07 | 159,7 | 3,85 | 0,0 |
| 3 × 2 vCPU | 38,73 | 38,93 | 34,31 | 38,73 | 193,1 | 3,33 | 782,9 |

Der Einzelworker benötigte 27,5 % weniger Zeit als die drei Worker zusammen. In diesem separat ausgeführten Paarvergleich hat ein einzelner DuckDB-Worker sechs parallele Leser, sechs SQL-Threads und 5.250 MB DuckDB-Speicherlimit. Drei Worker haben jeweils zwei Leser, zwei SQL-Threads und 1.750 MB. Das Gateway hat in beiden Varianten zusätzlich 2 vCPU und 3 GiB. Nur bei der Aufteilung übernimmt es die Endaggregation. Alle sechs Profile sind identisch. Bei einem großen Worker meldete der SQL-Profiler im Median 0,0 MB Auslagerung, bei drei Workern insgesamt 782,9 MB. Die Aufteilung verändert neben dem Auslagern auch die Zwischenformate und die Zusammenführung. Den Anteil einer einzelnen Ursache an der Laufzeit können wir hier nicht trennen.

## 3. Ressourcen und Vorhersage

| Median je Variante | CPU-s | RAM¹ GiB | Lesen² GB | Schreiben² GB | Spill³ MB | Shuffle⁴ MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DuckDB · 1 Worker | 127,1 | 1,76 | 67,70 | 0,90 | 570,2 | – |
| DuckDB · 3 Worker | 244,4 | 3,63 | 67,70 | 1,33 | 764,8 | – |
| Spark · 1 Worker | 273,2 | 2,16 | 67,69 | 0,88 | 410,6 | 290,0 |
| Spark · 3 Worker | 346,3 | 5,06 | 67,69 | 0,65 | 424,4 | 353,5 |

1. Die CPU-Zeit summiert die Werte der aktiven Projektcontainer einschließlich Gateway. RAM zeigt das je Lauf ungefähr gleichzeitig beobachtete Maximum anonymer Speicherseiten im Abstand von etwa 0,5 s. Dateicache und weitere Kernelbelegungen kommen hinzu.
2. Lesen und Schreiben stammen aus der [Linux-cgroup](https://docs.kernel.org/admin-guide/cgroup-v2.html). Die virtuellen Blockgeräte liefern keine direkte Messung physischer SSD-Schreibvorgänge.
3. DuckDB meldet die kumulierten ausgelagerten Bytes seiner SQL-Phasen, Spark die Summe von `Disk Bytes Spilled`. Die Definitionen sind systemspezifisch. Der größte gemeldete [DuckDB-Puffer](https://duckdb.org/docs/2.0/dev/metrics) einer einzelnen Instanz betrug im Median 1.753,4 MB mit einem und 1.755,2 MB mit drei Workern. Die entsprechenden Spitzen im temporären Verzeichnis lagen bei 782,1 und 878,9 MB. Einzelspitzen wurden nicht addiert.
4. Shuffle bezeichnet die von Spark für die Umverteilung geschriebenen Bytes. Die DuckDB-Variante tauscht Parquet-Dateien über das gemeinsame Volume aus. Ein Strich kennzeichnet eine nicht anwendbare Metrik.

**Speicher auf Windows.** Die kleinste gemessene Reserve betrug 1,2 MiB. In 151 von 2.075 Stichproben standen weniger als 512 MiB zur Verfügung. In den zwölf regulären Läufen meldete keine gemessene Containergruppe einen speicherbedingten Prozessabbruch. Schwankungen der Hostlast und des Dateicaches können die Zeiten beeinflusst haben.

### Welche Phase braucht die Zeit?

| Median in Sekunden | Erste Phase | Endphase | Gesamt |
| --- | ---: | ---: | ---: |
| DuckDB · 1 Worker | 59,42 | 6,06 | 65,71 |
| DuckDB · 3 Worker | 40,63 | 6,28 | 49,79 |
| Spark · 1 Worker | 81,73 | 52,03 | 141,27 |
| Spark · 3 Worker | 29,50 | 30,26 | 66,24 |

Bei DuckDB mit drei Workern enthält die erste Phase auch die lokale Zusammenführung je Worker. Die letzte SQL-Phase läuft auf dem Gateway. Bei den übrigen Varianten deckt die erste Phase die Dekodierung bis zum Zwischenformat ab. Die Endphase umfasst Zusammenführung und Auswertung. Start- und Abschlussarbeiten sowie getrennt gebildete Mediane erklären Differenzen zur Gesamtdauer.

### Wie gut traf die Vorabschätzung?

| Rechenweg | Vorab in s | Median in s | Im Intervall |
| --- | ---: | ---: | ---: |
| DuckDB · 1 Worker | 178,9–250,8 | 65,7 | Nein |
| DuckDB · 3 Worker | 118,6–164,1 | 49,8 | Nein |
| Spark · 1 Worker | 226,2–304,1 | 141,3 | Nein |
| Spark · 3 Worker | 136,7–194,0 | 66,2 | Nein |

**Keiner der vier Mediane lag im vorhergesagten Intervall.** Alle vier Varianten waren schneller als erwartet. Die Schätzung vom 12. Dezember um 01:37 Uhr MEZ verwendete ältere QEMU-Zeiten für dieselben Julitage. Pro Variante wurde diese Referenzzeit mit dem 10. bzw. 90. Perzentil der Sekunden je GB aus 66 historischen Tagesläufen multipliziert und durch deren Median geteilt. Das ist eine Heuristik für einen Aufbauwechsel. Eine statistisch abgesicherte Prognose für weitere Jahre folgt daraus nicht. Die neue Messung trennt den Einfluss des Backends, der Cachelage und der übrigen Systemlast nicht kausal.

## 4. Das fertige Profil abfragen

Jedes System liest exakt das geprüfte Profil aus dem ersten DuckDB-Lauf. Vor der Zeitmessung haben wir alle 4.209 Zeilen aus dem jeweiligen Zielsystem zurückgelesen. Für jeden Schlüssel werden die Tageswerte für den 14., 15. und 16. Juli abgerufen. Der Import bzw. die Einrichtung wird je Durchgang einmal pro System gemessen. Zwei Zusatzrunden wiederholen den Abruf mit wechselnder Reihenfolge. Die folgenden Tabellen zeigen jeweils den Median der drei Durchgänge.

| System | Einrichtung | Zeit in s | Geprüfte Zeilen |
| --- | ---: | ---: | ---: |
| DuckDB 2.0.1 | Tabelle und Index | 0,020 | 4.209 |
| Spark SQL 4.0.1 | Cache, 1 Partition | 4,528 | 4.209 |
| Cassandra 5.0.9 | Import mit zwei Kopien | 1,683 | 4.209 |

Beim ersten Durchgang brauchten die drei Cassandra-Dienste zusammen rund 141 s, bis der Cluster bereit war. Diese Näherung beruht auf dem Docker-Erstellungszeitpunkt des ersten Knotens und dem Zeitstempel des Bereitschaftsprotokolls. Die separat gemessene Importzeit umfasst das Einfügen in die vorbereitete Tabelle.

Die erste Serie fragt HTM-Tram 3 jeweils 32-mal ab. Die zweite verwendet 48 verschiedene Kombinationen aus Betreiber, interner Linie und Verkehrsmittel. Enthalten sind 19 Bus-, 18 Tram-, fünf Metro-, vier Boots- und zwei Zuglinien. Jeder Schlüssel hat drei Tage mit verwertbaren Werten für beide Vorlaufzeiten. Er kommt zweimal vor. Zufallsstartwert 20261212. Alle Systeme erhalten pro Clientstufe dieselbe vorgegebene Folge. Bei acht Clients kann die tatsächliche Ausführungsreihenfolge abweichen. Vor der Messung erfolgt eine Aufwärmphase, beim Mix einmal je Schlüssel.

| System | Clients | HTM Median | HTM P95 | Mix Median | Mix P95 | Mix Abfragen/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DuckDB | 1 | 1,67 | 3,95 | 1,60 | 4,40 | 460,9 |
| DuckDB | 8 | 3,57 | 6,86 | 4,27 | 49,64 | 958,0 |
| Spark SQL | 1 | 141,12 | 315,22 | 60,95 | 83,85 | 15,7 |
| Spark SQL | 8 | 492,00 | 617,87 | 280,66 | 390,84 | 28,8 |
| Cassandra | 1 | 2,46 | 5,65 | 1,75 | 2,38 | 525,2 |
| Cassandra | 8 | 5,13 | 8,03 | 4,24 | 9,92 | 1.007,7 |

Alle Latenzen sind in **Millisekunden** angegeben. P95 ist die kleinste gemessene Zeit, bis zu der mindestens 95 % der Antworten eingetroffen waren. Jede einzelne Antwort wurde mit dem Referenzwert verglichen. Für den Mix führte jedes System pro Clientstufe dreimal 96 Abfragen aus. Die angegebenen P95-Werte sind die Mediane der drei jeweiligen 95. Perzentile. Die Einzelproben wurden nicht zu einer einzigen Verteilung zusammengezogen.

**Warum die Wiederholung wichtig ist.** Im ersten Durchgang fiel bei acht Clients ein großer Abstand zwischen dem Median und dem P95 von DuckDB auf. Deshalb haben wir im Anschluss an die Hauptreihe zwei getrennte Durchgänge ergänzt und die Reihenfolge der Systeme rotiert. Auf die 48 Linien greifen dabei alle drei Systeme in jeder Runde gleich zu.

| Linienmix · 8 Clients | P95 Runde 1 in ms | P95 Runde 2 in ms | P95 Runde 3 in ms | Median der P95 |
| --- | ---: | ---: | ---: | ---: |
| DuckDB | 55,73 | 49,64 | 13,96 | 49,64 |
| Spark SQL | 660,03 | 390,84 | 367,08 | 390,84 |
| Cassandra | 27,04 | 5,80 | 9,92 | 9,92 |

**Bei acht Clients lagen die Mediane von Cassandra und DuckDB praktisch gleichauf.** Die Differenz der ungerundeten Messwerte betrug 0,036 ms. Angesichts der Schwankungen gibt es bei dieser Kennzahl keinen belastbaren Sieger. Beim P95 lag Cassandra in allen drei Durchgängen niedriger. Die Mediane der P95-Werte betrugen 9,92 ms für Cassandra und 49,64 ms für DuckDB. Die drei Systeme beantworteten einschließlich der Einzellinie zusammen 2.304 gemessene Anfragen korrekt. Aufwärm- und Ausfallabfragen kommen gesondert hinzu.

Dieser Teil vergleicht verschiedene Zugriffswege auf ein kleines, bereits geladenes Profil. DuckDB arbeitet lokal, Spark SQL greift auf eine Cache-Partition zu und Cassandra ruft über ein Netzwerkprotokoll zwei Replikate ab. Eine allgemeine Aussage über die Leistung unter Dauerlast wäre voreilig.

**Kontrollabfrage HTM 3.** Diese Werte vom 15-Minuten-Stichtag kamen in allen drei Systemen an.

| Betriebstag | Bewertbar | Treffer | Fehlalarme | Übersehen |
| --- | ---: | ---: | ---: | ---: |
| 2024-07-14 | 5.368 | 0 | 0 | 70 |
| 2024-07-15 | 7.675 | 49 | 1 | 154 |
| 2024-07-16 | 7.737 | 0 | 6 | 57 |

## 5. Zwei unterschiedliche Ausfalltests

### Cassandra und die zwei Kopien

Eine Partition ist durch Profilversion, Betreiber, interne Linie und Verkehrsmittel bestimmt. Die Betriebstage stehen innerhalb der Partition. Insgesamt wurden 1.519 Partitionen überprüft. Bei Replikationsfaktor 2 verlangt `LOCAL_QUORUM` beide zuständigen Kopien. `LOCAL_ONE` fragt mit einer erforderlichen Antwort ab. Wir testeten beide Stufen getrennt und schalteten die Konsistenz bei Fehlern nicht automatisch herunter.

| Knotenzustand | Quorum erfolgreich | Quorum nicht verfügbar | LOCAL_ONE erfolgreich |
| --- | ---: | ---: | ---: |
| 3 aktiv | 48 | 0 | 48 |
| Nr. 3 gestoppt | 22 | 26 | 48 |
| Nr. 3 zurück | 48 | 0 | 48 |

Für die 48 Prüfschlüssel lagen 22 Replikatpaare auf den Knoten 1 und 2, 15 auf 1 und 3 sowie 11 auf 2 und 3. Der Stopp von Knoten 3 betraf somit genau 26 Schlüssel. Nach dem Wiederanlauf stimmte die Prüfsumme des gesamten Profils. Der Test verwendete einen unveränderten Datenstand und keine gleichzeitigen Schreibzugriffe. Er belegt keine allgemeine Aktualitätsgarantie für `LOCAL_ONE`. [Replikation und Konsistenz bei Cassandra](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html)

### Spark und die Wiederholung von Arbeit

Im zusätzlichen Dreitageslauf wurde Worker 2 während der Verarbeitung gestoppt. Spark registrierte die verlorenen Aufgaben und berechnete die beiden betroffenen Partitionen auf Worker 3 erneut. Die Ausfallprobe lief 71,00 s und lieferte das identische Profil. Wir haben für jede Wiederholung die Stage, Partition, Task-ID, Versuch, Start, Ende und ausführenden Worker aus dem Spark-Ereignisprotokoll geprüft.

| Stage / Partition | Task-ID | Versuch | Worker | Dauer in ms | Status |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 / 40 | 40 | 0 | 2 | 703 | ExecutorLostFailure |
| 0 / 40 | 44 | 1 | 3 | 2.142 | Success |
| 0 / 42 | 42 | 0 | 2 | 270 | ExecutorLostFailure |
| 0 / 42 | 43 | 1 | 3 | 2.218 | Success |

Das Ereignisprotokoll belegt die Wiederholung einzelner Aufgaben in diesem Lauf. Weil alle Container auf einem PC laufen, bleiben das Gateway, der gemeinsame Datenträger und der Host eigene Ausfallrisiken. Die Zusatzprobe ist kein kontrollierter Zeitvergleich für die Kosten eines Ausfalls. [Aufgabenwiederholung in Spark](https://spark.apache.org/docs/4.0.1/configuration.html#scheduling)

## 6. Was jetzt überprüfbar ist

- **Vorbereitung und Wiederanlauf.** Die acht Tests der Eingabestufe bestanden im Image. Unter Windows bestanden diese und vier weitere Tests. Ein fehlender, verkürzter, vertauschter oder bei gleicher Länge veränderter Teil führt zum Neuaufbau des betroffenen Tages aus dem geprüften XZ-Archiv. Ist die Quelle beschädigt, stoppt die Verarbeitung. Der Vollversuch hat alle 64 Teile gegen SHA-256 geprüft.
- **Speicher und Arbeitsverteilung.** Die DuckDB-Werte kommen aus dem Feld `system` der SQL-Profile. Bei drei Workern sind die Eingabemengen jetzt getrennt erfasst. Ihre Summe ergibt genau 67.472.439.293 Byte. Die parallele Phase erhält ihre eigene Zeitmessung.
- **Funktionstest.** Vier Systemeinstellungen erzeugten aus 70.422 Meldungszeilen die erwarteten 802 Profilzeilen. Zusätzlich wurden 22 echte Meldungszeilen zu acht gezielt ausgewählten Halten geprüft. Die acht Kombinationen aus Warnung bei 30 Minuten, Warnung bei 15 Minuten und Verspätung waren in allen vier Varianten korrekt. Zwei Halte teilen eine Profilgruppe. Daher entstehen sieben Profilzeilen. Die Fälle dienen der Funktionskontrolle und erlauben keine Aussage über Häufigkeiten.
- **Zeitgrenzen.** Das ausgelieferte Decoderprogramm bestand acht synthetische, eindeutig datierte Prüfungen einschließlich Mitternacht, Zeiten über 24 Uhr, Sommer- und Winterzeit sowie Übergängen. Geprüft wurde auch eine Meldung eine Mikrosekunde nach dem Stichtag. In der doppelten Herbststunde lässt sich eine Planzeit wie 02:30 Uhr ohne weiteren Bezug nicht eindeutig einem realen Zeitpunkt zuordnen. Das betrifft die gewählten Julitage nicht. Vor einem Mehrjahreslauf müssen doppelte und entfallene Ortszeiten fachlich geregelt werden.
- **Unabhängige Kontrolle.** Die vorhandene Python-Auswertung `Kontrollen/Referenz/rohkontrolle.py` hatte alle drei Archive ohne den Projektdecoder verarbeitet. Ihre Prüfsumme, alle zwölf Gesamtzähler und die gemeinsamen Grundgesamtheiten stimmen mit dieser Docker-Messung überein.

### Abweichungen und Wiederholungen

Beim ersten Start der Zusatzprüfung für gemeinsam auswertbare Halte konnte das Hilfsprogramm die Konsolenausgabe nicht als reines JSON lesen (`JSONDecodeError`, zusätzliche Daten). Die korrigierte Ausgabe trennt die Datenzeile vom Fortschritt. Die Prüfung wurde mit denselben Zwischenständen wiederholt. Die zwölf regulären Laufzeiten blieben unverändert.

Der ursprüngliche Messplan umfasst drei Runden Profilaufbau und eine Runde Profilabruf. Die Kontrolle bei gleichem Workerbudget, die Prüfung der Zeitgrenzen, die Neuberechnung der gemeinsamen Halte und die beiden weiteren Abrufrunden sind ergänzend ausgewiesen. Für die Vorbereitung, die Funktionstests und die Messreihe hat Docker die Images jeweils neu gebaut. Die 14 Prüfsummen im Softwaremanifest für Warnfälle, Ausschnitt und Hauptreihe stimmen überein. Bei der früheren Vorbereitung war die Eingabestufe bereits identisch.

### Nachvollziehen

Der Auswertungsordner ist `Bericht` im Projekt `E:\ADE-KV8\Docker-WSL2`. Alle Pfade sind ab dem Projektordner angegeben.

| Zweck | Pfad |
| --- | --- |
| Vollständiger Versuch | `Ergebnisse/20261212t004244560915z-drei-tage/` |
| Ausschnitt | `Ergebnisse/20261212t003736013510z-funktion/` |
| Acht Halte | `Ergebnisse/20261212t003613253150z-warnfaelle/` |
| Eingabestufe und Tests | `Ergebnisse/20261212-vorbereitung/` |
| Vorhersagen | `Messplan/zeitannahmen-20261212.json` |
| Tabelle der zwölf regulären Läufe | `Bericht/messungen.csv` |
| Weitere Tabellen | `Bericht/abruf.csv`, `Bericht/budget.csv`, `Bericht/warnungen.csv` |
| Berechnete Kennzahlen | `Bericht/auswertung.json` |

SHA-256 der sortierten Profilzeilen

```text
9e8224df6ae145ddec165867d0c3e42c44545cffbdd0e08a3202215567209db3
```

**Archivierte Messwerte prüfen.** Im entpackten Nachweispaket genügen Python ab 3.11 und die Standardbibliothek. Aus dem Projektordner ausführen.

```powershell
python -X utf8 Bericht\pruefen.py
python -X utf8 Bericht\dokumentieren.py
```

**Neu messen.** Voraussetzungen und Installation stehen in `Anleitung.md`. Die folgenden Befehle verwenden einen frisch ausgegebenen Laufnamen. Die auf dem eigenen PC erzeugten Zeiten werden abweichen.

```powershell
python -X utf8 -m unittest discover -s tests -v
python -X utf8 -u versuch.py funktion
python -X utf8 -u versuchsreihe.py
$lauf = Read-Host 'Kennung der neuen Dreitagesreihe'
python -X utf8 -u Kontrollen\basis.py $lauf
python -X utf8 -u Kontrollen\budget.py $lauf
python -X utf8 -u Kontrollen\abrufreihen.py $lauf
```

Die Hauptmessung lässt sich nach einer Unterbrechung mit `python -X utf8 -u versuchsreihe.py --fortsetzen $lauf` wieder aufnehmen. Quellstand, Docker-Image und Eingabeteile werden verglichen. Die Kennungen der archivierten Messung bleiben für die Offline-Prüfung voreingestellt. Für einen neuen Durchlauf nimmt `Bericht/pruefen.py` die Optionen `--lauf`, `--funktion` und `--warnfaelle` entgegen.

**Quellen und Abgrenzung.** [Niederländisches ÖV-Archiv](https://trein.fwrite.org/idx.html) von Adriaan van Natijne und Simon Pellegrom. [Sammlung CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [KV8-Dateiliste](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) und [BISON-Felddefinitionen](https://bison.dova.nu/sites/default/files/bestanden/TMI8%20Geplande%20en%20Actuele%20Reisinformatie%20op%20Halteniveau%20%28kv%207-8%29%20v8.5.1.1%20release.pdf#page=27). Eigene Auswahl, Verdichtung und Auswertung mit Unterstützung von Codex. UTC-Zeiten stehen in den maschinenlesbaren Protokollen. Frühere Versuche mit dem deutschen Datensatz und den QEMU-VMs sind getrennte Versuche.
