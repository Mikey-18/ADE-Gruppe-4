# Quellcode des Parquet-Vergleichs

Einstieg über [README](../README.md) und [Messplan](../docs/Messplan.md). Für den neuen Klon alle Befehle aus dem Hauptverzeichnis aufrufen.

```powershell
python ade.py pruefen
python ade.py plan
```

| Datei | Aufgabe |
|---|---|
| [demo.py](demo.py) und [bericht.py](bericht.py) | Ein-Befehl-Demo (Offline-Tests + Live-Vergleich) und automatischer interaktiver `Ergebnisbericht.html` |
| [einrichtung.py](einrichtung.py) | Standard-Containerimage bauen (`Dockerfile.standard`) bzw. optional drei SHA-256-geprüfte Offline-Pakete verwenden und testen |
| [basis.py](basis.py) | Docker-Engine, Ressourcen, Sperren und Dateifreigaben |
| [quellen.py](quellen.py) | Zeitfenster, Inventar, wiederaufnehmbare XZ-Downloads |
| [bereit.py](bereit.py) und [aufbereitung.py](aufbereitung.py) | Archivtag einmalig nach Parquet projizieren, Eingaben vor Wiederverwendung prüfen |
| [start.py](start.py) und [nacht.py](nacht.py) | Reihenfolge, Prüfstände, Fortsetzung, Speicherung und Zeitbudget |
| [dockerjobs.py](dockerjobs.py) | Rechencontainer und isoliertes Spark-Netz anlegen und beenden |
| [arbeit.py](arbeit.py) | SQL ausführen und Systemmetriken aufzeichnen |
| [teilstand.sql](teilstand.sql), [zeit.py](zeit.py), [profil.sql](profil.sql) | Fachliche Berechnung |
| [kontrolle.py](kontrolle.py), [selbsttest.py](selbsttest.py) | Kleine Container-Prüfung und netzunabhängige Tests |
| [nachpruefen.py](nachpruefen.py), [vergleich.py](vergleich.py), [austausch.py](austausch.py) | Ergebnisprüfung, Messtabelle und Datenaustausch |

## Aufbau der lokalen Ablage

```text
<Datenordner>/
├── Pakete/                        Installationspakete
└── Skalierung/
    ├── Archiv/                    XZ-Dateien und Herkunft
    ├── Parquet/                   Geprüfte Eingaben je Archivtag
    ├── Kontrollen/                Funktionstests
    ├── Protokoll/                 Meldungen der Aufbereitung
    ├── Export/                    Geprüfte Ergebnis-ZIPs
    └── Ergebnisse/
        └── monat-sparsam-r01/     Zeitraum, Ressourcenmodus, Runde
            ├── plan.json          Datenumfang und Code-Hashes
            ├── Quellstand/        Gesicherte Programmversion des Laufs
            ├── umgebung.json      Image-ID, Kernel, CPU und Speicher
            ├── status.json        Letzter bekannter Zustand
            ├── verlauf.log        Zeitlicher Ablauf
            ├── Teilstaende/       Verdichtung je Archivtag
            ├── Profile/           Zusammenführung je Betriebstag
            ├── archivtage.json    Vollständigkeit und Eingabegrößen
            ├── messungen.csv      Einzelzeiten und Containerwerte
            ├── profil.csv         Geprüfte Profilzeilen
            └── ergebnis.json      Abschluss und Vergleich beider Systeme
```

Die Dateien `Nacht.cmd`, `Status.cmd` und `Vergleich.cmd` bleiben mit dem [Wochenbericht](../docs/ADE-KV8-Skalierung.pdf) kompatibel. Der frühere Pfad im Bericht ist ein Beispiel vom Referenz-PC. [Einrichtung auf einer anderen SSD](../docs/Start.md).

## Kleine Datenproben

- `Beispiele/klein` enthält neun Parquet-Ausschnitte. Sie stammen aus dem [KV8-Archiv](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) vom 14. bis 16. Juli 2024. [Herkunft und Prüfsummen](referenz.json)
- `Beispiele/2020-01-25.raw` ist der erste vollständige Meldungsblock des Tages. `Beispiele/warnmeldungen.raw` enthält ausgewählte Aktualisierungen vom 15. Juli 2024. Der Parser prüft die beiden Spaltenvarianten.
- `Beispiele/extra` enthält aus realen Meldungen abgeleitete Kontrollfälle und synthetische Grenzfälle. Nur [kontrollsatz.py](kontrollsatz.py) dient der kontrollierten Neuerzeugung. Für reguläre Tests werden die gespeicherten Sollwerte verwendet.

Die Dateien sind bearbeitete Auszüge aus der Sammlung von Adriaan van Natijne und Simon Pellegrom, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Details zu Herkunft und Bewertung](../docs/Methode.md)
