"""Runs inside the measured Linux guests. Raw inputs are immutable for all variants."""
import concurrent.futures
import json
from pathlib import Path
import socket
import sys
import time

from kv8_cluster import portion
from profil import COUNTS, KEYS, digest, merged, normalize, scoring

LOCAL=Path("/var/lib/ade/work/kv8-mehrtag")

def save(path,data):
    p=path.with_suffix(".writing")
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    p.replace(path)

def duck():
    import duckdb
    spill=LOCAL/"spill";spill.mkdir(exist_ok=True)
    return duckdb.connect(config={"threads":2,"memory_limit":"1750MB","temp_directory":str(spill)})

def attach(db,out):
    date="regexp_extract(filename,'([0-9]{4}-[0-9]{2}-[0-9]{2})-[0-9]{3}-',1)"
    db.execute(f"CREATE OR REPLACE TEMP VIEW parts AS SELECT * EXCLUDE(filename),{date} AS src_min,{date} AS src_max FROM read_parquet('{out}/*.parquet',filename=true)")

def counts(partials):
    c=[sum(x[2][i] for x in partials) for i in range(6)]
    if c[2] or c[3]<=0:raise ValueError(f"Unlesbares Schema oder leere Eingabe: {c}")
    return {"envelopes":c[0],"headers":c[1],"unsupported_headers":c[2],"rows_read":c[3],"with_plan":c[4],
            "partial_stop_keys":c[5],"native_cpu_s":sum(x[3] for x in partials),
            "hosts":sorted(set(x[1] for x in partials))}

def spark(cores,events=None):
    from pyspark.sql import SparkSession
    builder=(SparkSession.builder.master("spark://192.168.248.2:7077").appName("ADE KV8 historisches Warnprofil")
           .config("spark.cores.max",str(cores)).config("spark.executor.cores","2").config("spark.executor.memory","1024m")
           .config("spark.sql.shuffle.partitions",str(max(24,cores*6))).config("spark.ui.enabled","false")
           .config("spark.driver.host","192.168.248.2").config("spark.driver.bindAddress","0.0.0.0"))
    if events:
        events.mkdir(parents=True,exist_ok=True)
        builder=(builder.config("spark.eventLog.enabled","true").config("spark.eventLog.dir",events.as_uri())
                 .config("spark.eventLog.compress","false").config("spark.eventLog.rolling.enabled","false"))
    return builder.getOrCreate()

def event_metrics(directory):
    sums={"tasks":0,"shuffle_read_B":0,"shuffle_write_B":0,"disk_spill_B":0,"memory_spill_B":0}
    attempts=[]
    for file in directory.rglob("*"):
        if not file.is_file() or file.name.startswith("."):continue
        with file.open() as f:
            for line in f:
                e=json.loads(line)
                if e.get("Event")!="SparkListenerTaskEnd":continue
                info=e.get("Task Info",{})
                reason=e.get("Task End Reason",{}).get("Reason","unknown")
                attempts.append({"stage":e["Stage ID"],"stage_attempt":e.get("Stage Attempt ID",0),
                    "partition":info.get("Index"),"attempt":info.get("Attempt"),"task":info.get("Task ID"),
                    "host":info.get("Host"),"executor":info.get("Executor ID"),"result":reason,
                    "start_ms":info.get("Launch Time"),"end_ms":info.get("Finish Time")})
                m=e.get("Task Metrics") or {};sums["tasks"]+=1
                r=m.get("Shuffle Read Metrics",{});sums["shuffle_read_B"]+=r.get("Remote Bytes Read",0)+r.get("Local Bytes Read",0)
                sums["shuffle_write_B"]+=m.get("Shuffle Write Metrics",{}).get("Shuffle Bytes Written",0)
                sums["disk_spill_B"]+=m.get("Disk Bytes Spilled",0);sums["memory_spill_B"]+=m.get("Memory Bytes Spilled",0)
    if not sums["tasks"]:raise ValueError("Keine Taskdaten im Spark-Ereignisprotokoll")
    sums["failed_attempts"]=sum(a["result"]!="Success" for a in attempts)
    return sums,attempts


def duck_metrics(profile):
    """Keep SQL peaks distinct from traffic and from the container's RAM usage."""
    data=profile.get("system",{})
    result={}
    for metric in ("peak_buffer_memory","peak_temp_dir_size","total_bytes_spilled"):
        value=data.get(metric,profile.get("system_"+metric,profile.get(metric)))
        # Older profilers may omit cumulative writes. Never fabricate a zero.
        if value is None and metric=="total_bytes_spilled":
            result[metric+"_B"]=None
            continue
        if not isinstance(value,int) or value<0:
            raise ValueError(f"DuckDB-Metrik fehlt oder ist ungültig: {metric}")
        result[metric+"_B"]=value
    result["profiled_sql_s"]=profile.get("query",{}).get("total_time",profile.get("latency"))
    result["io"]=profile.get("io",{})
    return result

def run(base,folder,kind,index=0):
    manifests=json.loads((base/"eingabeteile.json").read_text())
    parts=[p for day in manifests for p in day["parts"]]
    if kind=="duck3-map":
        parts=parts[index::3]
    elif kind=="duck3-finish":
        parts=[]
    paths=[base/"input"/p["name"] for p in parts]
    rawbytes=sum(p["bytes"] for p in parts)
    out=folder/("maps-"+str(index));out.mkdir(exist_ok=True)
    items=[(str(p),str(out)) for p in paths]
    metrics={};engine_extra={};parse=0.0;rows=None
    inspect_stops=base.name=="eingaben-warnfaelle" and kind!="duck3-map"
    stop_query="SELECT stop_key,w30,w15,actual FROM ("+merged("parts")+") AS all_stops"
    if kind.startswith("spark"):
        from pyspark.sql import functions as F
        events=LOCAL/("events-"+folder.name);db=spark(2 if kind=="spark1" else 6,events)
        try:
            db.sparkContext.addPyFile(str(LOCAL/"kv8_cluster.py"))
            start=time.perf_counter()
            partials=db.sparkContext.parallelize(items,len(items)).map(portion).collect()
            parse=time.perf_counter()-start;metrics=counts(partials)
            source=F.regexp_extract(F.input_file_name(),r"([0-9]{4}-[0-9]{2}-[0-9]{2})-[0-9]{3}-",1)
            table=db.read.parquet(*[v[0] for v in partials]).withColumn("src_min",source).withColumn("src_max",source)
            table.createOrReplaceTempView("parts")
            rows=normalize(db.sql(scoring("parts")).collect());elapsed=time.perf_counter()-start
            if inspect_stops:
                metrics["warnfaelle"]={r[0]:list(r[1:]) for r in db.sql(stop_query).collect()}
        finally:db.stop()
        engine_extra,attempts=event_metrics(events)
        save(folder/"tasks.json",attempts)
    else:
        db=duck()
        try:
            start=time.perf_counter()
            if kind!="duck3-finish":
                with concurrent.futures.ThreadPoolExecutor(2) as pool:partials=list(pool.map(portion,items))
                parse=time.perf_counter()-start;metrics=counts(partials)
                attach(db,out)
            else:
                db.execute(f"CREATE TEMP VIEW parts AS SELECT * FROM read_parquet('{folder}/worker-*.parquet')")
            profile=folder/(kind+"-"+str(index)+"-profiling.json")
            db.execute("SET enable_profiling='json'");db.execute(f"SET profiling_output='{profile}'")
            if kind=="duck3-map":
                db.execute(f"COPY ({merged('parts')}) TO '{folder}/worker-{index}.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")
            else:rows=normalize(db.execute(scoring("parts")).fetchall())
            elapsed=time.perf_counter()-start
            p=json.loads(profile.read_text())
            engine_extra=duck_metrics(p)
            if inspect_stops:
                db.execute("PRAGMA disable_profiling")
                metrics["warnfaelle"]={r[0]:list(r[1:]) for r in db.execute(stop_query).fetchall()}
        finally:db.close()
    result={"variant":kind,"host":socket.gethostname(),"input_raw_B":rawbytes,"input_parts":len(parts),"in_engine_s":elapsed,
            "map_s":parse,"score_s":elapsed-parse,**metrics,"telemetry":engine_extra}
    if rows is not None:
        if not rows or len(set(tuple(r[:4]) for r in rows))!=len(rows):raise ValueError("Unvollständiges Profil")
        result.update({"profile_rows":len(rows),"sha256":digest(rows)})
        save(folder/"profil.json",{"columns":KEYS+COUNTS,"rows":rows})
    save(folder/(kind+"-"+str(index)+".json"),result)
    print(json.dumps(result),flush=True)

if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]) if len(sys.argv)>4 else 0)
