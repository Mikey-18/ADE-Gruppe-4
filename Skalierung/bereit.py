"""Windows-Controller für genau den angeforderten Tag. Wiederverwendung erst nach SHA-Prüfung."""
from pathlib import Path
import argparse
import time
import os
import uuid
from quellen import ROOT,HERE,sha,save,read,fetch,window,ARCH,check
from basis import base,IMG,INPUT,LOG,bind,guard,logged,environment,lock

def verified(day,folder,verify=True):
    p=folder/"ok.json"
    if not p.exists():return None
    data=read(p)
    check(data["day"]==day and data["parser"]==sha(HERE/"aufbereitung.py"), "Anderer Parser in "+str(folder))
    check(sum(f['rows'] for f in data['parts'])==data['updates'] and len(data["fields"])==17,"Spalten- oder Zeilenzahl")
    check(sorted(f.name for f in folder.glob("*.parquet"))==sorted(v["name"] for v in data["parts"]),"Dateiliste "+day)
    for it in data['parts']:
        file=folder/it["name"]
        check(file.stat().st_size==it["size"] and (not verify or sha(file)==it["sha256"]),str(file)+" ungültig")
    return data

def prepare(row,speed="6M"):
    day=row["day"]
    folder=INPUT/day
    known=verified(day,folder)
    if known is not None:
        check(known["raw_B"]==row["raw_bytes"] and known["source"]["url"]==row["url"],"Abweichende Datenquelle")
        print(day, "Parquet geprüft", known["updates"], flush=True)
        return known,True
    guard()
    file,info=fetch(row,speed)
    check(not folder.exists(),f"{folder} ist nicht vollständig. Bitte prüfen.")
    tmp=INPUT/(day+f".tmp-{time.time_ns()}")
    tmp.mkdir(parents=True)
    parser=sha(HERE/"aufbereitung.py")
    log=LOG/f"Parquet-{day}-{time.time_ns()}.log"
    cmd=base(f"ade-projektion-{uuid.uuid4().hex[:10]}",2,3)+bind(file,"/archiv.xz")+bind(tmp,"/ziel",False)
    cmd+=["--entrypoint","python3",IMG,"-u","/code/aufbereitung.py",day,str(row["raw_bytes"])]
    print(day,"XZ -> Parquet gestartet",log.name,flush=True)
    wall=logged(cmd,log)
    data=read(tmp/"eingabe.json")
    check(sha(HERE/"aufbereitung.py")==parser,"Parser während des Laufs verändert")
    save(tmp/"ok.json",{**data,"parser":parser,"wall_s":wall,"source":info})
    valid=verified(day,tmp)
    tmp.rename(folder)
    print(day, valid['updates'], "Meldungen", valid['parquet_B'], "Byte", wall,"s",flush=True)
    return valid,False

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--woche",action="store_true",required=True)
    ap.add_argument("--bis",default="2024-07-20")
    args=ap.parse_args()
    with lock("aktiv"):
        print(environment(),flush=True)
        for row in window("woche")[0]:
            if row["day"]<=args.bis:prepare(row)
