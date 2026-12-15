"""Feste Datenfenster und fortsetzbare HTTPS-Downloads. Keine geplanten Starts."""
from __future__ import annotations
import argparse
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import os

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SETTINGS = REPO / ".ade.local.json"
CONFIG = json.loads(SETTINGS.read_bytes()) if SETTINGS.is_file() else {}
BASE = Path(os.environ.get("ADE_BASIS") or CONFIG.get("basis") or REPO / ".ade").expanduser().resolve()
if BASE.is_relative_to(REPO) and not BASE.is_relative_to(REPO / ".ade"):
    raise ValueError("Für Ergebnisse .ade oder einen Ordner außerhalb des Klons wählen.")
ROOT = BASE / "Skalierung"
ARCH = ROOT / "Archiv"
WINDOWS = {
    "woche": ("2024-07-14","2024-07-20"),
    "monat": ("2024-07-14","2024-08-12"),
    "jahr": ("2024-01-01","2024-12-31"),
    "sechs": ("2020-01-01","2025-12-31"),
}
GiB = 1 << 30

def sha_stream(fileobj):
    if hasattr(hashlib,"file_digest"):
        return hashlib.file_digest(fileobj,"sha256").hexdigest()
    digest=hashlib.sha256()
    for chunk in iter(lambda: fileobj.read(1<<20),b""):
        digest.update(chunk)
    return digest.hexdigest()

def sha(path):
    with open(path,"rb") as f:
        return sha_stream(f)

def read(path):
    return json.loads(Path(path).read_bytes())

def save(path,data):
    p=Path(path)
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_name(p.name+f".{os.getpid()}.new")
    t.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    t.replace(p)

def check(ok,why):
    if not ok:
        raise ValueError(why)

def url(day):
    d=date.fromisoformat(day)
    return f"https://trein.fwrite.org/dedup/{d:%Y-%m}/KV8passtimes_{d.isoformat()}.csv.xz"

def catalog():
    f=HERE/"inventar.json"
    check(sha(f)=="9e475c6e342d2db5e5e02e6e63a0cf83648a7cbbb2b0f575ac68866922b56a66","Archivverzeichnis geändert")
    inv=read(f)
    days=inv["days"]
    check(len(days)==len({r["day"] for r in days})==2142,"Archivbestand unvollständig")
    refs={row["day"]:row["sha256_xz"] for row in read(HERE/"referenz.json")}
    for row in days:
        check(url(row["day"])==row["url"] and row["xz_bytes"]>0 and row["raw_bytes"]>0,"Unerwartetes Archiv")
        row["reference"]=refs.get(row["day"])
    return inv

def window(key):
    a,b=WINDOWS[key]
    inv=catalog()
    days=sorted((r for r in inv['days'] if a<=r['day']<=b),key=lambda r:r["day"])
    absent=[d for d in inv['absent'] if a<=d<=b]
    damaged=[r['day'] for r in inv['damaged'] if a<=r['day']<=b]
    length=(date.fromisoformat(b)-date.fromisoformat(a)).days+1
    check(len(set([r['day'] for r in days]+absent+damaged))==len(days)+len(absent)+len(damaged)==length,"Unklare Kalenderabdeckung")
    return days,dict(von=a,bis=b,kalendertage=length,archivtage=len(days),fehlend=absent,defekt=damaged,
                     xz_B=sum(r['xz_bytes'] for r in days),roh_B=sum(r["raw_bytes"] for r in days))

def local(row):
    d=row["day"]
    candidates=[BASE/"Daten"/f"kv8-{d}.xz",ARCH/f"{d}.xz"]
    return next((p for p in candidates if p.is_file() and p.stat().st_size==row["xz_bytes"]),None)

def fetch(row,limit="6M"):
    """Read-only reuse of pre-existing sources. Generated .partial files are resumable."""
    ARCH.mkdir(parents=True,exist_ok=True)
    day=row["day"]
    check(row["url"]==url(day),"Download außerhalb des KV8-Archivs")
    target=ARCH/f"{day}.xz"
    tmp=ARCH/f"{day}.partial"
    meta=ARCH/f"{day}.json"
    p=local(row)
    start=time.monotonic()
    got=0
    if p is None:
        check(not target.exists(),f"{target} hat unerwartete Größe. Separat prüfen.")
        check(shutil.disk_usage(ROOT).free>row["xz_bytes"]+35*GiB,"SSD-Reserve nicht verfügbar")
        before=tmp.stat().st_size if tmp.exists() else 0
        check(before<=row['xz_bytes'],"Überlange Teildatei")
        if before<row['xz_bytes']:
            print(f"{day} | Download ab {before:,} von {row['xz_bytes']:,} Byte",flush=True)
            curl_bin="curl.exe" if os.name=="nt" else "curl"
            check(shutil.which(curl_bin) is not None,"curl fehlt. Bitte curl installieren (z. B. sudo apt install curl).")
            for i in range(4):
                if tmp.exists() and tmp.stat().st_size==row["xz_bytes"]:
                    break
                cmd=[curl_bin,"--disable","--fail","--show-error","--silent","--proto","=https",
                     "--connect-timeout","25","--speed-limit","1024","--speed-time","120",
                     "--limit-rate",limit,"--continue-at","-","--output",str(tmp),row["url"]]
                ret=subprocess.run(cmd)
                if ret.returncode==0:break
                if i<3:time.sleep(2**(i+2))
        check(tmp.is_file() and tmp.stat().st_size==row["xz_bytes"],"Download unvollständig: "+day)
        p=tmp
        got=row["xz_bytes"]-before
    digest=sha(p)
    with p.open('rb') as f:
        check(f.read(6)==b"\xfd7zXZ\x00",day+" keine XZ-Datei")
    if row["reference"]:
        check(digest==row["reference"],day+" weicht von der lokalen Referenz ab")
    if meta.is_file():
        check(read(meta)["sha256"]==digest,day+" SHA-256 hat sich geändert")
    if p==tmp:
        tmp.replace(target)
        p=target
    result=dict(day=day,url=row["url"],xz_bytes=row["xz_bytes"],raw_bytes=row["raw_bytes"],sha256=digest)
    if not meta.exists():
        save(meta,{**result,"bytes_first_download":got,"first_fetch_s":round(time.monotonic()-start,3)})
    return p,{**result,"download_B":got,"fetch_s":round(time.monotonic()-start,3)}

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--wochendownload",action="store_true")
    args=ap.parse_args()
    for k in WINDOWS:
        days,scope=window(k)
        print(k,scope["archivtage"],scope["xz_B"],scope["roh_B"])
    if args.wochendownload:
        for day in window("woche")[0]:
            p,s=fetch(day)
            print(p.name,s["sha256"],s["fetch_s"],flush=True)
