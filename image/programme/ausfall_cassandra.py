"""Read the very same partitions before, during and after a controlled node stop.
No DDL, inserts, deletes or consistency fallback. LOCAL_ONE is a separate control.
"""
from datetime import date
import json
from pathlib import Path
import sys
import time
from abruf import DAYS,MIX_SIZE,requests
from messen import save
from profil import COUNTS,digest

LIB=Path("/opt/ade/cassandra/lib")
sys.path[:0]=[str(LIB/"cassandra-driver-internal-only-3.29.0.zip/cassandra-driver-3.29.0"),
              str(LIB/"pyasyncore-1.0.5-py3-none-any.zip")]
from cassandra import ConsistencyLevel
from cassandra.cluster import Cluster,ExecutionProfile,EXEC_PROFILE_DEFAULT
from cassandra.concurrent import execute_concurrent_with_args
from cassandra.policies import DCAwareRoundRobinPolicy,FallthroughRetryPolicy


def probe(folder,phase,stopped):
    rows=json.loads((folder/"profil.json").read_text())["rows"]
    ref=json.loads((folder/"abruf-cassandra.json").read_text())
    version=digest(rows)
    answers=requests(rows)
    placement={tuple(r["key"]):r["replicas"] for r in ref["routes"]}
    if version!=ref["profile_sha256"] or len(answers)!=MIX_SIZE or set(answers)!=set(placement):
        raise ValueError("Profil, Versuchsmenge oder Zuordnung weicht ab")
    if len(set(map(tuple,placement.values())))!=3 or not all(len(a)==2 for a in placement.values()):
        raise ValueError("Drei Replikatpaare mit je zwei Replikaten erforderlich")
    live=[n for n in ref["nodes"] if not(phase=="gestoppt" and n==stopped)]
    ep=ExecutionProfile(load_balancing_policy=DCAwareRoundRobinPolicy(local_dc="ade_dc"),
        consistency_level=ConsistencyLevel.LOCAL_QUORUM,retry_policy=FallthroughRetryPolicy(),request_timeout=15)
    report={"phase":phase,"stopped_target":stopped,"source_sha256":version,"observations":[]}
    with Cluster(live,protocol_version=4,execution_profiles={EXEC_PROFILE_DEFAULT:ep}) as cluster:
        db=cluster.connect()
        cluster.refresh_schema_metadata()
        rf=cluster.metadata.keyspaces["ade_kv8_v1"].replication_strategy.dc_replication_factors
        if int(rf["ade_dc"])!=2:
            raise ValueError("RF ist nicht mehr zwei")
        report["rf"]=int(rf["ade_dc"])
        fields=",".join("c_"+x for x in COUNTS)
        get=db.prepare(f"SELECT opday,{fields} FROM ade_kv8_v1.linienwarnungen "
                       "WHERE version=? AND owner=? AND line_id=? AND mode_name=? AND opday>=? AND opday<=?")
        for label in ("LOCAL_QUORUM","LOCAL_ONE"):
            for key,expected in answers.items():
                stmt=get.bind((version,*key,*(date.fromisoformat(x) for x in DAYS)))
                stmt.consistency_level=getattr(ConsistencyLevel,label)
                record={"line":list(key),"replicas":placement[key],"target_replica":stopped in placement[key],
                        "consistency":label}
                begin=time.perf_counter_ns()
                try:
                    values=[[str(r[0]),*r[1:]] for r in db.execute(stmt)]
                except Exception as exc:
                    record.update(status=type(exc).__name__,reason=str(exc)[:400],
                                  required=getattr(exc,"required_replicas",None),alive=getattr(exc,"alive_replicas",None))
                else:
                    if values!=expected:
                        raise ValueError(f"Falsche Antwort für {key}")
                    record.update(status="OK",rows=len(values))
                record["ms"]=(time.perf_counter_ns()-begin)/1e6
                report["observations"].append(record)
        if phase=="wiederhergestellt":
            lo,hi=min(x[0] for x in rows),max(x[0] for x in rows)
            partitions=sorted({tuple(x[1:4]) for x in rows})
            params=[(version,*p,date.fromisoformat(lo),date.fromisoformat(hi)) for p in partitions]
            get.consistency_level=ConsistencyLevel.LOCAL_QUORUM
            recovered=[]
            for key,(ok,rec) in zip(partitions,execute_concurrent_with_args(db,get,params,
                                                     concurrency=16,raise_on_first_error=True),strict=True):
                if not ok:
                    raise RuntimeError(str(rec))
                recovered.extend([[str(v[0]),*key,*v[1:]] for v in rec])
            if sorted(recovered)!=rows:
                raise ValueError("Wiederhergestelltes Profil weicht ab")
            report.update(restored_rows=len(recovered),restored_sha256=digest(sorted(recovered)))
    for obs in report["observations"]:
        expected_failure=(phase=="gestoppt" and obs["target_replica"] and obs["consistency"]=="LOCAL_QUORUM")
        obs["matches_expected"]=(obs["status"]=="Unavailable" if expected_failure else obs["status"]=="OK")
    report["verified"]=all(q["matches_expected"] for q in report["observations"])
    save(folder/f"ausfall-cassandra-{phase}.json",report)
    print(phase,len(report["observations"]),report["verified"],flush=True)


if __name__=="__main__":
    probe(Path(sys.argv[1]),sys.argv[2],sys.argv[3])
