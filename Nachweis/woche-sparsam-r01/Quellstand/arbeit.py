"""Ein Docker-Job. Zeitnahme umfasst SQL, Parquet-I/O und Materialisierung je Auftrag."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import threading
import traceback
from quellen import check,save,read
from zeit import KEYS,COUNTS,FINAL,state_query

HOME=Path("/aus")
TEMP=Path("/scratch")
CG=Path("/sys/fs/cgroup")
clock=time.perf_counter

def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()

def cgroup():
    if not (CG/"cpu.stat").exists():return (0,0,0,0)
    info=dict(v.split() for v in (CG/"cpu.stat").read_text().splitlines())
    mem=dict(v.split() for v in (CG/"memory.stat").read_text().splitlines())
    io=[v.split("=") for row in (CG/"io.stat").read_text().splitlines() for v in row.split()[1:]]
    return (int(info['usage_usec']),int(mem['anon']),sum(int(v) for k,v in io if k=='rbytes'),
            sum(int(v) for k,v in io if k=='wbytes'))

class Trace:
    def __init__(self):
        self.stop=threading.Event()
        self.peak=0
        self.tmp=0
        self.thread=threading.Thread(target=self.sample,daemon=True)
        self.thread.start()
    def sample(self):
        while not self.stop.is_set():
            self.peak=max(self.peak,cgroup()[1])
            size=0
            for root,dirs,files in os.walk(TEMP):
                if 'events' in dirs:dirs.remove('events')
                for file in files:
                    try:size+=os.stat(os.path.join(root,file)).st_size
                    except OSError:pass
            self.tmp=max(self.tmp,size)
            self.stop.wait(2)
    def finish(self):
        self.stop.set()
        self.thread.join(4)
        return dict(anon_B=max(self.peak,cgroup()[1]),scratch_B=self.tmp)

def events(folder):
    totals={"tasks":0,"disk_spill_B":0,"shuffle_write_B":0,"shuffle_read_B":0,"executor_cpu_s":0.0}
    hosts=set()
    for path in folder.glob("*"):
        if not path.is_file() or path.name.startswith("."):continue
        with path.open(encoding="utf-8") as f:
            for line in f:
                if '"SparkListenerTaskEnd"' not in line:continue
                event=json.loads(line)
                m=event.get("Task Metrics",{})
                if not m:continue
                hosts.add(event.get("Task Info",{}).get("Host"))
                totals["tasks"]+=1
                totals["disk_spill_B"]+=m["Disk Bytes Spilled"]
                totals["shuffle_write_B"]+=m.get("Shuffle Write Metrics",{}).get("Shuffle Bytes Written",0)
                sr=m.get("Shuffle Read Metrics",{})
                totals["shuffle_read_B"]+=sr.get("Remote Bytes Read",0)+sr.get("Local Bytes Read",0)
                totals["executor_cpu_s"]+=m["Executor CPU Time"]/1e9
    totals["hosts"]=sorted(hosts)
    return totals

def spark_connect(spec):
    from pyspark.sql import SparkSession
    n=spec["cores"]
    remote=spec.get("cluster",False)
    bits=spec["heap"]
    opts=f"-XX:ActiveProcessorCount={2 if remote else n} -XX:+UseG1GC"
    os.environ["PYSPARK_SUBMIT_ARGS"]=f"--driver-memory {1350 if remote else bits}m pyspark-shell"
    base=SparkSession.builder.appName("HKA-KV8-"+spec["phase"]).master("spark://master:7077" if remote else f"local[{n}]")
    config={"spark.ui.enabled":"false","spark.ui.showConsoleProgress":"false","spark.sql.session.timeZone":"Europe/Amsterdam",
            "spark.driver.host":"master" if remote else "127.0.0.1",
            "spark.driver.bindAddress":"0.0.0.0" if remote else "127.0.0.1",
            "spark.sql.parquet.compression.codec":"zstd",
            "spark.sql.shuffle.partitions":str(96 if n==6 or remote else 32),
            "spark.sql.files.maxPartitionBytes":"32m","spark.sql.adaptive.enabled":"true",
            "spark.sql.adaptive.coalescePartitions.parallelismFirst":"false",
            "spark.sql.adaptive.advisoryPartitionSizeInBytes":"24m",
            "spark.sql.warehouse.dir":"/tmp/warehouse","spark.eventLog.enabled":"true",
            "spark.eventLog.dir":"file:///scratch/events","spark.eventLog.compress":"false",
            "spark.eventLog.rolling.enabled":"false","spark.sql.sources.partitionColumnTypeInference.enabled":"false",
            "spark.hadoop.mapreduce.fileoutputcommitter.algorithm.version":"2",
            "spark.driver.extraJavaOptions":opts}
    if remote:
        config.update({"spark.executor.memory":f"{bits}m","spark.executor.cores":"2","spark.cores.max":"6",
                       "spark.executor.extraJavaOptions":"-XX:ActiveProcessorCount=2 -XX:+UseG1GC",
                       "spark.scheduler.minRegisteredResourcesRatio":"1.0"})
    for k,v in config.items():base=base.config(k,v)
    db=base.getOrCreate()
    db.sparkContext.setLogLevel("WARN")
    if remote:
        until=clock()+105
        while db.sparkContext._jsc.sc().getExecutorMemoryStatus().size()!=4:
            if clock()>until:raise RuntimeError("Drei Spark-Executors fehlen")
            time.sleep(1)
    return db,config

def run(spec):
    which=spec["engine"]
    start=clock()
    is_duck=which=="duck"
    partial=spec["phase"]=="teil"
    n=spec["cores"]
    eventdir=TEMP/"events"
    eventdir.mkdir(exist_ok=True,parents=True)
    stats=[]
    if is_duck:
        import duckdb
        config={"threads":n,"preserve_insertion_order":False,
                "memory_limit":str(spec["heap"])+"MiB","temp_directory":str(TEMP/"spill"),
                "max_temp_directory_size":"24GiB"}
        db=duckdb.connect(config=config)
        db.execute("SET TimeZone='Europe/Amsterdam'")
        db.execute("PRAGMA disable_progress_bar")
        version=duckdb.__version__
    else:
        db,config=spark_connect(spec)
        version=db.version
    boot=round(clock()-start,6)
    print(which,version,spec["phase"],boot,"s Start",flush=True)
    totals={"version":version,"boot_s":boot,"settings":config,"jobs":stats,"engine":which,"phase":spec["phase"]}
    try:
        for i,job in enumerate(spec['jobs']):
            key=job["key"]
            files=["/eins/"+p for p in job['files']]
            check(files and all("'" not in f and ".." not in f for f in files),"Ungültige Eingabepfade")
            view="kv8" if partial else "staende"
            sql=state_query(which,job["dates"]) if partial else FINAL
            saved_sql=HOME/f"{key}.sql"
            saved_sql.write_text(sql+";\n",encoding="utf8")
            sub=HOME/(key+"-teile")
            print(key,"Start",len(files),"Dateien",flush=True)
            trace=Trace()
            c0=cgroup()
            start_query=clock()
            try:
                if is_duck:
                    inputs=",".join("'"+f+"'" for f in files)
                    db.execute(f"CREATE OR REPLACE TEMP VIEW {view} AS SELECT * FROM read_parquet([{inputs}],hive_partitioning=false)")
                    exec_sql=(f"COPY ({sql}) TO '{sub}' (FORMAT PARQUET, COMPRESSION ZSTD, PARTITION_BY (partday))" if partial else sql)
                    db.execute("SET enable_profiling='json'")
                    db.execute("SET profiling_output='"+str(HOME/(key+"-plan.json"))+"'")
                    cur=db.execute(exec_sql)
                    rows=cur.fetchall()
                    columns=[v[0] for v in cur.description]
                    db.execute("PRAGMA disable_profiling")
                else:
                    db.read.option("recursiveFileLookup","true").parquet(*files).createOrReplaceTempView(view)
                    cur=db.sql(sql)
                    if partial:
                        cur.coalesce(6 if spec.get("cluster") or n==6 else 3).write.partitionBy("partday").parquet(str(sub))
                    else:
                        columns=cur.columns
                        rows=cur.collect()
                elapsed=round(clock()-start_query,6)
            finally: peaks=trace.finish()
            c1=cgroup()
            m=dict(key=key,wall_s=elapsed,cpu_s=(c1[0]-c0[0])/1e6,read_B=c1[2]-c0[2],write_B=c1[3]-c0[3],**peaks)
            if is_duck:
                prof=read(HOME/(key+"-plan.json"))
                m["duck_peak_tmp_B"]=prof["system"]["peak_temp_dir_size"]
                m["duck_buffer_B"]=prof["system"]["peak_buffer_memory"]
                m["duck_spill_B"]=prof["system"]["total_bytes_spilled"]
            else:
                (HOME/f"{key}-plan.txt").write_text(cur._jdf.queryExecution().executedPlan().toString(),"utf8")
            if partial:
                import pyarrow.parquet as pq
                parts=sorted(sub.glob("partday=*/*.parquet"))
                check(parts,key+" keine Zwischenstände")
                m['rows']=sum(pq.ParquetFile(f).metadata.num_rows for f in parts)
                m['out_B']=sum(f.stat().st_size for f in parts)
                check(m['rows']>0,"Leere Ausgabe")
                import pyarrow.compute as pc
                m["used_updates"]=sum(pc.sum(b.column(0)).as_py() for p in parts
                    for b in pq.ParquetFile(p).iter_batches(batch_size=65536,columns=["meldungen"],use_threads=False))
                check(m["used_updates"]>=m["rows"], "Teilzählung ungültig")
            else:
                check(columns==KEYS+COUNTS,str(columns))
                normalized=sorted([*map(str,r[:4]),*map(int,r[4:])] for r in rows)
                check(normalized and all(len(r)==16 and r[4]>0 for r in normalized),"Kein Profil")
                m["rows"]=len(normalized)
                m["sha256"]=digest(normalized)
                save(HOME/(key+"-profil.json"),dict(columns=columns,sha256=m["sha256"],rows=normalized))
            stats.append(m)
            save(HOME/"fortschritt.json",totals)
            print(key,m,flush=True)
    finally:
        if is_duck:db.close()
        else:db.stop()
    if not is_duck:
        totals["events"]=events(eventdir)
        check(totals["events"]["tasks"]>0,"Keine Spark-Aufgaben im Protokoll")
    totals["process_s"]=round(clock()-start,6)
    save(HOME/"ok.json",totals)
    print("OK",totals["process_s"],"s",flush=True)

if __name__=="__main__":
    run(read(HOME/"job.json"))
