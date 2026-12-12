"""Nur lesende Momentaufnahme, ohne Docker- oder Datenstart."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import shutil
import sys
import time
from quellen import ROOT,read,GiB
from basis import disk_free

def value(p):
    try:return read(p)
    except (OSError,ValueError):return {}
def show():
    print("\nADE | KV8 |",datetime.now().astimezone().isoformat(timespec="seconds"))
    free=disk_free(ROOT)/GiB
    print(f"Frei: {free:.1f} GiB | vollständige Tage im Parquet-Ordner:",len(list((ROOT/"Parquet").glob("*/ok.json"))))
    runs=sorted((ROOT/"Ergebnisse").glob("*/plan.json"),key=lambda p:p.stat().st_mtime,reverse=True)
    if not runs:print("Noch kein Lauf.")
    for p in runs:
        folder=p.parent
        s=value(folder/"status.json")
        data=value(folder/"ergebnis.json")
        if data:
            print(folder.name,"|",data["profile_rows"],"Profilzeilen | SQL",
                  " / ".join(f"{e}: {data['messung'][e]['sql_s']:.2f} s" for e in ("duck","spark")))
        else:
            print(folder.name,"|",s)
            phase=s.get("phase")
            if phase=="Eingabe":
                day=s["tag"]
                down=ROOT/"Archiv"/(day+".partial")
                if down.is_file():
                    with down.open("rb") as f:print("Download:",round(f.seek(0,2)/1e6,1),"MB")
                logs=sorted((ROOT/"Protokoll").glob("Parquet-"+day+"-*.log"))
                if logs:
                    r=logs[-1].read_text("utf8",errors="replace").splitlines()
                    if r:print("  ",r[-1])
            if phase=="SQL":
                box=folder/("Teilstaende" if s["aufgabe"]=="teil" else "Profile")/s["block"]/s["system"]
                for log in box.glob("*/prozess.log"):
                    with log.open("rb") as f:
                        f.seek(max(0,log.stat().st_size-2500))
                        text=f.read().decode("utf8","replace").splitlines()
                    if text:print("  ",log.parent.name,text[-1][:120])

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--live",action="store_true")
    args=ap.parse_args()
    if args.live:print("Anzeige endet mit Strg+C. Das beendet nur diese Anzeige.")
    try:
        while True:
            show()
            if not args.live:break
            time.sleep(20)
    except KeyboardInterrupt:pass
