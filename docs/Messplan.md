# Messplan: Woche bis sechs Jahre

Jede Zeile unten ist **genau ein Auftrag**. Der Start führt DuckDB und Spark nacheinander aus. Vorab in der Gruppe Zeitraum, Modus, Rechnerkennung und Runde abstimmen. Für eine belastbare Aussage über die Skalierung gehören `gross` und `verteilt` auf denselben Rechner mit derselben SSD. Bei verschiedenen Rechnern die Laufzeiten getrennt ausweisen.

[Einrichtung](Start.md) · [Methode](Methode.md) · [Zurück](../README.md)

## Vor dem Start

```powershell
python ade.py pruefen
python ade.py plan
python ade.py test sparsam
```

Für das **Wochenfenster** liegen sowohl die vollständige [Wochenreferenz](../Nachweis/woche-sparsam-r01/ergebnis.json) (`sparsam`, Ryzen 7 7800X3D) als auch die [komplette 3-Modi-Messreihe auf einer Maschine](../Nachweis/woche-modi-2026-12-15/Vergleich.md) (`sparsam`, `gross`, `verteilt`, Ryzen 7 5800X) geprüft im Repository vor. Die neun größeren Zellen (`monat`, `jahr`, `sechs`) sowie Wiederholungsrunden (`--runde 2`, `--runde 3`) sind für weiterführende Läufe vorbereitet. Die kleinen Kontrollen unter `Nachweis/Kontrollen` sind reine Funktionstests; ihre Laufzeiten sind keine Vollmessungen.

1. Passenden Test einmal mit `python ade.py test gross` oder `python ade.py test verteilt` prüfen. Für `sparsam` genügt der Test oben.
2. **Nur den eigenen Befehl** aus der Tabelle kopieren. Für eine Vorschau `--plan` anhängen. Ohne `--plan` beginnen Download und Verarbeitung.
3. Am nächsten Abend denselben Aufruf wiederholen. Modus, Runde und Speicherstrategie müssen gleich bleiben. Die Stunden dürfen sich ändern.

## Woche

Sieben komplette Archive vom 14. bis 20. Juli 2024. Alle drei Modi (`sparsam`, `gross`, `verteilt`) liegen in Runde 1 bereits verifiziert unter [`Nachweis/woche-modi-2026-12-15/`](../Nachweis/woche-modi-2026-12-15/) (sowie [`Nachweis/woche-sparsam-r01/`](../Nachweis/woche-sparsam-r01/)) vor und können auf weiteren Rechnern oder für zusätzliche Wiederholungsrunden reproduziert werden.

| Modus | Tatsächlicher Start |
|---|---|
| Ein großer Container | `python ade.py lauf woche gross --stunden 8` |
| Drei Worker | `python ade.py lauf woche verteilt --stunden 8` |

Eine freiwillige Wiederholung der Referenz auf dem eigenen PC ist mit `python ade.py lauf woche sparsam --stunden 8` möglich. Das vollständige Vergleichsprofil hat 9.395 Zeilen. Der Nachweis im Repository bleibt unangetastet.

## Monat

30 aufeinanderfolgende Archive vom 14. Juli bis 12. August 2024. Die erste Woche kann aus dem lokalen Bestand übernommen werden.

| Modus | Tatsächlicher Start |
|---|---|
| Sparsam | `python ade.py lauf monat sparsam --stunden 8` |
| Ein großer Container | `python ade.py lauf monat gross --stunden 8` |
| Drei Worker | `python ade.py lauf monat verteilt --stunden 8` |

## Jahr

Das Kalenderjahr 2024 hat 366 Tage. Die Beispiele behalten Eingaben für weitere Messungen. Bei kleiner SSD von Anfang an die unten beschriebene Option `--rollierend` verwenden.

| Modus | Tatsächlicher Start |
|---|---|
| Sparsam | `python ade.py lauf jahr sparsam --stunden 8` |
| Ein großer Container | `python ade.py lauf jahr gross --stunden 8` |
| Drei Worker | `python ade.py lauf jahr verteilt --stunden 8` |

## Sechs

2020 bis 2025, insgesamt 2.142 nutzbare Archive. Welche 50 Kalendertage ausfallen, steht unter `absent` und `damaged` im [Inventar](../Skalierung/inventar.json). Der Download eines frischen Laufs kann bis zu 2,37 TB übertragen. Diesen Auftrag nur auf einem geeigneten Anschluss ausführen.

| Modus | Tatsächlicher Start |
|---|---|
| Sparsam | `python ade.py lauf sechs sparsam --stunden 8` |
| Ein großer Container | `python ade.py lauf sechs gross --stunden 8` |
| Drei Worker | `python ade.py lauf sechs verteilt --stunden 8` |

## Netzwerk und SSD

Für die Planung gelten Dezimaleinheiten bei Dateien und Binäreinheiten bei Speicherlimits. Die Tabelle gilt für **eine Runde eines Modus auf einem leeren Datenlaufwerk**. Die Netzzeit ist eine Untergrenze bei 6 MiB/s. Sie enthält keine Berechnung. Die Platzwerte sind grobe Hochrechnungen aus dem Wochenlauf. Je nach Anzahl der Halte und Kompression kann der Verbrauch abweichen.

| Zeitraum | XZ über das Netz | Nur Download | XZ, Parquet und Teilstände¹ | Bei rollierender Freigabe¹ |
|---|---:|---:|---:|---:|
| Woche | 6,14 GB | 16 min | ca. 10 GB | ca. 10 GB |
| Monat | 24,67 GB | 1,09 h | ca. 42 GB | ca. 23 GB |
| Jahr | 393,47 GB | 17,37 h | ca. 650 GB | ca. 80 GB |
| Sechs Jahre | 2.366,68 GB | 104,49 h | rechnerisch ca. 3,89 TB | ca. 360 GB |

¹ Modell mit 3,26 GB Parquet und 0,91 GB Teilständen beider Systeme je 156,30 GB Rohtext. Für die rollierende Variante zählen sämtliche Teilstände, maximal ein Siebentagesblock an Eingaben und die aufbewahrte Referenzwoche. **Zusätzlich einplanen** sind die geprüfte Mindestreserve von 35 GiB auf dem Datenlaufwerk, die Laufzeitpakete, Messprotokolle und der separate Docker-Speicher für Image und temporäre Daten. Teilstände wachsen mit jeder Runde. Die Prüfung vor einem Schritt garantiert keinen festen Spitzenverbrauch.

- `--rollierend` gibt die neu erzeugten Tageskopien eines Blocks nach der Sicherung und Prüfung beider Teilstände wieder frei. Bereits vorhandene Eingaben und die Referenzwoche bleiben erhalten. Bei sechs Jahren ist diese Option immer aktiv. Bei einer Wiederholung kann ein neuer Download nötig werden.
- Ein Beispiel für eine kleinere SSD ist `python ade.py lauf jahr sparsam --stunden 8 --rollierend`. Auch an den folgenden Abenden dieselbe Option setzen.
- Jeweils nur einen Lauf pro Datenordner starten. Neue Runden erzeugen eigene Ergebnisse und eigene Teilstände. Derselbe Parquet-Bestand kann für mehrere Varianten dienen.

## Pausieren und fortsetzen

Die acht Stunden sind eine weiche Grenze. Der nächste Tagesdownload mit Aufbereitung oder der nächste SQL-Block startet erst beim Fortsetzen. Eine laufende Einheit darf fertig werden. `--stunden 0` läuft ohne Zeitgrenze. Windows kann für die aktive Sitzung automatischen Standby unterdrücken. Zuklappen oder manuelles Versetzen in den Ruhezustand kann den Lauf trotzdem unterbrechen.

- `python ade.py status --live` in einem zweiten Fenster verfolgt den Fortschritt. Strg+C dort beendet nur die Anzeige.
- Für einen vorzeitigen Halt eine leere Datei namens `PAUSE` im betreffenden Laufordner unter `Skalierung/Ergebnisse` des **Datenordners** anlegen. Vor dem Fortsetzen diese Datei entfernen.
- Bei Unterbrechung denselben Befehl erneut ausführen. Vollständige Blöcke bleiben erhalten. Der Controller erkennt geänderte Quellen und Image-IDs. Zwischen Anfang und Ende eines Laufs den Code und das Image unverändert lassen.
- Für eine neue unabhängige Messung `--runde 2` und danach `--runde 3` verwenden. Eine fertiggestellte Runde wird bei gleichem Aufruf übersprungen. Für Berichte drei vollständige Runden mit übereinstimmenden Profilen verwenden und den Median angeben.

## Ergebnisse austauschen

Nach erfolgreichem Abschluss, hier am Beispiel von `woche gross`, aus dem Repository ausführen.

```powershell
python ade.py vergleich
python ade.py export woche gross --runde 1
```

Der Export prüft zuerst die lokalen Messprotokolle. Anschließend schreibt er ein ZIP mit Ergebnis, Zeitmessungen, Profil, Archivverzeichnis und Prüfsummen in den Ordner `Skalierung/Export` des Datenlaufwerks. Dieses ZIP zusammen mit einer kurzen anonymen Rechnerkennung, CPU-Modell, RAM, SSD und dem Git-Stand an die Gruppe weitergeben. `git rev-parse --short HEAD` zeigt den Stand. Die große Parquet-Ablage bleibt lokal.

Die empfangende Person kann die Datei unter dem Namen `lauf.zip` ablegen und ohne Docker prüfen.

```powershell
python ade.py paket lauf.zip
```

Dabei werden unter anderem die Zähler, das Zeitfenster und der Profil-Hash geprüft. Ein Wochenlauf wird zusätzlich mit dem Git-Nachweis verglichen. Für andere Zeiträume dient ein bereits vorliegender lokaler Lauf desselben Zeitraums als Vergleich. Gibt es noch keinen, die ausgegebene Profilprüfsumme für die nächste Variante festhalten. Prüfsummen erkennen Übertragungsfehler. Sie belegen keine Identität des Absenders.
