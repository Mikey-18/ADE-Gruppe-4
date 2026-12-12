"""Prepare the local Docker image and a reproducible excerpt of three real KV8 archive days."""
from pathlib import Path
import hashlib
import json
import lzma
import re
import shutil
import urllib.request

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
IMAGE = ROOT / "image"
PACKAGES = IMAGE / "pakete"
SCRIPTS = PROJECT / "Skripte"
ARCHIVES = PROJECT / "Daten"
DOWNLOADS = Path.home() / "Documents/ChatGPT/ADE/ADE-Downloads"
KIT = Path("E:/ADE-Ausweichrouten/Berechnungen/Cluster/input")
SOURCE = "https://cloud-images.ubuntu.com/releases/noble/release-20261017/ubuntu-24.04-server-cloudimg-amd64-root.tar.xz"
BASE_HASH = "ec6972af8ea2bd05c55299d204e5ae3f91769b84cfaec7395639d236a39f9a03"
PROGRAMS = {
    "ausfall_cassandra.py": "d88b0ef3a2af024184427cc536458ce02872f7d95caa722eb18b63c23c73a47a",
    "kv8-worker": "bc8dad32d4887ce6da26eb17535f9223de28db50f5fc2dee3d88655c1729be72",
    "kv8_cluster.py": "4ca6949b29f5d2e8c4fe8f9ed4e7ca7f938bcf9b97249005932ca1ba286e9b43",
    "messen.py": "98fcb9a7e68946c966156b6c12d8c4fa5123b0e3134649a2d50cadb29625ef1b",
    "profil.py": "c4482d97e239cc958189d9a4cf5113af264513ffc5383ef6e96385a58b3624d0",
    "stufen.py": "1d6f94ad959a5cf90857865453659a1e9a94ef4e284152bd6842e9815e24f393",
    "abruf.py": "bf49706225305ee88313eace09a0a84f7f2ff82b04a4cae928604558c144abfc",
}
HEADER = re.compile(rb"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?[+-]\d\d:\d\d,,")
MIB = 1024**2

def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()

def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".writing")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                   newline="\n" if path.name=="software.json" else None)
    tmp.replace(path)

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def prepare_image():
    PACKAGES.mkdir(parents=True, exist_ok=True)
    base = PACKAGES / "ubuntu-root.tar.xz"
    if not base.is_file():
        temp = base.with_suffix(".download")
        with urllib.request.urlopen(SOURCE, timeout=120) as response, temp.open("wb") as target:
            shutil.copyfileobj(response, target, 4*MIB)
        if sha(temp) != BASE_HASH:
            raise ValueError("Prüfsumme des Ubuntu-Downloads weicht ab")
        temp.replace(base)
    if sha(base) != BASE_HASH:
        raise ValueError(f"Prüfsumme {base}")
    hashes = {base.name: BASE_HASH}
    sources = {
        "java.tgz": (DOWNLOADS / "temurin-17-linux-x64.tar.gz", "0b0ac5eab6db6abaec68c9913bcddb31321e5da411c45073d520d9c125e6f7b4"),
        "cassandra.tgz": (DOWNLOADS / "apache-cassandra-5.0.9-bin.tar.gz", "eee1460b47ebe188a29521207230617f22aad7f9e1674f5ea454f10c8f344d61"),
        "python-runtime.tar": (KIT / "python-runtime.tar", "2f9e35333b36a62c5dc77e185d897000505ffc2650bdfa4667493f73618af827"),
    }
    for name, (source, expected) in sources.items():
        dest = PACKAGES / name
        if not dest.is_file() or sha(dest) != expected:
            temp = dest.with_suffix(".part")
            shutil.copyfile(source, temp)
            if sha(temp) != expected:
                raise ValueError(f"Prüfsumme {source}")
            temp.replace(dest)
        hashes[name] = expected
    programs = IMAGE / "programme"
    programs.mkdir(exist_ok=True)
    for name, expected in PROGRAMS.items():
        source, dest = SCRIPTS / name, programs / name
        if not dest.is_file():
            shutil.copyfile(source, dest)
        hashes[name] = sha(dest)
        if hashes[name] != expected:
            raise ValueError(f"Abweichender Programmstand: {name}")
    for name in ("Dockerfile", "rolle.sh", "cassandra_konfiguration.py"):
        hashes[name] = sha(IMAGE / name)
    save(ROOT / "Setup" / "software.json", {"ubuntu_url": SOURCE, "sha256": hashes})
    return hashes

def archives():
    records = load(ROOT / "Eingaben" / "archivtage.json")
    if [r["day"] for r in records] != ["2024-07-14", "2024-07-15", "2024-07-16"]:
        raise ValueError("Archivtage weichen ab")
    for r in records:
        source = ARCHIVES / r["filename"]
        if source.stat().st_size != r["xz_bytes"] or sha(source) != r["sha256_xz"]:
            raise ValueError(f"Archiv weicht ab: {source}")
    return records

def excerpt(records):
    dest = ROOT / "Eingaben" / "ausschnitt"
    parts_dir = dest / "input"
    parts_dir.mkdir(parents=True, exist_ok=True)
    manifests = []
    for r in records:
        parts = []
        with lzma.open(ARCHIVES / r["filename"]) as stream:
            line = stream.readline()
            for index in range(3):
                if not HEADER.match(line):
                    raise ValueError("Ungültige Meldungsgrenze")
                data = bytearray(line)
                data.extend(stream.read(4*MIB))
                if not data.endswith(b"\n"):
                    data.extend(stream.readline())
                line = stream.readline()
                while line and not HEADER.match(line):
                    data.extend(line)
                    line = stream.readline()
                name = f"{r['day']}-{index:03}.raw"
                (parts_dir / name).write_bytes(data)
                parts.append({"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        manifests.append({"day": r["day"], "source": r["url"], "sha256_xz": r["sha256_xz"],
                          "complete_stream": False, "raw_bytes": sum(x["bytes"] for x in parts), "parts": parts})
    save(dest / "eingabeteile.json", manifests)
    return dest

if __name__ == "__main__":
    prepare_image()
    print("Softwarepakete und Decoder geprüft.")
