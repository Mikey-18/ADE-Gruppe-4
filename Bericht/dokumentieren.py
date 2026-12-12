"""Lesbaren Bericht und drei Tabellen direkt aus den bestätigten Messwerten erzeugen."""
from pathlib import Path
import csv
import json
from statistics import median

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
STEM="ADE-KV8-Docker-WSL2-Dreitagesversuch-2026-12-12"
NAMES={"duck1":"DuckDB · 1 Worker","duck3":"DuckDB · 3 Worker",
       "spark1":"Spark · 1 Worker","spark3":"Spark · 3 Worker"}
ENG={"duckdb":"DuckDB","spark":"Spark SQL","cassandra":"Cassandra"}
REF="9e8224df6ae145ddec165867d0c3e42c44545cffbdd0e08a3202215567209db3"
DAY="2024-07-15"
GIB=2**30
MIB=2**20


def read(name):
    return json.loads((HERE/name).read_text(encoding="utf-8-sig"))


def dec(value,n=1):
    if value is None:return "–"
    return f"{value:,.{n}f}".replace(",","X").replace(".",",").replace("X",".")


def count(x):return dec(x,0)


def pct(x,n=1):return dec(100*x,n)+" %"


def table(headers,rows):
    return "\n".join("| "+" | ".join(str(x) for x in row)+" |" for row in
                     [headers,["---"]+["---:"]*(len(headers)-1),*rows])


def csv_de(name,columns,rows):
    with (HERE/name).open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.writer(out,delimiter=";")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([str(round(x,6)).replace(".",",") if type(x) is float else x for x in row])


def load_data():
    d=read("auswertung.json")
    if not d["verified"] or not d["supplement_verified"]:
        raise RuntimeError("Die vollständige Messreihe und alle Zusatzkontrollen werden benötigt.")
    return d


def output_csv(d):
    lat=[[i,k,mode,int(c),x["queries"],x["median_ms"],x["p95_ms"],x["queries_per_s"],e["profile_setup_s"]]
         for i,lookup in enumerate(d["lookup_rounds"],1) for k,e in lookup.items() for mode in ("hot","mix") for c,x in e[mode].items()]
    csv_de("abruf.csv",["runde","system","last","clients","abfragen","median_ms","p95_ms","abfragen_pro_s","einmalige_einrichtung_s"],lat)
    groups=[[s,h,r["n"],r["late"],r["tp"],r["fp"],r["fn"],r["tn"],r["recall"],r["precision"]]
            for s,values in d["matched"].items() for h in ("30","15") for r in [values[h]]]
    csv_de("warnungen.csv",["fenster","vorlauf_min","halte","verspaetet","tp","fp","fn","tn","erkennungsrate","praezision"],groups)
    oth=[[i,g,v["wall_s"],v["cpu_s"],v["anon_peak_B"],v["duck_spill_sum_B"],v["host_free_min_B"]]
         for i,r in enumerate(d["budget"]["runs"],1) for g,v in r.items()]
    csv_de("budget.csv",["paar","aufteilung","dauer_s","cpu_s","anon_spitze_B","duckdb_spill_B","windows_min_B"],oth)


def write_md(d):
    t=d["totals"]
    L=d["lookup_summary"]
    m=d["median"]
    x=d["relative"]
    b=d["budget"]
    p=d["matched"]["both_horizons"]
    q=d["matched"]["both_july15"]
    r=d["faults"]
    data=d["input"]
    peak=min(v["host_free_min_B"] for a in d["rounds"] for v in a.values())
    under=sum(v["host_low_samples"] for a in d["rounds"] for v in a.values())
    samples=sum(v["host_samples"] for a in d["rounds"] for v in a.values())
    if not all(v["median_s"]<v["forecast"][0] for v in m.values()):raise ValueError("Text zur Zeitprognose aktualisieren")
    h2=p["late_by_warning"]
    order=[[NAMES[k],*(dec(t,2) for t in a["wall_s"]),dec(a["median_s"],2),dec(a["input_MB_s"],0)]
           for k,a in m.items()]
    nearest=min(m,key=lambda k:m[k]["median_s"])
    big=b["median_s"]["einzeln"]
    split=b["median_s"]["geteilt"]
    budget_note=(f"Der Einzelworker benötigte {pct(1-big/split)} weniger Zeit als die drei Worker zusammen."
                 if big<split else f"Die drei Worker benötigten {pct(1-split/big)} weniger Zeit als der Einzelworker.")
    out=[]
    add=out.append
    add(f"""# Verspätungswarnungen im niederländischen Nahverkehr

**ADE · Gruppe 4 · Docker Desktop mit WSL 2 · 12. Dezember 2026**

Jede der vier Varianten verarbeitete alle drei KV8-Archive vom **14. bis 16. Juli 2024**. Die zwölf regulären Berechnungen ergaben jeweils **151.254.522 Meldungszeilen, 4.346.839 Fahrthalte und 4.209 identische Profilzeilen**. Alle vier Schlüsselspalten und alle zwölf Zähler je Zeile stimmen mit der unabhängigen Kontrolle überein.

- **Rechenzeit.** {NAMES[nearest]} erreichte mit {dec(m[nearest]["median_s"],2)} s den niedrigsten Median der Hauptreihe. Bei gleichem Gesamtbudget war ein einzelner großer DuckDB-Worker mit {dec(big,2)} s in der Zusatzmessung schneller als drei kleine mit {dec(split,2)} s. Die erste Bereitstellung dauerte separat {dec(d["initial_prepare"]["seconds"])} s.
- **Nutzen der Warnungen.** Bei 15 Minuten Vorlauf erkannte die Regel {pct(p["15"]["recall"],2)} der Verspätungen ab fünf Minuten. Bei 30 Minuten waren es {pct(p["30"]["recall"],2)}. Für diesen Vergleich zählt jeder Fahrthalt nur einmal und ist zu beiden Zeitpunkten auswertbar.
- **Betriebsverhalten.** Spark wiederholte {len(r["spark_retried"])} unterbrochene Aufgaben auf einem anderen Worker. Bei Cassandra entschied neben der Replikation auch die verlangte Zahl an Antworten über die Verfügbarkeit.

Die Messung betrifft die drei vollständigen Tagesdateien auf einem PC. Sie belegt weder einen Lauf über 2020–2025 noch eine Rechenzeit von 18 oder 24 Stunden auf einem Worker.

## 1. Was wir berechnet haben

Wie oft war eine später registrierte Abfahrtsverspätung von mindestens fünf Minuten schon 30 oder 15 Minuten vor der geplanten Abfahrt erkennbar? Grundlage sind archivierte Meldungen. Wir prüfen, was bis zum Stichtag im Archiv eingetroffen war. Ob ein bestimmter Fahrgast diese Information gesehen hat, bleibt offen.""")
    add(table(["Archivdatum","XZ in GB","Rohdaten in GB","Teile","Meldungszeilen"],
              [[s["day"],dec(s["xz_bytes"]/1e9,3),dec(s["raw_bytes"]/1e9,3),s["parts"],count(s["updates"])] for s in data]+
              [["Gesamt",dec(sum(s["xz_bytes"] for s in data)/1e9,3),dec(sum(s["raw_bytes"] for s in data)/1e9,3),64,"151.254.522"]]))
    add(f"""Eine Meldung ist eine Aktualisierung eines Halts. Der gemeinsame C++-Decoder identifiziert den Halt über Betreiber, Betriebstag, interne Linie, Fahrt, Verstärker, Haltposition und Haltcode. Die Systeme führen die Teilstände auch über Archivgrenzen zusammen. {count(t["multiday"])} Halte kamen in mehreren Dateien vor. Die Profile gruppieren nach Betriebstag, Betreiber, interner Linie und Verkehrsmittel.

Für jede Vorlaufzeit `h` betrachten wir die letzte bis einschließlich `Plan − h` eingegangene Meldung. Eine Warnung liegt vor, wenn `ExpectedDepartureTime − TargetDepartureTime ≥ 300 s`. Die registrierte Abfahrt mit Status `PASSED` bestimmt über `RecordedDepartureTime − TargetDepartureTime ≥ 300 s`, ob der Halt tatsächlich als verspätet zählt. Bei geänderten Planzeiten, Ausfällen, fehlenden oder widersprüchlichen Werten wird der Fall für die betroffene Auswertung ausgeschlossen. Als ungenau gekennzeichnete Vorhersagen zählen ebenfalls nicht. Ein bereits gemeldeter Planwert kann als „keine Warnung“ zählen.

**Beispiel HTM-Tram 3 am 15. Juli.** Fahrt 30001, Haltposition 27, Code 1122. Die geplante Abfahrt war um 05:48:11 Uhr. 30 Minuten vorher lag die letzte erwartete Abfahrt bei 05:48:39 Uhr (+28 s). 15 Minuten vorher war es 05:53:40 Uhr (+329 s). Registriert wurde 05:56:49 Uhr (+518 s). Die Regel warnte erst beim zweiten Stichtag.""")
    add("### Treffer und Fehlalarme an denselben Halten")
    add(table(["Fenster und Vorlauf","Halte","Treffer","Fehlalarm","Übersehen","Erkannt","Präzision"],
              [[label+" · "+h+" min",count(g["n"]),count(g["tp"]),count(g["fp"]),count(g["fn"]),
                pct(g["recall"],2),pct(g["precision"],2)]
               for label,group in [("Archivfenster",p),("15. Juli",q)] for h in ("30","15") for g in [group[h]]]))
    add(f"""**Erkennungsrate** = Treffer / (Treffer + übersehene Verspätungen). **Präzision** = Treffer / (Treffer + Fehlalarme). Bei {count(h2["01"])} von {count(p["15"]["late"])} verspäteten Halten lag nur am späteren der beiden Stichtage eine Warnung vor. In {count(h2["10"])} Fällen verschwand eine zuvor richtige Warnung.

Für beide Stichtage gemeinsam sind {count(p["15"]["n"])} von {count(t["stops"])} Halten bewertbar ({pct(p["15"]["n"]/t["stops"],2)}). Die normalen Profilzähler haben je einen eigenen Nenner mit {count(t["n30"])} bzw. {count(t["n15"])} Halten. Den direkten Vergleich haben wir deshalb zusätzlich aus den 64 Zwischendateien berechnet und gegen eine unabhängige Python-Auswertung geprüft.

Die Archive wechseln um etwa 04:00 Uhr. Enthalten sind auch Teile der Betriebstage 13. und 17. Juli. Die letzte gespeicherte Meldung des dritten Archivs stammt vom 17. Juli um 03:52:16 Uhr Ortszeit. Alle Dateien wurden bis zum Ende gelesen. Vollständige Abdeckung aller Fahrten folgt daraus nicht. Der 15. Juli liegt im Inneren des Fensters. Unter seinen gemeinsam bewertbaren Halten entfallen {pct(q['modes'].get('Bus',0)/q['15']['n'],2)} auf Busse. Aussagen ausschließlich über Züge wären irreführend.""")
    add("""## 2. Aufbau und Messgrenzen

```text
Windows-PC · Python steuert und prüft
└── Docker Desktop · eine gemeinsame WSL-2-VM · 8 vCPU · bis 12 GiB RAM
    ├── Gateway · 2 vCPU · 3 GiB
    ├── Profilaufbau · je nach Lauf ein oder drei Worker à 2 vCPU und 3 GiB
    ├── Alternative für den Profilabruf · drei Cassandra-Knoten à 2 vCPU und 3 GiB
    └── SSD E · Eingaben und Zwischenstände gemeinsam, Auslagerung je Container
```

DuckDB 2.0.1 und Spark 4.0.1 arbeiten nacheinander. Beide nutzen dieselben 64 Eingabeteile und denselben C++-Decoder. DuckDB mit drei Workern nutzt drei extern koordinierte Prozesse. Jeder verdichtet seinen Anteil. Das Gateway vereint die Ergebnisse mit einer abschließenden SQL-Abfrage. Spark verteilt die Arbeit über seinen Scheduler und führt die Teilstände mit Spark SQL zusammen. Die Cassandra-Knoten starten erst nach dem Stopp der Rechenworker.

Der Wechsel von einem auf drei Worker erhöht auch das verfügbare CPU- und RAM-Budget. Die Container teilen sich CPU, Kernel und SSD eines einzigen PCs. Das begrenzt die Aussagekraft für physisch getrennte Server.""")
    add("### Hauptmessung mit drei Durchläufen je Variante")
    add(table(["Profilaufbau","1 in s","2 in s","3 in s","Median in s","MB/s"],order))
    add(f"""Ein Durchlauf umfasst den Programmstart bei bereiten Diensten, Dekodierung, Schreiben der Zwischenstände, Zusammenführung und Ausgabe des Profils. Der Durchsatz ist die entpackte Eingabegröße geteilt durch den Median. Der Wechsel auf drei Worker senkte die Zeit von DuckDB um {pct(x["duck"]["time_reduction"])} (Faktor {dec(x["duck"]["ratio"],2)}) und von Spark um {pct(x["spark"]["time_reduction"])} (Faktor {dec(x["spark"]["ratio"],2)}).

Die Reihenfolge war in Runde 1 DuckDB 1, Spark 1, DuckDB 3, Spark 3. Runde 2 kehrte sie um. Runde 3 verwendete Spark 1, DuckDB 1, Spark 3, DuckDB 3. Dateibezogene Linux-Hinweise bitten um Freigabe des Caches. Ein vollständig kalter Cache ist nicht garantiert. Die Ausfall- und Zusatzmessungen gehen in keinen Median dieser Tabelle ein.

**Bereitstellung.** Die erstmalige Übertragung der lokalen Archive, das Entpacken und Prüfen dauerten {dec(d["initial_prepare"]["seconds"])} s. Die Wiederverwendung mit erneuter Datei- und Hashprüfung dauerte {dec(d["recheck_s"])} s. Der Download ist jeweils ausgeschlossen. Ein separater Einzeltest erfasste den Dienststart samt Compose- und Bereitschaftsprüfung aus gestopptem Zustand. Das Image war bereits vorhanden.""")
    add(table(["Dienststart","DuckDB 1","DuckDB 3","Spark 1","Spark 3"],
              [["Dauer in s",*(dec(d["startup_s"][key],2) for key in NAMES)]]))
    add("### Kontrolle mit gleichem gesamten Workerbudget")
    add(table(["6 vCPU und 9 GiB","1 in s","2 in s","3 in s","Median in s","CPU-s","RAM¹ in GiB","Spill³ in MB"],
              [[title,*(dec(row[key]["wall_s"],2) for row in b["runs"]),dec(b["median_s"][key],2),
                 dec(b["median_cpu_s"][key]),dec(b["median_anon_B"][key]/GIB,2),dec(b["median_spill_B"][key]/1e6)]
               for key,title in [("einzeln","1 × 6 vCPU"),("geteilt","3 × 2 vCPU")]]))
    add(f"""{budget_note} In diesem separat ausgeführten Paarvergleich hat ein einzelner DuckDB-Worker sechs parallele Leser, sechs SQL-Threads und 5.250 MB DuckDB-Speicherlimit. Drei Worker haben jeweils zwei Leser, zwei SQL-Threads und 1.750 MB. Das Gateway hat in beiden Varianten zusätzlich 2 vCPU und 3 GiB. Nur bei der Aufteilung übernimmt es die Endaggregation. Alle sechs Profile sind identisch. Bei einem großen Worker meldete der SQL-Profiler im Median {dec(b["median_spill_B"]["einzeln"]/1e6)} MB Auslagerung, bei drei Workern insgesamt {dec(b["median_spill_B"]["geteilt"]/1e6)} MB. Die Aufteilung verändert neben dem Auslagern auch die Zwischenformate und die Zusammenführung. Den Anteil einer einzelnen Ursache an der Laufzeit können wir hier nicht trennen.""")
    add("## 3. Ressourcen und Vorhersage")
    add(table(["Median je Variante","CPU-s","RAM¹ GiB","Lesen² GB","Schreiben² GB","Spill³ MB","Shuffle⁴ MB"],
              [[NAMES[k],dec(a["median_cpu_s"]),dec(a["median_anon_peak_B"]/GIB,2),
                dec(a["median_io_read_B"]/1e9,2),dec(a["median_io_write_B"]/1e9,2),
                dec(a.get("median_duck_spill_sum_B",a.get("median_disk_spill_B"))/1e6),
                dec(a["median_shuffle_write_B"]/1e6) if k.startswith("spark") else "–"] for k,a in m.items()]))
    add(f"""1. Die CPU-Zeit summiert die Werte der aktiven Projektcontainer einschließlich Gateway. RAM zeigt das je Lauf ungefähr gleichzeitig beobachtete Maximum anonymer Speicherseiten im Abstand von etwa 0,5 s. Dateicache und weitere Kernelbelegungen kommen hinzu.
2. Lesen und Schreiben stammen aus der [Linux-cgroup](https://docs.kernel.org/admin-guide/cgroup-v2.html). Die virtuellen Blockgeräte liefern keine direkte Messung physischer SSD-Schreibvorgänge.
3. DuckDB meldet die kumulierten ausgelagerten Bytes seiner SQL-Phasen, Spark die Summe von `Disk Bytes Spilled`. Die Definitionen sind systemspezifisch. Der größte gemeldete [DuckDB-Puffer](https://duckdb.org/docs/2.0/dev/metrics) einer einzelnen Instanz betrug im Median {dec(m["duck1"]["median_duck_max_buffer_single_B"]/1e6)} MB mit einem und {dec(m["duck3"]["median_duck_max_buffer_single_B"]/1e6)} MB mit drei Workern. Die entsprechenden Spitzen im temporären Verzeichnis lagen bei {dec(m["duck1"]["median_duck_max_temp_single_B"]/1e6)} und {dec(m["duck3"]["median_duck_max_temp_single_B"]/1e6)} MB. Einzelspitzen wurden nicht addiert.
4. Shuffle bezeichnet die von Spark für die Umverteilung geschriebenen Bytes. Die DuckDB-Variante tauscht Parquet-Dateien über das gemeinsame Volume aus. Ein Strich kennzeichnet eine nicht anwendbare Metrik.

**Speicher auf Windows.** Die kleinste gemessene Reserve betrug {dec(peak/MIB,1)} MiB. In {count(under)} von {count(samples)} Stichproben standen weniger als 512 MiB zur Verfügung. In den zwölf regulären Läufen meldete keine gemessene Containergruppe einen speicherbedingten Prozessabbruch. Schwankungen der Hostlast und des Dateicaches können die Zeiten beeinflusst haben.""")
    add("### Welche Phase braucht die Zeit?")
    add(table(["Median in Sekunden","Erste Phase","Endphase","Gesamt"],
              [[NAMES[k],dec(a["median_parallel_phase_s" if k=="duck3" else "median_map_s"],2),
                 dec(a["median_finish_sql_s" if k=="duck3" else "median_score_s"],2),dec(a["median_s"],2)] for k,a in m.items()]))
    add("""Bei DuckDB mit drei Workern enthält die erste Phase auch die lokale Zusammenführung je Worker. Die letzte SQL-Phase läuft auf dem Gateway. Bei den übrigen Varianten deckt die erste Phase die Dekodierung bis zum Zwischenformat ab. Die Endphase umfasst Zusammenführung und Auswertung. Start- und Abschlussarbeiten sowie getrennt gebildete Mediane erklären Differenzen zur Gesamtdauer.""")
    add("### Wie gut traf die Vorabschätzung?")
    add(table(["Rechenweg","Vorab in s","Median in s","Im Intervall"],
              [[NAMES[k],"–".join(dec(x,1) for x in a["forecast"]),dec(a["median_s"],1),
                "Ja" if a["in_forecast"] else "Nein"] for k,a in m.items()]))
    add(f"""**Keiner der vier Mediane lag im vorhergesagten Intervall.** Alle vier Varianten waren schneller als erwartet. Die Schätzung vom 12. Dezember um 01:37 Uhr MEZ verwendete ältere QEMU-Zeiten für dieselben Julitage. Pro Variante wurde diese Referenzzeit mit dem 10. bzw. 90. Perzentil der Sekunden je GB aus 66 historischen Tagesläufen multipliziert und durch deren Median geteilt. Das ist eine Heuristik für einen Aufbauwechsel. Eine statistisch abgesicherte Prognose für weitere Jahre folgt daraus nicht. Die neue Messung trennt den Einfluss des Backends, der Cachelage und der übrigen Systemlast nicht kausal.""")
    add("""## 4. Das fertige Profil abfragen

Jedes System liest exakt das geprüfte Profil aus dem ersten DuckDB-Lauf. Vor der Zeitmessung haben wir alle 4.209 Zeilen aus dem jeweiligen Zielsystem zurückgelesen. Für jeden Schlüssel werden die Tageswerte für den 14., 15. und 16. Juli abgerufen. Der Import bzw. die Einrichtung wird je Durchgang einmal pro System gemessen. Zwei Zusatzrunden wiederholen den Abruf mit wechselnder Reihenfolge. Die folgenden Tabellen zeigen jeweils den Median der drei Durchgänge.""")
    add(table(["System","Einrichtung","Zeit in s","Geprüfte Zeilen"],
              [[ENG[k]+" "+d["lookup"][k]["release"].lstrip("v"),{"duckdb":"Tabelle und Index","spark":"Cache, 1 Partition","cassandra":"Import mit zwei Kopien"}[k],
                dec(v["profile_setup_s"],3),count(d["lookup"][k]["rows_verified"])] for k,v in L.items()]))
    approx=d.get("start_cass_s")
    if approx is not None:
        add(f"Beim ersten Durchgang brauchten die drei Cassandra-Dienste zusammen rund {dec(approx,0)} s, bis der Cluster bereit war. Diese Näherung beruht auf dem Docker-Erstellungszeitpunkt des ersten Knotens und dem Zeitstempel des Bereitschaftsprotokolls. Die separat gemessene Importzeit umfasst das Einfügen in die vorbereitete Tabelle.")
    add("""Die erste Serie fragt HTM-Tram 3 jeweils 32-mal ab. Die zweite verwendet 48 verschiedene Kombinationen aus Betreiber, interner Linie und Verkehrsmittel. Enthalten sind 19 Bus-, 18 Tram-, fünf Metro-, vier Boots- und zwei Zuglinien. Jeder Schlüssel hat drei Tage mit verwertbaren Werten für beide Vorlaufzeiten. Er kommt zweimal vor. Zufallsstartwert 20261212. Alle Systeme erhalten pro Clientstufe dieselbe vorgegebene Folge. Bei acht Clients kann die tatsächliche Ausführungsreihenfolge abweichen. Vor der Messung erfolgt eine Aufwärmphase, beim Mix einmal je Schlüssel.""")
    add(table(["System","Clients","HTM Median","HTM P95","Mix Median","Mix P95","Mix Abfragen/s"],
              [[ENG[k],c,*(dec(item[mode][c][name],2) for mode in ("hot","mix") for name in ("median_ms","p95_ms")),
                dec(item["mix"][c]["queries_per_s"])] for k,item in L.items() for c in ("1","8")]))
    add(f"""Alle Latenzen sind in **Millisekunden** angegeben. P95 ist die kleinste gemessene Zeit, bis zu der mindestens 95 % der Antworten eingetroffen waren. Jede einzelne Antwort wurde mit dem Referenzwert verglichen. Für den Mix führte jedes System pro Clientstufe dreimal 96 Abfragen aus. Die angegebenen P95-Werte sind die Mediane der drei jeweiligen 95. Perzentile. Die Einzelproben wurden nicht zu einer einzigen Verteilung zusammengezogen.

**Warum die Wiederholung wichtig ist.** Im ersten Durchgang fiel bei acht Clients ein großer Abstand zwischen dem Median und dem P95 von DuckDB auf. Deshalb haben wir im Anschluss an die Hauptreihe zwei getrennte Durchgänge ergänzt und die Reihenfolge der Systeme rotiert. Auf die 48 Linien greifen dabei alle drei Systeme in jeder Runde gleich zu.""")
    add(table(["Linienmix · 8 Clients","P95 Runde 1 in ms","P95 Runde 2 in ms","P95 Runde 3 in ms","Median der P95"],
              [[ENG[k],*(dec(rr[k]["mix"]["8"]["p95_ms"],2) for rr in d["lookup_rounds"]),
                dec(L[k]["mix"]["8"]["p95_ms"],2)] for k in L]))
    d8=L["duckdb"]["mix"]["8"]
    c8=L["cassandra"]["mix"]["8"]
    add(f"""**Bei acht Clients lagen die Mediane von Cassandra und DuckDB praktisch gleichauf.** Die Differenz der ungerundeten Messwerte betrug {dec(abs(c8['median_ms']-d8['median_ms']),3)} ms. Angesichts der Schwankungen gibt es bei dieser Kennzahl keinen belastbaren Sieger. Beim P95 lag Cassandra in allen drei Durchgängen niedriger. Die Mediane der P95-Werte betrugen {dec(c8['p95_ms'],2)} ms für Cassandra und {dec(d8['p95_ms'],2)} ms für DuckDB. Die drei Systeme beantworteten einschließlich der Einzellinie zusammen 2.304 gemessene Anfragen korrekt. Aufwärm- und Ausfallabfragen kommen gesondert hinzu.

Dieser Teil vergleicht verschiedene Zugriffswege auf ein kleines, bereits geladenes Profil. DuckDB arbeitet lokal, Spark SQL greift auf eine Cache-Partition zu und Cassandra ruft über ein Netzwerkprotokoll zwei Replikate ab. Eine allgemeine Aussage über die Leistung unter Dauerlast wäre voreilig.""")
    add("**Kontrollabfrage HTM 3.** Diese Werte vom 15-Minuten-Stichtag kamen in allen drei Systemen an.")
    add(table(["Betriebstag","Bewertbar","Treffer","Fehlalarme","Übersehen"],
              [[v[0],*(count(w) for w in v[5:9])] for v in d["htm3"]]))
    add("""## 5. Zwei unterschiedliche Ausfalltests

### Cassandra und die zwei Kopien

Eine Partition ist durch Profilversion, Betreiber, interne Linie und Verkehrsmittel bestimmt. Die Betriebstage stehen innerhalb der Partition. Insgesamt wurden 1.519 Partitionen überprüft. Bei Replikationsfaktor 2 verlangt `LOCAL_QUORUM` beide zuständigen Kopien. `LOCAL_ONE` fragt mit einer erforderlichen Antwort ab. Wir testeten beide Stufen getrennt und schalteten die Konsistenz bei Fehlern nicht automatisch herunter.""")
    c=r["cassandra"]
    add(table(["Knotenzustand","Quorum erfolgreich","Quorum nicht verfügbar","LOCAL_ONE erfolgreich"],
              [[label,rec["LOCAL_QUORUM"]["ok"],rec["LOCAL_QUORUM"]["unavailable"],rec["LOCAL_ONE"]["ok"]]
               for key,label in (("vorher","3 aktiv"),("gestoppt","Nr. 3 gestoppt"),("wiederhergestellt","Nr. 3 zurück")) for rec in [c[key]]]))
    pairs=d["lookup"]["cassandra"]["pairs"]
    add(f"""Für die 48 Prüfschlüssel lagen {pairs['1 + 2']} Replikatpaare auf den Knoten 1 und 2, {pairs['1 + 3']} auf 1 und 3 sowie {pairs['2 + 3']} auf 2 und 3. Der Stopp von Knoten 3 betraf somit genau {c['gestoppt']['LOCAL_QUORUM']['target_replica']} Schlüssel. Nach dem Wiederanlauf stimmte die Prüfsumme des gesamten Profils. Der Test verwendete einen unveränderten Datenstand und keine gleichzeitigen Schreibzugriffe. Er belegt keine allgemeine Aktualitätsgarantie für `LOCAL_ONE`. [Replikation und Konsistenz bei Cassandra](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html)""")
    add(f"""### Spark und die Wiederholung von Arbeit

Im zusätzlichen Dreitageslauf wurde Worker 2 während der Verarbeitung gestoppt. Spark registrierte die verlorenen Aufgaben und berechnete die beiden betroffenen Partitionen auf Worker 3 erneut. Die Ausfallprobe lief {dec(r["spark_wall_s"],2)} s und lieferte das identische Profil. Wir haben für jede Wiederholung die Stage, Partition, Task-ID, Versuch, Start, Ende und ausführenden Worker aus dem Spark-Ereignisprotokoll geprüft.""")
    add(table(["Stage / Partition","Task-ID","Versuch","Worker","Dauer in ms","Status"],
              [[str(g["stage"])+" / "+str(g["partition"]),event["task"],event["attempt"],
                int(event["host"].split(".")[-1])-5,count(event["end_ms"]-event["start_ms"]),event["result"]]
               for g in r["spark_retried"] for event in g["attempts"]]))
    add("Das Ereignisprotokoll belegt die Wiederholung einzelner Aufgaben in diesem Lauf. Weil alle Container auf einem PC laufen, bleiben das Gateway, der gemeinsame Datenträger und der Host eigene Ausfallrisiken. Die Zusatzprobe ist kein kontrollierter Zeitvergleich für die Kosten eines Ausfalls. [Aufgabenwiederholung in Spark](https://spark.apache.org/docs/4.0.1/configuration.html#scheduling)")
    add("""## 6. Was jetzt überprüfbar ist

- **Vorbereitung und Wiederanlauf.** Die acht Tests der Eingabestufe bestanden im Image. Unter Windows bestanden diese und vier weitere Tests. Ein fehlender, verkürzter, vertauschter oder bei gleicher Länge veränderter Teil führt zum Neuaufbau des betroffenen Tages aus dem geprüften XZ-Archiv. Ist die Quelle beschädigt, stoppt die Verarbeitung. Der Vollversuch hat alle 64 Teile gegen SHA-256 geprüft.
- **Speicher und Arbeitsverteilung.** Die DuckDB-Werte kommen aus dem Feld `system` der SQL-Profile. Bei drei Workern sind die Eingabemengen jetzt getrennt erfasst. Ihre Summe ergibt genau 67.472.439.293 Byte. Die parallele Phase erhält ihre eigene Zeitmessung.
- **Funktionstest.** Vier Systemeinstellungen erzeugten aus 70.422 Meldungszeilen die erwarteten 802 Profilzeilen. Zusätzlich wurden 22 echte Meldungszeilen zu acht gezielt ausgewählten Halten geprüft. Die acht Kombinationen aus Warnung bei 30 Minuten, Warnung bei 15 Minuten und Verspätung waren in allen vier Varianten korrekt. Zwei Halte teilen eine Profilgruppe. Daher entstehen sieben Profilzeilen. Die Fälle dienen der Funktionskontrolle und erlauben keine Aussage über Häufigkeiten.
- **Zeitgrenzen.** Das ausgelieferte Decoderprogramm bestand acht synthetische, eindeutig datierte Prüfungen einschließlich Mitternacht, Zeiten über 24 Uhr, Sommer- und Winterzeit sowie Übergängen. Geprüft wurde auch eine Meldung eine Mikrosekunde nach dem Stichtag. In der doppelten Herbststunde lässt sich eine Planzeit wie 02:30 Uhr ohne weiteren Bezug nicht eindeutig einem realen Zeitpunkt zuordnen. Das betrifft die gewählten Julitage nicht. Vor einem Mehrjahreslauf müssen doppelte und entfallene Ortszeiten fachlich geregelt werden.
- **Unabhängige Kontrolle.** Die vorhandene Python-Auswertung `Kontrollen/Referenz/rohkontrolle.py` hatte alle drei Archive ohne den Projektdecoder verarbeitet. Ihre Prüfsumme, alle zwölf Gesamtzähler und die gemeinsamen Grundgesamtheiten stimmen mit dieser Docker-Messung überein.""")
    add(f"""### Abweichungen und Wiederholungen

Beim ersten Start der Zusatzprüfung für gemeinsam auswertbare Halte konnte das Hilfsprogramm die Konsolenausgabe nicht als reines JSON lesen (`JSONDecodeError`, zusätzliche Daten). Die korrigierte Ausgabe trennt die Datenzeile vom Fortschritt. Die Prüfung wurde mit denselben Zwischenständen wiederholt. Die zwölf regulären Laufzeiten blieben unverändert.

Der ursprüngliche Messplan umfasst drei Runden Profilaufbau und eine Runde Profilabruf. Die Kontrolle bei gleichem Workerbudget, die Prüfung der Zeitgrenzen, die Neuberechnung der gemeinsamen Halte und die beiden weiteren Abrufrunden sind ergänzend ausgewiesen. Für die Vorbereitung, die Funktionstests und die Messreihe hat Docker die Images jeweils neu gebaut. Die 14 Prüfsummen im Softwaremanifest für Warnfälle, Ausschnitt und Hauptreihe stimmen überein. Bei der früheren Vorbereitung war die Eingabestufe bereits identisch.

### Nachvollziehen

Der Auswertungsordner ist `Bericht` im Projekt `E:\\ADE-KV8\\Docker-WSL2`. Alle Pfade sind ab dem Projektordner angegeben.

| Zweck | Pfad |
| --- | --- |
| Vollständiger Versuch | `Ergebnisse/{d["tag"]}/` |
| Ausschnitt | `Ergebnisse/{d["pilot"]}/` |
| Acht Halte | `Ergebnisse/{d["control"]}/` |
| Eingabestufe und Tests | `Ergebnisse/20261212-vorbereitung/` |
| Vorhersagen | `Messplan/zeitannahmen-20261212.json` |
| Tabelle der zwölf regulären Läufe | `Bericht/messungen.csv` |
| Weitere Tabellen | `Bericht/abruf.csv`, `Bericht/budget.csv`, `Bericht/warnungen.csv` |
| Berechnete Kennzahlen | `Bericht/auswertung.json` |

SHA-256 der sortierten Profilzeilen

```text
{REF}
```

**Archivierte Messwerte prüfen.** Im entpackten Nachweispaket genügen Python ab 3.11 und die Standardbibliothek. Aus dem Projektordner ausführen.

```powershell
python -X utf8 Bericht\\pruefen.py
python -X utf8 Bericht\\dokumentieren.py
```

**Neu messen.** Voraussetzungen und Installation stehen in `Anleitung.md`. Die folgenden Befehle verwenden einen frisch ausgegebenen Laufnamen. Die auf dem eigenen PC erzeugten Zeiten werden abweichen.

```powershell
python -X utf8 -m unittest discover -s tests -v
python -X utf8 -u versuch.py funktion
python -X utf8 -u versuchsreihe.py
$lauf = Read-Host 'Kennung der neuen Dreitagesreihe'
python -X utf8 -u Kontrollen\\basis.py $lauf
python -X utf8 -u Kontrollen\\budget.py $lauf
python -X utf8 -u Kontrollen\\abrufreihen.py $lauf
```

Die Hauptmessung lässt sich nach einer Unterbrechung mit `python -X utf8 -u versuchsreihe.py --fortsetzen $lauf` wieder aufnehmen. Quellstand, Docker-Image und Eingabeteile werden verglichen. Die Kennungen der archivierten Messung bleiben für die Offline-Prüfung voreingestellt. Für einen neuen Durchlauf nimmt `Bericht/pruefen.py` die Optionen `--lauf`, `--funktion` und `--warnfaelle` entgegen.

**Quellen und Abgrenzung.** [Niederländisches ÖV-Archiv](https://trein.fwrite.org/idx.html) von Adriaan van Natijne und Simon Pellegrom. [Sammlung CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [KV8-Dateiliste](https://trein.fwrite.org/idx/dedup_KV8passtimes.html) und [BISON-Felddefinitionen](https://bison.dova.nu/sites/default/files/bestanden/TMI8%20Geplande%20en%20Actuele%20Reisinformatie%20op%20Halteniveau%20%28kv%207-8%29%20v8.5.1.1%20release.pdf#page=27). Eigene Auswahl, Verdichtung und Auswertung mit Unterstützung von Codex. UTC-Zeiten stehen in den maschinenlesbaren Protokollen. Frühere Versuche mit dem deutschen Datensatz und den QEMU-VMs sind getrennte Versuche.""")
    text="\n\n".join(out)+"\n"
    if "None" in text or text.count(chr(96)*3)%2:raise ValueError("Unvollständiger Bericht")
    (HERE/(STEM+".md")).write_text(text,encoding="utf-8",newline="\n")


if __name__=="__main__":
    data=load_data()
    output_csv(data)
    write_md(data)
    print(STEM+".md")
