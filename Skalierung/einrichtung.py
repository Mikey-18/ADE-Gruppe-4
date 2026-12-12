"""Reproduzierbares Docker-Setup mit drei festgelegten Laufzeitpaketen."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

from basis import DOCKER, TAG, bind, command, disk_free, guard, lock, resolve_image, server
from quellen import BASE, HERE, REPO, ROOT, SETTINGS, GiB, check, read, save, sha

BUILD = REPO / "docker"
PACKAGES = read(BUILD / "pakete.json")


def verify(file, meta):
    if not file.is_file() or file.stat().st_size != meta["size"] or sha(file) != meta["sha256"]:
        raise ValueError(f"{file}: Größe oder SHA-256 stimmt nicht. Die vorhandene Datei separat prüfen.")


def obtain(folder):
    """Erst unter zufälligem Namen speichern. Keine vorhandene Fremddatei ersetzen."""
    folder.mkdir(parents=True, exist_ok=True)
    missing = sum(meta["size"] for name, meta in PACKAGES.items() if not (folder / name).exists())
    check(disk_free(folder) > missing + 256 * 2**20, "Zu wenig Platz für die Laufzeitpakete.")
    for name, meta in PACKAGES.items():
        dest = folder / name
        if not dest.exists():
            tmp = folder / f"{name}.{uuid.uuid4().hex}.partial"
            try:
                print(f"Lade {name} ({meta['size']/1e6:.0f} MB)", flush=True)
                if "url" in meta:
                    curl = "curl.exe" if os.name == "nt" else "curl"
                    subprocess.run([curl, "--disable", "--fail", "--location", "--proto", "=https",
                                    "--proto-redir", "=https", "--retry", "3", "--connect-timeout", "25",
                                    "--progress-bar", "--output", str(tmp), meta["url"]], check=True)
                else:
                    result = None
                    if shutil.which("gh"):
                        result = subprocess.run(["gh", "release", "download", meta["tag"], "--repo",
                                                 meta["repo"], "--pattern", name, "--output", str(tmp)])
                    if result is None or result.returncode:
                        raise RuntimeError(
                            "GitHub-Zugriff fehlt. Mit gh auth login anmelden oder im Browser das Paket unter "
                            f"https://github.com/{meta['repo']}/releases/tag/{meta['tag']} herunterladen, "
                            f"unter {dest} speichern und den Befehl wiederholen.")
                verify(tmp, meta)
                check(not dest.exists(), f"Datei wurde parallel angelegt: {dest}")
                tmp.rename(dest)
            finally:
                tmp.unlink(missing_ok=True)
        else:
            verify(dest, meta)
        print(f"SHA-256 OK  {name}", flush=True)
    return folder


def build(folder):
    # Der Build-Kontext enthält selbst dann nur die erlaubten Dateien,
    # wenn jemand mit --pakete auf einen größeren Downloadordner zeigt.
    uid = os.getuid() if hasattr(os, "getuid") and os.getuid() > 0 else 1699
    check(disk_free(BASE) > 2 * GiB, f"Zu wenig Speicherplatz für die Einrichtung auf {BASE}.")
    with tempfile.TemporaryDirectory(prefix="ade-build-", dir=BASE) as tmp:
        stage = Path(tmp)
        for name in PACKAGES:
            try:
                os.link(folder / name, stage / name)
            except OSError:
                shutil.copyfile(folder / name, stage / name)
        shutil.copyfile(BUILD / "Dockerfile", stage / "Dockerfile")
        print("Baue das Linux-Image. Dieser Schritt lädt keine Verkehrsdaten.", flush=True)
        subprocess.run(DOCKER + ["build", "--platform=linux/amd64", "--network=none", "--load",
                                  "--build-arg", f"ADE_UID={uid}", "-t", TAG, str(stage)], check=True)
    return resolve_image(TAG)


def probe(image):
    # Auch ein lokal übergebenes Image muss den Test bestehen.
    script = """
import json,shutil,subprocess,sys
from pathlib import Path
from zoneinfo import ZoneInfo
import duckdb,pyarrow,pyspark
assert sys.version_info[:2] == (3,12)
assert (duckdb.__version__,pyspark.__version__,pyarrow.__version__) == ('2.0.1','4.0.1','20.0.0')
assert shutil.which('xz') and ZoneInfo('Europe/Amsterdam')
assert 'version "17.' in subprocess.check_output(
    ['java','-XX:ActiveProcessorCount=1','-version'],stderr=subprocess.STDOUT,text=True)
assert Path('/code/teilstand.sql').is_file()
Path('/ziel/test').write_text('ok')
print('Python',sys.version.split()[0], 'Java 17, DuckDB',duckdb.__version__,'Spark',pyspark.__version__,'PyArrow',pyarrow.__version__)
"""
    with tempfile.TemporaryDirectory(prefix="ade-probe-", dir=BASE) as tmp:
        argv = DOCKER + ["run", "--rm", "--pull=never", "--network=none", "--user", "ade",
                         "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                         "--cpus=1", "--memory=512m", "--memory-swap=512m",
                         "--tmpfs", "/tmp:rw,size=64m,mode=1777", "-e", "HOME=/tmp",
                         "-e", "PYTHONDONTWRITEBYTECODE=1"] + bind(HERE, "/code") + bind(tmp, "/ziel", False)
        print(command(argv + ["--entrypoint", "python3", image, "-c", script], 100))
        check((Path(tmp) / "test").read_text() == "ok", "Docker kann den Datenordner nicht beschreiben.")


def setup(args):
    folder = Path(args.pakete).expanduser().resolve() if args.pakete else BASE / "Pakete"
    print("Datenordner:", BASE)
    if args.nur_pakete:
        check(not args.image, "--nur-pakete und --image schließen sich aus.")
        obtain(folder)
        print("Nur die Pakete geprüft. Kein Docker-Start, keine Konfigurationsänderung.")
        return
    check(not (args.pakete and args.image), "Entweder --image oder --pakete angeben.")
    with lock("aktiv"):
        guard(2, reserve=1)
        machine = server(start=True)
        guard(2, reserve=1)
        print("Docker", machine["docker"], machine["kernel"], machine["vcpus"], "vCPU,", round(machine["ram_B"]/GiB, 1), "GiB")
        img = resolve_image(args.image) if args.image else build(obtain(folder))
        probe(img)
        save(SETTINGS, {"basis": str(BASE), "image": img})
        print("Einrichtung abgeschlossen. Image-ID", img)
        print("Nächster Schritt: python ade.py test sparsam")


if __name__ == "__main__":
    import argparse
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pakete")
    parser.add_argument("--image")
    parser.add_argument("--nur-pakete", action="store_true")
    try:
        setup(parser.parse_args())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Einrichtung abgebrochen: {exc}")
