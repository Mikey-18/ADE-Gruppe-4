"""Lokaler KV8-Vergleich auf einer gemeinsamen WSL-2-VM von Docker Desktop."""
import argparse
import configparser
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid
from vorbereiten import ROOT, ARCHIVES, archives, excerpt, load, prepare_image, save

DOCKER = [shutil.which("docker") or r"C:\Program Files\Docker\Docker\resources\bin\docker.exe", "--context", "desktop-linux"]
APP = "/var/lib/ade/work/kv8-mehrtag"
WORKERS = ["worker1", "worker2", "worker3"]
CASS = ["cassandra1", "cassandra2", "cassandra3"]
DEFAULT_ENV = os.environ.copy()

def docker(*args, env=None, log=None, timeout=3600):
    proc = subprocess.run([*DOCKER, *args], cwd=ROOT, env=env or DEFAULT_ENV, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    if log is not None:
        log.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    if proc.returncode:
        raise RuntimeError(f"{' '.join(args[:7])}: " + (proc.stderr or proc.stdout)[-2400:])
    return proc.stdout.strip()

def compose(*args, **kwargs):
    return docker("compose", "--profile", "abruf", *args, **kwargs)

def node(role, *args, user="ade", **kwargs):
    return compose("exec", "-T", "--user", user, "-e", "HOME=/home/ade", role, *args, **kwargs)

def read_wsl_settings():
    path = Path.home() / ".wslconfig"
    raw = path.read_bytes()
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    config = configparser.ConfigParser(interpolation=None)
    config.read_string(raw.decode(encoding))
    settings = config["wsl2"]
    memory = re.fullmatch(r"(\d+)\s*(GB|MB)", settings.get("memory", "").strip(), re.I)
    if not memory:
        raise RuntimeError("Das WSL-Speicherlimit fehlt in .wslconfig.")
    scale = 1024**3 if memory.group(2).upper() == "GB" else 1024**2
    swap = settings.get("swapFile", "").strip().replace("\\\\", "\\")
    return settings.getint("processors"), int(memory.group(1))*scale, swap

def status():
    endpoint = docker("context", "inspect", "desktop-linux", "--format", "{{.Endpoints.docker.Host}}")
    if endpoint.lower() != "npipe:////./pipe/dockerdesktoplinuxengine":
        raise RuntimeError(f"Unerwarteter Docker-Endpunkt {endpoint}")
    info = json.loads(docker("info", "--format", "{{json .}}"))
    kernel = info["KernelVersion"]
    if info["OSType"] != "linux" or not all(s in kernel.lower() for s in ("microsoft", "wsl2")):
        raise RuntimeError(f"Docker Desktop muss den WSL-2-Kernel verwenden. Gemeldet wurde {kernel}.")
    listing = subprocess.run(["wsl.exe","--list","--running","--quiet"],check=True,capture_output=True,timeout=20).stdout
    text = listing.decode("utf-16le" if b"\x00" in listing else "utf-8-sig").strip("\ufeff")
    if "docker-desktop" not in text.split():
        raise RuntimeError("Die WSL-Distribution docker-desktop ist nicht gestartet.")
    cpus, maximum, swap = read_wsl_settings()
    if cpus != 8 or maximum != 12*1024**3 or info["NCPU"] != 8 or not 11*1024**3 <= info["MemTotal"] <= maximum:
        raise RuntimeError("Für den Versuch sind 8 vCPU und bis zu 12 GiB WSL-RAM vorgesehen. Prüfe .wslconfig und die aktive Engine.")
    prefs = load(Path(os.environ["APPDATA"])/"Docker/settings-store.json")
    keys = {k.lower(): v for k,v in prefs.items()}
    disk_dir = Path(keys.get("customwsldistrodir") or Path(os.environ["LOCALAPPDATA"])/"Docker/wsl")
    disk = (disk_dir/"disk/docker_data.vhdx").resolve()
    if not disk.is_file() or disk.drive.upper() != "E:":
        raise RuntimeError(f"Der Docker-Datenträger muss auf E: liegen. Gefunden: {disk}")
    if not swap or Path(swap).resolve().drive.upper() != "E:":
        raise RuntimeError("Setze swapFile unter [wsl2] auf einen Pfad auf E:.")
    return {"backend":"wsl2", "distribution":"docker-desktop", "kernel":kernel,
            "docker":info["ServerVersion"], "cpus":cpus, "ram_limit_bytes":maximum, "ram_sichtbar_bytes":info["MemTotal"],
            "docker_datentraeger":str(disk), "datentraeger_dateigroesse_bytes":disk.stat().st_size,
            "wsl_swap":swap, "host_frei_E_bytes":shutil.disk_usage(ROOT).free, "endpunkt":endpoint}

def check_cluster(roles):
    expected = {f"192.168.248.{5+int(role[-1])}" for role in roles}
    code = "import urllib.request;print(urllib.request.urlopen('http://192.168.248.2:8080/json/',timeout=4).read().decode())"
    end = time.monotonic()+120
    last = ""
    while time.monotonic() < end:
        try:
            master = json.loads(node("gateway","python3","-c",code,timeout=10))
            alive = [w for w in master["workers"] if w["state"]=="ALIVE"]
            if {w["host"] for w in alive} == expected and all(w["cores"]==2 for w in alive):
                return sorted([{"host":w["host"], "cores":w["cores"], "memory_mib":w["memory"]} for w in alive],
                              key=lambda w:w["host"])
            last = str([(w.get("host"),w.get("state")) for w in master["workers"]])
        except (RuntimeError, ValueError, KeyError) as err:
            last = str(err)
        time.sleep(2)
    raise RuntimeError(f"Spark-Worker fehlen: {last}")

def running_services():
    return set(compose("ps","--status","running","--services").splitlines())

def snapshot(roles):
    running = running_services()
    if running != set(roles):
        raise RuntimeError(f"Aktive Container {sorted(running)}, erwartet {sorted(roles)}")
    ids = compose("ps","-q",*roles).splitlines()
    containers = json.loads(docker("inspect",*ids))
    checks = []
    def inspect_role(c):
        role = c["Config"]["Labels"]["com.docker.compose.service"]
        hdr = c["HostConfig"]
        command = c["Config"]["Cmd"][0]
        if command != roles[role] or hdr["NanoCpus"] != 2_000_000_000 or hdr["Memory"]!=3*1024**3 or hdr["MemorySwap"]!=hdr["Memory"]:
            raise RuntimeError(f"Unpassende Rolle oder Ressourcengrenzen bei {role}")
        boot = node(role,"cat","/proc/sys/kernel/random/boot_id",timeout=10)
        mounts = {m["Destination"]:m.get("Name") for m in c["Mounts"] if m["Type"]=="volume"}
        expected = {"/zustand"} if command=="cassandra" else {"/versuch","/scratch"}
        if not expected.issubset(mounts):
            raise RuntimeError(f"Fehlendes Datenvolume bei {role}: {mounts}")
        return {"dienst":role, "rolle":command, "cpu":2, "ram_bytes":hdr["Memory"],
                "kernel_boot_id":boot, "volumes":mounts}
    with ThreadPoolExecutor(max_workers=4) as pool:
        checks = sorted(pool.map(inspect_role,containers),key=lambda c:c["dienst"])
    if len({c["kernel_boot_id"] for c in checks})!=1:
        raise RuntimeError("Die gemessenen Container teilen nicht dieselbe Kernel-Instanz.")
    return {"aktive_container":checks}

def activate(engine, workers):
    spark = engine=="spark"
    roles = {"gateway":"gateway" if spark else "steuerung"}
    roles.update({w:"worker" if spark else "duckdb" for w in workers})
    env = {**DEFAULT_ENV,"ADE_GATEWAY_ROLE":roles["gateway"],"ADE_WORKER_ROLE":"worker" if spark else "duckdb"}
    excess = running_services()-set(roles)
    if excess:
        compose("stop",*sorted(excess),timeout=190)
    compose("up","-d","--no-build",*roles,env=env,timeout=180)
    state = snapshot(roles)
    if spark:
        state["spark_worker"] = check_cluster(workers)
    return state

def start():
    state = status()
    prepare_image()
    compose("build","gateway",log=ROOT/"Setup"/"image-build-letzter.log",timeout=1200)
    state["start"] = activate("bereit",[])
    state["image_id"] = docker("image","inspect","ade-kv8:ubuntu24-wsl2-v1","--format","{{.Id}}")
    return state

def copy_in(local, remote):
    docker("cp", os.path.relpath(local, ROOT), compose("ps", "-q", "gateway") + ":" + remote, timeout=1200)

def copy_out(remote, local):
    docker("cp", compose("ps", "-q", "gateway") + ":" + remote, os.path.relpath(local, ROOT), timeout=600)

def stage(mode, folder):
    records = archives()
    base = "/versuch/eingaben-" + mode
    node("gateway", "mkdir", "-p", base+"/input", base+"/archive", base+"/runs")
    if mode == "funktion":
        example = excerpt(records)
        copy_in(example/"eingabeteile.json", base+"/eingabeteile.json")
        for piece in sorted((example/"input").glob("*.raw")):
            copy_in(piece, base+"/input/"+piece.name)
    else:
        inputfile = ROOT/"Eingaben"/"archivtage.json"
        copy_in(inputfile, base+"/eingaben.json")
        for row in records:
            copy_in(ARCHIVES/row["filename"], base+"/archive/"+row["filename"])
        node("gateway", "python3", APP+"/stufen.py", base, log=folder/"entpacken.log", timeout=3600)
    copy_out(base+"/eingabeteile.json", folder/"eingabeteile.json")
    manifests = load(folder/"eingabeteile.json")
    # Verify the exact bytes that the four engines will read from the Linux volume.
    verify = ("import hashlib,json,pathlib,sys; p=pathlib.Path(sys.argv[1]); "
              "parts=[x for d in json.loads((p/'eingabeteile.json').read_text()) for x in d['parts']]; "
              "\nfor x in parts:\n with (p/'input'/x['name']).open('rb') as f:\n"
              "  if hashlib.file_digest(f,'sha256').hexdigest()!=x['sha256']: raise ValueError(x['name'])")
    node("gateway","python3","-c",verify,base,timeout=1800)
    return base, sum(r["raw_bytes"] for r in manifests)

def compute(variant, base, remote, folder):
    node("gateway","mkdir","-p",remote)
    def execute(role, kind, i=0):
        out = node(role, "python3", "-u", APP+"/messen.py", base, remote, kind, str(i),
                   log=folder/f"{kind}-{i}.log", timeout=7200)
        return json.loads(out.splitlines()[-1])
    start_s = time.perf_counter()
    if variant == "duck3":
        with ThreadPoolExecutor(3) as pool:
            maps = list(pool.map(lambda i: execute(WORKERS[i], "duck3-map", i),range(3)))
        result = execute("gateway","duck3-finish")
        for counter in ["rows_read","with_plan","headers","unsupported_headers","envelopes","partial_stop_keys","native_cpu_s"]:
            result[counter] = sum(m[counter] for m in maps)
        result["hosts"] = sorted({h for m in maps for h in m["hosts"]})
        result["maps"] = maps
    else:
        result = execute("worker3" if variant == "duck1" else "gateway",variant)
    result["wall_s"] = time.perf_counter() - start_s
    result["variant"] = variant
    if len(result["hosts"]) != (3 if variant.endswith("3") else 1):
        raise RuntimeError(f"Rechenarbeit lief auf unerwarteten Knoten: {variant}, {result['hosts']}")
    copy_out(remote+"/profil.json",folder/f"{variant}-profil.json")
    print(f"{variant}: {result['rows_read']:,} Meldungszeilen, {result['profile_rows']} Profilzeilen, {result['wall_s']:.1f} s", flush=True)
    return result

def cass_ready(count, env):
    end = time.monotonic()+240
    last = ""
    while time.monotonic()<end:
        try:
            last = compose("exec","-T","--user","ade","-e","CASSANDRA_CONF=/zustand/conf","cassandra1",
                           "/opt/ade/cassandra/bin/nodetool","status",env=env,timeout=18)
            nodes = re.findall(r"^UN\s+(192\.168\.248\.\d+)\s", last, flags=re.MULTILINE)
            if set(nodes) == {f"192.168.248.{i}" for i in range(3,3+count)}:
                probe = "import socket,sys; [socket.create_connection((ip,9042),2).close() for ip in sys.argv[1:]]"
                node("gateway", "python3", "-c", probe, *nodes, timeout=12)
                return last
        except (RuntimeError, subprocess.TimeoutExpired) as err:
            last = str(err)
        time.sleep(3)
    raise RuntimeError(f"Cassandra-Knoten nicht bereit: {last[-600:]}")

BUILDS = ("duck1","spark1","duck3","spark3")
LOOKUPS = ("abruf-duckdb","abruf-spark","abruf-cassandra")
CONTROL = {
    "funktion": (70422, 802, "55b030e161c7ee5a12117bb7056c272146cb1e7854c6aeb04257588b8cdef2b0"),
    "drei-tage": (151254522, 4209, "9e8224df6ae145ddec165867d0c3e42c44545cffbdd0e08a3202215567209db3"),
}

def new_run(mode):
    tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ").lower()+"-"+mode
    folder = ROOT/"Ergebnisse"/tag
    folder.mkdir(parents=True)
    state = start()
    save(folder/"umgebung.json",state)
    shutil.copyfile(ROOT/"Setup/software.json",folder/"software.json")
    t0 = time.perf_counter()
    base, size = stage(mode, folder)
    report = {"lauf":tag, "umfang":mode, "backend":state["backend"], "eingabe_im_container":base, "rohbytes":size,
              "staging_s":time.perf_counter()-t0, "aufbau":[], "abruf":[], "profil_identisch":False,
              "abruf_abgeschlossen":False, "abruf_identisch":False}
    save(folder/"vergleich.json",report)
    print(f"Eingabe bereit: {size:,} Bytes",flush=True)
    return tag

def build_profile(phase, report, folder):
    engine = "spark" if phase.startswith("spark") else "duckdb"
    workers = WORKERS if phase.endswith("3") else ["worker3"]
    topology = activate(engine,workers)
    base, tag = report["eingabe_im_container"], report["lauf"]
    remote = f"{base}/runs/{tag}/{tag}-{phase}-{uuid.uuid4().hex[:8]}"
    result = compute(phase,base,remote,folder)
    if {h.removeprefix("ade-") for h in result["hosts"]} != set(workers):
        raise ValueError(f"Tatsächlich rechnende Worker stimmen nicht mit der Topologie überein: {result['hosts']}")
    if result["input_raw_B"]!=report["rohbytes"]:
        raise ValueError(f"Eingabegröße weicht bei {phase} ab")
    control = CONTROL[report["umfang"]]
    if (result["rows_read"],result["profile_rows"],result["sha256"])!=control:
        raise ValueError(f"Abweichung vom archivierten Kontrollprofil bei {phase}")
    current = load(folder/f"{phase}-profil.json")
    if report["aufbau"]:
        first = report["aufbau"][0]["variant"]
        if current != load(folder/f"{first}-profil.json"):
            raise ValueError(f"Spalten, Schlüssel oder Zähler unterscheiden sich bei {phase} und {first}")
    result.update(topologie=topology, ordner_im_container=remote)
    report["aufbau"].append(result)
    report["profile_sha256"] = result["sha256"]
    report["profil_identisch"] = len(report["aufbau"])==len(BUILDS)

def lookup(engine, profile, folder):
    role = "worker3" if engine=="duckdb" else "gateway"
    name = f"abruf-{engine}.json"
    remote = profile["ordner_im_container"]+"/"+name
    node(role,"python3","-u",APP+"/abruf.py",profile["ordner_im_container"]+"/profil.json",engine,remote,
         log=folder/f"abruf-{engine}.log",timeout=1200)
    copy_out(remote,folder/name)
    return load(folder/name)

def lookup_cassandra(profile, folder):
    activate("bereit",[])
    # An interrupted import must use fresh volumes on retry.
    volumes = folder.name+"-"+uuid.uuid4().hex[:8]
    env = {**DEFAULT_ENV,"ADE_CASS_LAUF":volumes}
    try:
        for i, member in enumerate(CASS,start=1):
            compose("up","-d","--no-build",member,env=env,timeout=120)
            membership = cass_ready(i,env)
        (folder/"cassandra-knoten.txt").write_text(membership+"\n",encoding="utf-8")
        roles = {"gateway":"steuerung", **{c:"cassandra" for c in CASS}}
        topology = snapshot(roles)
        result = lookup("cassandra",profile,folder)
        if result["rf"]!=2 or len(result["nodes"])!=3 or len(result["replicas"])!=2:
            raise ValueError("Unerwartete Cassandra-Topologie")
        return result,topology
    finally:
        compose("stop",*CASS,env=env,timeout=190)

def query_profile(engine, report, folder):
    if not report["profil_identisch"]:
        raise ValueError("Vor den Abfragen müssen vier identische Profile vorliegen.")
    source = next(r for r in report["aufbau"] if r["variant"]=="duck1")
    if engine=="cassandra":
        result,topology = lookup_cassandra(source,folder)
    else:
        topology = activate(engine,WORKERS if engine=="spark" else ["worker3"])
        result = lookup(engine,source,folder)
    if result["profile_sha256"]!=source["sha256"] or result["rows_verified"]!=source["profile_rows"]:
        raise ValueError(f"{engine} hat ein abweichendes Gesamtprofil gelesen.")
    for previous in report["abruf"]:
        if any(result[k]!=previous[k] for k in ("key","range","lookup_rows")):
            raise ValueError(f"Die Antwort von {engine} weicht ab.")
    result["topologie"] = topology
    report["abruf"].append(result)
    done = len(report["abruf"])==len(LOOKUPS)
    report.update(abruf_identisch=done,abruf_abgeschlossen=done)
    print(f"Abruf {engine}: {result['rows_verified']} Profilzeilen geprüft, {len(result['lookup_rows'])} Tageswerte",flush=True)

def step(tag, phase):
    if not re.fullmatch(r"[0-9]{8}t[0-9]{12}z-(funktion|drei-tage)",tag):
        raise ValueError("Bitte die Laufkennung aus dem Ergebnisordner verwenden.")
    folder = ROOT/"Ergebnisse"/tag
    report = load(folder/"vergleich.json")
    done = {r["variant"] for r in report["aufbau"]} | {"abruf-"+r["engine"] for r in report["abruf"]}
    if phase in done:
        print(f"{phase} ist für diesen Lauf bereits geprüft.",flush=True)
        return
    if phase in BUILDS:
        build_profile(phase,report,folder)
    else:
        query_profile(phase.removeprefix("abruf-"),report,folder)
    save(folder/"vergleich.json",report)

@contextmanager
def lock():
    path = ROOT/"Setup"/"versuch.lock"
    with path.open("a+b") as f:
        if path.stat().st_size==0:
            f.write(b"0"); f.flush()
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as err:
            raise RuntimeError("Eine andere Docker-Messung läuft bereits.") from err
        try:
            yield
        finally:
            f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="aktion",required=True)
    for action in ("status","start","stop","funktion","drei-tage"):
        cli.add_parser(action)
    manual = cli.add_parser("neu",help="Umgebung und Eingaben für einen Handlauf vorbereiten")
    manual.add_argument("umfang",choices=CONTROL)
    manual = cli.add_parser("schritt",help="Eine Aufbau- oder Abfragephase durchführen")
    manual.add_argument("lauf")
    manual.add_argument("phase",choices=(*BUILDS,*LOOKUPS))
    args = parser.parse_args()
    action = args.aktion
    if action=="status":
        print(json.dumps(status(),ensure_ascii=False,indent=2))
        print(compose("ps","-a"))
    else:
        with lock():
            if action=="start":
                print(json.dumps(start(),ensure_ascii=False,indent=2))
            elif action=="stop":
                compose("stop",timeout=240)
            elif action=="neu":
                print(new_run(args.umfang),flush=True)
            elif action=="schritt":
                status()
                step(args.lauf,args.phase)
            else:
                status()
                try:
                    tag = new_run(action)
                    for phase in (*BUILDS,*LOOKUPS):
                        print(f"Starte {phase}",flush=True)
                        step(tag,phase)
                    print("Ergebnisdatei:",ROOT/"Ergebnisse"/tag/"vergleich.json",flush=True)
                finally:
                    compose("stop",timeout=240)
