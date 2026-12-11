"""Verify and split each complete local XZ stream at a real message boundary."""
import hashlib
import json
import lzma
from pathlib import Path
import re
import shutil
import sys
import time

HEADER = re.compile(rb"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?[+-]\d\d:\d\d,,")
BLOCK = 4 * 1024**2
TARGET = 1024**3


def save(path, value):
    temp = path.with_suffix(".writing")
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(path)


def stage(base, rec):
    day = rec["day"]
    done = base/"input"/(day+".json")
    if done.exists():
        present=json.loads(done.read_text())
        if present["sha256_xz"]==rec["sha256_xz"] and all((base/"input"/x["name"]).stat().st_size==x["bytes"] for x in present["parts"]):
            return present
    src=base/"archive"/rec["filename"]
    with src.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=rec["sha256_xz"]:
            raise ValueError(f"{day}: übertragene Prüfsumme abweichend")
    if shutil.disk_usage(base).free < rec["raw_bytes"] + 3*1024**3:
        raise OSError(f"{day}: freier Platz reicht für den Archivtag und temporäre Dateien nicht")
    parts=[]
    total=hashlib.sha256()
    start=time.monotonic()
    with lzma.open(src,"rb") as archive:
        header=archive.readline()
        if not HEADER.match(header):
            raise ValueError(f"{day}: unerwarteter erster Meldungsumschlag")
        while header:
            target=base/"input"/f"{day}-{len(parts):03}.raw"
            temp=target.with_suffix(".writing")
            digest=hashlib.sha256()
            size=0
            with temp.open("wb") as w:
                def emit(data):
                    nonlocal size
                    w.write(data); digest.update(data); total.update(data);size+=len(data)
                emit(header)
                last=header[-1:]
                while size<TARGET:
                    block=archive.read(min(BLOCK,TARGET-size))
                    if not block:break
                    emit(block);last=block[-1:]
                if last!=b"\n":emit(archive.readline())
                header=archive.readline()
                while header and not HEADER.match(header):
                    emit(header)
                    header=archive.readline()
            temp.replace(target)
            parts.append({"name":target.name,"bytes":size,"sha256":digest.hexdigest()})
    if sum(p["bytes"] for p in parts)!=rec["raw_bytes"]:
        raise ValueError(f"{day}: Größe nach dem Entpacken abweichend")
    result={**rec,"sha256_raw":total.hexdigest(),"parts":parts,"stage_s":time.monotonic()-start}
    save(done,result)
    return result


if __name__=="__main__":
    root=Path(sys.argv[1])
    for sub in ("archive","input","runs"):(root/sub).mkdir(parents=True,exist_ok=True)
    records=json.loads((root/"eingaben.json").read_text())
    manifests=[]
    for record in records:
        row=stage(root,record);manifests.append(row)
        print(row["day"],len(row["parts"]),row["raw_bytes"],flush=True)
    save(root/"eingabeteile.json",manifests)
