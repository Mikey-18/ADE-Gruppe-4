# Einrichtung auf einem neuen Rechner

Zum [Messplan](Messplan.md) · Zur [Startseite](../README.md)

## 1. Repository holen

Das Projekt und das Python-Laufzeitpaket sind privat. Ein Gruppenmitglied braucht Lesezugriff für den eigenen GitHub-Account. Es werden keine Kennwörter oder Zugriffsschlüssel in Projektdateien eingetragen.

```powershell
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
python --version
python ade.py pruefen
python ade.py plan
```

Python 3.11 oder neuer reicht dafür aus. Bei Bedarf unter Windows `py -3.11` oder unter Linux `python3` statt `python` verwenden. Der geschützte Nachweis der Woche liegt unter `Nachweis`. Die Offline-Prüfung liest keine persönliche Messung und startet keinen Docker-Dienst.

## 2. Docker vorbereiten

Der Referenzrechner arbeitet mit Windows, [Docker Desktop mit WSL 2](https://docs.docker.com/desktop/features/wsl/) und Linux-Containern auf x86-64. Für alle drei Modi zusammen genügt eine gemeinsame VM mit 8 vCPU und bis zu 12 GiB. Während der Messung verwenden die Systeme den Rechner nacheinander. Die Skripte ändern die WSL-Konfiguration nicht.

| Modus | Budget der Rechencontainer | Dienst für Spark | Ziel für die gemeinsame Docker-VM |
|---|---|---|---|
| `sparsam` | 1 × 2 vCPU und 3 GiB | im Container, `local[2]` | ab ca. 2 vCPU und 4 GiB |
| `gross` | 1 × 6 vCPU und 9 GiB | im Container, `local[6]` | ab ca. 6 vCPU und 10 GiB |
| `verteilt` | 3 × 2 vCPU und jeweils 3 GiB | zusätzlich Master und Treiber mit 2 vCPU und 3 GiB | 8 vCPU und 12 GiB |

Der Windows-Host benötigt zusätzlich freien RAM. Vor einem vollständigen Lauf prüft das Programm mindestens 3 GiB verfügbar für `sparsam` und 7 GiB für `gross` bzw. `verteilt`. Ein zurückgewinnbarer Dateicache der Docker-VM kann teilweise mitgezählt werden. Weniger als 3 GiB freier Host-RAM stoppen den Start eines Messschritts.

Unter Windows erwartet das Programm den lokalen Kontext `desktop-linux`. Für Linux x86-64 sind die Pfade, Prozesssperre, curl und die Benutzer-ID für eine lokale Docker Engine ausgelegt. Der Referenzlauf wurde unter Windows mit WSL 2 gemessen. Bei nativem Linux muss der Docker-Benutzer in den ausgewählten Ordner schreiben können. Für andere Prozessorarchitekturen sind die mitgelieferten Linux-Pakete ungeeignet.

Im Terminal prüfen, dass `docker info` einen Linux-Server meldet. Bei abweichendem lokalen Kontext kann `ADE_DOCKER_CONTEXT` gesetzt werden. Für den Download wird curl benötigt. Ein lokaler Docker-Kontext ist wegen der eingebundenen Ordner erforderlich.

## 3. Softwarepakete und Datenordner

**Mit GitHub CLI** einmalig `gh auth login` im eigenen Konto durchführen. Wer bereits angemeldet ist, kann diesen Schritt überspringen.

```powershell
python ade.py einrichten
```

Eigenen SSD-Ordner direkt bei der Einrichtung festlegen, wenn das Repository selbst auf einer kleinen Platte liegt. Folgender Befehl ist eine Alternative zum vorigen.

```powershell
python ade.py einrichten --basis "D:\ADE-Daten"
```

Die Dateien des Klons bleiben an ihrem Platz. Die Option `--basis` bestimmt den Speicherort für Eingaben, Ergebnisse und den Paketcache. Ohne Angabe verwendet der erste Start `.ade` im Projekt. Das Programm speichert die lokale Image-ID und den Ordner in der von Git ignorierten Datei `.ade.local.json`. Der Datenträger des Docker-Diensts und die dortigen temporären Volumes bleiben an ihrem bisherigen Ort.

### Ohne GitHub CLI

1. Im Browser mit dem eigenen GitHub-Konto [das vorhandene Projekt-Release](https://github.com/Mikey-18/ADE-Gruppe-4/releases/tag/kv8-wsl2-pilot-2026-12-11) öffnen.
2. Unter **Assets** die Datei `python-runtime.tar` herunterladen. Unverändert in den gewählten Paketordner legen. Bei der Standardkonfiguration ist dies `.ade/Pakete` im Klon. Bei anderer Basis liegt `Pakete` direkt unter dem gewählten Verzeichnis.
3. `python ade.py einrichten` ggf. zusammen mit dem gewählten `--basis` aufrufen. Das Programm lädt die noch fehlenden öffentlichen Pakete und prüft alle drei Prüfsummen.

### Vorhandene Pakete weiterverwenden

Eine Gruppe kann die drei [festgelegten Pakete](../docker/pakete.json) lokal bereitstellen. Die Prüfung kontrolliert Größe und SHA-256. Dateien mit unpassender Prüfsumme werden nicht überschrieben.

```powershell
python ade.py einrichten --pakete "D:\ADE-Pakete" --nur-pakete
python ade.py einrichten --pakete "D:\ADE-Pakete" --basis "D:\ADE-Daten"
```

| Datei | Inhalt | Download |
|---|---|---:|
| `python-runtime.tar` | DuckDB 2.0.1, PySpark 4.0.1, PyArrow 20.0.0 und Abhängigkeiten | 687,74 MB |
| `ubuntu-root.tar.xz` | Ubuntu 24.04 für AMD64 mit Python 3.12 und XZ | 227,21 MB |
| `java.tgz` | Temurin OpenJDK 17 | 193,63 MB |

Der [Docker-Bauplan](../docker/Dockerfile) benötigt BuildKit. Der Build läuft ohne Paketinstallation über das Netz. Die Einrichtung prüft die Softwareversionen, Zeitzone, XZ und den Schreibzugriff im Zielordner. Auf einem Rechner mit kompatiblem ADE-Image kann `python ade.py einrichten --image NAME_ODER_ID` den Neubau ersetzen. Bei gesetzter Umgebungsvariable `ADE_IMAGE` hat diese Vorrang vor der gespeicherten Image-ID. Ebenso hat `ADE_BASIS` Vorrang vor der gespeicherten Basis.

**Bei knappem Host-RAM** zuerst nur `python ade.py einrichten --nur-pakete` ausführen. Beim Neubau muss Docker zusätzlich zum laufenden Linux-Gast gut 1,1 GB Build-Kontext verarbeiten. Auch bei einer RAM-Obergrenze von 12 GiB braucht der Windows-Host freie Kapazität. Bei Abbruch während „transferring context“ zuerst andere speicherintensive Arbeiten abschließen und denselben Einrichtungsbefehl erneut ausführen. Bereits geprüfte Pakete bleiben im Cache. Die lokale Konfiguration wird erst nach erfolgreicher Image-Prüfung gespeichert.

## 4. Kleiner Docker-Test

```powershell
python ade.py test sparsam
```

Zunächst werden zwei mitgelieferte KV8-Proben lokal komprimiert und im Container wieder nach Parquet umgewandelt. Anschließend prüfen beide Systeme dieselben Referenzdateien. Ein erfolgreicher Test meldet je System 802 Zeilen für `klein`, 7 für `kontrolle`, 10 für `grenzen` und 7 für `zeit`. Die sieben Kontrollzeilen gruppieren acht einzelne Fahrthaltfälle. `python ade.py test verteilt` startet dafür drei echte Spark-Worker. Die CPU ist bei den Funktionstests gedrosselt.

Für die erste Messung im [Messplan](Messplan.md) einen Auftrag auswählen. Ein Start ohne Argumente, `plan`, `pruefen` und `lauf … --plan` führen keine Vergleichsmessung aus.

**Optionale Fachprüfung unter Linux.** Wer bereits Python 3.12 mit DuckDB 2.0.1, PyArrow 20.0.0, PySpark 4.0.1 sowie Java 17 und XZ hat, kann `python3 tests/fachtest.py` ausführen. Dieser [kleine Test](../tests/fachtest.py) rechnet die SQL-Abfragen mit je einem Thread bzw. Spark-Slot direkt auf den Beispieldaten durch. Für den Leistungsvergleich gelten weiterhin die definierten Docker-Läufe.

## 5. Typische Probleme

| Beobachtung | Vorgehen |
|---|---|
| GitHub meldet `404` oder `repository not found` | Konto und angenommene Einladung prüfen. Der Paketdownload braucht ebenfalls Lesezugriff. |
| Docker ist nicht erreichbar | Desktop starten, Linux-Container und den lokalen Kontext mit `docker context ls` prüfen. Danach den Befehl wiederholen. |
| Ordner kann nicht eingebunden werden | Lokales beschreibbares Verzeichnis ohne Komma wählen. Pfade mit Leerzeichen in Anführungszeichen setzen. |
| Speicherprüfung stoppt den Lauf | Freien RAM und Platz im gewählten Datenordner und auf dem Docker-Datenträger prüfen. Nach Freigabe mit demselben Befehl fortfahren. |
| Unterbrochene Internetverbindung | Den Befehl erneut ausführen. Unvollständige Downloads liegen als `.partial` vor und werden fortgesetzt. |
| Quellstand oder Image hat sich während des Laufs geändert | Passenden Git-Stand und ursprüngliches Image wiederherstellen oder mit einer anderen Rundennummer eine getrennte Messung beginnen. |
| Der Aufruf meldet „bereits abgeschlossen“ | `python ade.py vergleich` aufrufen. Für eine weitere Messung `--runde 2` verwenden. |
| Das Profil weicht ab | Laufordner sichern, SQL, Eingabe-Hash und betroffenen Betriebstag vergleichen. Laufzeiten erst nach übereinstimmenden Ergebnissen werten. |

Der [PDF-Bericht](ADE-KV8-Skalierung.pdf) protokolliert den ursprünglichen Arbeitsplatz. Für einen frischen Klon gelten die hier beschriebenen Einstiegspunkte. Die früheren absoluten Laufwerkspfade im Bericht gelten nur für das Referenzsystem.
