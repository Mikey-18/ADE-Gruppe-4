"""Lokale Docker-Werkzeuge. Keine Installation oder Änderung der WSL-Konfiguration."""
import ctypes
import os
import shutil
import subprocess
import time
import sys
import contextlib
from pathlib import Path
import json
from quellen import HERE,ROOT,check,save,read,sha,GiB
IMG = os.environ.get("ADE_IMAGE","sha256:f137e0770473c804498fc3686104e515ec849fc6cda2fe676f8c710f3df84d21")
DOCKER=["docker","--context","desktop-linux"]
TMP=["--tmpfs","/tmp:rw,exec,nosuid,mode=1777,size=768m","-e","HOME=/tmp","-e","PYTHONDONTWRITEBYTECODE=1",
     "-e","TZ=Europe/Amsterdam","-e","SPARK_LOCAL_DIRS=/scratch/spark","--workdir","/tmp"]
INPUT=ROOT/"Parquet"
LOG=ROOT/"Protokoll"
def command(argv,timeout=60):
    return subprocess.check_output(argv,encoding="utf-8",errors="replace",timeout=timeout).strip()

def environment(start=False):
    try:
        version=command(DOCKER+['info','--format','{{.ServerVersion}}|{{.KernelVersion}}|{{.NCPU}}|{{.MemTotal}}'],20)
    except (subprocess.SubprocessError,OSError):
        if not start:raise
        subprocess.run(["docker","desktop","start","--timeout","150"],check=True,timeout=180)
        return environment(False)
    v,k,n,m=version.split("|")
    check("wsl2" in k.lower() and int(n)>=2 and int(m)>=5*GiB,"Docker-WSL2 oder Budget fehlt")
    dig=command(DOCKER+["image","inspect","--format","{{.Id}}",IMG])
    return dict(kernel=k,docker=v,vcpus=int(n),ram_B=int(m),image=dig)

def ram():
    if os.name!="nt":return None
    class S(ctypes.Structure):
        _fields_=[("size",ctypes.c_ulong),("use",ctypes.c_ulong)]+[(s,ctypes.c_ulonglong) for s in ("total","free","a","b","c","d","e")]
    s=S()
    s.size=ctypes.sizeof(s)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):raise ctypes.WinError()
    return s.free

def guard(required_gib=3,reserve=35):
    ROOT.mkdir(exist_ok=True,parents=True)
    check(shutil.disk_usage(ROOT).free>=reserve*GiB,f"Weniger als {reserve} GiB SSD-Reserve. Nach Freigabe fortsetzen.")
    free=ram()
    if free is None:return
    cache=0
    if 3*GiB<=free<required_gib*GiB:
        # Für große Nachtläufe darf der wiederverwendbare Linux-Dateicache mitgezählt werden.
        try:
            txt=command(DOCKER+["run","--rm","--pull=never","--network","none","--cpus","0.25",
                         "--memory","64m","--entrypoint","/bin/cat",IMG,"/proc/meminfo"],12)
            v={s.split(":")[0]:int(s.split()[1])*1024 for s in txt.splitlines() if ":" in s}
            cache=max(0,v.get("Cached",0)-v.get("Shmem",0))
        except (OSError,ValueError,subprocess.SubprocessError):pass
    check(free>=3*GiB and free+cache>=required_gib*GiB,
          f"Wenig Host-RAM ({free/GiB:.1f} GiB frei, {cache/GiB:.1f} GiB Dateicache). Später fortsetzen.")

def bind(host,target,ro=True):
    path=Path(host).resolve(strict=True)
    return ["--mount",f"type=bind,source={path},destination={target}"+(",readonly" if ro else "")]

def base(name,cpus=2,mem=3,net="none",hostname="localhost"):
    return DOCKER+["run","--pull=never","--rm","--init","--name",name,"--network",net,
                  "--hostname",hostname,"--read-only","--user","ade","--cpus",str(cpus),
                  "--cpu-shares","256","--memory",f"{mem}g","--memory-swap",f"{mem}g",
                  "--cap-drop","ALL","--security-opt","no-new-privileges"]+TMP+bind(HERE,"/code")

def logged(argv,logfile,timeout=21600):
    logfile.parent.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    with logfile.open("wb") as w:
        try:
            rc=subprocess.run(argv,stdout=w,stderr=subprocess.STDOUT,timeout=timeout).returncode
        except BaseException:
            if "--name" in argv and "--rm" in argv:
                subprocess.run(DOCKER+["stop","-t","5",argv[argv.index("--name")+1]],capture_output=True,timeout=30)
            raise
    if rc!=0:
        with logfile.open('rb') as f:
            f.seek(max(0,logfile.stat().st_size-1250))
            print(f.read().decode('utf8','replace'),flush=True)
        raise RuntimeError(f"Fehler {rc}, siehe {logfile}")
    return round(time.monotonic()-start,4)

@contextlib.contextmanager
def lock(name):
    import msvcrt
    p=ROOT/(name+".lock")
    ROOT.mkdir(parents=True,exist_ok=True)
    with p.open('a+b') as f:
        if f.tell()==0:f.write(b"x");f.flush()
        f.seek(0)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise RuntimeError("Ein weiterer Lauf ist aktiv.")
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
