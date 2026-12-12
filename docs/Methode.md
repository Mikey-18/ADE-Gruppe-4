# Die Messung verstehen

## Woher die Daten kommen

Die [niederländischen KV8-Tagesarchive](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) enthalten aufeinanderfolgende Aktualisierungen eines Fahrthalts. Eine Zeile ist eine Meldung zu einem Halt. Viele Meldungen können zur selben Abfahrt gehören. Die historischen Prognosen werden rückblickend geprüft. Das Projekt misst keine Fahrgastentscheidungen und fragt keine Live-Schnittstelle ab.

Im [eingefrorenen Verzeichnis](../Skalierung/inventar.json) vom 7. Dezember 2026 stehen URL und erwartete Größen für 2.142 nutzbare Archive. Für 42 Kalendertage fehlt ein Archiv, bei acht weiteren war der XZ-Index defekt. Ein nutzbarer Index garantiert noch keine vollständige inhaltliche Qualität. Die Verarbeitung prüft die empfangene Größe, XZ-Integrität, entpackte Länge und verfügbare lokale Prüfsummen. Eine veröffentlichte Prüfsumme des Anbieters für jede Datei liegt dem Versuch nicht vor.

## Vom Archiv zum Warnprofil

1. [Python und PyArrow](../Skalierung/aufbereitung.py) lesen einen XZ-Datenstrom. 15 KV8-Felder plus Archivtag und Eingangszeit ergeben 17 Parquet-Spalten. Die gemeinsame Aufbereitung verhindert abweichende Textinterpretationen und wird getrennt gemessen. Die Spalten sind mit Zstandard auf Stufe 3 komprimiert.
2. [SQL je Archivtag](../Skalierung/teilstand.sql) gruppiert nach Unternehmen, Betriebstag, Linie, Fahrt, Verstärker, Halteposition und Haltestelle. Die letzte bis zum Stichtag im Archiv eingegangene Prognose zählt. Die Grenze ist die Planabfahrt abzüglich 15 bzw. 30 Minuten. Eine Prognose ab 300 Sekunden Verspätung gilt als Warnung.
3. [Zeitregeln](../Skalierung/zeit.py) behandeln Uhrzeiten nach 24 Uhr, UTC-Offsets und die Ortszeit in Amsterdam. Eine fehlende oder doppelte Ortsstunde ohne eindeutige Zuordnung bleibt offen. Der jüngste Zeitstempel wird mit zwei entgegengesetzt sortierenden Statuswerten kodiert. So bleiben Konflikte am selben Eingangszeitpunkt nach dem Zusammenführen erkennbar.
4. [SQL je Betriebstag](../Skalierung/profil.sql) vereinigt die Teilstände aller zugehörigen Archive. Einzelne Fahrten überschreiten die Tagesgrenze. Ein Halt zählt erst nach dem Zusammenführen. Ausfall, geänderte Planzeit, unbrauchbare Prognose und Konflikte können eine Bewertung ausschließen. Für die beobachtete Abfahrt sind `PASSED` und eine registrierte Zeit erforderlich.
5. [Der Controller](../Skalierung/start.py) vergleicht jedes Profil je Betriebstag, Betreiber, Linie und Verkehrsmittel. Er prüft alle vier Schlüssel und zwölf Zähler, keine Duplikate und die Zählergrenzen. Ein abweichendes Ergebnis verhindert den Abschluss.

**Beispiel vom 15. Juli 2024.** Die HTM-Tram 3 sollte um 05:48:11 abfahren. 30 Minuten vorher lautete die Prognose 05:48:39, 15 Minuten vorher 05:53:40. Registriert wurde 05:56:49. Die Abfahrt lag damit 518 Sekunden hinter Plan. Die Prognose mit 15 Minuten Vorlauf erkannte die Verspätung. Mit 30 Minuten Vorlauf blieb sie unerkannt.

Für jeden Vorlauf zählt die Erkennungsquote die Treffer im Verhältnis zu allen auswertbaren tatsächlichen Verspätungen dieser Frist.

$$
E_h = \frac{TP_h}{TP_h + FN_h}\,\cdot 100\,\%
$$

**TP** steht für erkannte Verspätungen und **FN** für übersehene. Fehlalarme **FP** werden separat ausgewiesen. Die Nenner können sich zwischen 15 und 30 Minuten unterscheiden.

### Ältere Formate

Die erste kontrollierte Meldung vom [25. Januar 2020](https://trein.fwrite.org/dedup/2020-01/KV8passtimes_2020-01-25.csv.xz) hat 65 Felder. `TransportType` und `PredictionInaccurate` fehlen. Dieselbe Abweichung trat in Stichproben vom 3. August 2021, 1. Mai 2022 und 1. Februar 2023 auf. Die geprüften Meldungen der Referenzwoche haben 76 Felder. Das sind Stichproben, keine vollständige Prüfung aller Jahre.

Bei fehlendem Verkehrsmittel steht `Unknown`. Bei fehlender Kennzeichnung ungenauer Prognosen kann der Filter diese Ungenauigkeit nicht erkennen. Das kann Zeitvergleiche zwischen Jahrgängen verzerren. Fehlende optionale Felder und gekürzte Zeilen stehen in `archivtage.json` unter `missing_optional_headers` und `short`. Bei unbekannten Pflichtfeldern stoppt die Aufbereitung. Zusätzlich die Zähler `updates` und `used` vergleichen.

## Was die Zeitangaben enthalten

| Größe | Bedeutung |
|---|---|
| Aufbereitung | Entpacken, Feldprojektion, Parquet schreiben und prüfen. Frühere Arbeit aus dem Cache gesondert beachten. |
| SQL-Zeit | Eingaberegistrierung, Planung, Lesen, Berechnung und Ausgabe der Teilstände bzw. Rückgabe der Profilzeilen. |
| Zeit mit Start | Einschließlich Containerstart, Prozessstart, Protokollierung und Beenden. |
| CPU und RAM | Container-CPU während der Rechenschritte und höchster beobachteter anonymer Speicher. Beim verteilten Spark erfassen diese Werte nur den Steuercontainer. |
| Spill und Shuffle | DuckDB meldet `total_bytes_spilled`. Spark ermittelt `Disk Bytes Spilled` und Shuffle-Bytes aus Task-Ereignissen. Die Definitionen sind systemspezifisch. |

DuckDB nutzt einen eingebetteten SQL-Prozess. Im Modus `verteilt` teilt [Python](../Skalierung/dockerjobs.py) die Dateien auf drei Prozesse auf und führt die Teilstände in einem Prozess zusammen. Für parallel laufende DuckDB-Prozesse zählt pro Block die größte der drei aufsummierten SQL-Zeiten.

Spark läuft bei `sparsam` und `gross` lokal. Bei `verteilt` koordiniert ein Master mit Treiber drei Worker. Die Container teilen dieselbe physische CPU und SSD. Der zusätzliche Spark-Steuercontainer beansprucht Ressourcen. Die drei Worker haben zusammen 6 vCPU und 9 GiB, genau wie der große Einzelcontainer. Nur der Vergleich innerhalb desselben Modus und auf demselben Rechner isoliert die Wahl des Systems weitgehend.

Die [Ausführungslogik](../Skalierung/arbeit.py) setzt für DuckDB ein Speicherlimit von 1.664 bzw. 4.992 MiB und maximal 24 GiB temporäre Dateien pro Rechenprozess. Spark erhält den gleichen nominellen Heap je Rechenprozess, 32 bzw. 96 Shuffle-Partitionen und adaptive Optimierung. Das Containerlimit deckt auch weiteren Prozessspeicher ab. Im verteilten Betrieb erhält der Spark-Treiber 1.350 MiB Heap.

## Aussagekraft und Nachweis

Das vollständige Ergebnis der [Woche](../Nachweis/woche-sparsam-r01/ergebnis.json) ist eine Einzelmessung. Es belegt keine generelle Überlegenheit einer Technologie. Die Rechenblöcke sind auf sieben Archive begrenzt. Eine größere Zahl von Tagen bedeutet daher mehr Blöcke und größere dauerhafte Teilstände. Der einzelne SQL-Schritt wächst nicht proportional zum gesamten Datenbestand.

Die [ursprünglichen Quellen](../Nachweis/woche-sparsam-r01/Quellstand) dokumentieren die Messung. Das Team-Setup ergänzt portable Pfade, eine prüfbare Einrichtung, zusätzliche Tests und einen Export. Die fachlichen SQL-Dateien, die Projektion, die Zeitberechnung und der innerhalb des Containers gemessene Code werden auf Bytegleichheit mit der Referenz geprüft.

Der [frühere Dreitagesversuch](https://github.com/Mikey-18/ADE-Gruppe-4/tree/kv8-dreitagesversuch-2026-12-12) umfasste einen gemeinsamen C++-Decoder, den Profilabruf und eine Ausfallprobe mit Cassandra. Der aktuelle Versuch endet beim geprüften Profil. Die Laufzeiten beider Versuchsreihen lassen sich wegen der unterschiedlichen Messgrenzen nur eingeschränkt vergleichen.

**Quellen und Rechte.** Das [Archiv](https://trein.fwrite.org/idx.html) von Adriaan van Natijne und Simon Pellegrom ist als Sammlung unter [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) gekennzeichnet. Es enthält Verkehrsmeldungen verschiedener Betreiber. Im Projekt wurden einzelne Blöcke ausgeschnitten, ausgewählte Felder nach Parquet übertragen und zu Warnprofilen verdichtet. Synthetische Fälle stehen in [Beispiele/extra](../Skalierung/Beispiele/extra). Entwicklung und Dokumentation mit Unterstützung von Codex.
