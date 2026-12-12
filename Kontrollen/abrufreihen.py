"""Zwei zusätzliche Abrufserien auf demselben fertigen Profil. Keine weiteren Knotenausfälle."""
import argparse
from datetime import datetime,timezone
import re
import time
import uuid
from budget import ROOT,HERE,v,load,save,sha,require

ORDERS=[["spark","cassandra","duckdb"],["cassandra","duckdb","spark"]]


def stamp():
    return datetime.now(timezone.utc).isoformat()


def run(parent,tag,main,image):
    out=parent/"abrufe"
    out.mkdir(exist_ok=True)
    file=out/"plan.json"
    code=HERE/"abrufreihen.py"
    primary=load(parent/"abruf-duckdb.json")
    cfg={"additional_orders":ORDERS,"image":image,"trial":tag,"seed":20261212,"profile_sha256":primary["profile_sha256"],
         "summary":"Median der drei Einzelmediane und Median der drei pro Durchgang ermittelten P95. Keine Poolbildung.",
         "source_hashes":{s.relative_to(ROOT).as_posix():sha(s) for s in (code,HERE/"budget.py")}}
    if file.exists():
        require(all(load(file)[k]==val for k,val in cfg.items()),"Änderung der Abrufkontrolle")
    else:
        save(file,{**cfg,"created_utc":stamp()})
    for i,order in enumerate(ORDERS,2):
        folder=out/f"runde-{i}"
        folder.mkdir(exist_ok=True)
        protocol=folder/"vergleich.json"
        report=load(protocol) if protocol.exists() else {"lauf":tag,"runde":i,"abruf":[],"abruf_identisch":False,
                                                         "abruf_abgeschlossen":False}
        v.activate("bereit",[])
        remote=f"{main['eingabe_im_container']}/runs/{tag}/abruf-{i}-"+uuid.uuid4().hex[:8]
        v.node("gateway","mkdir","-p",remote)
        v.copy_in(parent/"duck1-profil.json",remote+"/profil.json")
        digest=v.node("gateway","sha256sum",remote+"/profil.json").split()[0]
        require(digest==sha(parent/"duck1-profil.json"),"Quellprofil")
        source={"ordner_im_container":remote,"sha256":primary["profile_sha256"]}
        for system in order:
            if any(row["engine"]==system for row in report["abruf"]):continue
            print(stamp(),"Abrufrunde",i,system,flush=True)
            begin=stamp()
            t0=time.perf_counter()
            if system=="cassandra":
                actual,topology=v.lookup_cassandra(source,folder,full=False)
            else:
                topology=v.activate(system,v.WORKERS if system=="spark" else ["worker3"])
                actual=v.lookup(system,source,folder)
            elapsed=time.perf_counter()-t0
            require(actual["engine"]==system and actual["rows_verified"]==4209,"Zielsystem oder Zeilen")
            for key in ("profile_sha256","lookup_rows","range","key"):
                require(actual[key]==primary[key],"Abweichende Antworten "+key)
            for key in ("keys","sequence","expected_sha256","seed"):
                require(actual["mix"][key]==primary["mix"][key],"Abweichende Abfrageserie "+key)
            for clients in ("1","8"):
                require(actual["latency"][clients]["queries"]==32 and
                        actual["mix"]["latency"][clients]["queries"]==96,"Laststufe")
            if system=="spark":require(actual["cached_partitions"]==1,"Cache-Partition")
            if system=="cassandra":
                require(actual["rf"]==2 and actual["consistency"]=="LOCAL_QUORUM"
                        and actual["partitions_verified"]==1519,"Cassandra-Setup")
            actual.update(started_utc=begin,ended_utc=stamp(),topologie=topology,
                          elapsed_including_service_changes_s=elapsed,source_file_sha256=digest)
            report["abruf"].append(actual)
            done=len(report["abruf"])==3
            report.update(abruf_identisch=done,abruf_abgeschlossen=done)
            save(protocol,report)
            res=actual["mix"]["latency"]["8"]
            print(system,"Mix, 8 Clients",round(res["median_ms"],2),round(res["p95_ms"],2),"ms",flush=True)
        require(report["abruf_identisch"],"Unvollständige Runde")
    print("Zwei Zusatzreihen bestätigt",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lauf")
    tag=parser.parse_args().lauf
    require(re.fullmatch(r"[0-9]{8}t[0-9]{12}z-drei-tage",tag),"Laufkennung")
    parent=ROOT/"Ergebnisse"/tag
    original=load(parent/"vergleich.json")
    image=load(parent/"umgebung.json")["image_id"]
    require(original["lauf"]==tag and original["eingabe_im_container"]=="/versuch/eingaben-drei-tage"
            and original["abruf_identisch"] and load(parent/"runde-3/vergleich.json")["profil_identisch"],"Hauptlauf")
    require(all(sha(ROOT/f)==h for f,h in load(parent/"plan.json")["source_hashes"].items()),"Programmstand")
    with v.lock():
        v.status()
        require(v.docker("image","inspect","ade-kv8:ubuntu24-wsl2-v1","--format","{{.Id}}")==image,"Image fehlt")
        require(not v.running_services(),"Die laufende Messreihe hat Vorrang")
        try:
            run(parent,tag,original,image)
        finally:
            v.compose("stop",timeout=240)


if __name__=="__main__":
    main()
