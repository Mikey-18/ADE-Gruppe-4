"""Use the same six actual consecutive slices and the same map-side reduction in every mode."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import uuid

SHARED=Path("/var/lib/ade/work/mehrfach-20261206-v1/shared/datensatzpruefung-ov")
LOCAL=Path("/var/lib/ade/work/datensatzwahl-kv8")

def slices(full=False):
    SHARED.mkdir(exist_ok=True)
    manifest=SHARED/("umfang-tag.json" if full else "umfang.json")
    if manifest.exists():return
    with (LOCAL/"kv8-2024-07-15.raw").open("rb") as f:
        length=os.fstat(f.fileno()).st_size;edges=[0]
        limit=(length-1)//(1024**3) if full else 6
        for i in range(1,limit+1):
            pos=i*1024**3;f.seek(pos);f.readline()
            while True:
                loc=f.tell();line=f.readline()
                if not line:raise ValueError("Incomplete source")
                if re.match(rb"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d[^,\r\n]{0,20},,",line):break
            edges.append(loc)
        if full:edges.append(length)
        sizes=[]
        for i,(start,end) in enumerate(zip(edges,edges[1:])):
            dest=SHARED/(f"morgen-{i}.raw" if i<6 else f"rest-{i:02}.raw");left=end-start;f.seek(start)
            if dest.is_file() and dest.stat().st_size==left:
                sizes.append(left);continue
            with dest.with_suffix(".writing").open("wb") as w:
                while left:
                    b=f.read(min(4*1024**2,left))
                    if not b:raise ValueError("Input truncated")
                    w.write(b);left-=len(b)
            dest.with_suffix(".writing").replace(dest);sizes.append(end-start)
    manifest.write_text(json.dumps(sizes))


def portion(item):
    import pyarrow as pa,pyarrow.csv as csv,pyarrow.parquet as pq
    file,outdir=item
    schema={"stop_key":pa.string(),"mode":pa.string(),"plan_min":pa.int32(),"plan_max":pa.int32(),
            **{t:pa.int64() for t in ("t15","t30","ta","tc")},**{v:pa.int8() for v in ("w15","w30","actual","cancelled")}}
    with tempfile.TemporaryDirectory(dir=str(LOCAL)) as tmp:
        txt=Path(tmp)/"a.psv"
        counter_file=Path(tmp)/"count"
        with counter_file.open("w") as w:
            proc=subprocess.Popen([str(LOCAL/"kv8-worker"),file,str(txt),"0","1"],stdout=w)
            _,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
            if proc.returncode:raise subprocess.CalledProcessError(proc.returncode,proc.args)
        count=list(map(int,counter_file.read_text().split()))
        path=Path(outdir)/(Path(file).stem+"-"+uuid.uuid4().hex+".parquet")
        batches=csv.open_csv(txt,parse_options=csv.ParseOptions(delimiter="|"),convert_options=csv.ConvertOptions(column_types=schema))
        writer=pq.ParquetWriter(path,batches.schema,compression="zstd")
        try:
            for b in batches:writer.write_batch(b)
        finally:writer.close()
    return str(path),socket.gethostname(),count,usage.ru_utime+usage.ru_stime


def measure(kind,tag,full=False):
    from kv8_lauf import query
    files=sorted(SHARED.glob("morgen-*.raw"))
    if full:files+=sorted(SHARED.glob("rest-*.raw"))
    expected=json.loads((SHARED/("umfang-tag.json" if full else "umfang.json")).read_text())
    assert [f.stat().st_size for f in files]==expected
    out=SHARED/("profile-"+tag);out.mkdir(exist_ok=False)
    items=[(str(p),str(out)) for p in files]
    if kind=="duckdb":
        import duckdb
        db=duckdb.connect(config={"threads":2,"memory_limit":"1750MB","temp_directory":str(LOCAL/"spill")})
        start=time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:partials=list(pool.map(portion,items))
        parse=time.perf_counter()-start
        db.execute(f"CREATE VIEW parts AS SELECT * FROM read_parquet('{out}/*.parquet')")
        rows=[list(r) for r in db.execute(query(True)).fetchall()]
    else:
        from pyspark.sql import SparkSession
        cores=2 if kind=="spark1" else 6
        db=(SparkSession.builder.master("spark://192.168.248.2:7077").appName("ADE-OV-Warnungen-"+tag)
            .config("spark.cores.max",str(cores)).config("spark.executor.cores","2").config("spark.executor.memory","1024m")
            .config("spark.sql.shuffle.partitions",str(cores*3)).config("spark.ui.enabled","false")
            .config("spark.driver.host","192.168.248.2").config("spark.driver.bindAddress","0.0.0.0")
            .getOrCreate())
        db.sparkContext.addPyFile(str(LOCAL/"kv8_cluster.py"))
        start=time.perf_counter()
        from kv8_cluster import portion as work
        partials=db.sparkContext.parallelize(items,len(items)).map(work).collect()
        parse=time.perf_counter()-start
        db.read.parquet(*[v[0] for v in partials]).createOrReplaceTempView("parts")
        rows=[list(r) for r in db.sql(query(True)).collect()]
    elapsed=time.perf_counter()-start
    db.close() if kind=="duckdb" else db.stop()
    result={"engine":kind,"seconds":elapsed,"map_s":parse,"score_s":elapsed-parse,
            "worker_hosts":sorted(set(v[1] for v in partials)),"bytes":sum(p.stat().st_size for p in files),
            "rows_read":sum(v[2][3] for v in partials),"operator_line_mode_groups":len(rows),
            "counters_sha256":hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest(),
            "scored_15min":sum(v[6] for v in rows),"native_cpu_s":sum(v[3] for v in partials),"full_day":full}
    (SHARED/(tag+".json")).write_text(json.dumps(result,indent=2))
    print(result,flush=True)

if __name__=="__main__":
    slices("full" in sys.argv) if sys.argv[1]=="stage" else measure(sys.argv[1],sys.argv[2],"full" in sys.argv)
