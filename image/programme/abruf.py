"""Import one immutable, fully verified profile and time the same warm range lookup."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import math
from pathlib import Path
import statistics
import sys
import time

from messen import duck, save, spark
from profil import COUNTS, KEYS, digest

DAYS=("2024-07-14","2024-07-16")
N=32

def latency(call,expected):
    results={}
    def once(_):
        begin=time.perf_counter_ns();actual=call();ms=(time.perf_counter_ns()-begin)/1e6
        if actual!=expected:raise ValueError(f"Abruf ungleich: {actual} / {expected}")
        return ms
    for clients in (1,8):
        with ThreadPoolExecutor(clients) as pool:
            list(pool.map(once,range(clients)))
            start=time.perf_counter();samples=list(pool.map(once,range(N)));wall=time.perf_counter()-start
        values=sorted(samples)
        results[str(clients)]={"queries":N,"median_ms":statistics.median(samples),"p95_ms":values[math.ceil(.95*N)-1],"wall_s":wall,"samples_ms":samples}
    return results

def selection(rows):
    chosen=sorted((r for r in rows if r[0]=="2024-07-15" and r[3]=="Tram"),key=lambda r:(-r[4+COUNTS.index("n15")],r[1],r[2]))[0]
    key=chosen[1:4]
    expected=sorted([r[0]]+r[4:] for r in rows if r[1:4]==key and DAYS[0]<=r[0]<=DAYS[1])
    return key,expected

def cass(rows,version,key,expected):
    from datetime import date
    lib=Path("/opt/ade/cassandra/lib");sys.path[:0]=[str(lib/"cassandra-driver-internal-only-3.29.0.zip/cassandra-driver-3.29.0"),str(lib/"pyasyncore-1.0.5-py3-none-any.zip")]
    from cassandra import ConsistencyLevel
    from cassandra.cluster import Cluster,ExecutionProfile,EXEC_PROFILE_DEFAULT
    from cassandra.concurrent import execute_concurrent_with_args
    from cassandra.policies import DCAwareRoundRobinPolicy
    nodes=["192.168.248."+str(i) for i in (3,4,5)]
    ep=ExecutionProfile(load_balancing_policy=DCAwareRoundRobinPolicy(local_dc="ade_dc"),consistency_level=ConsistencyLevel.LOCAL_QUORUM,request_timeout=25)
    with Cluster(nodes,protocol_version=4,execution_profiles={EXEC_PROFILE_DEFAULT:ep}) as cluster:
        db=cluster.connect()
        found=sorted(str(h.address) for h in cluster.metadata.all_hosts() if h.is_up)
        if found!=nodes:raise ValueError("Topologie unvollständig")
        release=db.execute("SELECT release_version FROM system.local").one()[0]
        db.execute("CREATE KEYSPACE IF NOT EXISTS ade_kv8_v1 WITH replication = {'class':'NetworkTopologyStrategy','ade_dc':2}")
        cluster.refresh_schema_metadata()
        if str(cluster.metadata.keyspaces["ade_kv8_v1"].replication_strategy.dc_replication_factors.get("ade_dc"))!="2":raise ValueError("RF ungleich 2")
        table="ade_kv8_v1.linienwarnungen"
        # Prefix counting fields for portability across CQL versions.
        vals=["c_"+x for x in COUNTS]
        db.execute("CREATE TABLE IF NOT EXISTS "+table+" (version text, owner text, line_id text, mode_name text, opday date,"+",".join(k+" bigint" for k in vals)+",PRIMARY KEY ((version,owner,line_id,mode_name),opday))")
        fields=["version","owner","line_id","mode_name","opday"]+vals
        ins=db.prepare("INSERT INTO "+table+" ("+",".join(fields)+") VALUES ("+",".join("?" for _ in fields)+")")
        get=db.prepare("SELECT opday,"+",".join(vals)+" FROM "+table+" WHERE version=? AND owner=? AND line_id=? AND mode_name=? AND opday>=? AND opday<=?")
        t=time.perf_counter()
        args=[(version,r[1],r[2],r[3],date.fromisoformat(r[0]),*r[4:]) for r in rows]
        for ok,answer in execute_concurrent_with_args(db,ins,args,concurrency=24,raise_on_first_error=True):
            if not ok:raise RuntimeError(str(answer))
        ingest=time.perf_counter()-t
        # Reread all versioned partitions, including service days outside the archive-date range.
        partitions=sorted(set(tuple(r[1:4]) for r in rows));lo=min(r[0] for r in rows);hi=max(r[0] for r in rows)
        params=[(version,*p,date.fromisoformat(lo),date.fromisoformat(hi)) for p in partitions]
        checked=[]
        for p,(ok,rec) in zip(partitions,execute_concurrent_with_args(db,get,params,concurrency=16,raise_on_first_error=True)):
            if not ok:raise RuntimeError(str(rec))
            checked.extend([[str(r[0]),*p,*r[1:]] for r in rec])
        if sorted(checked)!=rows:raise ValueError("Cassandra-Gesamtprofil weicht ab")
        stmt=get.bind((version,*key,*(date.fromisoformat(x) for x in DAYS)))
        replicas=sorted(str(h.address) for h in cluster.metadata.get_replicas("ade_kv8_v1",stmt.routing_key))
        timings=latency(lambda:[[str(r[0]),*r[1:]] for r in db.execute(stmt)],expected)
    return {"engine":"cassandra","release":release,"nodes":found,"rf":2,"consistency":"LOCAL_QUORUM","replicas":replicas,
            "profile_setup_s":ingest,"partitions_verified":len(partitions),"rows_verified":len(checked),"latency":timings}

def main(source,engine,output):
    profile=json.loads(source.read_text());rows=profile["rows"]
    if profile["columns"]!=KEYS+COUNTS:raise ValueError("Profil-Schema")
    key,expected=selection(rows);version=digest(rows)
    if engine=="cassandra":info=cass(rows,version,key,expected)
    else:
        import pyarrow as pa,pyarrow.parquet as pq
        pfile=source.with_suffix(".parquet")
        if not pfile.is_file():
            tmp=pfile.with_suffix(".writing");pq.write_table(pa.table({c:[r[i] for r in rows] for i,c in enumerate(KEYS+COUNTS)}),tmp,compression="zstd");tmp.replace(pfile)
        expr="SELECT opday,"+",".join(COUNTS)+" FROM profil WHERE owner=? AND line=? AND mode=? AND opday>=? AND opday<=? ORDER BY opday"
        sqlbind=[*key,*DAYS]
        if engine=="duckdb":
            db=duck();t=time.perf_counter()
            db.execute(f"CREATE TABLE profil AS SELECT * FROM read_parquet('{pfile}')")
            db.execute("CREATE INDEX abrufschluessel ON profil(owner,line,mode,opday)")
            ingest=time.perf_counter()-t;got=sorted([list(r) for r in db.execute("SELECT * FROM profil").fetchall()])
            def lookup():
                cur=db.cursor()
                try:return [list(r) for r in cur.execute(expr,sqlbind).fetchall()]
                finally:cur.close()
            release=db.execute("SELECT version()").fetchone()[0]
        else:
            db=spark(6);t=time.perf_counter();df=db.read.parquet(str(pfile)).cache();df.createOrReplaceTempView("profil");df.count()
            ingest=time.perf_counter()-t;partitions=df.rdd.getNumPartitions();got=sorted(list(r) for r in df.collect());release=db.version
            def lookup():return [list(r) for r in db.sql(expr,args=sqlbind).collect()]
        try:
            if got!=rows:raise ValueError("SQL-Gesamtprofil weicht ab")
            timings=latency(lookup,expected)
        finally:
            db.close() if engine=="duckdb" else db.stop()
        info={"engine":engine,"release":release,"profile_setup_s":ingest,"rows_verified":len(got),"latency":timings}
        if engine=="spark":info["cached_partitions"]=partitions
    save(output,{**info,"range":DAYS,"key":key,"lookup_rows":expected,"profile_sha256":version})
    print(engine,len(rows),key,{k:(round(v["median_ms"],2),round(v["p95_ms"],2)) for k,v in info["latency"].items()},flush=True)

if __name__=="__main__":main(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
