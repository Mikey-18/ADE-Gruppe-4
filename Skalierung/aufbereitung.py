"""Gemeinsame, zeitlich separat erfasste Projektion. Ein XZ-Strom, kein entpackter Tag auf Disk."""
from collections import Counter
import hashlib
from operator import itemgetter
from pathlib import Path
import re
import subprocess
import sys
import time
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq
from quellen import check, save, sha

FIELDS = ["DataOwnerCode","OperationDate","LinePlanningNumber","JourneyNumber",
          "FortifyOrderNumber","UserStopOrderNumber","UserStopCode",
          "TargetDepartureTime","ExpectedDepartureTime","RecordedDepartureTime",
          "TripStopStatus","TransportType","CancelledJourney","CancelledCall","PredictionInaccurate"]
NAMES = ["ArchiveDay","ArchiveReceipt",*FIELDS]
SCHEMA = pa.schema([(name,pa.string()) for name in NAMES])
HEAD = re.compile(rb"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d{1,6})?[+-]\d\d:\d\d),,")
BATCH = 131072
PART = BATCH*16

def project(source,day,raw_size,out):
    import datetime
    started=time.perf_counter()
    pa.set_cpu_count(1)
    pa.set_io_thread_count(1)
    counters=Counter()
    headers=Counter()
    missing=Counter()
    dates=set()
    files=[]
    rows=[]
    writer=None
    seen=None
    last=None
    pick=None
    prefix=None
    logical=hashlib.sha256()
    def flush():
        nonlocal writer,part_n,fn
        if not rows:return
        data=b"".join(rows)
        n=len(rows)
        rows.clear()
        logical.update(data)
        tbl=csv.read_csv(pa.BufferReader(data),
            read_options=csv.ReadOptions(column_names=NAMES,use_threads=False,block_size=1<<23),
            parse_options=csv.ParseOptions(delimiter="|",quote_char=False,escape_char=False),
            convert_options=csv.ConvertOptions(column_types=SCHEMA,strings_can_be_null=True,null_values=[r"\0"]))
        check(len(tbl)==n,"Zeilenverlust in der Projektion")
        for value in pc.unique(tbl.column("OperationDate")).to_pylist():
            if value and len(value)==10:
                check(datetime.date.fromisoformat(value).isoformat()==value,"Betriebstag nicht lesbar")
                dates.add(value)
        if writer is None:
            part_n=0
            fn=out/f"{day}-{len(files):03d}.parquet"
            writer=pq.ParquetWriter(fn,SCHEMA,compression="zstd",compression_level=3,use_dictionary=True)
        writer.write_table(tbl,row_group_size=BATCH)
        part_n+=n
        counters["rows"]+=n
        if part_n>=PART:closepart()
    def closepart():
        nonlocal writer
        if writer is None:return
        writer.close()
        writer=None
        obj=pq.ParquetFile(fn)
        check(obj.metadata.num_rows==part_n and obj.schema_arrow==SCHEMA,"Parquet-Prüfung")
        files.append(dict(name=fn.name,rows=part_n,size=fn.stat().st_size,sha256=sha(fn)))
        if len(files)%4==0:
            print(day,len(files),"Teile",counters["rows"],"Zeilen",round(100*total/raw_size,1),"%",flush=True)
    total=part_n=0
    fn=None
    with subprocess.Popen(["xz","-dc","-T1","--memlimit-decompress=512MiB",str(source)],
                          stdout=subprocess.PIPE,bufsize=2**20) as p:
        try:
            for row in p.stdout:
                total+=len(row)
                ch=row[0]
                if 48<=ch<=57:
                    mt=HEAD.match(row)
                    if mt:
                        seen=mt[1]
                        counters["messages"]+=1
                        prefix=day.encode()+b"|"+seen+b"|"
                        pick=None
                        continue
                    if row[4:5]==b"-" and b",," in row[:45]:
                        raise ValueError(f"{day} Unbekannter Empfangszeitstempel bei Byte {total}")
                if row.startswith(b"\\L"):
                    check(seen is not None, "Kopf ohne Archivzeit")
                    if last!=row:
                        names=row[2:].rstrip(b"\r\n").decode("utf8").split("|")
                        absent=[field for field in FIELDS if field not in names]
                        check(not (set(FIELDS[:11])&set(absent)),f"Fehlende Pflichtfelder {absent}")
                        idx=[names.index(f) if f in names else -1 for f in FIELDS]
                        high=max(idx)
                        selector=itemgetter(*idx)
                        last=row
                    headers[len(names)]+=1
                    missing.update(absent)
                    pick=selector
                    continue
                if ch in (10,13,34,92):continue
                check(pick is not None and seen is not None, f"{day}: unbekannte Zeile bei Byte {total}")
                cols=row.rstrip(b"\r\n").split(b"|",high+1)
                if len(cols)<=high:
                    counters["short"]+=1
                    cols.extend([br"\0"]*(high+1-len(cols)))
                if absent:cols.append(br"\0")
                rows.append(prefix+b"|".join(pick(cols))+b"\n")
                if len(rows)>=BATCH:flush()
            flush()
            closepart()
            check(p.wait()==0,"XZ-Prüfung fehlgeschlagen")
        finally:
            if p.poll() is None:p.terminate()
            if writer:writer.close()
    check(total==raw_size and counters['rows']>0 and dates, f"Eingabe unerwartet: {total} statt {raw_size}")
    report=dict(day=day,raw_B=total,parquet_B=sum(r['size'] for r in files),fields=NAMES,
        dates=sorted(dates),messages=counters['messages'],updates=counters["rows"],
        header_width=dict(headers),missing_optional_headers=dict(missing),short=counters['short'],
        canonical_sha256=logical.hexdigest(),parts=files,engine_s=round(time.perf_counter()-started,4))
    save(out/"eingabe.json",report)
    print(day,counters['rows'],"Zeilen",len(files),"Dateien",report['engine_s'],"s",flush=True)

if __name__=="__main__":
    project(Path("/archiv.xz"),sys.argv[1],int(sys.argv[2]),Path("/ziel"))
