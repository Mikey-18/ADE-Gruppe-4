# Den KV8-Versuch mit Docker und WSL 2 von Hand durchführen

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

Jeder Container hat ein Limit von 2 vCPU und 3 GiB RAM. Alle teilen sich einen Linux-Kernel und die SSD des PCs. Während der DuckDB-Messungen ist die Steuerung ein einfacher Linux-Prozess. Während der Spark-Messungen übernimmt sie zusätzlich die Rolle des Spark-Masters.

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

## Messnachweis vom 11. Dezember 2026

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
