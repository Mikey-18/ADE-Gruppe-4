"""Geprüfte Ergebnisse zwischen Rechnern austauschen. Keine Ausführung fremder Dateien."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import tempfile
import zipfile

from nachpruefen import check_results, inspect
from quellen import HERE, ROOT, REPO, check, read, sha

FILES = {"ergebnis.json": 2, "archivtage.json": 64, "profil.csv": 1024, "messungen.csv": 48}


def checksum(file):
    return hashlib.file_digest(file,"sha256").hexdigest()


def verify(path):
    with zipfile.ZipFile(path, "r") as z:
        names = set(FILES) | {"pruefsummen.json"}
        check(len(z.namelist()) == len(names) and set(z.namelist()) == names, "Unerwarteter ZIP-Inhalt")
        check(z.getinfo("pruefsummen.json").file_size < 4096, "Ungültige Prüfliste")
        hashes = json.loads(z.read("pruefsummen.json"))
        for key, limit in FILES.items():
            check(z.getinfo(key).file_size <= limit * (1<<20), "Datei zu groß: "+key)
            with z.open(key) as file:
                check(hashes[key] == checksum(file), "Prüfsumme abweichend: "+key)
        result = json.loads(z.read("ergebnis.json"))
        source = json.loads(z.read("archivtage.json"))
        with z.open("profil.csv") as f, io.TextIOWrapper(f, encoding="utf-8-sig", newline="") as stream:
            count,_ = check_results(result,source,stream)
    spec = result["versuch"]
    m = result["messung"]
    print(f"Geprüft: {spec['zeitraum']} / {spec['modus']} / Runde {spec['runde']}, {count} Zeilen.")
    print("DuckDB", m["duck"]["sql_s"], "s | Spark SQL", m["spark"]["sql_s"], "s")
    print("Profil SHA-256",result["sha256"])
    for f in ("arbeit.py", "aufbereitung.py", "zeit.py", "teilstand.sql", "profil.sql", "inventar.json"):
        check(spec["code"].get(f) == sha(HERE / f), "Andere Berechnung oder Datenbasis: "+f)
    if spec["zeitraum"] == "woche":
        ref=read(REPO / "Nachweis" / "woche-sparsam-r01" / "ergebnis.json")
        check(result["sha256"] == ref["sha256"], "Das Profil weicht von der Wochenreferenz ab.")
        print("Das komplette Profil stimmt mit der Wochenreferenz überein.")
    own = ROOT / "Ergebnisse"
    for other in sorted(own.glob(spec["zeitraum"]+"-*/ergebnis.json")):
        check(read(other)["sha256"] == result["sha256"], "Profil weicht von "+other.parent.name+" ab.")
        print("Profil identisch mit", other.parent.name)
    return result


def export(folder, target=None):
    if not (folder/"ergebnis.json").exists():
        raise ValueError(f"{folder.name} ist noch nicht abgeschlossen. Siehe python ade.py status.")
    result = inspect(folder)
    target = target or ROOT / "Export"
    target.mkdir(exist_ok=True, parents=True)
    suffix = result["utc"].split(".")[0].replace(":","").replace("-","")
    name = f"KV8-{folder.name}-{suffix}Z.zip"
    final = target / name
    with tempfile.TemporaryDirectory(dir=target) as td:
        path = Path(td)/name
        hashes = {n:sha(folder/n) for n in FILES}
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for n in FILES:
                z.write(folder/n,n)
            z.writestr("pruefsummen.json",json.dumps(hashes,sort_keys=True,indent=2))
        verify(path)
        if final.exists():
            with zipfile.ZipFile(final) as previous:
                check(json.loads(previous.read("pruefsummen.json")) == hashes and previous.testzip() is None,
                      "Es gibt schon einen abweichenden Export: "+str(final))
        else:
            path.rename(final)
    print("Export:",final)
    return final
