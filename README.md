# ADE Gruppe 4 · Verspätungsprognosen im niederländischen Nahverkehr

> **Archiv des Dreitagesversuchs.** Dieser Stand enthält den C++-Decoder, den Profilabruf mit Cassandra und die damaligen Messergebnisse. Für den aktuellen Parquet-Vergleich und die offenen Langzeitversuche geht es [hier zum Hauptzweig](https://github.com/Mikey-18/ADE-Gruppe-4/tree/main).

Wie oft war eine Abfahrtsverspätung von mindestens fünf Minuten bereits 15 oder 30 Minuten vor Plan erkennbar? DuckDB und Spark berechnen aus archivierten KV8-Meldungen dasselbe Profil je Betriebstag, Betreiber, Linie und Verkehrsmittel. DuckDB, Spark SQL und Cassandra beantworten anschließend dieselbe Linienabfrage. Cassandra importiert das fertige Profil in einen Cluster aus drei Knoten.

## Architektur mit gemeinsamer Datenaufbereitung

Im [neuen Architekturplan](Architektur/ADE-KV8-Architektur.md) bereitet das Gateway jeden Archivtag einmal auf. DuckDB und Spark sollen anschließend dieselben 17 Parquet-Spalten direkt lesen und die Warnungen selbst berechnen. Die geprüfte Arbeitskopie enthält alle 151.254.522 Meldungen auf 1,40 GB. Der direkte SQL-Vergleich steht noch aus. Die folgenden Laufzeiten gelten für den bisherigen Rohtextversuch mit gemeinsamem C++-Decoder.

[Datenfluss als Grafik](Architektur/ADE-KV8-Datenfluss.svg) · [Bearbeitbarer Plan mit sechs Ansichten](Architektur/ADE-KV8-Architektur.html) · Die HTML-Datei lokal im Browser öffnen.

## Ergebnis vom 12. Dezember 2026

Alle zwölf regulären Docker-Läufe haben aus den drei vollständigen Tagesarchiven vom 14. bis 16. Juli 2024 jeweils **151.254.522 Meldungszeilen** verarbeitet und dieselben **4.209 Profilzeilen** geliefert. Die erste Bereitstellung dauerte separat 369,02 s. Die Tabelle zeigt den Median aus drei Durchläufen je Variante bei bereits gestarteten Diensten.

| Profil aufbauen | 1 Worker | 3 Worker | Zeitersparnis |
| --- | ---: | ---: | ---: |
| DuckDB 2.0.1 | 65,71 s | 49,79 s | 24,2 % |
| Spark 4.0.1 | 141,27 s | 66,24 s | 53,1 % |

Beim Wechsel von einem auf drei Worker stieg das Workerbudget von 2 auf 6 vCPU und von 3 auf 9 GiB. DuckDB nutzte drei extern koordinierte Prozesse. In der [separaten Kontrolle bei gleichem Gesamtbudget](Bericht/budget.csv) brauchte ein großer DuckDB-Worker mit 6 vCPU und 9 GiB im Median **28,07 s**, die drei kleineren Worker **38,73 s**. Alle sechs Profile stimmten überein. Das Ergebnis gilt für den gemeinsamen Windows-PC mit einer SSD.

Nach dem Ausfall eines Spark-Workers übernahm ein anderer zwei unterbrochene Aufgaben. Bei Cassandra 5.0.9 waren mit einem gestoppten Knoten und zwei Kopien 22 von 48 Linien mit `LOCAL_QUORUM` und alle 48 mit `LOCAL_ONE` abrufbar. Nach seiner Rückkehr stimmte das vollständige Profil.

Von 3.620.515 Halten mit zwei auswertbaren Vorlaufzeiten waren 205.207 mindestens fünf Minuten verspätet. 15 Minuten vor Plan waren 13,06 % dieser Verspätungen erkennbar, 30 Minuten vorher 3,32 %. Das sind Werte für das untersuchte niederländische Archivfenster.

[PDF mit Architektur und Ergebnissen](Bericht/ADE-KV8-Docker-WSL2-Dreitagesversuch-2026-12-12.pdf) · [Messprotokoll und Methode](Bericht/ADE-KV8-Docker-WSL2-Dreitagesversuch-2026-12-12.md) · [Einzelmessungen](Bericht/messungen.csv) · [Profilabruf](Bericht/abruf.csv) · [Prüfung](Anleitung.md#9-ergebnisse-nachlesen-und-ohne-laufende-container-prüfen)

Der frühere [Funktionstest vom 11. Dezember 2026](Ergebnisse/20261211t084127444229z-funktion/vergleich.json) verarbeitete **70.422 Meldungszeilen** und lieferte **802 Profilzeilen**. In der Testabfrage für GVB-Tram 1 waren keine Halte mit Prognose und registrierter Abfahrt bewertbar. Darum prüft der neue Funktionstest zusätzlich [acht reale Warnverläufe](tests/warnfaelle.json) bis hinunter zum einzelnen Halt.

## Auf dem Windows-PC nachbauen

Windows Pro, Docker Desktop mit WSL 2 und Python ab 3.11 bilden die Grundlage. Die gemeinsame WSL-VM erhält 8 vCPU und bis zu 12 GiB RAM. Der Docker-Datenträger und die WSL-Auslagerungsdatei liegen auf E:. Die Einstellungen und die einzeln startbaren Versuchsschritte stehen in der [Handanleitung](Anleitung.md).

1. Das private Repository in einen neuen Projektordner klonen und PowerShell dort öffnen.

   ```powershell
   git clone --branch kv8-dreitagesversuch-2026-12-12 https://github.com/Mikey-18/ADE-Gruppe-4.git E:\ADE-KV8\Docker-WSL2
   Set-Location E:\ADE-KV8\Docker-WSL2
   ```

2. Die Eingaben und Linux-Pakete abrufen. Dafür braucht die GitHub CLI (`gh`) Zugriff auf dieses Repository. Alternativ lässt sich das Release-Asset `python-runtime.tar` über den Browser nach `image\pakete` laden. Das Setup prüft vorhandene Dateien anhand ihrer SHA-256-Prüfsummen. [Laufzeitpaket des Referenztests](https://github.com/Mikey-18/ADE-Gruppe-4/releases/tag/kv8-wsl2-pilot-2026-12-11)

   ```powershell
   .\Team-Setup.ps1
   ```

   Bei einer frischen Einrichtung fallen rund 3,8 GB Download an. Davon entfallen rund 2,63 GB auf die drei komprimierten Tagesarchive in `..\Daten`. Der gemessene Ablauf prüft die Originalarchive und erzeugt daraus für den Funktionstest neun kleine Ausschnitte. Zum direkten Ansehen stehen diese bereits unter [Eingaben/ausschnitt/input](Eingaben/ausschnitt/input).

3. Docker Desktop starten, die Umgebung prüfen und den Funktionstest durchführen.

   ```powershell
   python .\versuch.py status
   python .\versuch.py funktion
   ```

Jeder Lauf legt sein Protokoll unter `Ergebnisse\<Laufkennung>\vergleich.json` ab. Der Funktionstest erzeugt zwei getrennte Ordner. Der erste enthält die acht Warnfälle, der zweite den bisherigen Ausschnitt.

## Drei ganze Archivtage

`python -X utf8 -u .\versuchsreihe.py` führt drei Runden mit wechselnder Reihenfolge aus. Die vier Varianten lesen pro Runde je 67.472.439.293 Byte. Alle vier müssen dieselben 4.209 Profilzeilen erzeugen. Die fertigen Werte werden pro System für eine einzelne Linie sowie für 48 unterschiedliche Linien abgefragt. Zusätzlich prüft das Skript einen gestoppten Cassandra-Knoten und den Verlust eines Spark-Workers. Beides geschieht innerhalb des lokalen Projektclusters. Details zum Wiederanlauf stehen in [Abschnitt 7 der Anleitung](Anleitung.md#7-alle-drei-archivtage-vergleichen).

Für einen einzelnen Vergleich ohne zusätzliche Rechenrunden und ohne Spark-Ausfallprobe genügt `python -X utf8 -u .\versuch.py drei-tage`. Die Cassandra-Ausfallprobe gehört in beiden Fällen zum Dreitagesversuch.

Die [Zeitannahmen](Messplan/zeitannahmen-20261212.json) wurden vor der Docker-Messung anhand älterer VM-Versuche festgehalten. Sie dienen als vorläufige Orientierung.

## Daten und Programmstand

Die Ausschnitte stammen aus dem *Samengesteld archief reisinformatie Nederlands Openbaar Vervoer* von Adriaan van Natijne und Simon Pellegrom. Das Archiv nennt für die Sammlung CC BY 4.0 und verweist für die ursprünglichen Verkehrsmeldungen auf die jeweiligen Quellen. Verwendet wurden KV8passtimes vom 14. bis 16. Juli 2024. Aus jedem Tagesarchiv stammen drei aufeinanderfolgende Stücke, geschnitten an Meldungsgrenzen. [Archiv und Rechtehinweise](https://trein.fwrite.org/idx.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Quell-URLs und Prüfsummen](Eingaben/archivtage.json)

Das Repository enthält den [C++-Decoder](src/kv8.cc), die [Auswertungsprogramme](image/programme) und die [Container-Konfiguration](compose.yaml). Das Python-Laufzeitpaket, die Herstellerpakete und der beim Test verwendete Decoder sind im [Softwaremanifest](Ergebnisse/20261211t084127444229z-funktion/software.json) durch Prüfsummen festgelegt.
