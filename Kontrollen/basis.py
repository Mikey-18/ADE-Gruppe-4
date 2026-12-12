"""Zusätzliche Checks außerhalb der regulären Messreihe. Aufruf mit deren Kennung."""
from pathlib import Path
import argparse
from datetime import datetime,timezone
import json
import re
import sys
import time
from budget import HERE,ROOT,load,save,sha,v,require


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lauf")
    tag=parser.parse_args().lauf
    require(re.fullmatch(r"[0-9]{8}t[0-9]{12}z-drei-tage",tag),"Laufkennung")
    parent=ROOT/"Ergebnisse"/tag
    original=load(parent/"vergleich.json")
    target=parent/"kontrollen"
    image=load(parent/"umgebung.json")["image_id"]
    require(original["lauf"]==tag and original["abruf_identisch"],"Hauptlauf")
    require(all(sha(ROOT/f)==h for f,h in load(parent/"plan.json")["source_hashes"].items()),"Programmstand")
    with v.lock():
        v.status()
        require(v.docker("image","inspect","ade-kv8:ubuntu24-wsl2-v1","--format","{{.Id}}")==image,"Image fehlt")
        require(not v.running_services(),"Der Versuch ist noch aktiv")
        target.mkdir(exist_ok=True)
        for f in ("startzeiten.json","zeitgrenzen.json","gemeinsame-halte.json"):
            if (target/f).is_file() and (target/"nachweis.json").is_file():
                raise RuntimeError("Die abgeschlossene Kontrolle bleibt erhalten.")
        try:
            v.activate("bereit",[])
            worker_id=v.compose("ps","-q","gateway")
            require(v.docker("inspect","--format","{{.Image}}",worker_id)==image,"Aktiver Container")
            scripts=[HERE/name for name in ("basis.py","vergleichbare_halte.py","zeitgrenzen.py")]
            test=v.node("gateway","python3","-c",scripts[2].read_text(encoding="utf-8"),timeout=90)
            clock=json.loads(test)
            require(clock["decoder_sha256"]==sha(ROOT/"image/programme/kv8-worker"),"Decoder")
            save(target/"zeitgrenzen.json",clock)
            print("Zeitgrenzen",len(clock["checks"]),"eindeutige Fälle und eine mehrdeutige Uhrzeit",flush=True)
            folder=next(d["ordner_im_container"] for d in original["aufbau"] if d["variant"]=="duck1")
            require(folder.startswith("/versuch/eingaben-drei-tage/runs/"+tag+"/"),"Parquet-Auswahl")
            log=v.node("gateway","python3","-c",scripts[1].read_text(encoding="utf-8"),folder,
                       log=target/"gemeinsame-halte.log",timeout=420)
            out=json.loads(log.splitlines()[-1])
            reference=load(HERE/"Referenz/pruefung-drei-tage.json")
            for day,name in ((None,"both_horizons"),("2024-07-15","both_july15")):
                selection=[x for x in out["rows"] if day is None or x[0]==day]
                for h,pos in (("30",2),("15",3)):
                    expect=reference["groups"][name][h]
                    totals={"n":sum(r[5] for r in selection)}
                    for key,a,b in (("tp",1,1),("fp",1,0),("fn",0,1)):
                        totals[key]=sum(x[5] for x in selection if x[pos]==a and x[4]==b)
                    require(expect==totals,"Vergleichbare Halte stimmen nicht überein")
                print(name,totals["n"],flush=True)
            save(target/"gemeinsame-halte.json",out)
            v.release_input_cache(original["eingabe_im_container"],folder)
            v.compose("stop",timeout=240)
            # Service startup, including Compose and validation, no request and no SQL session.
            starts=[]
            for key,engine,roles in [("duck1","duckdb",["worker3"]),("spark1","spark",["worker3"]),
                                     ("duck3","duckdb",v.WORKERS),("spark3","spark",v.WORKERS)]:
                require(not v.running_services(),"Dienste wurden nicht gestoppt")
                start=time.perf_counter()
                topology=v.activate(engine,roles)
                t=time.perf_counter()-start
                starts.append({"variant":key,"seconds":t,"topology":topology})
                print(key,"Dienste bereit",round(t,1),"s",flush=True)
                v.compose("stop",timeout=240)
            save(target/"startzeiten.json",starts)
            save(target/"nachweis.json",{"image":image,"trial":tag,"tested_utc":datetime.now(timezone.utc).isoformat(),
                 "programs":{s.relative_to(ROOT).as_posix():sha(s) for s in scripts},
                 "outputs":{f.name:sha(f) for f in target.glob("*.json") if f.name!="nachweis.json"}})
        finally:
            v.compose("stop",timeout=240)

if __name__=="__main__":
    main()
