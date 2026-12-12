"""Sample the measured containers. The launch of the samplers is outside wall_s."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import ctypes
import json
import subprocess
import threading
import time

# No extra container, privilege or mounted socket is needed. Per-container cgroup v2.
READER = r"""
import json,sys,select,time
from pathlib import Path
root=Path('/sys/fs/cgroup')
def values(name):
    return {k:int(v) for k,v in (line.split() for line in (root/name).read_text().splitlines())}
def counters():
    io={'rbytes':0,'wbytes':0}
    for line in (root/'io.stat').read_text().splitlines():
        for pair in line.split()[1:]:
            k,v=pair.split('=')
            if k in io:io[k]+=int(v)
    cpu=values('cpu.stat')
    events=values('memory.events')
    return dict(cpu_us=cpu['usage_usec'],throttled_us=cpu.get('throttled_usec',0),
                read_B=io['rbytes'],write_B=io['wbytes'],oom_kill=events['oom_kill'])
def measure():
    ram=values('memory.stat')
    return [time.time_ns()//1000000,int((root/'memory.current').read_text()),ram['anon'],ram['file']]
print("ready",flush=True)
if sys.stdin.readline().strip()!='measure':sys.exit(1)
first=counters()
samples=[measure()]
print("measuring",flush=True)
while not select.select([sys.stdin],[],[],0.5)[0]:samples.append(measure())
samples.append(measure())
last=counters()
print(json.dumps({'samples':samples,'delta':{k:v-first[k] for k,v in last.items()}}),flush=True)
"""


def available():
    # Windows MEMORYSTATUSEX has two DWORDs followed by seven DWORDLONGs.
    class Memory(ctypes.Structure):
        _fields_=[("length",ctypes.c_uint32),("load",ctypes.c_uint32),("total",ctypes.c_uint64),
                  ("free",ctypes.c_uint64),("rest",ctypes.c_uint64*5)]
    stats=Memory()
    stats.length=ctypes.sizeof(stats)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stats)):
        raise ctypes.WinError()
    return stats.free


def compact(data):
    summary={}
    for role,record in data["containers"].items():
        s=record["samples"]
        summary[role]={**record["delta"],"peak_anon_B":max(v[2] for v in s),
                       "peak_current_B":max(v[1] for v in s),"peak_file_B":max(v[3] for v in s),
                       "samples":len(s)}
    # Emulate sample-and-hold at the common timestamps, not the sum of individual peaks.
    live={}
    ram=[]
    for stamp,role,anon in sorted((r[0],role,r[2]) for role,d in data["containers"].items() for r in d["samples"]):
        live[role]=anon
        if len(live)==len(summary):
            ram.append(sum(live.values()))
    return {"by_role":summary,"cpu_s":sum(v["cpu_us"] for v in summary.values())/1e6,
            "peak_anon_sampled_B":max(ram),"host_available_min_B":min(x[1] for x in data["host"]),
            "io_read_B":sum(v["read_B"] for v in summary.values()),
            "io_write_B":sum(v["write_B"] for v in summary.values()),
            "oom_kill":sum(v["oom_kill"] for v in summary.values())}


@contextmanager
def observe(docker_command,container_ids,folder,variant):
    processes={}
    result={}
    data={"columns":["epoch_ms","memory_current_B","anon_B","file_B"],"target_interval_s":0.5,
          "containers":{},"host":[]}
    finished=threading.Event()
    def sample_host():
        while not finished.is_set():
            data["host"].append([time.time_ns()//1000000,available()])
            finished.wait(0.5)

    def launch(role):
        p=subprocess.Popen([*docker_command,"exec","--interactive","--user","ade",container_ids[role],
                            "python3","-u","-c",READER],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE,text=True,encoding="utf-8")
        processes[role]=p
        if p.stdout.readline().strip()!="ready":
            raise RuntimeError(f"Ressourcenleser {role}: {p.stderr.read()[-500:]}")

    def collect(role):
        p=processes[role]
        stdout,errors=p.communicate("end\n",timeout=30)
        if p.returncode:
            raise RuntimeError(f"Ressourcenmessung {role}: {errors[-500:]}")
        data["containers"][role]=json.loads(stdout)

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(launch,container_ids))
            for p in processes.values():
                p.stdin.write("measure\n")
                p.stdin.flush()
            if any(p.stdout.readline().strip()!="measuring" for p in processes.values()):
                raise RuntimeError("Fehler beim Start der Ressourcenmessung")
            sampler=threading.Thread(target=sample_host,daemon=True)
            sampler.start()
            try:
                yield result
            finally:
                finished.set()
                sampler.join()
                list(pool.map(collect,processes))
                data["host"].append([time.time_ns()//1000000,available()])
                result.update(compact(data))
                target=folder/(variant+"-ressourcen.json")
                target.write_text(json.dumps({**data,"summary":result},separators=(",",":"))+"\n",encoding="utf-8")
    finally:
        for p in processes.values():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
