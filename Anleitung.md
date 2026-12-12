# Den KV8-Versuch mit Docker und WSL 2 von Hand durchführen

Diese Anleitung reproduziert den gemessenen Rohtextversuch. Die [geplante Datenaufbereitung mit Parquet](Architektur/ADE-KV8-Architektur.md) ist getrennt beschrieben. Die folgenden Befehle verwenden weiterhin den gemeinsamen C++-Decoder.

Wir prüfen, ob eine Abfahrtsverspätung von mindestens fünf Minuten schon 15 oder 30 Minuten vor der geplanten Abfahrt erkennbar war. Dazu vergleichen wir archivierte Prognosen aus den Niederlanden mit der später gemeldeten Abfahrt. DuckDB und Spark zählen die Ergebnisse je Betriebstag, Betreiber, Linie und Verkehrsmittel. Anschließend beantworten DuckDB, Spark SQL und Cassandra dieselbe Frage aus der fertigen Tabelle.

Eine Tram soll um 08:00 Uhr abfahren. Um 07:45 Uhr nennt die Prognose 08:07 Uhr, später sind 08:06 Uhr als Abfahrt erfasst. Das zählt als richtige Warnung 15 Minuten vor Plan.

```text
Windows-PC
├── PowerShell und versuch.py – starten, messen, Ergebnisse vergleichen
└── Docker Desktop mit WSL 2 – eine Linux-VM, 8 vCPU, bis zu 12 GiB RAM insgesamt
    └── Steuer-Container (gateway) plus die Container der jeweiligen Phase
        ├── 1 oder 3 Rechenworker für DuckDB oder Spark
        └── 3 Datenbankknoten für Cassandra
```

Im Hauptvergleich hat jeder Container ein Limit von 2 vCPU und 3 GiB RAM. Alle teilen sich einen Linux-Kernel und die SSD des PCs. Während der DuckDB-Messungen steuert das Gateway den Versuch und führt bei drei Workern die Teilergebnisse zusammen. Während der Spark-Messungen übernimmt es die Rollen des Masters und des Treibers. Abschnitt 8 behandelt einen eigenen Budgetvergleich mit einem größeren DuckDB-Worker.

## 1. Docker öffnen und die Einstellungen prüfen

Starte **Docker Desktop** über das Windows-Startmenü. Auf diesem PC ist WSL 2 eingerichtet. Beim Nachbauen wählst du unter **Settings → General** das WSL-2-Backend. Unter **Resources → Advanced → Disk image location** liegt der Docker-Datenträger in `E:\ADE-KV8\Docker-WSL2\Docker-Datentraeger`. Darin liegen die Datenvolumes und der temporäre Platz für DuckDB und Spark. [Docker-Dokumentation](https://docs.docker.com/desktop/features/wsl/)

Die Datei `%USERPROFILE%\.wslconfig` enthält die folgenden Werte. Die RAM-Grenze gilt für alle WSL-2-Distributionen zusammen. WSL belegt den Speicher nach Bedarf. Beim Nachbauen den Ordner `E:\ADE-KV8\Docker-WSL2\WSL-Swap` anlegen und die Werte im vorhandenen Abschnitt ergänzen. Nach einer Änderung Docker beenden, offene WSL-Arbeit speichern, in PowerShell `wsl --shutdown` ausführen und Docker wieder öffnen. [Microsoft-Dokumentation](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)

```ini
[wsl2]
processors=8
memory=12GB
swapFile=E:\\ADE-KV8\\Docker-WSL2\\WSL-Swap\\swap.vhdx
```

Öffne **ein PowerShell-Fenster** und verwende es für die folgenden Schritte.

```powershell
Set-Location 'E:\ADE-KV8\Docker-WSL2'
wsl --list --verbose
python .\versuch.py status
```

Bei `docker-desktop` muss Version **2** stehen. Das Skript meldet `backend = wsl2`, acht CPUs und einen Docker-Datenträger auf E:. Unter `ram_limit_bytes` stehen 12.884.901.888 Byte. `ram_sichtbar_bytes` zeigt den für Linux nutzbaren Speicher.

## 2. Den kleinen Datenausschnitt vorbereiten

Vor der Handmessung einmal die Software und die echten Warnfälle prüfen. Die folgenden Befehle im Projektordner ausführen.

```powershell
python -X utf8 -m unittest discover -s tests -v
python -X utf8 -u .\versuch.py warnfaelle
```

Diese Kontrolle nutzt 22 ausgewählte Meldungen zu acht Halten. Die beiden Prognosen können aus derselben Meldung stammen. Für jede Kombination aus Warnung bei 30 Minuten, Warnung bei 15 Minuten und registrierter Verspätung ist ein Halt enthalten. Das Programm prüft zunächst jeden Halt und dann alle sieben Profilzeilen. Zwei Halte gehören zur gleichen Fahrt. Die Anteile in dieser absichtlichen Auswahl lassen sich nicht auf den Fahrplan übertragen.

Mit `python .\warnfaelle.py --extrahieren` lässt sich die Auswahl aus dem Originalarchiv neu erstellen. Die Halteschlüssel, Eingangszeitpunkte und erwarteten Ergebnisse stehen in `tests/warnfaelle.json`. Die Meldungsumschläge wurden auf die ausgewählten Zeilen gekürzt. Für die Vollmessung verwendet das Projekt nur die vollständigen Archive.

Die Originalarchive liegen in `E:\ADE-KV8\Daten`. Du brauchst die drei Dateien `kv8-2024-07-14.xz`, `kv8-2024-07-15.xz` und `kv8-2024-07-16.xz`. Die Downloadadressen und Prüfsummen stehen in `Eingaben\archivtage.json`. Zum Nachbauen gehören auch die Softwarepakete aus `image\pakete` zum Projekt. Windows benötigt Python ab Version 3.11.

```powershell
python .\versuch.py neu funktion | Tee-Object -Variable vorbereitung
if ($LASTEXITCODE -ne 0) { throw 'Vorbereitung fehlgeschlagen.' }
$lauf = @($vorbereitung)[-1].Trim()
$ordner = Join-Path '.\Ergebnisse' $lauf
```

Das Skript prüft die Pakete und die Archive, baut das Container-Image und startet die Steuerung. Es entnimmt pro Tag drei Stücke am Anfang des Archivs. Jedes Stück endet an einer Meldungsgrenze. Alle vier Rechenläufe lesen dieselben neun Stücke aus einem gemeinsamen Volume. Die letzte Ausgabezeile ist die Kennung deines Laufs. Sie steckt jetzt in `$lauf`.

Die neun Stücke umfassen **37.775.650 Byte**, rund 36 MiB. Mit den folgenden Befehlen siehst du die Dateinamen und vier Zeilen aus dem zweiten Archivtag.

```powershell
Get-ChildItem '.\Eingaben\ausschnitt\input' | Select-Object Name, Length
Get-Content '.\Eingaben\ausschnitt\input\2024-07-15-000.raw' -TotalCount 4
```

## 3. Die vier Profilberechnungen einzeln starten

Führe jede Zeile einzeln aus und warte auf ihre Ausgabe. Das Skript stellt jeweils die benötigten Container bereit und misst die Rechenphase. Die Bereitstellung der Container und das Entpacken der Eingabe liegen außerhalb dieser Zeit.

```powershell
python .\versuch.py schritt $lauf duck1
python .\versuch.py schritt $lauf spark1
python .\versuch.py schritt $lauf duck3
python .\versuch.py schritt $lauf spark3
```

| Schritt | Was passiert |
| --- | --- |
| `duck1` | Ein Worker liest die Meldungen und berechnet das gesamte Profil mit DuckDB. |
| `spark1` | Der Spark-Master verteilt die Arbeit auf einen angemeldeten Worker. |
| `duck3` | Das Messprogramm teilt die Eingabestücke auf drei DuckDB-Prozesse auf. Die Steuerung führt die Teilergebnisse zusammen. |
| `spark3` | Spark verteilt die Aufgaben auf drei angemeldete Worker und führt die Ergebnisse zusammen. |

Nach einem Schritt zeigt `docker --context desktop-linux compose --profile abruf ps --status running --services` die aktiven Container. Nach `duck1` sind es `gateway` und `worker3`, nach `spark3` die Steuerung und alle drei Worker. Die tatsächlich rechnenden Worker und ihre Ressourcenlimits stehen im Messprotokoll.

## 4. Prüfen, ob die Ergebnisse stimmen

```powershell
$bericht = Get-Content -Raw -Encoding UTF8 "$ordner\vergleich.json" | ConvertFrom-Json
$bericht.aufbau | Format-Table variant, rows_read, profile_rows, wall_s
$bericht.profil_identisch
```

Jede Variante muss aus **70.422 Meldungszeilen** genau **802 Profilzeilen** erzeugen. Das Skript vergleicht alle Schlüssel und alle zwölf Zähler jeder Profilzeile. Außerdem prüft es die Prüfsumme gegen den archivierten Kontrollwert. Bei Übereinstimmung zeigt die letzte Zeile `True`. In `wall_s` steht die Dauer der jeweiligen Rechenphase in Sekunden.

## 5. Das fertige Profil in drei Systemen abfragen

```powershell
python .\versuch.py schritt $lauf abruf-duckdb
python .\versuch.py schritt $lauf abruf-spark
python .\versuch.py schritt $lauf abruf-cassandra
```

Alle Systeme erhalten dieselbe Profildatei aus `duck1`. DuckDB baut eine Tabelle mit Index auf. Spark hält die Profildaten im Speicher. Für Cassandra stoppt das Skript die Rechenworker und startet nacheinander drei Datenbankknoten mit frischen Volumes. Cassandra speichert jede Partition auf zwei Knoten. Das Skript misst den Import, liest das Profil zur Kontrolle zurück und fragt dann die ausgewählte Linie ab.

Im kleinen Ausschnitt ist das die **GVB-Tramlinie 1**. Für den gewählten Zeitraum liefern alle drei Systeme dieselben **zwei Tageszeilen**. Gemessen werden je 32 Abfragen mit einem Client und mit acht gleichzeitigen Clients.

## 6. Messwerte ansehen und den Versuch beenden

```powershell
$bericht = Get-Content -Raw -Encoding UTF8 "$ordner\vergleich.json" | ConvertFrom-Json
$bericht | Select-Object profil_identisch, abruf_abgeschlossen, abruf_identisch
$bericht.abruf | Format-Table engine, rows_verified, profile_setup_s
$cassandra = $bericht.abruf | Where-Object engine -eq 'cassandra'
$cassandra.latency.'8' | Select-Object queries, median_ms, p95_ms
python .\versuch.py stop
```

Alle drei Prüffelder müssen `True` anzeigen. `profile_setup_s` enthält die Lade- bzw. Importzeit in Sekunden. Der Median in `median_ms` gibt an, nach welcher Zeit die Hälfte der Antworten eingetroffen war. Beim Wert `p95_ms` waren es 95 Prozent. Im Ergebnisordner stehen außerdem `umgebung.json` mit dem aktiven Backend und `cassandra-knoten.txt` mit dem Zustand der drei Knoten. Der Stopp beendet die Projektcontainer. Die Messdateien bleiben auf E:.

Tritt ein Fehler auf, lies die Fehlermeldung und das Protokoll des Schritts unter `$ordner`. Nach Behebung der Ursache kannst du denselben Schritt mit derselben Laufkennung wiederholen. Für einen neuen kompletten Funktionstest erledigt `python .\versuch.py funktion` die Schritte automatisch und stoppt die Container am Ende.

## 7. Alle drei Archivtage vergleichen

Für einen einzelnen Durchlauf mit vier Berechnungen, Profilabruf und Cassandra-Ausfallprobe genügt `python -X utf8 -u .\versuch.py drei-tage`. Die vollständige Messreihe enthält zusätzlich zwei Wiederholungen und eine separate Spark-Ausfallprobe. Dafür nur den folgenden Befehl ausführen.

```powershell
python -X utf8 -u .\versuchsreihe.py
```

1. Das Programm entpackt die drei Archive und prüft jedes Eingabeteil. Fehlt bei vorhandenem Tagesmanifest ein Teil oder stimmt seine Prüfsumme nicht, wird der Tag aus dem geprüften XZ-Archiv neu aufgebaut. Der Eintrag im Manifest wird erst nach dem vollständigen Entpacken ersetzt.
2. Der Ordner `Ergebnisse\<Laufkennung>-drei-tage` enthält den eingefrorenen Messplan und den ersten Vergleich. Es müssen 151.254.522 Meldungszeilen und 4.209 identische Profilzeilen mit zwölf Zählern herauskommen.
3. Die drei Systeme beantworten je Laststufe 32 Abfragen zur HTM-Tramlinie 3 und 96 Abfragen über 48 verschiedene Kombinationen aus Betreiber, Linie und Verkehrsmittel. Es gibt je einen Durchgang mit einem und acht Clients. Alle Sollantworten werden vor der Zeitmessung bestimmt. Jede Antwort wird nach der Zeitmessung geprüft.
4. Das Programm stoppt nur den dritten Cassandra-Testcontainer. Es prüft die gleichen 48 Schlüssel vor dem Stopp, während des Ausfalls und nach Wiederherstellung. Es liest mit `LOCAL_QUORUM` und separat mit `LOCAL_ONE`. Es gibt keinen automatischen Wechsel der Konsistenzstufe. Danach wird das gesamte Profil nochmals geprüft.
5. Für die getrennte Spark-Ausfallprobe stoppt das Programm Worker 2 während der Verarbeitung. Es prüft Wiederholungen auf einem anderen Worker, die Wiederanmeldung und das gesamte Profil. Die Dauer dieser Probe geht nicht in die regulären Laufzeiten ein.
6. In `runde-2` und `runde-3` stehen die weiteren Durchläufe. Die Reihenfolge wechselt. `wall_s` misst die Zeit des Aufrufs einschließlich des Programmstarts bei bereits bereitstehenden Diensten. Das Entpacken, der Containerstart und die Profilabfragen sind separate Schritte. Vor den regulären Dreitagesläufen bittet das Programm Linux, die Eingabedateien des Versuchs aus dem Dateicache freizugeben. Einen garantiert kalten Cache erzwingt das nicht.

Nach einer Unterbrechung kann die Reihe die bereits geprüften Schritte übernehmen. Die vollständige Kennung steht im Namen des Ergebnisordners. Das Programm vergleicht Quellstand, Image und Eingabeteile. Es startet keine zweite Messung parallel.

```powershell
$lauf = Read-Host 'Vollständige Kennung des Dreitageslaufs'
python -X utf8 -u .\versuchsreihe.py --fortsetzen $lauf
```

Unter `*-ressourcen.json` stehen die Stichproben der Linux-Container im Abstand von etwa einer halben Sekunde. Arbeitsspeicher für anonyme Seiten, Dateicache und DuckDB-Pufferspeicher sind verschiedene Größen. `peak_temp_dir_size_B` beschreibt die höchste gleichzeitige Belegung des temporären Verzeichnisses. `total_bytes_spilled_B` beschreibt die über den Lauf ausgelagerte Datenmenge. Bei drei DuckDB-Workern liegen die Workerwerte unter `maps`, die letzte SQL-Phase unter `telemetry`. Spark protokolliert die einzelnen Task-Versuche in `*-tasks.json`.

## 8. Das gleiche Workerbudget und die Zeitgrenzen überprüfen

Nach der vollständigen Messreihe stehen alle Projektcontainer still. In der PowerShell die neue Dreitageskennung eingeben und die drei Befehle nacheinander starten. Sie übernehmen das bestehende Image und prüfen den Programmstand.

```powershell
$lauf = Read-Host 'Kennung der vollständigen Dreitagesreihe'
python -X utf8 -u .\Kontrollen\basis.py $lauf
python -X utf8 -u .\Kontrollen\budget.py $lauf
python -X utf8 -u .\Kontrollen\abrufreihen.py $lauf
```

Die erste Kontrolle prüft den installierten Decoder an acht eindeutigen Zeitfällen und untersucht die doppelte Herbststunde separat. Anschließend berechnet sie die Erkennungsraten für Halte, die an beiden Stichtagen bewertbar sind. Dazu braucht sie die 64 Parquet-Zwischenstände aus dem ersten DuckDB-Lauf. Der Ordner `kontrollen` enthält auch die separat gemessenen Startzeiten der Dienste.

Die zweite Kontrolle prüft erneut alle 64 Rohteile und startet drei zusätzliche Messpaare. Sie vergleicht einen DuckDB-Worker mit 6 vCPU und 9 GiB mit drei Workern zu je 2 vCPU und 3 GiB. Nur für den Einzelworker überschreibt `Kontrollen/budget.yaml` die Standardlimits. Die drei Einstellungen im separat gespeicherten Programm `messen-gross.py` sind die Zahl der Dekodierprozesse, die DuckDB-Threads und das DuckDB-Speicherlimit. Die Steuerung stellt am Ende die normalen Limits wieder her und stoppt die Projektcontainer. Die Ergebnisse unter `budget` gehören zu einem eigenen Vergleich.

Die dritte Kontrolle wiederholt die Abrufe aus derselben Profildatei zweimal mit wechselnder Reihenfolge der Systeme. Je System und Laststufe umfasst eine Runde 32 Einzellinienabfragen und 96 gemischte Abfragen. Der Knotenausfall gehört nur zum ersten Durchgang. Die neuen Abrufrunden werden unter `abrufe` abgelegt.

## 9. Ergebnisse nachlesen und ohne laufende Container prüfen

Der [Messbericht vom 12. Dezember](Bericht/ADE-KV8-Docker-WSL2-Dreitagesversuch-2026-12-12.pdf) und die [ausführlichen Tabellen](Bericht/ADE-KV8-Docker-WSL2-Dreitagesversuch-2026-12-12.md) beziehen sich ausschließlich auf das dort genannte Messprotokoll. Die folgenden Befehle verwenden dessen vollständige lokale Ergebnisordner oder die Kopien aus dem entpackten Nachweispaket. Bei einem reinen Git-Klon bleiben neue Messprotokolle lokal und fehlen dort.

```powershell
python -X utf8 .\Bericht\pruefen.py
python -X utf8 .\Bericht\dokumentieren.py
```

Die Prüfung vergleicht die Profile, die zwölf Zähler, den Quellstand, die Messreihenfolge, die Laststufen, die Ausfallprotokolle und die Zusatzkontrollen. Die beiden Befehle benötigen Python ab 3.11 mit Standardbibliothek. Die PDF lässt sich zusätzlich unter Windows mit den Schriften Segoe UI und Consolas sowie ReportLab über `python -X utf8 .\Bericht\bericht_pdf.py` erzeugen.

Für eine neue Messreihe auch die Kennungen der beiden Funktionstests aus Abschnitt 2 übergeben. So bleiben die archivierten Tabellen erhalten. Die neue Auswertung liegt unter `Ergebnisse\<Laufkennung>\auswertung`.

```powershell
$warnung = Read-Host 'Kennung mit Endung -warnfaelle'
$ausschnitt = Read-Host 'Kennung mit Endung -funktion'
python -X utf8 .\Bericht\pruefen.py --lauf $lauf --warnfaelle $warnung --funktion $ausschnitt
```

Die Tabellen `messungen.csv`, `abruf.csv`, `warnungen.csv` und `budget.csv` im Ordner `Bericht` verwenden Semikolon und Dezimalkomma. Die Rohwerte, Profile und Zeitstempel stehen in den JSON-Dateien. Der archivierte Vergleich der Eingabestufe liegt unter `Ergebnisse\20261212-vorbereitung`.

## Historischer Messnachweis vom 11. Dezember 2026

Alle vier WSL-2-Profile stimmen Zeile für Zeile mit dem Hyper-V-Kontrollprofil vom 8. Dezember überein. Alle aktiven Container meldeten dieselbe Linux-Kernelinstanz. Die Bereitstellung des Ausschnitts dauerte 5,51 s.

| Profil berechnen | 1 Worker | 3 Worker |
| --- | ---: | ---: |
| DuckDB 2.0.1 | 0,53 s | 1,00 s |
| Spark 4.0.1 | 14,12 s | 15,87 s |

| Fertiges Profil nutzen | Laden bzw. Import | Median bei 1 Client | Median bei 8 Clients |
| --- | ---: | ---: | ---: |
| DuckDB | 0,006 s | 1,22 ms | 4,14 ms |
| Spark SQL | 4,127 s | 113,56 ms | 426,40 ms |
| Cassandra 5.0.9 | 0,516 s | 2,72 ms | 7,51 ms |

Die zwei zurückgegebenen Tageszeilen betreffen den **15. und 16. Juli 2024**. Die Werte stammen aus einem einzelnen Funktionstest mit kleinem Datenvolumen. Spark meldete dabei 0 Byte SSD-Spill. Für DuckDB enthält dieses Protokoll keinen Spill-Messwert.

Der Ergebnisordner auf E: heißt `Ergebnisse\20261211t084127444229z-funktion`. Im OneDrive-Ordner `Michi` liegt die Kopie des Messprotokolls als `ADE-KV8-WSL2-Funktionstest-2026-12-11.json`.
