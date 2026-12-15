"""Skalierungsversuch. Ohne explizites 'lauf' startet keine Messung."""
from __future__ import annotations
import argparse
import csv
from collections import defaultdict, Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import time
from basis import environment,guard,lock,ram,INPUT,disk_free,require_budget
from bereit import prepare
from dockerjobs import BUDGETS,run
from quellen import HERE,ROOT,ARCH,WINDOWS,GiB,read,save,check,sha,window,local
from zeit import KEYS,COUNTS

BATCH=7
SOURCES=("aufbereitung.py","bereit.py","arbeit.py","teilstand.sql","profil.sql","zeit.py",
         "quellen.py","basis.py","dockerjobs.py","start.py","inventar.json","referenz.json")
RESULT=ROOT/"Ergebnisse"
def now():return datetime.now(timezone.utc).isoformat()
def launcher(key,mode,r):return RESULT/f"{key}-{mode}-r{r:02}"
def chunks(lst,n=BATCH):return [lst[i:i+n] for i in range(0,len(lst),n)]
def human(n):return f"{n/1e9:,.3f} GB".translate(str.maketrans(",.",".,"))
def plan():
    print("Nur Planung. Es wird weder Docker gestartet noch ein Archiv geladen.")
    for key in WINDOWS:
        days,scope=window(key)
        cached=sum((INPUT/r['day']/'ok.json').is_file() for r in days)
        missing=sum(r["xz_bytes"] for r in days if not (INPUT/r['day']/'ok.json').exists() and local(r) is None)
        print(f"{key:7} {scope['von']} bis {scope['bis']} | {len(days)}/{scope['kalendertage']} Tage | "
              f"XZ {human(scope['xz_B'])} | Text {human(scope['roh_B'])} | noch zu laden ~{human(missing)} | {cached} Tag(e) Parquet")
    available=ram()
    print("Freier Platz",human(disk_free(ROOT)),"| RAM",f"{available/GiB:.1f} GiB" if available is not None else "unbekannt")
    print("Wahlweise sparsam (1 x 2 vCPU/3 GiB), gross (1 x 6/9), verteilt (3 x 2/3).")
    print("Beispiel: python ade.py lauf monat sparsam --stunden 8")
    print("Status und Resultate:",RESULT)

def matrix(mode,r):
    print("Ausgaben für",mode,"Wiederholung",r)
    for k in WINDOWS:
        dest=launcher(k,mode,r)
        if (dest/'ergebnis.json').is_file():
            rec=read(dest/'ergebnis.json')
            print(k,"geprüft",rec["profile_rows"],"Profilzeilen",[(e,rec["messung"][e]["sql_s"]) for e in ["duck","spark"]])
        elif (dest/'status.json').is_file():print(k,read(dest/'status.json'))
        else:print(k,"bereit, nicht gestartet")

def ingest_state(folder,key,meta):
    pieces=[]
    for f in sorted(folder.glob(f"*/{key}-teile/partday=*/*.parquet")):
        d=f.parent.name.partition("=")[2]
        check(d in meta["dates"],"Unerwarteter Betriebstag "+d)
        pieces.append(dict(file=f.relative_to(folder).as_posix(),day=d,bytes=f.stat().st_size,sha256=sha(f)))
    check(bool(pieces),"Keine Teilstände "+key)
    return pieces

def profile(folder,key):
    res=read(folder/"prozess"/(key+"-profil.json"))
    check(res["columns"]==KEYS+COUNTS,"Falsches Schema")
    return res["rows"]

def same(k,a,b):
    if a!=b:
        delta=list(set(map(tuple,a))-set(map(tuple,b)))[:5]
        raise ValueError(f"{k}: Profilunterschied, z. B. {delta}")
    seen=set()
    for row in a:
        key=tuple(row[:4])
        check(key[0]==k and key not in seen and len(row)==16,"Doppelte oder ungültige Zeile")
        seen.add(key)
        stops,*_=row[4:]
        check(all(isinstance(v,int) and 0<=v<=stops for v in row[4:]),"Zählergrenze")
        for idx in (8,12):check(sum(row[idx+1:idx+4])<=row[idx],"Warnungszähler unplausibel")

def discard_own(row,meta):
    """Freigabe nur der in diesem Lauf neu erstellten Tageskopien, niemals von Bestandsdaten."""
    day=row["day"]
    folder=INPUT/day
    if meta['keep'] or not folder.is_dir():return
    check(folder.resolve().parent==INPUT.resolve() and folder.name==day,"Eingabepfad")
    ok=folder/"ok.json"
    if ok.exists():
        check(sha(ok)==meta["ok_hash"],"Eingabe wurde verändert")
        parquets=read(ok)["parts"]
        for p in parquets:
            f=folder/p["name"]
            check(f.resolve().parent==folder.resolve() and f.suffix==".parquet","Unbekannter Pfad")
            if f.exists():
                check(sha(f)==p["sha256"],"Geänderte Tageskopie")
                f.unlink()
        (folder/"eingabe.json").unlink(missing_ok=True)
        ok.unlink()
    if not any(folder.iterdir()):folder.rmdir()
    archive=ARCH/(day+".xz")
    if meta["own_download"] and archive.is_file():
        check(archive.resolve().parent==ARCH.resolve() and sha(archive)==meta["input"]["source"]["sha256"],"Geändertes Archiv")
        archive.unlink()

class Pause(Exception):pass

def measure(opts):
    key,variant,repeat=opts.zeitraum,opts.modus,opts.runde
    days,scope=window(key)
    out=launcher(key,variant,repeat)
    out.mkdir(parents=True,exist_ok=True)
    if (out/"ergebnis.json").exists():
        print("Bereits abgeschlossen.",out,"Für erneutes Messen --runde mit neuer Nummer angeben.")
        return
    rolling=key=="sechs" or bool(getattr(opts,"rollierend",False))
    opt=dict(zeitraum=key,modus=variant,runde=repeat,budget=BUDGETS[variant],scope=scope,rollierend=rolling,
             code={f:sha(HERE/f) for f in SOURCES},paketgroesse=BATCH)
    if (out/"plan.json").exists():
        check(read(out/"plan.json")==opt,"Plan oder Code geändert. Neuen Lauf mit --runde beginnen.")
    else:save(out/"plan.json",opt)
    # Nur die in der Messung verwendeten, technischen Quellen einfrieren.
    # Auch nach einer Aktualisierung des Klons sind sie so offline prüfbar.
    frozen=out/"Quellstand"
    frozen.mkdir(exist_ok=True)
    for filename,digest in opt["code"].items():
        target=frozen/filename
        if not target.is_file():
            tmp=target.with_name(filename+".new")
            shutil.copyfile(HERE/filename,tmp)
            check(sha(tmp)==digest,"Quelltext während der Sicherung geändert")
            tmp.replace(target)
        check(sha(target)==digest,"Geänderter Quellstand: "+filename)
    start=time.monotonic()
    until=start+opts.stunden*3600 if opts.stunden else float("inf")
    def status(phase,**kw):
        stamp=now()
        save(out/"status.json",dict(phase=phase,utc=stamp,**kw))
        with (out/"verlauf.log").open("a",encoding="utf-8") as log:
            print(stamp,phase,kw,file=log)
        print(stamp[11:19],phase,kw,flush=True)
    def proceed():
        if time.monotonic()>=until:raise Pause("Zeitbudget erreicht")
        if (out/"PAUSE").is_file():raise Pause("PAUSE-Datei gefunden")
        guard(3 if variant=="sparsam" else 7)
    def stage(p,eng,phase,jobs,inp):
        path=p/eng
        if not (path/"fertig.json").exists():
            proceed()
            if path.exists():
                check(path.resolve().parent==p.resolve(),"Unerwarteter Pfad")
                path.rename(p/(eng+"-unvollstaendig-"+str(time.time_ns())))
            status("SQL",block=p.name,system=eng,aufgabe=phase,einheiten=len(jobs))
            result=run(eng,phase,variant,jobs,inp,path)
            status("SQL abgeschlossen",system=eng,sql_s=result["sql_s"],mit_start_s=result["wall_s"])
        return path
    def order(i):return ("duck","spark") if (repeat+i)%2 else ("spark","duck")
    def save_index(folder,data):save(folder/"index.json",data)
    def check_and_index(block,entries):
        idx={}
        for eng in ("duck","spark"):
            idx[eng]={}
            for day,meta in entries.items():
                idx[eng][day]=ingest_state(block/eng,day,meta["input"])
        counts={}
        for eng in ("duck","spark"):
            used=Counter()
            for rep in read(block/eng/"fertig.json")["reports"]:
                for unit in rep["jobs"]:used[unit["key"]]+=unit["used_updates"]
            counts[eng]=dict(used)
        check(counts["duck"]==counts["spark"],"Anzahl verwerteter Meldungen verschieden")
        check(all(0<counts["duck"][d]<=e["input"]["updates"] for d,e in entries.items()),"Ungültige Eingabezählung")
        save(block/"verwertet.json",counts["duck"])
        save_index(block,idx)
        return idx
    try:
        proceed()
        machine=environment(True)
        require_budget(machine,variant)
        if (out/"umgebung.json").is_file():
            check(read(out/"umgebung.json")['image']==machine['image'],"Anderes Container-Image")
        else:save(out/"umgebung.json",dict(**machine,ram_start_B=ram(),ssd_start_B=disk_free(ROOT),utc=now()))
        status("Start oder Fortsetzung",modus=variant,zeitraum=key,archivtage=len(days))
        file_index={e:defaultdict(list) for e in ("duck","spark")}
        source_days={}
        phases=out/"Teilstaende"
        all_phases=[]
        for i,chunk in enumerate(chunks(days)):
            block=phases/f"block-{i+1:04d}"
            block.mkdir(exist_ok=True,parents=True)
            entries={}
            mark=block/"index.json"
            if mark.exists():
                idx=read(mark)
                entries=read(block/"quellen.json")
            else:
                for r in chunk:
                    day=r["day"]
                    marker=block/(day+".json")
                    if marker.is_file():
                        old=read(marker)
                        check((INPUT/day/"ok.json").exists() and sha(INPUT/day/"ok.json")==old['ok_hash'],"Fehlende Parquet-Datei "+day)
                        data,cached=prepare(r,opts.rate)
                        entries[day]=old
                        continue
                    proceed()
                    status("Eingabe",tag=day,block=i+1,von=len(chunks(days)))
                    existed=local(r) is not None
                    before=time.monotonic()
                    data,cached=prepare(r,opts.rate)
                    info=dict(input=data,keep=not rolling or cached or WINDOWS["woche"][0]<=day<=WINDOWS["woche"][1],
                              own_download=not existed and not cached,ok_hash=sha(INPUT/day/"ok.json"),
                              cached=cached,tatsache_s=round(time.monotonic()-before,4))
                    save(marker,info)
                    entries[day]=info
                save(block/"quellen.json",entries)
                tasks=[dict(key=day,dates=v["input"]["dates"],files=[day+"/"+f["name"] for f in v["input"]["parts"]])
                       for day,v in entries.items()]
                for eng in order(i):stage(block,eng,"teil",tasks,INPUT)
                idx=check_and_index(block,entries)
            check(set(entries)=={r["day"] for r in chunk},"Unvollständige Tagesliste")
            for eng in ("duck","spark"):
                for day,parts in idx[eng].items():
                    for part in parts:
                        file=block/eng/part["file"]
                        check(file.stat().st_size==part["bytes"] and sha(file)==part["sha256"],"Teilstand verändert: "+str(file))
                        file_index[eng][part["day"]].append(file.relative_to(phases).as_posix())
            if rolling and not (block/"freigabe.json").is_file():
                for r in chunk:discard_own(r,entries[r["day"]])
                save(block/"freigabe.json",dict(utc=now(),tage=[d for d,v in entries.items() if not v["keep"]]))
            used=read(block/"verwertet.json")
            for day,entry in entries.items():
                source_days[day]={k:v for k,v in entry["input"].items() if k not in ["parts","fields"]}
                source_days[day].update(used=used[day],cached=entry['cached'],tatsache_s=entry['tatsache_s'])
            all_phases.append(block)
            status("Eingabeblock gesichert",block=i+1,tage=len(source_days),gesamt=len(days))
        dates=sorted(file_index["duck"])
        check(dates and dates==sorted(file_index["spark"]),"Betriebstage weichen ab")
        save(out/"archivtage.json",source_days)
        for i,piece in enumerate(chunks(dates)):
            block=out/"Profile"/f"block-{i+1:04d}"
            block.mkdir(exist_ok=True,parents=True)
            for eng in order(i+1):
                jobs=[dict(key=d,files=file_index[eng][d]) for d in piece]
                stage(block,eng,"profil",jobs,phases)
            for d in piece:same(d,profile(block/"duck",d),profile(block/"spark",d))
            all_phases.append(block)
            status("Profilblock identisch",block=i+1,bis=piece[-1])
        check(opt["code"]=={f:sha(HERE/f) for f in SOURCES},"Code während des Laufs verändert")
        result=report(out,opt,source_days,all_phases,dates)
        save(out/"ergebnis.json",result)
        status("Bestanden",profilzeilen=result["profile_rows"],sha256=result["sha256"])
        print(out/"ergebnis.json",flush=True)
        if RESULT==ROOT/"Ergebnisse":
            try:
                from bericht import generate as generate_report
                html_path=generate_report(base_root=ROOT,mode_label=f"Messlauf abgeschlossen ({key} / {variant} / Runde {repeat})")
                print("HTML-Ergebnisbericht aktualisiert:",html_path,flush=True)
            except Exception as exc:
                print("Hinweis: HTML-Ergebnisbericht konnte nicht aktualisiert werden:",exc,flush=True)
    except Pause as reason:
        status("Pausiert",grund=str(reason))
        print("Denselben Befehl für die Fortsetzung erneut starten.")
    except BaseException as e:
        status("Unterbrochen",grund=str(e)[:800])
        raise

def report(out,opt,sources,phases,opdays):
    metrics={}
    flat=[]
    allblocks={}
    for eng in ("duck","spark"):
        reports=[read(block/eng/"fertig.json") for block in phases]
        allblocks[eng]=reports
        vals=[rep for bundle in reports for rep in bundle["reports"]]
        jobs=[job for report in vals for job in report["jobs"]]
        metrics[eng]=dict(
            sql_s=round(sum(x["sql_s"] for x in reports),4),
            teil_s=round(sum(x["sql_s"] for x in reports if x["phase"]=="teil"),4),
            profil_s=round(sum(x["sql_s"] for x in reports if x["phase"]=="profil"),4),
            mit_start_s=round(sum(x["wall_s"] for x in reports),4),
            container_cpu_s=round(sum(x["cpu_s"] for x in reports),3),
            peak_anon_B=max(j['anon_B'] for j in jobs),
            scratch_peak_B=max(j['scratch_B'] for j in jobs),
            shuffle_write_B=sum(rep['events']['shuffle_write_B'] for rep in vals) if eng=="spark" else None,
            spill_kumuliert_B=sum(rep['events']['disk_spill_B'] for rep in vals) if eng=="spark" else sum(j["duck_spill_B"] for j in jobs),
            spark_tasks=sum(rep['events']['tasks'] for rep in vals) if eng=="spark" else None,
            peak_duck_temp_B=max(j["duck_peak_tmp_B"] or 0 for j in jobs) if eng=="duck" else None,
            stand_B=sum(j.get("out_B",0) for j in jobs),
            version=sorted({rep['version'] for rep in vals}))
        for b,bundle in enumerate(reports):
            for i,rep in enumerate(bundle['reports']):
                for j in rep['jobs']:
                    flat.append([eng,bundle["phase"],b+1,i+1,j["key"],j["rows"],j["wall_s"],j["cpu_s"],j["anon_B"],j["scratch_B"],j["read_B"],j["write_B"]])
    with (out/"messungen.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f,delimiter=";")
        writer.writerow("system phase block prozess tag zeilen wall_s cpu_s anon_B scratch_B io_read_B io_write_B".split())
        for row in flat:writer.writerow([str(v).replace(".",",") if isinstance(v,float) else v for v in row])
    count=0
    totals=Counter()
    def iterrows():
        for i,piece in enumerate(chunks(opdays)):
            block=out/"Profile"/f"block-{i+1:04d}"/"duck"
            for day in piece:
                yield from profile(block,day)
    digest=hashlib.sha256(b"[")
    with (out/"profil.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f,delimiter=";")
        writer.writerow(KEYS+COUNTS)
        for row in iterrows():
            if count:digest.update(b",")
            digest.update(json.dumps(row,separators=(",",":"),ensure_ascii=True).encode())
            writer.writerow(row)
            totals.update(dict(zip(COUNTS,row[4:])))
            count+=1
    digest.update(b"]")
    for eng in ("duck","spark"):
        check(sum(m["rows"] for b in allblocks[eng] if b["phase"]=="profil" for rep in b["reports"] for m in rep["jobs"])==count,
              "Profilzeilen im Messprotokoll")
    sums={k:sum(r[k] for r in sources.values()) for k in ("updates","raw_B","parquet_B","messages","short","used")}
    check(sums['raw_B']==opt['scope']['roh_B'],"Abweichende Eingabegröße")
    sums.update(parquet_erzeugt_s=round(sum(r["wall_s"] for r in sources.values()),4),
        quellpruefung_und_download_s=round(sum(r['source']['fetch_s'] for r in sources.values()),4),
        davon_gecachete_tage=sum(r['cached'] for r in sources.values()),
        vorbereiten_in_dieser_runde_s=round(sum(r['tatsache_s'] for r in sources.values()),4))
    return dict(utc=now(),profil_gleich=True,profile_rows=count,sha256=digest.hexdigest(),zaehler=dict(totals),
                daten=sums,messung=metrics,versuch=opt,umgebung=read(out/"umgebung.json"),
                messgrenze="SQL ohne Start. Je Block längste Summe der SQL-Zeiten eines Prozesses, inklusive Lesen und Ausgabe. Bei verteiltem Spark beziehen sich cgroup-Werte nur auf das Gateway.")
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    ap=parser.add_subparsers(dest='aktion')
    ap.add_parser("plan")
    for sub in ("status","lauf"):
        p=ap.add_parser(sub)
        if sub=="lauf":
            p.add_argument("zeitraum",choices=WINDOWS)
            p.add_argument("--stunden",type=float,default=8,help="Ab dann keine neue Einheit starten. 0 = unbegrenzt")
            p.add_argument("--rollierend",action="store_true",help="Nur neue Tageskopien nach der Prüfung freigeben.")
            p.add_argument("--rate",choices=["2M","4M","6M","10M","20M","40M"],default="6M")
        p.add_argument("--modus",choices=BUDGETS,default="sparsam")
        p.add_argument("--runde",type=int,choices=range(1,100),metavar="1..99",default=1)
    args=parser.parse_args()
    if args.aktion in (None,"plan"):plan()
    elif args.aktion=="status":matrix(args.modus,args.runde)
    else:
        check(0<=args.stunden<=10000,"Stunden ungültig")
        try:
            with lock("aktiv"):measure(args)
        except (OSError,ValueError,RuntimeError) as exc:
            raise SystemExit(f"Lauf angehalten. {exc}") from exc

if __name__=="__main__":main()
