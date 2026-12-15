"""Serielle Messung der Systeme, parallele Worker nur im expliziten Modus 'verteilt'."""
import contextlib
import concurrent.futures
import json
from pathlib import Path
import math
import os
import shutil
import subprocess
import time
import uuid
from quellen import check,read,save
from basis import DOCKER,IMG,base,command,bind,logged,guard

BUDGETS={
    "sparsam":dict(cores=2,mem=3,heap=1664,workers=1),
    "gross":dict(cores=6,mem=9,heap=4992,workers=1),
    "verteilt":dict(cores=2,mem=3,heap=1664,workers=3)
}
def quiet(argv,timeout=60):
    return subprocess.run(argv,capture_output=True,encoding="utf-8",errors="replace",timeout=timeout)

@contextlib.contextmanager
def scratch():
    name="ade-sk-"+uuid.uuid4().hex[:16]
    vol=["--mount","type=volume,source="+name+",destination=/scratch"]
    check(command(DOCKER+["volume","create","--label","ade.skalierung=temp",name])==name,"Temporäres Volume")
    try:
        command(DOCKER+["run","--rm","--pull=never","--network","none","--cpus","0.5","--memory","96m",
                         *vol,"--user","0:0","--entrypoint","/bin/bash",IMG,"-ec","chown ade /scratch"])
        yield vol
    finally:
        for attempt in range(3):
            rm=quiet(DOCKER+["volume","rm",name])
            if rm.returncode==0:break
            if attempt<2:time.sleep(1)
        else:
            print("Temporäres Volume verblieben:",name,flush=True)

def standalone(spec,inp,out,mini=False):
    """Echtes Spark Standalone nur im Modus mit drei Workern. Keine veröffentlichten Ports."""
    group="ade-net-"+uuid.uuid4().hex[:10]
    remote=[("master",["org.apache.spark.deploy.master.Master","--host","master","--port","7077","--webui-port","8080"])]
    for i in range(1,4):
        host=f"arbeit{i}"
        remote.append((host,["org.apache.spark.deploy.worker.Worker","--host",host,"--cores","2","--memory","1664m",
                             "--webui-port","8081","spark://master:7077"]))
    with contextlib.ExitStack() as stack:
        command(DOCKER+["network","create","--internal",group])
        stack.callback(quiet,DOCKER+["network","rm",group])
        for host,args in remote:
            vol=stack.enter_context(scratch())
            name=group+"-"+host
            run=base(name,0.5 if mini else 2,3,group,host)+bind(inp,"/eins")+bind(out,"/aus",False)+vol
            run+=["--network-alias",host,"-e","SPARK_LOCAL_IP="+host,"-e","SPARK_DAEMON_MEMORY=256m",
                  "--detach","--entrypoint","/opt/ade/python/pyspark/bin/spark-class",IMG]+args
            command(run,90)
            stack.callback(quiet,DOCKER+["stop","-t","5",name])
        m=group+"-master"
        check_script=("import time,urllib.request,json\n"
            "for i in range(90):\n"
            " try:\n"
            "  d=json.load(urllib.request.urlopen('http://master:8080/json/',timeout=2))\n"
            "  if d['aliveworkers']==3 and d['cores']==6:print(d['aliveworkers']);break\n"
            " except Exception:pass\n"
            " time.sleep(1)\n"
            "else:raise RuntimeError('Worker fehlen')\n")
        try:
            command(DOCKER+["exec",m,"python3","-c",check_script],130)
            return logged(DOCKER+["exec",m,"python3","-u","/code/arbeit.py"],out/"prozess.log")
        finally:
            for host,_ in remote:
                p=quiet(DOCKER+["logs","--tail","160",group+"-"+host])
                (out/(host+".log")).write_text(p.stdout+"\n"+p.stderr,"utf8")

def piece(engine,phase,budget,jobs,inp,out,mini=False):
    out.mkdir(parents=True,exist_ok=False)
    spec=dict(engine=engine,phase=phase,**budget,jobs=jobs,cluster=budget["workers"]==3 and engine=="spark")
    save(out/"job.json",spec)
    if spec["cluster"]:
        seconds=standalone(spec,inp,out,mini)
    else:
        with scratch() as volume:
            name="ade-"+engine+"-"+uuid.uuid4().hex[:12]
            n=(min(2,spec["cores"]) if budget["workers"]==1 else 0.6) if mini else spec["cores"]
            cmd=base(name,n,spec["mem"])+volume+bind(inp,"/eins")+bind(out,"/aus",False)
            cmd+=["-e","SPARK_LOCAL_IP=127.0.0.1","--entrypoint","python3",IMG,"-u","/code/arbeit.py"]
            seconds=logged(cmd,out/"prozess.log")
    data=read(out/"ok.json")
    check([r['key'] for r in data["jobs"]]==[j['key'] for j in jobs],"Lückenhafte Messung")
    return {**data,"container_s":seconds}

def run(engine,phase,variant,jobs,inp,out,mini=False):
    budget=BUDGETS[variant].copy()
    check(engine in ("duck","spark") and phase in ("teil","profil") and jobs,"Ungültiger Auftrag")
    if mini:
        guard(2 if variant=="sparsam" else 4, reserve=1)
    else:
        guard(3 if variant=="sparsam" else 7)
    out.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    if engine=="duck" and variant=="verteilt" and phase=="teil":
        def shards(j):
            return [{**job,"files":job["files"][j::3]} for job in jobs if job["files"][j::3]]
        def launch(i):
            tasks=shards(i)
            if tasks:return piece(engine,phase,budget,tasks,inp,out/f"worker{i+1}",mini)
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            reports=[v for v in pool.map(launch,range(3)) if v]
    else:
        if engine=="duck" and variant=="verteilt":budget["workers"]=1
        reports=[piece(engine,phase,budget,jobs,inp,out/"prozess",mini)]
    wall=round(time.monotonic()-start,6)
    cpu=sum(x["cpu_s"] for rep in reports for x in rep["jobs"])
    timings=[sum(x["wall_s"] for x in rep["jobs"]) for rep in reports]
    info=dict(engine=engine,phase=phase,variant=variant,wall_s=wall,sql_s=round(max(timings),6),
              cpu_s=round(cpu,4),reports=reports,mini=mini)
    save(out/"fertig.json",info)
    return info
