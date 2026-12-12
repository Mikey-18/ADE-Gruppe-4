# HKA · Advanced Data Engineering · Gruppe 4

**Wie früh war eine Abfahrtsverspätung von mindestens fünf Minuten erkennbar?** Wir prüfen niederländische KV8-Fahrplanmeldungen 15 und 30 Minuten vor der geplanten Abfahrt. DuckDB und Spark SQL berechnen dafür dasselbe Profil. Erst wenn jede Zeile übereinstimmt, vergleichen wir die Laufzeiten.

[Offene Messläufe](docs/Messplan.md) · [Einrichtung und Fehlerhilfe](docs/Start.md) · [Versuchsbericht als PDF](docs/ADE-KV8-Skalierung.pdf) · [Messwerte der Woche](Nachweis/Vergleich.md)

## Was noch zu messen ist

Vor dem Start [offene Aufträge prüfen](https://github.com/Mikey-18/ADE-Gruppe-4/issues) und bei Bedarf [einen Messlauf übernehmen](https://github.com/Mikey-18/ADE-Gruppe-4/issues/new?template=messlauf.md). So lässt sich doppelte Arbeit auf mehreren Rechnern vermeiden.

Jede Zelle steht für **einen Vergleich beider Systeme auf demselben Rechner**. Nur die erste Woche im Modus `sparsam` ist als vollständiger Messlauf belegt. Kleine Funktionstests zählen separat.

| Archivzeitraum | Nutzbare Tage | XZ-Download¹ | `sparsam` | `gross` | `verteilt` |
|---|---:|---:|---|---|---|
| 14.–20. Juli 2024 | 7 / 7 | 6,14 GB | [gemessen](Nachweis/woche-sparsam-r01/ergebnis.json) | [offen](docs/Messplan.md#woche) | [offen](docs/Messplan.md#woche) |
| 14. Juli–12. August 2024 | 30 / 30 | 24,67 GB | [offen](docs/Messplan.md#monat) | [offen](docs/Messplan.md#monat) | [offen](docs/Messplan.md#monat) |
| Kalenderjahr 2024 | 366 / 366 | 393,47 GB | [offen](docs/Messplan.md#jahr) | [offen](docs/Messplan.md#jahr) | [offen](docs/Messplan.md#jahr) |
| 2020–2025 | 2.142 / 2.192 | 2.366,68 GB | [offen](docs/Messplan.md#sechs) | [offen](docs/Messplan.md#sechs) | [offen](docs/Messplan.md#sechs) |

¹ Maximaler Download der Verkehrsdaten beim ersten Durchlauf. Vorhandene geprüfte Eingaben werden wiederverwendet. Im sechsjährigen Bestand fehlen 42 Tagesdateien und acht XZ-Indizes sind beschädigt.

**Empfohlener Einstieg für die Gruppe** ist eine Woche mit `gross` und `verteilt` auf demselben Rechner. Beide Varianten haben zusammen sechs Rechenkerne für die Worker. So lässt sich mit nur einem Download prüfen, ob die Aufteilung auf drei Worker Zeit spart.

## Erste Schritte

Im privaten Repository brauchen alle Mitwirkenden Lesezugriff. Auf dem Host genügt für die erste Prüfung Python ab 3.11. Die folgenden Befehle starten weder Docker noch einen Archivdownload.

```powershell
git clone --depth 1 https://github.com/Mikey-18/ADE-Gruppe-4.git
cd ADE-Gruppe-4
python ade.py pruefen
python ade.py plan
```

`pruefen` kontrolliert 9.395 archivierte Profilzeilen und führt die Offline-Tests aus. `plan` zeigt Datenmengen, lokalen Fortschritt und Speicherplatz. Die Referenz im Git bleibt getrennt von eigenen Ergebnissen.

### Rechenumgebung einmal einrichten

Für den Referenzaufbau werden Windows mit Docker Desktop, WSL 2 und ein x86-64-Prozessor benötigt. Docker muss Linux-Container ausführen. Für das private Laufzeitpaket einmalig `gh auth login` verwenden oder die [Browser-Variante](docs/Start.md#ohne-github-cli) wählen. Drei geprüfte Softwarepakete umfassen zusammen etwa 1,11 GB.

```powershell
python ade.py einrichten
python ade.py test sparsam
```

Standardmäßig liegen eigene Daten im ignorierten Ordner `.ade`. Für eine andere SSD gleich bei der ersten Einrichtung `python ade.py einrichten --basis "D:\ADE-Daten"` verwenden. Der Buchstabe ist frei wählbar. Der Funktionstest nutzt nur die mitgelieferten kleinen Proben. Erwartet werden unter anderem **802 identische Profilzeilen aus 70.422 Meldungszeilen**.

### Einen offenen Lauf übernehmen

Zuerst Zeitraum und Variante in der Gruppe absprechen. `--plan` zeigt den gewählten Aufruf. Erst ohne diese Option werden die benötigten Archive abgerufen und beide Systeme nacheinander ausgeführt.

```powershell
python ade.py lauf woche gross --stunden 8 --plan
```

**Beispiel für den tatsächlichen Start** mit einem großen Einzelcontainer.

```powershell
python ade.py lauf woche gross --stunden 8
```

Alternativ unter Windows [Nacht.cmd](Nacht.cmd) im geklonten Ordner doppelklicken. Nach Ablauf des Zeitbudgets beendet das Programm die begonnene Einheit und pausiert am nächsten Prüfpunkt. Derselbe Befehl setzt den Lauf am nächsten Abend fort. `python ade.py status --live` zeigt den Fortschritt in einer zweiten Konsole.

[Alle elf offenen Aufrufe, Platzbedarf, Wiederholungen und Ergebnisabgabe](docs/Messplan.md)

## Was verglichen wird

```mermaid
flowchart TD
    A["KV8-Tagesarchiv · XZ"] --> B["Einmalige Aufbereitung · Python und PyArrow"]
    B --> C["17 Spalten · Parquet mit Zstandard"]
    C --> D["DuckDB · ein oder drei Prozesse"]
    C --> S["Spark SQL · lokal oder drei Worker"]
    D --> V["Identische Schlüssel und zwölf Zähler prüfen"]
    S --> V
    V --> R["Profil, SQL-Zeiten, Ausführungspläne und Ressourcen"]
```

Im ersten Wochenlauf wurden 350.946.303 Meldungszeilen auf 3,26 GB Parquet aufbereitet. Bei jeweils 2 vCPU und 3 GiB RAM benötigte DuckDB **101,01 s**, Spark SQL **850,63 s** reine SQL-Zeit einschließlich Einlesen und Ergebnisausgabe. Die gemeinsame Aufbereitung dauerte in Summe 19 min 55 s. Das ist eine einzelne Messung. Die verteilten Laufzeiten bleiben offen.

- [Aufbereitung](Skalierung/aufbereitung.py), [Teilstände je Fahrthalt](Skalierung/teilstand.sql) und [Zusammenführung zum Profil](Skalierung/profil.sql)
- [Messmethode und Datenqualität](docs/Methode.md) · [LaTeX-Quelle](docs/ADE-KV8-Skalierung.tex) · [Einzelmessungen als CSV](Nachweis/woche-sparsam-r01/messungen.csv)
- [Früherer Dreitagesversuch mit C++ und Cassandra](https://github.com/Mikey-18/ADE-Gruppe-4/tree/kv8-dreitagesversuch-2026-12-12) · Dieser Archivstand misst eine andere Verarbeitungskette.

## Datenquelle

[KV8-Tagesarchive](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) aus dem [Samengesteld archief reisinformatie Nederlands Openbaar Vervoer](https://trein.fwrite.org/idx.html) von Adriaan van Natijne und Simon Pellegrom. Die Sammlung steht unter [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Das Projekt enthält ausgewählte Rohzeilen, daraus abgeleitete Testdaten und Profile sowie synthetische Grenzfälle. [Inventar und bekannte Lücken](Skalierung/inventar.json)
