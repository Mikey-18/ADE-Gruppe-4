"""Gemeinsame Grenzen, lokale Docker-Engine und Prozesssperre. Keine Änderung an WSL."""
import contextlib
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from quellen import HERE, ROOT, CONFIG, check, GiB

TAG = "ade-gruppe4-kv8:2.0.1-4.0.1"
IMG = os.environ.get("ADE_IMAGE") or CONFIG.get("image") or TAG
CONTEXT = os.environ.get("ADE_DOCKER_CONTEXT") or ("desktop-linux" if os.name == "nt" else "")
DOCKER = ["docker"] + (["--context", CONTEXT] if CONTEXT else [])
TMP = ["--tmpfs", "/tmp:rw,exec,nosuid,mode=1777,size=768m", "-e", "HOME=/tmp",
       "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "TZ=Europe/Amsterdam",
       "-e", "SPARK_LOCAL_DIRS=/scratch/spark", "--workdir", "/tmp"]
INPUT = ROOT / "Parquet"
LOG = ROOT / "Protokoll"


def command(argv, timeout=60):
    return subprocess.check_output(argv, encoding="utf-8", errors="replace", timeout=timeout).strip()


def _docker_search_dirs():
    dirs = []
    if os.name == "nt":
        try:
            import winreg
            for hive, subkey in (
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                (winreg.HKEY_CURRENT_USER, r"Environment"),
            ):
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        raw_path, _ = winreg.QueryValueEx(key, "Path")
                    for entry in raw_path.split(";"):
                        expanded = os.path.expandvars(entry.strip().strip('"'))
                        if expanded and "docker" in expanded.lower():
                            dirs.append(expanded)
                except OSError:
                    pass
        except ImportError:
            pass
        for env_var, tail in (
            ("ProgramFiles", Path("Docker") / "Docker" / "resources" / "bin"),
            ("ProgramFiles(x86)", Path("Docker") / "Docker" / "resources" / "bin"),
            ("LOCALAPPDATA", Path("Programs") / "Docker" / "Docker" / "resources" / "bin"),
            ("ProgramData", Path("DockerDesktop") / "version-bin"),
        ):
            base_dir = os.environ.get(env_var)
            if base_dir:
                dirs.append(str(Path(base_dir) / tail))
        dirs.append(r"C:\Program Files\Docker\Docker\resources\bin")
    elif sys.platform == "darwin":
        dirs.extend([
            "/Applications/Docker.app/Contents/Resources/bin",
            "/usr/local/bin",
            "/opt/homebrew/bin",
            str(Path.home() / ".docker" / "bin"),
        ])
    else:
        dirs.extend(["/usr/local/bin", "/usr/bin", "/snap/bin"])
    seen = set()
    result = []
    for d in dirs:
        norm = os.path.normcase(os.path.normpath(d))
        if norm not in seen and Path(d).is_dir():
            seen.add(norm)
            result.append(d)
    return result


def find_docker():
    found = shutil.which("docker")
    if found:
        return found
    extra = _docker_search_dirs()
    if not extra:
        return None
    found = shutil.which("docker", path=os.pathsep.join(extra))
    if not found:
        return None
    docker_dir = str(Path(found).parent)
    current = os.environ.get("PATH", "")
    parts = [p for p in current.split(os.pathsep) if p]
    norm_parts = {os.path.normcase(os.path.normpath(p)) for p in parts}
    prepend = [d for d in [docker_dir, *extra] if os.path.normcase(os.path.normpath(d)) not in norm_parts]
    if prepend:
        os.environ["PATH"] = os.pathsep.join(prepend + parts)
    return found


def _inspect_endpoint(quiet=False):
    if os.environ.get("DOCKER_HOST") and not CONTEXT:
        return os.environ["DOCKER_HOST"]
    kwargs = {"stderr": subprocess.DEVNULL} if quiet else {}
    return subprocess.check_output(
        DOCKER + ["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
        encoding="utf-8", errors="replace", timeout=60, **kwargs,
    ).strip()


def server(start=False, require_amd64=False):
    global CONTEXT
    if not find_docker():
        raise RuntimeError(
            "Docker fehlt. Benötigt werden Docker Desktop mit Linux-Containern oder Docker Engine. "
            "(Falls Docker Desktop gerade erst installiert wurde, bitte Docker Desktop einmal öffnen oder Windows neu anmelden.)"
        )
    try:
        endpoint = _inspect_endpoint(quiet=bool(not os.environ.get("ADE_DOCKER_CONTEXT") and CONTEXT))
    except (subprocess.SubprocessError, OSError):
        if not os.environ.get("ADE_DOCKER_CONTEXT") and CONTEXT:
            CONTEXT = ""
            DOCKER[:] = ["docker"]
            endpoint = _inspect_endpoint()
        else:
            raise
    check(endpoint.startswith(("npipe://", "unix://")), "Die Messung benötigt einen lokalen Docker-Kontext.")
    probe = DOCKER + ["info", "--format",
        "{{.ServerVersion}}|{{.KernelVersion}}|{{.NCPU}}|{{.MemTotal}}|{{.OSType}}|{{.Architecture}}"]
    try:
        version = subprocess.check_output(probe, encoding="utf-8", stderr=subprocess.PIPE, timeout=25).strip()
    except (subprocess.SubprocessError, OSError) as exc:
        if start and os.name == "nt" and CONTEXT in ("desktop-linux", ""):
            print("Docker Desktop läuft noch nicht – starte Docker Desktop (kann bis zu 2 Minuten dauern) ...", flush=True)
            try:
                subprocess.run(["docker", "desktop", "start", "--timeout", "150"], check=True, timeout=180)
            except (subprocess.SubprocessError, OSError) as start_exc:
                raise RuntimeError(
                    "Docker Desktop konnte nicht automatisch gestartet werden. "
                    "Bei einer Erstinstallation bitte Docker Desktop einmal manuell öffnen, Lizenzbedingungen akzeptieren "
                    "(Anmeldung kann übersprungen werden), ggf. nach WSL-2-Aktivierung Windows neu starten, "
                    "kurz warten bis 'Engine running' angezeigt wird und den Befehl erneut ausführen."
                ) from start_exc
            if not os.environ.get("ADE_DOCKER_CONTEXT") and not CONTEXT:
                CONTEXT = "desktop-linux"
                DOCKER[:] = ["docker", "--context", CONTEXT]
            print("Warte auf Docker Linux-Engine ...", flush=True)
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                try:
                    return server(False, require_amd64=require_amd64)
                except RuntimeError:
                    time.sleep(3)
        raise RuntimeError(
            "Docker läuft nicht oder die Linux-Engine ist noch nicht bereit. "
            "Bitte Docker Desktop öffnen (bei Erstinstallation Lizenzbedingungen bestätigen und kurz auf 'Engine running' warten) "
            "und den Befehl wiederholen."
        ) from exc
    ver, kernel, cores, mem, platform, arch = version.split("|")
    check(platform == "linux",
          "Die Laufzeitumgebung benötigt Linux-Container (in Docker Desktop auf Linux-Container umschalten).")
    if require_amd64:
        check(arch in ("x86_64", "amd64"),
              "Die offline geprüften Referenzpakete benötigen Linux-Container auf x86-64. "
              "Ohne --offline-pakete baut 'python ade.py einrichten' automatisch ein Standard-Image.")
    else:
        check(arch in ("x86_64", "amd64", "aarch64", "arm64"),
              f"Nicht unterstützte Container-Architektur: {arch}.")
    if os.name == "nt" and "wsl2" not in kernel.lower():
        print("Hinweis: Docker läuft ohne WSL-2-Backend. Für Referenzmessungen wird WSL 2 empfohlen.", flush=True)
    return dict(kernel=kernel, docker=ver, vcpus=int(cores), ram_B=int(mem), arch=arch)


def resolve_image(ref):
    find_docker()
    check(bool(ref) and not ref.startswith("-") and not any(c.isspace() for c in ref), "Image-Bezeichnung prüfen.")
    try:
        return subprocess.check_output(
            DOCKER + ["image", "inspect", "--format", "{{.Id}}", ref],
            encoding="utf-8", errors="replace", stderr=subprocess.DEVNULL, timeout=30,
        ).strip()
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("Das Laufzeit-Image fehlt. Zuerst python ade.py einrichten ausführen.") from exc


def environment(start=False):
    machine = server(start)
    # MemTotal einer 4-GiB-Docker-/WSL-VM liegt wegen Kernel-Reservierung bei ca. 3,7–3,85 GiB.
    check(machine["vcpus"] >= 2 and machine["ram_B"] >= (4 - 0.6) * GiB,
          "Für den kleinsten Modus mindestens 2 vCPU und 4 GiB für Docker bereitstellen.")
    return dict(**machine, image=resolve_image(IMG))


def require_budget(machine, variant, mini=False):
    # MemTotal der WSL-VM ist etwas kleiner als das konfigurierte Limit.
    vcpu, gib = {"sparsam": (2, 4), "gross": (6, 10), "verteilt": (8, 12)}[variant]
    if mini:
        vcpu = 2
        if variant == "gross":
            gib = 6
    check(machine["vcpus"] >= vcpu and machine["ram_B"] >= (gib - 0.6) * GiB,
          f"{variant} braucht ca. {vcpu} vCPU und {gib} GiB im Docker-Host. "
          f"Vorhanden: {machine['vcpus']} vCPU, {machine['ram_B']/GiB:.1f} GiB.")


def ram():
    if os.name == "nt":
        class S(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("use", ctypes.c_ulong)] + [
                (s, ctypes.c_ulonglong) for s in ("total", "free", "a", "b", "c", "d", "e")]
        s = S()
        s.size = ctypes.sizeof(s)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            raise ctypes.WinError()
        return s.free
    if sys.platform.startswith("linux"):
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    return None


def disk_free(path=ROOT):
    p = Path(path).resolve()
    while not p.exists() and p.parent != p:
        p = p.parent
    return shutil.disk_usage(p).free


def guard(required_gib=3, reserve=35):
    check(disk_free(ROOT) >= reserve * GiB,
          f"Weniger als {reserve} GiB frei bei {ROOT}. Nach Freigabe fortsetzen.")
    free = ram()
    if free is None:
        return
    cache = 0
    floor = min(required_gib, 1.5 if reserve <= 1 else 3)
    if os.name == "nt" and floor * GiB <= free < required_gib * GiB:
        try:
            txt = command(DOCKER+["run","--rm","--pull=never","--network","none","--cpus","0.25",
                          "--memory","64m","--entrypoint","/bin/cat",IMG,"/proc/meminfo"],12)
            v = {s.split(":")[0]: int(s.split()[1])*1024 for s in txt.splitlines() if ":" in s}
            cache = max(0, v.get("Cached", 0) - v.get("Shmem", 0))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    check(free >= floor * GiB and free + cache >= required_gib * GiB,
          f"Wenig Host-RAM ({free/GiB:.1f} GiB frei, {cache/GiB:.1f} GiB Dateicache). Später fortsetzen.")


def bind(host,target,ro=True):
    path=Path(host).resolve(strict=True)
    check("," not in str(path), "Docker-Pfad enthält ein Komma. Bitte einen anderen Projekt- oder Datenordner wählen.")
    if not ro and os.name != "nt" and path.is_dir():
        # Unter Linux mit sudo/root (UID 0) oder fremdem Image-UID braucht Container-User 'ade' Schreibrecht.
        if hasattr(os, "getuid") and os.getuid() == 0:
            with contextlib.suppress(OSError):
                if (path.parent.stat().st_mode & 0o777) == 0o700:
                    os.chmod(path.parent, 0o755)
                os.chmod(path, 0o777)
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
            print(f.read().decode("utf8","replace"),flush=True)
        raise RuntimeError(f"Fehler {rc}, siehe {logfile}")
    return round(time.monotonic()-start,4)


@contextlib.contextmanager
def lock(name):
    p = ROOT / (name + ".lock")
    ROOT.mkdir(parents=True, exist_ok=True)
    with p.open("a+b") as f:
        if f.tell() == 0:
            f.write(b"x")
            f.flush()
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            acquire = lambda: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            release = lambda: msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            release = lambda: fcntl.flock(f, fcntl.LOCK_UN)
        try:
            acquire()
        except OSError as exc:
            raise RuntimeError("Ein weiterer Lauf ist aktiv.") from exc
        try:
            yield
        finally:
            f.seek(0)
            release()
