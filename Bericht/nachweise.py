"""Nachweispaket aus einer expliziten Auswahl erstellen und vollständig zurücklesen."""
from pathlib import Path
import hashlib
import re
import sys
import zipfile
from dokumentieren import STEM,load_data
from pruefen import BASE,OUT,sha,read


NAME="ADE-KV8-Docker-WSL2-Nachweise-2026-12-12.zip"
PREP="20261212-vorbereitung"
OLD="20261211t084127444229z-funktion"
PREFIX="ADE-KV8-Docker-WSL2/"
SECRETS=re.compile(rb"-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----|gh[oprsu]_[0-9A-Za-z]{30,}|github_pat_[0-9A-Za-z_]{40,}|https?://[^/\s@:]+:[^/\s@]+@",re.I)


def paths(d):
    fixed=["README.md","Anleitung.md","Team-Setup.ps1","compose.yaml",".gitattributes",".gitignore",
           "vorbereiten.py","versuch.py","warnfaelle.py","versuchsreihe.py","ressourcen.py",
           "image/Dockerfile","image/rolle.sh","image/.dockerignore","image/cassandra_konfiguration.py",
           "image/programme/kv8-worker","Setup/software.json","Eingaben/archivtage.json",
           "Eingaben/ausschnitt/eingabeteile.json","src/kv8.cc","Messplan/zeitannahmen-20261212.json",
           "tests/warnmeldungen.raw","tests/warnfaelle.json","Bericht/auswertung.json",
           f"Bericht/{STEM}.md",f"Bericht/{STEM}.pdf","Bericht/abruf.csv","Bericht/warnungen.csv",
           "Bericht/budget.csv","Bericht/messungen.csv","Kontrollen/budget.yaml",
           "Kontrollen/Referenz/rohkontrolle.py","Kontrollen/Referenz/pruefung-drei-tage.json"]
    files={BASE/n for n in fixed}
    for pattern in ("tests/test_*.py","image/programme/*.py","Eingaben/ausschnitt/input/2024-07-*.raw",
                    "Kontrollen/*.py","Bericht/*.py"):
        files.update(BASE.glob(pattern))
    for folder in (d["tag"],d["control"],d["pilot"],PREP,OLD):
        if not re.fullmatch(r"[a-z0-9-]+",folder):raise ValueError("Ordner")
        for p in (BASE/"Ergebnisse"/folder).rglob("*"):
            if p.is_file() and p.suffix in (".json",".log",".txt",".py"):
                files.add(p)
    for p in files:
        if not p.is_file() or p.is_symlink() or p.stat().st_size>8*2**20 or not p.resolve().is_relative_to(BASE):
            raise ValueError(f"Unerwartete Datei {p}")
    return sorted(files,key=lambda p:p.relative_to(BASE).as_posix())


def verify(target):
    with zipfile.ZipFile(target,"r") as z:
        names=z.namelist()
        if z.testzip() is not None or len(names)!=len(set(names)):
            raise ValueError("Archiv unvollständig")
        checks=z.read(PREFIX+"SHA256SUMS.txt").decode("utf-8").splitlines()
        expected={PREFIX+"SHA256SUMS.txt"}
        for row in checks:
            h,rel=row.split("  ",1)
            key=PREFIX+rel
            if key in expected or ".." in Path(rel).parts or Path(rel).is_absolute():
                raise ValueError(key)
            expected.add(key)
            if hashlib.sha256(z.read(key)).hexdigest()!=h:raise ValueError(rel)
        if expected!=set(names):raise ValueError("Dateiliste weicht ab")
        print(len(checks),"Dateien mit Prüfsummen bestätigt.")


def main():
    if len(sys.argv)>1:
        verify(Path(sys.argv[1]))
        return
    d=load_data()
    parent=BASE/"Ergebnisse"/d["tag"]
    files=paths(d)
    source=read(parent/"plan.json")["source_hashes"]
    checks={p.relative_to(BASE).as_posix():sha(p) for p in files}
    if not all(checks.get(k)==v for k,v in source.items()):raise ValueError("Stand der Messprogramme")
    out=parent/NAME
    tmp=out.with_suffix(".writing")
    with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files:
            if p.suffix not in (".pdf",".raw") and SECRETS.search(p.read_bytes()):
                raise ValueError("Auffällige Zugangsdaten in "+p.name)
            z.write(p,PREFIX+p.relative_to(BASE).as_posix())
        z.writestr(PREFIX+"SHA256SUMS.txt","".join(f"{h}  {n}\n" for n,h in checks.items()))
    verify(tmp)
    tmp.replace(out)
    print(out,out.stat().st_size,sha(out))


if __name__=="__main__":
    main()
