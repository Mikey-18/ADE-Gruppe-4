# ADE Gruppe 4 · Verspätungsprognosen im niederländischen Nahverkehr

Wie oft war eine Abfahrtsverspätung von mindestens fünf Minuten bereits 15 oder 30 Minuten vor Plan erkennbar? DuckDB und Spark berechnen aus archivierten KV8-Meldungen dasselbe Profil je Betriebstag, Betreiber, Linie und Verkehrsmittel. DuckDB, Spark SQL und Cassandra beantworten anschließend dieselbe Linienabfrage. Cassandra importiert das fertige Profil in einen Cluster aus drei Knoten.

Der Funktionstest vom 11. Dezember 2026 verarbeitete **70.422 Meldungszeilen**. DuckDB und Spark lieferten mit einem und drei Workern jeweils dieselben **802 Profilzeilen** mit zwölf Zählern. Alle drei Abfragesysteme lieferten für die GVB-Tramlinie 1 dieselben zwei Tageswerte. Die Laufzeiten stehen im [Messprotokoll](Ergebnisse/20261211t084127444229z-funktion/vergleich.json).

## Auf dem Windows-PC nachbauen

Windows Pro, Docker Desktop mit WSL 2 und Python ab 3.11 bilden die Grundlage. Die gemeinsame WSL-VM erhält 8 vCPU und bis zu 12 GiB RAM. Der Docker-Datenträger und die WSL-Auslagerungsdatei liegen auf E:. Die Einstellungen und die einzeln startbaren Versuchsschritte stehen in der [Handanleitung](Anleitung.md).

1. Das private Repository in einen neuen Projektordner klonen und PowerShell dort öffnen.

   ```powershell
   git clone https://github.com/Mikey-18/ADE-Gruppe-4.git E:\ADE-KV8\Docker-WSL2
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

Jeder Lauf legt sein Protokoll unter `Ergebnisse\<Laufkennung>\vergleich.json` ab. Der enthaltene Referenzlauf ist abgeschlossen. Den vollständigen Pilotversuch über drei Archivtage startet `python .\versuch.py drei-tage`. Die entpackte Eingabe umfasst 67.472.439.293 Byte.

## Daten und Programmstand

Die Ausschnitte stammen aus dem *Samengesteld archief reisinformatie Nederlands Openbaar Vervoer* von Adriaan van Natijne und Simon Pellegrom. Das Archiv nennt für die Sammlung CC BY 4.0 und verweist für die ursprünglichen Verkehrsmeldungen auf die jeweiligen Quellen. Verwendet wurden KV8passtimes vom 14. bis 16. Juli 2024. Aus jedem Tagesarchiv stammen drei aufeinanderfolgende Stücke, geschnitten an Meldungsgrenzen. [Archiv und Rechtehinweise](https://trein.fwrite.org/idx.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Quell-URLs und Prüfsummen](Eingaben/archivtage.json)

Das Repository enthält den [C++-Decoder](src/kv8.cc), die [Auswertungsprogramme](image/programme) und die [Container-Konfiguration](compose.yaml). Das Python-Laufzeitpaket, die Herstellerpakete und der beim Test verwendete Decoder sind im [Softwaremanifest](Ergebnisse/20261211t084127444229z-funktion/software.json) durch Prüfsummen festgelegt.
