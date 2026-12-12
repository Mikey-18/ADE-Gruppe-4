"""Build the positive control set from selected real KV8 observations."""
import argparse
import csv
from datetime import datetime
import hashlib
from io import StringIO
import itertools
import json
import lzma
from pathlib import Path
from vorbereiten import ROOT, ARCHIVES, load, save, sha

TESTS = ROOT/"tests"
SAMPLE = TESTS/"warnmeldungen.raw"


def criteria():
    source=load(TESTS/"warnfaelle.json")
    cases=source["cases"]
    if {tuple(x["warn30_warn15_late"]) for x in cases} != set(itertools.product([0,1],repeat=3)) or len(cases)!=8:
        raise ValueError("Alle acht Kombinationen werden benötigt")
    return source


def extract():
    source=criteria()
    archive=ARCHIVES/"kv8-2024-07-15.xz"
    if sha(archive)!=source["sha256_xz"]:
        raise ValueError("Originalarchiv weicht ab")
    wanted={(datetime.fromisoformat(time),c["key"]):(status,clock)
            for c in source["cases"] for time,status,clock in c["fields_30_15_actual"]}
    times={t for t,k in wanted}
    csv.field_size_limit(128*1024**2)
    found={}
    with lzma.open(archive,"rt",encoding="utf-8-sig",newline="") as stream:
        for record in csv.reader(stream,strict=True):
            receipt=datetime.fromisoformat(record[0])
            if receipt>max(times):
                break
            if receipt not in times:
                continue
            prefix=[]
            for row in record[2].splitlines():
                if row.startswith("\\"):
                    prefix.append(row)
                    if row.startswith("\\L"):
                        columns=row[2:].split("|")
                    continue
                fields=row.split("|")
                key=(receipt,"|".join(fields[:7]))
                if key not in wanted:
                    continue
                status,clock=wanted[key]
                col="RecordedDepartureTime" if status=="PASSED" else "ExpectedDepartureTime"
                if fields[columns.index("TripStopStatus")]!=status or fields[columns.index(col)]!=clock:
                    raise ValueError(f"Widersprüchliche Beobachtung: {key}")
                capture=record[:2]+["\n".join(prefix+[row,""])]+record[3:]
                if key in found and found[key]!=capture:
                    raise ValueError(f"Unterschiedliche Dubletten: {key}")
                found[key]=capture
    if set(found)!=set(wanted):
        raise ValueError(f"Fehlende Beobachtungen: {set(wanted)-set(found)}")
    output=StringIO(newline="")
    writer=csv.writer(output,lineterminator="\n")
    for key in sorted(found):
        writer.writerow(found[key])
    SAMPLE.write_bytes(output.getvalue().encode("utf-8"))
    print(len(found),"Originalbeobachtungen",sha(SAMPLE))


def expected():
    counts={}
    for c in criteria()["cases"]:
        owner,day,line,*_=c["key"].split("|")
        group=(day,owner,line,c["mode"])
        total=counts.setdefault(group,[0]*12)
        total[0]+=1
        for h,pos in (("15",4),("30",8)):
            total[pos]+=1
            label=c["expected"+h]
            if label!="TN":
                total[pos+{"TP":1,"FP":2,"FN":3}[label]]+=1
    return sorted([*group,*values] for group,values in counts.items())


def make_parts():
    records=criteria()
    if sha(SAMPLE)!="c94b95380ba5ac66194e9ff78009f1b1f001fa4575b88a5dbd981966a9cb15e4":
        raise ValueError("Die 22 Beobachtungen stimmen nicht mit der Kontrollauswahl überein")
    target=ROOT/"Setup"/"warnfaelle"
    folder=target/"input"
    folder.mkdir(exist_ok=True,parents=True)
    parts=[]
    with SAMPLE.open("r",encoding="utf-8",newline="") as stream:
        for i,row in enumerate(csv.reader(stream,strict=True)):
            part=folder/f"2024-07-15-{i:03}.raw"
            with part.open("w",encoding="utf-8",newline="") as output:
                csv.writer(output,lineterminator="\n").writerow(row)
            parts.append({"name":part.name,"bytes":part.stat().st_size,"sha256":sha(part)})
    save(target/"eingabeteile.json",[{"day":"2024-07-15","parts":parts,"source":records["source"],
            "sha256_xz":records["sha256_xz"],"sample_sha256":sha(SAMPLE),"complete_stream":False,
            "raw_bytes":sum(x["bytes"] for x in parts)}])
    return target


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extrahieren",action="store_true")
    if parser.parse_args().extrahieren:
        extract()
    folder=make_parts()
    rows=expected()
    print(len(rows),hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest())
    print(folder)
