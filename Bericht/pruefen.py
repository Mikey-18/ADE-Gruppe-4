"""Prüft die archivierten Docker-Ergebnisse mit Python 3.11+, ohne Docker zu starten."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
from math import ceil, isclose
from pathlib import Path
from statistics import median,quantiles
import random
import re

BASE=Path(__file__).resolve().parents[1]
OUT=BASE/"Bericht"
VARS=("duck1","duck3","spark1","spark3")
REF="9e8224df6ae145ddec165867d0c3e42c44545cffbdd0e08a3202215567209db3"
DAY="2024-07-15"


def check(ok,reason):
    if not ok: raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()


def write(path,data):
    temp=path.with_suffix(".writing")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    temp.replace(path)


def qc_profile(folder,report,reference,variant,expected_updates,expected_hash,large=False):
    row=next(x for x in report["aufbau"] if x["variant"]==variant)
    source=read(folder/(variant+"-profil.json"))
    values=source["rows"]
    check(reference==source and len({tuple(v[:4]) for v in values})==len(values),"Profilversion oder Primärschlüssel")
    check(all(len(v)==16 for v in values) and len(values)==row["profile_rows"],"Spalten und Länge")
    check(row["sha256"]==expected_hash==digest(values),variant+" Profilhash")
    check(row["rows_read"]==expected_updates and row["input_raw_B"]==report["rohbytes"],"Rohmenge")
    check(row["unsupported_headers"]==0 and row["wall_s"]>0,"Schema oder Dauer")
    roles=row["topologie"]["aktive_container"]
    check(len(roles)==int(variant[-1])+1 and len({x["kernel_boot_id"] for x in roles})==1,"Topologie")
    for r in roles:
        scale=3 if large and r["dienst"]=="worker3" else 1
        check(r["cpu"]==2*scale and r["ram_bytes"]==3*scale*1024**3,"Ressourcenlimit")
    check(sorted(r["dienst"] for r in roles)==(["gateway","worker3"] if variant.endswith("1") else
          ["gateway","worker1","worker2","worker3"]),"Aktive Rollen")
    check(set(row["hosts"])=={"ade-"+r["dienst"] for r in roles if r["dienst"].startswith("worker")},"Worker")
    res=read(folder/(variant+"-ressourcen.json"))
    stats=row["resources"]
    check(res["summary"]==stats and stats["oom_kill"]==0,"Ressourcennachweis")
    check(set(res["containers"])=={r["dienst"] for r in roles},"Rollen im Ressourcenprotokoll")
    check(isclose(stats["cpu_s"],sum(r["delta"]["cpu_us"] for r in res["containers"].values())/1e6),"CPU")
    out={"variant":variant,"wall_s":row["wall_s"],"cpu_s":stats["cpu_s"],
         "anon_peak_B":stats["peak_anon_sampled_B"],"host_free_min_B":stats["host_available_min_B"],
         "io_read_B":stats["io_read_B"],"io_write_B":stats["io_write_B"],"oom_kill":stats["oom_kill"],
         "native_cpu_s":row["native_cpu_s"],"map_s":row.get("map_s"),"score_s":row.get("score_s"),
         "parallel_phase_s":row.get("parallel_phase_s"),"finish_sql_s":row.get("finish_sql_s"),
         "started_utc":row["started_utc"],"ended_utc":row["ended_utc"]}
    check(min(x[1] for x in res["host"])==out["host_free_min_B"],"Windows-RAM")
    out["host_low_samples"]=sum(x[1]<512*2**20 for x in res["host"])
    out["host_samples"]=len(res["host"])
    check(all(stats[name]==sum(r["delta"][k] for r in res["containers"].values())
              for name,k in (("io_read_B","read_B"),("io_write_B","write_B"),("oom_kill","oom_kill"))),"IO und OOM")
    if variant.startswith("duck"):
        ops=[*row.get("maps",[]),row]
        names=["duck1-0"] if variant=="duck1" else ["duck3-map-"+str(i) for i in range(3)]+["duck3-finish-0"]
        for op,name in zip(ops,names,strict=True):
            raw=read(folder/(name+"-profiling.json"))["system"]
            for field in ("peak_buffer_memory","peak_temp_dir_size","total_bytes_spilled"):
                check(op["telemetry"][field+"_B"]==raw[field]>=0,field)
        out["duck_max_buffer_single_B"]=max(r["telemetry"]["peak_buffer_memory_B"] for r in ops)
        out["duck_max_temp_single_B"]=max(r["telemetry"]["peak_temp_dir_size_B"] for r in ops)
        out["duck_spill_sum_B"]=sum(r["telemetry"]["total_bytes_spilled_B"] for r in ops)
        if variant=="duck3":
            check(sum(r["input_raw_B"] for r in row["maps"])==row["input_raw_B"],"Worker-Bytes")
            check(sum(r["rows_read"] for r in row["maps"])==row["rows_read"],"Worker-Zeilen")
            out["bytes_per_worker"]=[m["input_raw_B"] for m in row["maps"]]
    else:
        events=read(folder/(variant+"-tasks.json"))
        telemetry=row["telemetry"]
        check(telemetry["tasks"]==len(events)>0,"Taskzahl")
        check(telemetry["failed_attempts"]==sum(e["result"]!="Success" for e in events),"Taskfehler")
        out.update({k:telemetry[k] for k in ("tasks","failed_attempts","shuffle_read_B","shuffle_write_B","disk_spill_B")})
    return out


def check_run(folder,kind,total,rows,expected_hash):
    payload=read(folder/"vergleich.json")
    check(payload["umfang"]==kind and payload["backend"]=="wsl2" and payload["profil_identisch"],"Lauftyp")
    baseline=read(folder/"duck1-profil.json")
    check(len(baseline["rows"])==rows,"Ergebnislänge")
    check(len(payload["aufbau"])==len(VARS),"Aufbaurunden")
    runs={v:qc_profile(folder,payload,baseline,v,total,expected_hash) for v in VARS}
    return payload,baseline,runs


def timings(samples,num):
    result={}
    for clients in ("1","8"):
        m=samples[clients]
        times=sorted(m["samples_ms"])
        check(len(times)==num==m["queries"] and all(t>=0 for t in times),"Latenzstichprobe")
        p95=times[ceil(.95*num)-1]
        check(isclose(p95,m["p95_ms"]) and isclose(median(times),m["median_ms"]),"Median oder P95")
        result[clients]={"queries":num,"median_ms":median(times),"p95_ms":p95,"queries_per_s":num/m["wall_s"]}
    return result


def lookup(folder,report,baseline,full):
    out={}
    expected=None
    check(report["abruf_abgeschlossen"] and report["abruf_identisch"],"Abruf fehlt")
    def select(key):
        return sorted([[r[0],*r[4:]] for r in baseline["rows"] if r[1:4]==list(key) and "2024-07-14"<=r[0]<="2024-07-16"])
    for system in ("duckdb","spark","cassandra"):
        info=read(folder/f"abruf-{system}.json")
        check(info["profile_sha256"]==digest(baseline["rows"]) and info["rows_verified"]==len(baseline["rows"]),"Profil ungleich")
        check(info["lookup_rows"]==select(info["key"]),system+" Einzellinie")
        entry={"release":info["release"],"key":info["key"],"profile_setup_s":info["profile_setup_s"],
               "rows_verified":info["rows_verified"],"hot":timings(info["latency"],32)}
        mixed=info.get("mix")
        common=[info["key"],info["range"],info["lookup_rows"]]
        if full:
            keys=mixed["keys"]
            check(len(keys)==len(set(map(tuple,keys)))==48,"Schlüssel nicht verschieden")
            responses=[select(k) for k in keys]
            check(all(len(r)==3 for r in responses),"Dreitageantwort fehlt")
            check(digest(responses)==mixed["expected_sha256"],"Ergebnis-Mix")
            order=list(range(48))*2
            random.Random(20261212).shuffle(order)
            check(order==mixed["sequence"],"Ausführungsreihenfolge")
            common.extend([keys,order,mixed["expected_sha256"]])
            entry["mix"]=timings(mixed["latency"],96)
            entry["modes"]=dict(Counter(k[2] for k in keys))
        if expected is None: expected=common
        check(common==expected,"Unterschiedliche Abfragen")
        if system=="spark":entry["cached_partitions"]=info["cached_partitions"]
        if system=="cassandra":
            entry.update({k:info[k] for k in ("rf","consistency","partitions_verified")})
            check(len(set(tuple(r[1:4]) for r in baseline["rows"]))==entry["partitions_verified"],"Partitionen")
            entry["pairs"]={" + ".join(str(int(ip.split(".")[-1])-2) for ip in k):v
                              for k,v in sorted(Counter(tuple(x["replicas"]) for x in info["routes"]).items())}
            check(info["rf"]==2 and info["consistency"]=="LOCAL_QUORUM","Konsistenz oder RF")
        out[system]=entry
    return out

def fault(folder,reference,report):
    cass=read(folder/"ausfall-cassandra.json")
    original=read(folder/"abruf-cassandra.json")
    routes={tuple(row["key"]):row["replicas"] for row in original["routes"]}
    check(len(routes)==48 and len(set(tuple(nodes) for nodes in routes.values()))==3,"Replikatpaare")
    summary={}
    for phase in ("vorher","gestoppt","wiederhergestellt"):
        items=read(folder/f"ausfall-cassandra-{phase}.json")
        states=cass[phase]["states"]
        check(items["verified"] and items["source_sha256"]==REF,"Cassandra-Prüfung")
        check(states=={"192.168.248.3":"UN","192.168.248.4":"UN",
                       "192.168.248.5":"DN" if phase=="gestoppt" else "UN"},"Zustand")
        summary[phase]={}
        for level in ("LOCAL_QUORUM","LOCAL_ONE"):
            obs=[x for x in items["observations"] if x["consistency"]==level]
            check(len(obs)==48 and {tuple(r["line"]) for r in obs}==set(routes),"48 Linienschlüssel")
            for r in obs:
                target="192.168.248.5" in routes[tuple(r["line"])]
                fails=target and phase=="gestoppt" and level=="LOCAL_QUORUM"
                check(r["target_replica"]==target and r["replicas"]==routes[tuple(r["line"])],"Replikatzuordnung")
                check(r["status"]==("Unavailable" if fails else "OK"),"Unerwarteter Ausfall")
                if not fails:check(r["rows"]==3,"Unvollständige Antwort")
            counts=dict(Counter(r["status"] for r in obs))
            summary[phase][level]={"ok":counts.get("OK",0),"unavailable":counts.get("Unavailable",0),
                                   "target_replica":sum(r["target_replica"] for r in obs)}
    check(items["restored_rows"]==4209 and items["restored_sha256"]==REF,"Cassandra nach Wiederanlauf")
    spark=read(folder/"spark-ausfall.json")
    refdir=folder/spark["artifacts"]
    events=read(refdir/"spark3-tasks.json")
    check(spark["verified"] and spark["identical"] and read(refdir/"spark3-profil.json")==reference,"Spark-Ergebnis")
    check(len(spark["restored"])==3 and len(spark["retried"])>=1,"Spark-Wiederkehr")
    for group in spark["retried"]:
        turns=group["attempts"]
        check(all(t in events for t in turns),"Ereignis fehlt")
        check(any(a["host"]=="192.168.248.7" and a["result"]!="Success" and b["result"]=="Success"
                  and a["attempt"]<b["attempt"] and b["host"]!=a["host"]
                  for a in turns for b in turns),"Aufgabenwiederholung")
    return {"cassandra":summary,"recovered_partitions":original["partitions_verified"],
            "spark_retried":spark["retried"],"spark_recovered":len(spark["restored"]),
            "spark_wall_s":spark["result"]["wall_s"],"spark_tasks":len(events)}


def model(folder):
    frozen=read(BASE/"Messplan/zeitannahmen-20261212.json")
    plan=read(folder/"plan.json")
    check(datetime.fromisoformat(frozen["created_utc"])<=datetime.fromisoformat(plan["frozen_utc"]),"Vorgabe zu spät")
    check(all(sha(BASE/name)==h for name,h in plan["source_hashes"].items()),"Programmstand")
    for k,item in frozen["models"].items():
        values=item["historical_s_per_GB"]
        p=quantiles(values,n=10,method="inclusive")
        check(isclose(item["low_s"],item["anchor_s"]*p[0]/median(values)),"Untergrenze")
        check(isclose(item["high_s"],item["anchor_s"]*p[-1]/median(values)),"Obergrenze")
    return frozen


def aggregates(rows):
    result={}
    for day in sorted({r[0] for r in rows}):
        part=[r for r in rows if r[0]==day]
        totals=list(map(sum,zip(*(r[4:] for r in part))))
        item={"stops":totals[0],"groups":len(part),"multiday":totals[3],"cancelled":totals[2],"changes":totals[1]}
        for h,pos in (("15",4),("30",8)):
            n,tp,fp,fn=totals[pos:pos+4]
            item[h]={"n":n,"tp":tp,"fp":fp,"fn":fn,"tn":n-tp-fp-fn,
                     "late":tp+fn,"recall":tp/(tp+fn) if tp+fn else None,
                     "precision":tp/(tp+fp) if tp+fp else None}
        result[day]=item
    return result

def metrics(n,tp,fp,fn):
    check(0<=tp+fp+fn<=n,"Widersprüchliche Zähler")
    return {"n":n,"tp":tp,"fp":fp,"fn":fn,"tn":n-tp-fp-fn,
            "late":tp+fn,"alarms":tp+fp,"recall":tp/(tp+fn) if tp+fn else None,
            "precision":tp/(tp+fp) if tp+fp else None}


def independent(data):
    src=BASE/"Kontrollen/Referenz"
    check(sha(src/"pruefung-drei-tage.json")=="3fad413d6c5470020ff68b662b188a32a9d987d0d57c38405cdea1ca3eed37e5","Referenzprotokoll")
    check(sha(src/"rohkontrolle.py")=="581f9f4ec2fb8ab8c9a7cb150cbf680b53f5cfedbb5b96380d10013154c094d9","Referenzcode")
    d=read(src/"pruefung-drei-tage.json")
    check(d["profile_sha256"]==REF and d["reference_hash_matches"] and d["different_rows"]==0,"Referenzprofil")
    check(data["totals"]==d["totals"] and d["updates"]==151254522,"Fachliche Summe")
    for day in data["input"]:
        rec=d["files"][f'kv8-{day["day"]}.xz']
        check(rec["sha256"]==day["sha256_xz"],"Archiv-Prüfsumme")
        day.update({k:rec[k] for k in ("updates","first","last","envelopes")})
    check(sum(v["updates"] for v in data["input"])==d["updates"],"Meldungssumme")
    for key,day in data["opdays"].items():
        for h in ("15","30"):
            check(all(day[h][k]==val for k,val in d["groups"]["opday/"+key][h].items()),"Betriebstag "+key)
    return {k:{h:metrics(**v) for h,v in d["groups"][k].items()}
            for k in ("all","both_horizons","both_july15","july15_status/PLANNED")}


def controls(first,data):
    target=first/"kontrollen"
    evidence=read(target/"nachweis.json")
    check(evidence["trial"]==first.name and evidence["image"]==data["host"]["image_id"],"Kontrollumgebung")
    check(all(sha(BASE/k)==v for k,v in evidence["programs"].items()),"Kontrollprogramme")
    check(all(sha(target/k)==v for k,v in evidence["outputs"].items()),"Kontrollergebnisse")
    checks=read(target/"zeitgrenzen.json")
    check(checks["decoder_sha256"]==sha(BASE/"image/programme/kv8-worker"),"Zeitprüfung des Decoders")
    check(len(checks["checks"])==8 and all(c["observed"]==c["expected"] for c in checks["checks"]),"Zeitgrenzen")
    check(not checks["ambiguous"]["verified_as_unambiguous"],"Doppelte Herbststunde")
    readback=read(target/"gemeinsame-halte.json")
    check(readback["parts"]==64,"Parquet-Zahl")
    rows=readback["rows"]
    check(len({tuple(r[:-1]) for r in rows})==len(rows),"Mehrfacher Gruppenwert")
    check(all(r[5]>0 and all(b in (0,1) for b in r[2:5]) for r in rows),"Binärwerte")
    results={}
    for day,scope in ((None,"both_horizons"),(DAY,"both_july15")):
        subset=[r for r in rows if day is None or r[0]==day]
        totals=sum(r[5] for r in subset)
        item={}
        for h,pos in (("30",2),("15",3)):
            counts=[sum(r[5] for r in subset if r[pos]==a and r[4]==b) for a,b in [(1,1),(1,0),(0,1)]]
            item[h]=metrics(totals,*counts)
            check(item[h]==data["reference"][scope][h],"Halte mit beiden Vorlaufzeiten")
        item["modes"]={mode:sum(x[5] for x in subset if x[1]==mode) for mode in sorted({s[1] for s in subset})}
        item["late_by_warning"]={str(a)+str(b):sum(x[5] for x in subset if x[2:5]==[a,b,1]) for a in range(2) for b in range(2)}
        results[scope]=item
    data["matched"]=results
    data["clock"]={"pass":len(checks["checks"]),"diagnostic":checks["ambiguous"]}
    data["startup_s"]={row["variant"]:row["seconds"] for row in read(target/"startzeiten.json")}
    check(set(data["startup_s"])==set(VARS),"Startkontrolle")


def budget_check(first,data):
    out=first/"budget"
    extra=read(out/"plan.json")
    check(all(sha(BASE/k)==v for k,v in extra["source_hashes"].items()),"Programm im Budgetvergleich")
    check(extra["image"]==data["host"]["image_id"] and extra["lauf"]==first.name,"CPU-Vergleich")
    code=(BASE/"image/programme/messen.py").read_text(encoding="utf-8")
    for a,b in (('"threads":2','"threads":6'),('"memory_limit":"1750MB"','"memory_limit":"5250MB"'),
                ('ThreadPoolExecutor(2)','ThreadPoolExecutor(6)')):
        check(code.count(a)==1,"Kontrolle der drei Einstellungen")
        code=code.replace(a,b)
    check(code==(out/"messen-gross.py").read_text(encoding="utf-8"),"Andere Programmlogik bei 6 vCPU")
    baseline=read(first/"duck1-profil.json")
    rounds=[]
    prior=datetime.fromisoformat(extra["created_utc"])
    check(len(extra["orders"])==3,"Drei Paarungen")
    for i,order in enumerate(extra["orders"],1):
        block={}
        check(sorted(order)==["einzeln","geteilt"],"Paarungen")
        for group in order:
            folder=out/f"{i}-{group}"
            result=read(folder/"messung.json")
            source=result["variant"]
            name="duck1" if group=="einzeln" else "duck3"
            check(result["verified"] and result["budget"]==group and source["variant"]==name,"Gruppierung")
            check(prior<=datetime.fromisoformat(source["started_utc"]),"Reihenfolge der Kontrolle")
            prior=datetime.fromisoformat(source["ended_utc"])
            row=qc_profile(folder,{"aufbau":[source],"rohbytes":67472439293},baseline,name,151254522,REF,
                           large=(group=="einzeln"))
            block[group]=row
        rounds.append(block)
    data["budget"]={"runs":rounds,"median_s":{k:median(r[k]["wall_s"] for r in rounds) for k in rounds[0]},
                    "median_cpu_s":{k:median(r[k]["cpu_s"] for r in rounds) for k in rounds[0]},
                    "median_anon_B":{k:median(r[k]["anon_peak_B"] for r in rounds) for k in rounds[0]},
                    "median_spill_B":{k:median(r[k]["duck_spill_sum_B"] for r in rounds) for k in rounds[0]}}


def extra_lookups(first,data):
    extra=first/"abrufe"
    plan=read(extra/"plan.json")
    check(plan["trial"]==first.name and plan["image"]==data["host"]["image_id"],"Abrufstand")
    check(all(sha(BASE/k)==v for k,v in plan["source_hashes"].items()),"Programm Abrufkontrolle")
    check(plan["profile_sha256"]==REF and plan["seed"]==20261212,"Messplan Abruf")
    item=read(first/"abruf-duckdb.json")
    common=read(first/"duck1-profil.json")
    results=[data["lookup"]]
    history=[["duckdb","spark","cassandra"]]
    last_time=datetime.fromisoformat(plan["created_utc"])
    for n,order in enumerate(plan["additional_orders"],2):
        folder=extra/f"runde-{n}"
        compare=read(folder/"vergleich.json")
        check([e["engine"] for e in compare["abruf"]]==order,"Falsche Reihenfolge der Abrufphasen")
        history.append(order)
        for rec in compare["abruf"]:
            key=rec["engine"]
            evidence=read(folder/f"abruf-{key}.json")
            check(all(rec[k]==v for k,v in evidence.items()),"Abruf-Protokoll abweichend")
            check(rec["source_file_sha256"]==sha(first/"duck1-profil.json"),"Abweichende Datei")
            check(rec["key"]==item["key"] and rec["range"]==item["range"],"Einzellinie")
            check(all(rec["mix"][k]==item["mix"][k] for k in ("seed","sequence","keys","expected_sha256")),"Mix")
            check(last_time<=datetime.fromisoformat(rec["started_utc"]),"Reihenfolge der Abrufe")
            last_time=datetime.fromisoformat(rec["ended_utc"])
            roles=rec["topologie"]["aktive_container"]
            wanted={"duckdb":["gateway","worker3"],"spark":["gateway","worker1","worker2","worker3"],
                    "cassandra":["cassandra1","cassandra2","cassandra3","gateway"]}[key]
            check(sorted(r["dienst"] for r in roles)==wanted,"Dienste ändern sich")
            check(all(c["cpu"]==2 and c["ram_bytes"]==3*1024**3 for c in roles),"Ressourcengrenzen beim Abruf")
        results.append(lookup(folder,compare,common,True))
    check(len(results)==3 and all(len(set(col))==3 for col in zip(*history)),"Rotation der Systeme")
    median_by_engine={}
    for system in ("duckdb","spark","cassandra"):
        runs=[s[system] for s in results]
        check(len({r["release"] for r in runs})==1,"Softwareversion")
        if system=="spark":check(all(r["cached_partitions"]==1 for r in runs),"Cache-Partition")
        record={"profile_setup_s":median(r["profile_setup_s"] for r in runs)}
        for mode in ("hot","mix"):
            record[mode]={}
            for clients in ("1","8"):
                record[mode][clients]={key:median(r[mode][clients][key] for r in runs)
                    for key in ("median_ms","p95_ms","queries_per_s","queries")}
        median_by_engine[system]=record
    data["lookup_rounds"]=results
    data["lookup_summary"]=median_by_engine


def validate(tag,warn,mini,partial=False):
    first=BASE/"Ergebnisse"/tag
    small=BASE/"Ergebnisse"/mini
    chosen=BASE/"Ergebnisse"/warn
    prepared=BASE/"Ergebnisse"/"20261212-vorbereitung"
    data={"tag":tag,"pilot":mini,"control":warn,"rounds":[],"verified":False}
    programs=read(first/"software.json")["sha256"]
    check(all(read(f/"software.json")["sha256"]==programs for f in (chosen,small)),"Programmstände der Funktionstests")
    for path in (BASE/"image/programme").iterdir():
        if path.is_file() and (path.name=="kv8-worker" or path.suffix==".py"):
            check(sha(path)==programs[path.name],"Programmhash "+path.name)
    for path in ("Dockerfile","rolle.sh","cassandra_konfiguration.py"):
        check(sha(BASE/"image"/path)==programs[path],"Image-Programm "+path)
    data["software_sha256"]=programs
    selected=read(BASE/"tests/warnfaelle.json")["cases"]
    known={r["key"].replace("|","~"):r["warn30_warn15_late"] for r in selected}
    wc,wp,wr=check_run(chosen,"warnfaelle",22,7,"937981c1005c54eb4fdd31952930c0fc58346faf5a2a9d89a658944474cf7890")
    check(all(r["warnfaelle"]==known for r in wc["aufbau"]) and len(known)==8,"Warnfälle einzeln")
    check(list(map(sum,zip(*(r[4:] for r in wp["rows"]))))==[8,0,0,0,8,2,2,2,8,2,2,2],"Fälle pro Klasse")
    sc,sp,sr=check_run(small,"funktion",70422,802,"55b030e161c7ee5a12117bb7056c272146cb1e7854c6aeb04257588b8cdef2b0")
    data["small_lookup"]=lookup(small,sc,sp,False)
    data["small_runs"]=sr
    data["control_runs"]=wr
    data["small_totals"]=list(map(sum,zip(*(r[4:] for r in sp["rows"]))))
    if tag=="20261212t004244560915z-drei-tage":
        stage_code=read(prepared/"software.json")["sha256"]["stufen.py"]
        check(programs["stufen.py"]==stage_code,"Programmstand der Eingabestufe")
        for kind,n in [("host",12),("docker",8)]:
            text=(prepared/f"tests-{kind}.log").read_text(encoding="utf-8-sig")
            check(f"Ran {n} tests" in text and "OK" in text,"Regressionstest")
        raw=read(prepared/"eingabeteile.json")
        data["initial_prepare"]=read(prepared/"dauer.json")
        check(data["initial_prepare"]["raw_bytes"]==67472439293,"Vorbereitung")
    else:
        # A new run must not inherit the one-time setup cost from a different host.
        raw=read(first/"eingabeteile.json")
    check(sum(r["raw_bytes"] for r in raw)==67472439293,"Bytes")
    data["input"]=[{k:v[k] for k in ("day","xz_bytes","raw_bytes","sha256_raw","sha256_xz","stage_s")} |
                   {"parts":len(v["parts"])} for v in raw]
    data["host"]=read(first/"umgebung.json")
    check(data["host"]["backend"]=="wsl2" and data["host"]["cpus"]==8 and
          data["host"]["ram_limit_bytes"]==12*1024**3,"WSL-Umgebung")
    if not (first/"plan.json").is_file() and partial:return data
    proj=model(first)
    plan=read(first/"plan.json")
    staged=read(first/"eingabeteile.json")
    check([d["parts"] for d in raw]==[d["parts"] for d in staged],"Eingabeteile")
    allparts=[p for d in raw for p in d["parts"]]
    check(len(allparts)==64,"Anzahl Eingabeteile")
    key_counts=[sum(p["bytes"] for p in allparts[i::3]) for i in range(3)]
    report=read(first/"vergleich.json")
    data["recheck_s"]=report["staging_s"]
    data["stage_modes"]=[x["stage_mode"] for x in staged]
    for number,folder in enumerate((first,first/"runde-2",first/"runde-3"),1):
        if partial and not (folder/"vergleich.json").exists():break
        details=read(folder/"vergleich.json")
        runs={}
        order=[x["variant"] for x in details["aufbau"]]
        check(order==plan["orders"][number-1][:len(order)],"Reihenfolge")
        if order:
            ref=read(first/"duck1-profil.json")
            check(len(ref["rows"])==4209 and digest(ref["rows"])==REF,"Referenz")
            data["opdays"]=aggregates(ref["rows"])
            data["totals"]=dict(zip(ref["columns"][4:],map(sum,zip(*(r[4:] for r in ref["rows"]))),strict=True))
            for variant in order:
                row=qc_profile(folder,details,ref,variant,151254522,REF)
                check(datetime.fromisoformat(row["started_utc"])>datetime.fromisoformat(plan["frozen_utc"]),"Planzeit")
                if variant=="duck3":check(row["bytes_per_worker"]==key_counts,"Aufteilung")
                runs[variant]=row
        data["rounds"].append(runs)
        if not partial:
            check(len(runs)==4 and details["profil_identisch"],"Unvollständige Runde")
    if "totals" in data:data["reference"]=independent(data)
    if (first/"start-cassandra.json").is_file():
        start=read(first/"start-cassandra.json")
        check(len(start["created"])==3 and all(a["image"]==data["host"]["image_id"] for a in start["created"]),"Cassandra-Start")
        check(isclose(start["seconds"],(datetime.fromisoformat(start["ready_utc"])-datetime.fromisoformat(start["created"][0]["created"])).total_seconds()),"Startdauer")
        data["start_cass_s"]=start["seconds"]
    if report["abruf_identisch"]:
        data["lookup"]=lookup(first,report,ref,True)
        data["htm3"]=read(first/"abruf-cassandra.json")["lookup_rows"]
        if (first/"spark-ausfall.json").exists():
            data["faults"]=fault(first,ref,report)
    if (first/"kontrollen/nachweis.json").is_file():controls(first,data)
    if (first/"budget/3-geteilt/messung.json").is_file():budget_check(first,data)
    tail=first/"abrufe/runde-3/vergleich.json"
    if tail.is_file() and read(tail)["abruf_identisch"]:extra_lookups(first,data)
    if partial:return data
    check("faults" in data and len(data["rounds"])==3,"Fehlende Kontrolle")
    summary={}
    for var in VARS:
        model_v=proj["models"][var]
        runs=[r[var] for r in data["rounds"]]
        wall=[r["wall_s"] for r in runs]
        summary[var]={"wall_s":wall,"min_s":min(wall),"max_s":max(wall),"median_s":median(wall),
                      "forecast":[model_v["low_s"],model_v["high_s"]],"anchor_s":model_v["anchor_s"],
                      "in_forecast":model_v["low_s"]<=median(wall)<=model_v["high_s"],
                      "input_MB_s":67472.439293/median(wall)}
        for name,value in runs[0].items():
            if isinstance(value,(int,float)):
                summary[var]["median_"+name]=median(r[name] for r in runs)
    data["median"]=summary
    data["relative"]={name:{"ratio":summary[name+"1"]["median_s"]/summary[name+"3"]["median_s"],
                             "time_reduction":1-summary[name+"3"]["median_s"]/summary[name+"1"]["median_s"]}
                      for name in ("duck","spark")}
    data["verified"]=True
    data["supplement_verified"]=bool("matched" in data and "budget" in data and "lookup_summary" in data)
    return data


def write_csv(data,output):
    rows=[{"runde":i,**v} for i,r in enumerate(data["rounds"],1) for v in r.values()]
    if not rows:return
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with output.open("w",encoding="utf-8-sig",newline="") as fp:
        writer=csv.DictWriter(fp,keys,delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:(str(round(v,6)).replace(".",",") if type(v) is float else v) for k,v in row.items()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lauf",default="20261212t004244560915z-drei-tage")
    parser.add_argument("--warnfaelle",default="20261212t003613253150z-warnfaelle")
    parser.add_argument("--funktion",default="20261212t003736013510z-funktion")
    parser.add_argument("--zwischenstand",action="store_true")
    parser.add_argument("--ausgabe",type=Path,help="Abweichender Zielordner für Auswertung und CSV")
    args=parser.parse_args()
    for tag,kind in ((args.lauf,"drei-tage"),(args.warnfaelle,"warnfaelle"),(args.funktion,"funktion")):
        if not re.fullmatch(r"[0-9]{8}t[0-9]{12}z-"+kind,tag):
            parser.error(f"Falsche Kennung für {kind}")
    report=validate(args.lauf,args.warnfaelle,args.funktion,args.zwischenstand)
    if args.ausgabe:
        output=args.ausgabe
    elif args.zwischenstand:
        output=BASE/"Setup/Bericht"
    elif any(getattr(args,k)!=parser.get_default(k) for k in ("lauf","warnfaelle","funktion")):
        output=BASE/"Ergebnisse"/args.lauf/"auswertung"
    else:
        output=OUT
    output.mkdir(exist_ok=True,parents=True)
    write(output/"auswertung.json",report)
    write_csv(report,output/"messungen.csv")
    print("Geprüfte Runden",[{k:round(v["wall_s"],2) for k,v in d.items()} for d in report["rounds"]])
    print("Gesamtergebnis geprüft" if report["verified"] else "Zwischenstand, Prüfung der vorhandenen Schritte")
    if report["verified"]:
        print("Zusatzkontrollen geprüft" if report["supplement_verified"] else "Zusatzkontrollen noch offen")
    print(output.resolve())


if __name__=="__main__":
    main()
