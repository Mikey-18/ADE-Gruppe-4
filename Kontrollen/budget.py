"""Kontrollgruppe mit demselben gesamten Workerbudget, getrennt vom Hauptversuch."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import re
import sys
import time
import uuid

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import versuch as v
from vorbereiten import ROOT,load,save,sha
from ressourcen import observe

GIB=1024**3
ORDERS=[["einzeln","geteilt"],["geteilt","einzeln"],["einzeln","geteilt"]]
LIMITS={"threads":6,"pool":6,"cpu":6,"ram_B":9*GIB,"memory_limit_MB":5250}
REPLACE=[('"threads":2','"threads":6'),('"memory_limit":"1750MB"','"memory_limit":"5250MB"'),
         ('ThreadPoolExecutor(2)','ThreadPoolExecutor(6)')]


def utc():
    return datetime.now(timezone.utc).isoformat()


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def programme():
    """Exakt drei Einstellungen ändern. Decoder, Parquet, SQL und Messpunkte bleiben gleich."""
    src=(ROOT/"image/programme/messen.py").read_text(encoding="utf-8")
    for a,b in REPLACE:
        require(src.count(a)==1,"Unerwartete Version von messen.py")
        src=src.replace(a,b)
    compile(src,"messen-gross.py","exec")
    return src


def topology(image):
    require(v.running_services()=={"gateway","worker3"},"Unerwartete aktive Dienste")
    result=[]
    ids={}
    for role,cpus,ram,cmd in (("gateway",2,3,"steuerung"),("worker3",6,9,"duckdb")):
        ids[role]=v.compose("ps","-q",role)
        data=json.loads(v.docker("inspect",ids[role]))[0]
        cfg=data["HostConfig"]
        require(data["Image"]==image and data["Config"]["Cmd"][0]==cmd,"Image oder Rolle")
        require(cfg["NanoCpus"]==cpus*1_000_000_000 and cfg["Memory"]==cfg["MemorySwap"]==ram*GIB,
                "CPU- oder Speicherlimit")
        mounts={m["Destination"]:m["Name"] for m in data["Mounts"] if m["Type"]=="volume"}
        require(mounts["/versuch"]=="ade-kv8-wsl2_arbeitsdaten" and "/scratch" in mounts,"Datenvolume")
        result.append({"dienst":role,"cpu":cpus,"ram_bytes":ram*GIB,"rolle":cmd,"volumes":mounts,
                       "kernel_boot_id":v.node(role,"cat","/proc/sys/kernel/random/boot_id")})
    require(len({x["kernel_boot_id"] for x in result})==1,"WSL-Kernel weicht ab")
    return {"aktive_container":result},ids


def large(report,folder,program,image):
    # Compose richtet nur die beiden Projektrollen ein. Das Image bleibt unverändert.
    base=report["eingabe_im_container"]
    running=v.running_services()
    other=running-{"gateway","worker3"}
    if other:v.compose("stop",*sorted(other),timeout=150)
    env={**v.DEFAULT_ENV,"ADE_GATEWAY_ROLE":"steuerung","ADE_WORKER_ROLE":"duckdb"}
    v.docker("compose","-f","compose.yaml","-f","Kontrollen/budget.yaml","up","-d",
             "--no-build","gateway","worker3",env=env,timeout=180)
    state,ids=topology(image)
    remote=base+"/runs/"+report["lauf"]+"/einzeln-"+uuid.uuid4().hex[:12]
    v.node("gateway","mkdir","-p",remote)
    # Copy the generated file only into this trial's output on the shared volume.
    entry=remote+"/messen-gross.py"
    v.copy_in(program,entry)
    require(v.node("worker3","sha256sum",entry).split()[0]==sha(program),"Messprogramm weicht ab")
    hint=v.release_input_cache(base)
    stamp=utc()
    with observe(v.DOCKER,ids,folder,"duck1") as resource:
        start=time.perf_counter()
        output=v.node("worker3","env","PYTHONPATH="+v.APP+":/opt/ade/python","python3","-u",entry,
                      base,remote,"duck1","0",log=folder/"duck1-0.log",timeout=1800)
        row=json.loads(output.splitlines()[-1])
        row["wall_s"]=time.perf_counter()-start
    row.update(started_utc=stamp,ended_utc=utc(),resources=resource,topologie=state,cache_hint_files_before=hint,
               ordner_im_container=remote)
    v.collect_files(remote,folder,"duck1")
    row["cache_hint_files_after"]=v.release_input_cache(base,remote)
    require(row["hosts"]==["ade-worker3"] and resource["oom_kill"]==0,"Worker / Speicherfehler")
    print("Einzelner Worker mit 6 vCPU",round(row["wall_s"],2),"s",flush=True)
    return row


def verify_input(parent,base):
    parts=load(parent/"eingabeteile.json")
    actual=json.loads(v.node("gateway","cat",base+"/eingabeteile.json"))
    require([d["parts"] for d in parts]==[d["parts"] for d in actual],"Stückliste abweichend")
    code="""import json,sys,hashlib
from pathlib import Path
base=Path(sys.argv[1])
parts=[part for day in json.loads((base/'eingabeteile.json').read_text()) for part in day['parts']]
for p in parts:
    f=base/'input'/p['name']
    with f.open('rb') as stream:
        if f.stat().st_size!=p['bytes'] or hashlib.file_digest(stream,'sha256').hexdigest()!=p['sha256']:
            raise ValueError(f.name)
print(len(parts))"""
    require(v.node("gateway","python3","-c",code,base,timeout=1800)=="64","Verifikation der Eingabe")


def run(parent,out,image,original):
    source=out/"messen-gross.py"
    src=programme()
    if not source.exists():source.write_text(src,encoding="utf-8",newline="\n")
    require(source.read_text(encoding="utf-8")==src,"Abweichendes Kontrollprogramm")
    plan=out/"plan.json"
    cfg={"lauf":parent.name,"image":image,"orders":ORDERS,"limits":LIMITS,
         "source_hashes":{f.relative_to(ROOT).as_posix():sha(f)
                          for f in (HERE/"budget.py",HERE/"budget.yaml",source)}}
    if plan.exists():
        require(all(load(plan)[k]==val for k,val in cfg.items()),"Änderung der Zusatzmessung")
    else:
        save(plan,{**cfg,"created_utc":utc()})
    start=time.perf_counter()
    v.activate("bereit",[])
    verify_input(parent,original["eingabe_im_container"])
    print("64 Teile geprüft",round(time.perf_counter()-start,1),"s",flush=True)
    ref=load(parent/"duck1-profil.json")
    for n,order in enumerate(ORDERS,1):
        for kind in order:
            folder=out/f"{n}-{kind}"
            result=folder/"messung.json"
            if result.exists():
                require(load(result)["verified"],"Unbestätigte Messung")
                continue
            folder.mkdir(exist_ok=True)
            print(utc(),"Kontrolle",n,kind,flush=True)
            report={**original,"aufbau":[],"abruf":[],"profil_identisch":False}
            if kind=="einzeln":
                row=large(report,folder,source,image)
            else:
                v.build_profile("duck3",report,folder)
                row=report["aufbau"][0]
            key=row["variant"]
            ok=((row["rows_read"],row["profile_rows"],row["sha256"])==v.CONTROL["drei-tage"]
                and load(folder/f"{key}-profil.json")==ref and row["input_raw_B"]==67472439293
                and row["unsupported_headers"]==0 and row["resources"]["oom_kill"]==0)
            save(result,{"budget":kind,"runde":n,"variant":row,"verified":ok})
            require(ok,"Abweichung vom Referenzprofil")
    print("Zusatzvergleich vollständig",out,flush=True)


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
        require(not v.running_services(),"Bitte die laufende Projektmessung erst abschließen")
        out=parent/"budget"
        out.mkdir(exist_ok=True)
        try:
            run(parent,out,image,original)
        finally:
            try:
                # Restore worker3's regular Compose configuration before leaving the project stopped.
                v.activate("duckdb",["worker3"])
            finally:
                v.compose("stop",timeout=240)


if __name__=="__main__":
    main()
