"""Drei Runden, zwei unabhängige Ausfallproben und der Vergleich fertiger Profile."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import argparse
import re
import time
import uuid
import versuch as v
from vorbereiten import ROOT,load,save,sha

ORDERS=[["duck1","spark1","duck3","spark3"],["spark3","duck3","spark1","duck1"],
        ["spark1","duck1","spark3","duck3"]]
PLAN={"orders":ORDERS,"expected_rows":4209,"updates":151254522,"reference":v.CONTROL["drei-tage"][2],
      "source":"KV8passtimes 2024-07-14/16","sample_s":0.5,"warm_repeats":[32,96],
      "clients":[1,8],"replication_factor":2,"consistency":"LOCAL_QUORUM","separate_control":"LOCAL_ONE",
      "cassandra_victim":"cassandra3","spark_victim":"worker2","recovery_included_in_median":False}


def now():
    return datetime.now(timezone.utc).isoformat()


def retry_evidence(events):
    attempts={}
    for task in events:
        attempts.setdefault((task["stage"],task["partition"]),[]).append(task)
    matches=[]
    for (stage,pid),parts in sorted(attempts.items()):
        failed=[x for x in parts if x["result"]!="Success"]
        success=[x for x in parts if x["result"]=="Success"]
        if failed and success and any(old["host"]!=new["host"] and new["attempt"]>old["attempt"]
                                      for old in failed for new in success):
            matches.append({"stage":stage,"partition":pid,"attempts":parts})
    return matches


def spark_recovery(report,folder):
    output=folder/"spark-ausfall.json"
    if output.exists() and load(output)["verified"]:
        return
    base=report["eingabe_im_container"]
    remote=base+"/runs/"+report["lauf"]+"/ausfall-"+uuid.uuid4().hex[:8]
    evidence=folder/remote.split("/")[-1]
    evidence.mkdir()
    topology=v.activate("spark",v.WORKERS)
    v.release_input_cache(base)
    # Signal only after a decoder process was seen, and again while one is alive.
    ready="""from pathlib import Path
import time
first=None
limit=time.monotonic()+240
while time.monotonic()<limit:
    workers=[]
    for path in Path('/proc').glob('[0-9]*/comm'):
        try:
            if path.read_text().strip()=='kv8-worker':
                workers.append(path.parent.name)
        except FileNotFoundError:
            pass
    if workers:
        if first is None: first=time.monotonic()
        if time.monotonic()-first>15:
            print(','.join(workers),flush=True)
            break
    time.sleep(0.1)
else: raise RuntimeError('Kein aktiver Decoder')"""
    started=now()
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(v.compute,"spark3",base,remote,evidence,worker_loss=True)
        victim=v.node("worker2","python3","-c",ready,timeout=255)
        if not victim or future.done():
            raise RuntimeError("Kein aktiver Spark-Worker für die Ausfallprobe")
        try:
            stopped=now()
            v.compose("stop","-t","1","worker2",timeout=60)
            if "worker2" in v.running_services():
                raise RuntimeError("worker2 blieb aktiv")
            print("Spark-Ausfallprobe: worker2 gestoppt, aktive Decoder",victim,flush=True)
            result=future.result()
            ended=now()
            v.collect_files(remote,evidence,"spark3")
        finally:
            v.compose("start","worker2",timeout=120)
            restored=v.check_cluster(v.WORKERS)
    v.release_input_cache(base,remote)
    tasks=load(evidence/"spark3-tasks.json")
    retries=[item for item in retry_evidence(tasks) if any(t["host"] in ("192.168.248.7","ade-worker2")
             and t["result"]!="Success" for t in item["attempts"])]
    valid=(result["sha256"]==report["profile_sha256"] and result["rows_read"]==PLAN["updates"] and
           result["profile_rows"]==PLAN["expected_rows"] and load(evidence/"spark3-profil.json")==load(folder/"duck1-profil.json"))
    record={"started_utc":started,"stop_requested_utc":stopped,"run_finished_utc":ended,
            "target":"worker2","observed_worker_pids":victim,"topology_before":topology,"restored":restored,
            "retried":retries,"result":result,"identical":valid,"verified":bool(retries) and valid,
            "artifacts":evidence.name}
    save(output,record)
    if not record["verified"]:
        raise RuntimeError("Keine bestätigte Taskwiederholung auf anderem Worker mit identischer Ausgabe")
    print("Spark-Ausfallprobe bestanden. Wiederholte Partitionen:",len(retries),flush=True)


def repeat(folder,report,number):
    target=folder/f"runde-{number}"
    target.mkdir(exist_ok=True)
    file=target/"vergleich.json"
    if file.exists():
        r=load(file)
    else:
        r={**report,"aufbau":[],"abruf":[],"abruf_identisch":False,"abruf_abgeschlossen":False,
           "profil_identisch":False,"runde":number,"shared_input_run":report["lauf"]}
    for variant in ORDERS[number-1]:
        if any(s["variant"]==variant for s in r["aufbau"]):
            continue
        print(now(),"Runde",number,variant,flush=True)
        v.build_profile(variant,r,target)
        if load(target/f"{variant}-profil.json")!=load(folder/"duck1-profil.json"):
            raise ValueError(f"Abweichung in Runde {number}, Variante {variant}")
        save(file,r)


def run(tag):
    if not re.fullmatch(r"[0-9]{8}t[0-9]{12}z-drei-tage",tag):
        raise ValueError("Drei-Tage-Laufkennung erwartet")
    folder=ROOT/"Ergebnisse"/tag
    if (folder/"plan.json").exists():
        plan=load(folder/"plan.json")
        if plan["orders"]!=ORDERS or any(sha(ROOT/name)!=h for name,h in plan["source_hashes"].items()):
            raise ValueError("Code oder Messreihenfolge wurde geändert. Den vorhandenen Datenstand getrennt halten.")
    else:
        sources=sorted([*ROOT.glob("*.py"),*ROOT.glob("image/programme/*.py"),ROOT/"compose.yaml",
                        ROOT/"image/Dockerfile",ROOT/"image/rolle.sh",ROOT/"image/cassandra_konfiguration.py",
                        ROOT/"image/programme/kv8-worker",ROOT/"Eingaben/archivtage.json",
                        ROOT/"Messplan/zeitannahmen-20261212.json",ROOT/"tests/warnmeldungen.raw",
                        ROOT/"tests/warnfaelle.json"])
        save(folder/"plan.json",{**PLAN,"frozen_utc":now(),"source_hashes":{s.relative_to(ROOT).as_posix():sha(s) for s in sources}})
    for phase in (*ORDERS[0],*v.LOOKUPS):
        print(now(),"Runde 1",phase,flush=True)
        v.step(tag,phase)
    report=load(folder/"vergleich.json")
    if not report["abruf_identisch"] or not report["profil_identisch"]:
        raise ValueError("Die erste Messung ist unvollständig")
    spark_recovery(report,folder)
    for n in (2,3):
        v.activate("bereit",[])
        repeat(folder,report,n)
    print("Messreihe vollständig:",folder,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fortsetzen",help="Laufkennung des unvollständigen Dreitagesversuchs")
    args=parser.parse_args()
    with v.lock():
        v.status()
        try:
            if args.fortsetzen:
                tag=args.fortsetzen
                if not re.fullmatch(r"[0-9]{8}t[0-9]{12}z-drei-tage",tag):
                    raise ValueError("Ungültige Kennung")
                folder=ROOT/"Ergebnisse"/tag
                image_id=v.docker("image","inspect","ade-kv8:ubuntu24-wsl2-v1","--format","{{.Id}}")
                if image_id!=load(folder/"umgebung.json")["image_id"]:
                    raise ValueError("Docker-Image weicht vom Erstlauf ab")
                if any(sha(ROOT/name)!=h for name,h in load(folder/"plan.json")["source_hashes"].items()):
                    raise ValueError("Abweichender Quellstand")
                v.activate("bereit",[])
                verify=folder/"wiederanlauf"
                verify.mkdir(exist_ok=True)
                v.stage("drei-tage",verify)
                old=load(folder/"eingabeteile.json")
                new=load(verify/"eingabeteile.json")
                if [d["parts"] for d in old]!=[d["parts"] for d in new]:
                    raise ValueError("Andere Eingabeteile")
            else:
                tag=v.new_run("drei-tage")
            print("Laufkennung",tag,flush=True)
            run(tag)
        finally:
            v.compose("stop",timeout=240)


if __name__=="__main__":
    main()
