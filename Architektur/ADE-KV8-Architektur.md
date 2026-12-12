# KV8 · Datenaufbereitung und Warnprofil

**Architekturentscheidung · 12. Dezember 2026**

Das Gateway bereitet jeden neuen Archivtag einmal auf. DuckDB und Spark lesen danach dieselben Parquet-Dateien und berechnen das Warnprofil jeweils selbst. Die Originalarchive bleiben erhalten.

![Vom KV8-Archiv über das Gateway zum Profilvergleich und zur Abfrage](ADE-KV8-Datenfluss.svg)

[Bearbeitbaren Architekturplan öffnen](ADE-KV8-Architektur.html) · Die sechs Ansichten zeigen die Datenwege, die Container, ein Fahrbeispiel und den Messplan.

## Warum diese Aufteilung?

**Der Vergleich beginnt bei denselben Meldungen.** Im bisherigen Versuch hat ein gemeinsamer C++-Decoder bereits entschieden, ob eine Warnung vorlag. Die neue Vorbereitung wählt nur Felder aus und bewahrt alle Zeitstände. Beide Systeme bestimmen selbst, welche Prognose rechtzeitig vorlag und ob sie zutraf.

**Der Verlauf entscheidet.** Bei HTM-Tram 3, Fahrt 30001 am 15. Juli 2024, war die Abfahrt für 05:48:11 Uhr geplant. Die Grenze für eine Warnung lag bei fünf Minuten.

| Stand am Halt 1122 | Abfahrt | Abweichung vom Plan | Auswertung |
| --- | ---: | ---: | --- |
| Prognose 30 Minuten vorher | 05:48:39 | +28 s | Keine Warnung |
| Prognose 15 Minuten vorher | 05:53:40 | +329 s | Warnung |
| Registrierte Abfahrt | 05:56:49 | +518 s | Verspätung bestätigt |

Ein einziger Endstand je Halt würde verdecken, **wann** die Verspätung erkennbar war. Mit allen Meldungen lassen sich später auch andere Vorlaufzeiten prüfen.

## Was läuft wo?

1. **Windows und Docker Desktop.** `versuch.py` steuert den Ablauf. Eine WSL-2-VM stellt insgesamt 8 vCPU und bis zu 12 GiB RAM bereit. Die SSD auf Laufwerk E enthält den Docker-Datenträger.
2. **Gateway allein.** Der vorhandene Steuercontainer soll jedes XZ-Archiv blockweise entpacken und mit Python und PyArrow direkt in Parquet schreiben. So entfällt die dauerhafte Rohtextkopie. Von 76 Feldern bleiben sieben Kennungen, drei Abfahrtszeiten und fünf Angaben zu Status und Verkehrsmittel. Archivtag und Eingangszeitpunkt ergänzen die Auswahl auf 17 Spalten.
3. **Freigabe je Archivtag.** Das Gateway prüft Schema, Zeilenzahl und Prüfsummen. Erst dann veröffentlicht es die Dateiliste mit Prüfsumme der Quelle und Version der Aufbereitung. Nach einer Unterbrechung wird nur der betroffene Tag neu erzeugt. Die Worker lesen dieselbe freigegebene Liste und schreiben temporäre Daten getrennt.
4. **Profilaufbau.** DuckDB und Spark SQL laufen nacheinander mit jeweils einem und drei Workern. Im Hauptvergleich gelten 2 vCPU und 3 GiB je Container. Bei drei DuckDB-Prozessen verteilt die Steuerung die Arbeit und führt Teilstände zusammen. Spark verteilt die Aufgaben selbst. Für beide zählt die gesamte Zusammenführung zur Laufzeit.
5. **Kontrolle und Abfrage.** Das Steuerskript prüft je Profilzeile vier Schlüssel und zwölf Zähler gegen die Referenz. Erst nach Übereinstimmung folgt der Abruf aus demselben fertigen Profil. Für Cassandra stoppen die Rechenworker. Drei Cassandra-Knoten übernehmen das Profil. Import und Abfrage werden getrennt gemessen.

**Wichtig an Tagesgrenzen.** Ein Archivtag ist eine Speichereinheit. In den drei Tagen kamen 75.380 Fahrthalte in mehreren Archivdateien vor. Beide Systeme müssen die Meldungen desselben Halts über Dateigrenzen hinweg zusammenführen, bevor sie zählen. Maßgeblich ist jeweils der letzte bis zum Stichtag eingegangene Stand.

## Was ist belegt?

| Drei vollständige Archivtage vom 14. bis 16. Juli 2024 | Umfang |
| --- | ---: |
| XZ-Originale | 2,63 GB |
| Entpackter Rohtext | 67,47 GB |
| 17 Spalten als Text, im Datenstrom gezählt | 18,85 GB |
| Geprüfte Parquet-Kopie mit allen 151.254.522 Meldungen | **1,40 GB** |

Die Arbeitskopie braucht 97,9 % weniger Platz als der Rohtext und 46,7 % weniger als die XZ-Originale. Aus ihr ließen sich alle 4.346.839 Fahrthalte und 4.209 Profilzeilen rekonstruieren. Jede Zeile stimmt mit den zwölf bisherigen Vergleichsläufen überein.

Der Prototyp las bereits entpackte Daten. Zur Kontrolle nutzte er den bisherigen Decoder und DuckDB. Die direkte Umwandlung von XZ nach Parquet im Gateway und der direkte SQL-Vergleich sind **geplant**. Die bisherigen Zeiten gelten für den Rohtextversuch.

## Wann lohnt sich die Aufbereitung?

Für jeden Weg und jedes System erfassen wir die einmalige Bereitstellung sowie den Profilaufbau je Lauf. Bei unveränderten Eingaben gilt näherungsweise

**Gesamtzeit für n Profilaufbauten = Bereitstellung + n × Zeit je Profilaufbau.**

Für die erste Auswertung zählen beide Abschnitte. Bei wiederholten Berechnungen vergleichen wir auch die Zeit pro weiterem Aufbau. Ein bloßer Abruf des fertigen Profils zählt separat. Die 369,02 s der alten Bereitstellung sind kein Messwert für die neue Umwandlung.

Bei gleichen Ergebnissen vergleichen wir die mittlere der drei gemessenen Laufzeiten je Variante. Die Reihenfolge wechselt pro Runde. Dazu erfassen wir CPU, RAM, SSD-Zugriffe, Auslagerung und Datenaustausch. Eine Zusatzmessung vergleicht einen großen mit drei kleinen Workern bei gleichem Gesamtbudget. Der Wechsel zu direktem SQL verändert zusätzlich zum Dateiformat den Rechenweg. Die Zeitdifferenz zwischen beiden Abläufen lässt sich deshalb nicht allein Parquet zuschreiben.

Grundlage sind der lokale Dreitagesversuch vom 12.12.2026 und die Prüfung unter `E:\ADE-KV8\KV8-Kompakt-2024-07-14_16\drei-tage\groessen.json`. Daten aus dem [niederländischen Verkehrsarchiv](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) von Adriaan van Natijne und Simon Pellegrom, Sammlung [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
