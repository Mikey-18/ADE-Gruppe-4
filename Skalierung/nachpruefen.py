"""Offline-Prüfung der archivierten Ergebnisse. Keine JVM, kein Docker, keine Downloads."""
from pathlib import Path
import collections,csv,hashlib,json,sys
from quellen import window
from quellen import HERE,ROOT,check,read,sha

def rowhash(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()

def check_results(result,arch,stream):
    check(result.get("profil_gleich") is True,"Es liegt kein geprüfter Vergleich vor.")
    spec=result["versuch"]
    from dockerjobs import BUDGETS
    check(spec["modus"] in BUDGETS and spec["budget"]==BUDGETS[spec["modus"]],"Unbekanntes Ressourcenbudget")
    check(1<=spec["runde"]<=99,"Ungültige Runde")
    days,scope=window(spec["zeitraum"])
    check(spec["scope"]==scope and sorted(arch)==[r["day"] for r in days],"Anderes Archivfenster")
    for day in days:
        source=arch[day["day"]]["source"]
        check(all(day[k]==source[k] for k in ("day","url","xz_bytes","raw_bytes")),"Abweichende Archivquelle")
        if day.get("reference"):
            check(day["reference"]==source["sha256"],"Archiv-Prüfsumme")
    for eng in ("duck","spark"):
        m=result["messung"][eng]
        check(m["sql_s"]>0 and abs(m["sql_s"]-m["teil_s"]-m["profil_s"])<0.0002,"Zeitanteile")
    check(len(arch)==scope["archivtage"],"Zahl der Eingaben")
    for src,field in (("raw_B","roh_B"),("xz_bytes","xz_B")):
        total=sum(v[src] if src in v else v["source"][src] for v in arch.values())
        check(total==scope[field],"Größe "+src)
    for k in ("updates","parquet_B","used"):
        check(sum(m[k] for m in arch.values())==result["daten"][k],k)
    orig_keys="opday owner line mode stops changed cancel multiday n15 tp15 fp15 fn15 n30 tp30 fp30 fn30".split()
    cnt=collections.Counter()
    count=0
    prev=None
    h=hashlib.sha256(b"[")
    reference_path=HERE/"Beispiele"/"alte-referenz.json"
    baseline=None
    if result["versuch"]["zeitraum"]=="woche" and reference_path.exists():
        baseline=read(reference_path)
    checked=[]
    csvrows=csv.reader(stream,delimiter=";")
    check(next(csvrows)==orig_keys,"Spalten")
    for r in csvrows:
        check(len(r)==16, "Spaltenzahl")
        row=[*r[:4],*map(int,r[4:])]
        check(row[4]>0 and all(0<=v<=row[4] for v in row[4:]),"Wertebereich")
        check(len(row)==16 and (not prev or row[:4]>prev), "Doppelte oder unsortierte Zeile")
        for i in [8,12]:
            check(0<=sum(row[i+1:i+4])<=row[i]<=row[4],"Zähler")
        cnt.update(dict(zip(orig_keys[4:],row[4:])))
        prev=row[:4]
        if count:h.update(b",")
        h.update(json.dumps(row,separators=(',',':'),ensure_ascii=True).encode())
        if baseline and row[0] in baseline["days"]:checked.append(row)
        count+=1
    h.update(b"]")
    check(h.hexdigest()==result["sha256"] and count==result["profile_rows"],"Profil-Prüfsumme")
    check(dict(cnt)==result["zaehler"],"Zählersummen")
    if baseline:
        check(not any(set(r["dates"]) & set(baseline["days"]) for d,r in arch.items() if d>"2024-07-16"),
              "Überlappung der Vergleichstage klären")
        check(len(checked)==baseline["n"] and rowhash(checked)==baseline["sha256"],"Alte Referenz")
        print("Unveränderte Betriebstage im Dreitagesversuch:",len(checked),"Zeilen geprüft")
    return count,cnt


def inspect(folder):
    result=read(folder/"ergebnis.json")
    scope=result["versuch"]["scope"]
    arch=read(folder/"archivtage.json")
    frozen=folder/"Quellstand"
    required={"aufbereitung.py","bereit.py","arbeit.py","teilstand.sql","profil.sql","zeit.py",
              "quellen.py","basis.py","dockerjobs.py","start.py","inventar.json","referenz.json"}
    check(set(result["versuch"]["code"])==required,"Quellstand unvollständig")
    for source,digest in result['versuch']['code'].items():
        check(Path(source).name==source and not source.startswith("."),"Unerwarteter Dateiname")
        path=frozen/source if (frozen/source).is_file() else HERE/source
        check(sha(path)==digest,"Quelltext hat sich geändert: "+source)
    with (folder/"profil.csv").open(encoding="utf-8-sig",newline="") as stream:
        count,cnt=check_results(result,arch,stream)
    blockcount=0
    combined=hashlib.sha256(b"[")
    ncombined=0
    for fold,phase in (("Teilstaende","teil"),("Profile","profil")):
        dirs=sorted((folder/fold).glob("block-*"))
        check(len(dirs)>0,"Blöcke fehlen")
        for eng in ("duck","spark"):
            duration=0
            filled=[]
            for block in dirs:
                spec=read(block/eng/"fertig.json")
                check(spec["engine"]==eng and spec["phase"]==phase,"Messprotokoll")
                duration+=max(sum(job['wall_s'] for job in proc["jobs"]) for proc in spec["reports"])
                if phase=="profil":
                    for job in spec["reports"][0]["jobs"]:
                        b=block/eng/"prozess"/(job["key"]+"-profil.json")
                        obj=read(b)
                        check(rowhash(obj["rows"])==obj["sha256"]==job["sha256"],"Profilblock-Prüfsumme")
                        if eng=="duck":
                            for row in obj["rows"]:
                                if ncombined:combined.update(b",")
                                combined.update(json.dumps(row,separators=(",",":"),ensure_ascii=True).encode())
                                ncombined+=1
                        filled.append((job['key'],obj['sha256']))
            check(abs(duration-result["messung"][eng][phase+"_s"])<.00015,"Laufzeitprotokoll")
            if phase=="profil":
                if eng=="duck":first=filled
                else:check(first==filled,"DuckDB/Spark")
        blockcount+=len(dirs)
    combined.update(b"]")
    check(ncombined==count and combined.hexdigest()==result["sha256"],"CSV und SQL-Profile weichen ab")
    print("Geprüft:",scope["archivtage"],"Archive,",blockcount,"Blöcke,",count,"Profilzeilen")
    print("Profil SHA-256",result["sha256"])
    print("Auswertbare Meldungen",result["daten"]["used"],"von",result["daten"]["updates"])
    for h in (30,15):
        tp,fn,fp,n=[cnt[k+str(h)] for k in ["tp","fn","fp","n"]]
        print(h,"min | Bewertbar",n,"| Erkannt",tp,"von",tp+fn,"| Fehlalarme",fp,
              "| Quote",round(tp*100/(tp+fn),4) if tp+fn else None)
    for eng,m in result['messung'].items():print(eng,m["sql_s"],"s SQL-Zeit,",m["mit_start_s"],"s einschließlich Start")
    return result

if __name__=="__main__":
    default=ROOT/"Ergebnisse"/"woche-sparsam-r01"
    bundled=HERE.parent/"Nachweis"/"woche-sparsam-r01"
    inspect(Path(sys.argv[1]) if len(sys.argv)>1 else bundled if bundled.is_dir() else default)
