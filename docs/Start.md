# Einrichtung und Fehlerhilfe

Zur [Startseite](../README.md) · Zur [Architektur & Erklärung](Architektur_und_Ablauf.md) · Zum [Messplan](Messplan.md)

---

## 1. Schnellstart (empfohlen für Vorabgabe & neuen Rechner)

Benötigt werden **Python 3.9 oder neuer** (nur Standardbibliothek auf dem Host) sowie eine lokale Docker-Installation (**Docker Desktop** unter Windows/macOS oder **Docker Engine** unter Linux). Eine GitHub-CLI-Anmeldung ist **nicht erforderlich**.

> **Wichtig zur Dateiauswahl:**
> - **`01_Messlauf_Kurz_Demo.cmd`** / **`01_messlauf_kurz_demo.sh`** → **Hiermit starten!** Kurze Vorabgabe-Demo auf den mitgelieferten Proben (ca. 30–40 s; beim allerersten Start einmalig ~3–5 Min. für das Docker-Image, kein Archivdownload) und automatischer `Ergebnisbericht.html`.
> - **`02_Messlauf_Vollstaendig_Lang.cmd`** / **`02_messlauf_vollstaendig_lang.sh`** → **Nur für echte Langzeit-Benchmarks!** Lädt reale Tagesarchive herunter (**6,1 GB bis 2,37 TB**) und läuft je nach gewähltem Zeitraum **~30 Min. (1 Woche) bis viele Stunden oder mehrere Nächte** (Monat, Jahr 2024, 6 Jahre).

### Windows

```powershell
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
.\01_Messlauf_Kurz_Demo.cmd
```

*(Oder direkt im Terminal: `python ade.py demo`)*

### Linux / macOS

```bash
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
./01_messlauf_kurz_demo.sh
```

*(Oder direkt im Terminal: `python3 ade.py demo`)*

Der Befehl führt alle Schritte automatisch aus:
1. Offline-Prüfung der archivierten Wochenreferenz (**9.395 Profilzeilen**) und aller Unit-Tests.
2. Einmaliger Bau des Docker-Images ([`docker/Dockerfile.standard`](../docker/Dockerfile.standard), ca. 2–5 Min.) mit den fixierten Versionen `Python 3.12`, `Java 17`, `DuckDB 2.0.1`, `PySpark 4.0.1`, `PyArrow 20.0.0`, `xz` und Zeitzone `Europe/Amsterdam`. Funktioniert auf **x86-64 und ARM64** (inkl. Apple Silicon).
3. Live-Ausführung von Aufbereitung (`aufbereitung.py`), DuckDB und Spark SQL auf den mitgelieferten KV8-Prüfdaten mit zeilenweisem Abgleich.

**Ohne Docker (reine Offline-Prüfung in ca. 3 Sekunden):**

```powershell
python ade.py demo --ohne-docker
```

---

## 2. Docker-Ressourcen je Modus

Während einer Messung laufen DuckDB und Spark nacheinander. Für die Demo im Standardmodus `sparsam` genügen bereits **2 vCPU und 4 GiB RAM** in Docker.

| Modus | Budget der Rechencontainer | Dienst für Spark | Empfehlung für Docker-VM |
|---|---|---|---|
| `sparsam` | 1 × 2 vCPU und 3 GiB | im Container, `local[2]` | ab ca. 2 vCPU und 4 GiB |
| `gross` | 1 × 6 vCPU und 9 GiB | im Container, `local[6]` | ab ca. 6 vCPU und 10 GiB |
| `verteilt` | 3 × 2 vCPU und jeweils 3 GiB | zusätzlich Master/Treiber (2 vCPU, 3 GiB) | 8 vCPU und 12 GiB |

- **Windows:** Docker Desktop mit **Linux-Containern** (empfohlen: WSL-2-Backend). Falls Docker Desktop beim Start noch geschlossen ist, versucht `ade.py demo` bzw. `ade.py einrichten`, es automatisch zu starten.
- **Linux / macOS:** Lokaler Docker-Socket (`unix://`). Bei abweichendem lokalen Docker-Kontext kann `ADE_DOCKER_CONTEXT` gesetzt werden.
- **Speicherort für eigene Daten:** Standardmäßig liegen alle lokalen Dateien im von Git ignorierten Ordner `.ade/`. Für eine andere SSD gleich bei der Einrichtung `--basis` angeben:
  ```powershell
  python ade.py einrichten --basis "D:\ADE-Daten"
  ```
  Die gespeicherte Zuordnung steht in `.ade.local.json` (ebenfalls von Git ignoriert). Umgebungsvariablen `ADE_BASIS` und `ADE_IMAGE` haben Vorrang.

---

## 3. Einzelne Schritte manuell aufrufen

Falls Einrichtung und Tests getrennt ausgeführt werden sollen:

```powershell
python ade.py pruefen              # Offline-Referenz (9.395 Zeilen) + Unit-Tests
python ade.py plan                 # Datenfenster, Cache-Stand und freien Platz anzeigen
python ade.py einrichten           # Docker-Image einmalig bauen und prüfen
python ade.py test sparsam         # Kleiner Live-Vergleich (1 Container je System)
python ade.py test verteilt        # Live-Vergleich mit 3 echten Spark-Workern
```

**Optionale Fachprüfung direkt unter Linux (ohne Docker):** Wer bereits lokal Python 3.12 mit DuckDB 2.0.1, PyArrow 20.0.0, PySpark 4.0.1, Java 17 und `xz` installiert hat, kann `python3 tests/fachtest.py` ausführen.

---

## 4. Reproduzierbarer Offline-Bau aus drei SHA-256-geprüften Paketen (optional)

Für vollständig netzunabhängige Docker-Builds (Referenzaufbau auf x86-64) unterstützt `ade.py einrichten` weiterhin die drei in [`docker/pakete.json`](../docker/pakete.json) festgeschriebenen Pakete (`python-runtime.tar`, `ubuntu-root.tar.xz`, `java.tgz`, zusammen ~1,11 GB):

- Sind alle drei Dateien bereits im Paketordner vorhanden, oder wird `--offline-pakete` bzw. `--pakete "PFAD"` angegeben, nutzt `einrichtung.py` automatisch das Offline-[`docker/Dockerfile`](../docker/Dockerfile) mit `--network=none`.
- Für den automatischen Bezug von `python-runtime.tar` aus dem privaten Release (`kv8-wsl2-pilot-2026-12-11`) einmalig `gh auth login` ausführen oder das Asset manuell aus dem [GitHub-Release](https://github.com/Mikey-18/ADE-Gruppe-4/releases/tag/kv8-wsl2-pilot-2026-12-11) unter `.ade/Pakete/python-runtime.tar` ablegen.
- Nur Pakete vorab laden/prüfen: `python ade.py einrichten --pakete "D:\ADE-Pakete" --nur-pakete`.
- Bereits vorhandenes kompatibles Image direkt nutzen: `python ade.py einrichten --image NAME_ODER_ID`.

---

## 5. Typische Probleme & schnelle Lösungen

| Beobachtung | Lösung |
|---|---|
| `python` wird unter Windows/Linux nicht gefunden | Windows: `py -3 ade.py demo` oder `.\01_Messlauf_Kurz_Demo.cmd`. Linux/macOS: `python3 ade.py demo` oder `./01_messlauf_kurz_demo.sh`. |
| Docker ist nicht erreichbar / Erstinstallation | Nach der erstmaligen Installation Docker Desktop einmal manuell öffnen, Lizenzbedingungen akzeptieren (*Continue without signing in* genügt), ggf. nach WSL-2-Aktivierung Windows neu starten, auf **Linux-Container** und *Engine running* warten und Befehl wiederholen. |
| `verteilt` meldet zu wenig vCPU/RAM | In Docker Desktop unter *Settings → Resources* (bzw. `.wslconfig`) mindestens 8 vCPU / 12 GiB zuweisen – oder im Modus `sparsam` testen (`python ade.py demo`). |
| Ordner kann nicht eingebunden werden | Lokales beschreibbares Verzeichnis ohne Komma im Pfad wählen; Pfade mit Leerzeichen in Anführungszeichen setzen. |
| Speicherprüfung stoppt einen großen Messlauf (`lauf`) | Mindestens 35 GiB freien Platz auf dem Datenlaufwerk sicherstellen (oder `--rollierend` für `monat`/`jahr` nutzen) und mit demselben Befehl fortsetzen. |
| Unterbrochene Internetverbindung beim Archivdownload | Denselben Befehl erneut ausführen – unvollständige Downloads (`.partial`) werden automatisch fortgesetzt. |
| Der Aufruf meldet „bereits abgeschlossen“ | `python ade.py vergleich` zeigt die Übersicht; für eine neue unabhängige Wiederholung `--runde 2` angeben. |
| Das Profil weicht zwischen DuckDB und Spark ab | Laufordner sichern, ausgeführte SQL-Dateien, Eingabe-Hashes und betroffenen Betriebstag vergleichen. Laufzeiten erst nach 100 % Übereinstimmung werten. |
