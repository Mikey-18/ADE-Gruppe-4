"""Kleine unabhängige Kontrollen, keine Performance-Zeitnahme."""
import argparse
import lzma
import os
import tempfile
import time
import uuid
from pathlib import Path
from basis import IMG,base,bind,environment,guard,lock,logged,require_budget
from quellen import HERE,ROOT,check,read,save,sha
from dockerjobs import run,BUDGETS

def projektion(dest):
    """Zwei echte KV8-Formate. Komprimierung auf dem Host, Parser im Mess-Image."""
    examples = HERE / "Beispiele"
    dest.mkdir(parents=True, exist_ok=True)
    for name, spec in read(examples / "projektion.json").items():
        raw=examples/name
        check(sha(raw)==spec["sha256"], "Veränderte Kontrollprobe "+name)
        with tempfile.TemporaryDirectory(dir=dest) as td:
            archive=Path(td)/"test.xz"
            archive.write_bytes(lzma.compress(raw.read_bytes(),preset=1))
            target=Path(td)/"ziel"
            target.mkdir()
            if os.name!="nt":
                os.chmod(td,0o755)
                os.chmod(target,0o777)
            cmd=base(f"ade-probe-{uuid.uuid4().hex[:10]}",1,1)+bind(archive,"/archiv.xz")+bind(target,"/ziel",False)
            cmd+=["--entrypoint","python3",IMG,"-u","/code/aufbereitung.py",spec["day"],str(raw.stat().st_size)]
            logged(cmd,dest/(name+".log"),120)
            got=read(target/"eingabe.json")
            check(got["updates"]==spec["updates"] and sorted(got["missing_optional_headers"])==spec["missing"]
                  and got["canonical_sha256"]==spec["canonical_sha256"],"Rohdatenprüfung fehlgeschlagen: "+name)
            save(dest/(name+".json"),got)
            print("Parser",name,got['updates'],"Zeilen OK",flush=True)

def kontrolliere(variant,engines=("duck","spark"),dest=None):
    if dest is None:dest=ROOT/"Kontrollen"/(variant+"-"+str(time.time_ns()))
    fixtures=HERE/"Beispiele"
    projektion(dest/"Parser")
    truth=read(fixtures/"extra"/"soll.json")
    jobs=[dict(key=k,dates=v["dates"],files=v['files']) for k,v in truth.items()]
    print("Kontrolle",dest,flush=True)
    timings={}
    for eng in engines:
        piece=dest/eng/"teil"
        print(eng,"Teilstände",flush=True)
        r_teil=run(eng,"teil",variant,jobs,fixtures,piece,mini=True)
        more=[]
        for k,r in truth.items():
            fs=sorted(f.relative_to(piece).as_posix() for f in piece.glob(f"*/{k}-teile/partday=*/*.parquet"))
            check(fs,k+" Teilergebnisse fehlen")
            more.append(dict(key=k,files=fs))
        print(eng,"Profil",flush=True)
        r_prof=run(eng,"profil",variant,more,piece,dest/eng/"profil",mini=True)
        timings[eng]=dict(teil_sql_s=r_teil["sql_s"],profil_sql_s=r_prof["sql_s"],
                          sql_s=round(r_teil["sql_s"]+r_prof["sql_s"],4),
                          mit_start_s=round(r_teil["wall_s"]+r_prof["wall_s"],4))
        for k,meta in truth.items():
            got=read(dest/eng/"profil"/"prozess"/(k+"-profil.json"))
            ref=read(fixtures/"auszug.json")["rows"] if k=="klein" else read(fixtures/"extra"/(k+".json"))
            if got["rows"]!=ref:
                print("Unerwartet:",list(set(map(tuple,got["rows"]))-set(map(tuple,ref)))[:3])
                print("Fehlt:",list(set(map(tuple,ref))-set(map(tuple,got["rows"])))[:3])
                raise ValueError("Ergebnis abweichend: "+k)
            check(got["sha256"]==meta["sha256"],k+" SHA-256")
            print(k,meta['rows'],"Zeilen OK",flush=True)
    save(dest/"bestanden.json",dict(variant=variant,engines=list(engines),referenzen=truth,zeiten=timings))
    return dest

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("modus",choices=BUDGETS)
    ap.add_argument("--system",choices=["duck","spark"])
    ap.add_argument("--dest",type=Path)
    args=ap.parse_args()
    from quellen import SETTINGS
    if not SETTINGS.is_file() and not os.getenv("ADE_IMAGE"):
        raise SystemExit("Bitte zuerst python ade.py einrichten (oder python ade.py demo) ausführen.")
    try:
        with lock("aktiv"):
            guard(2 if args.modus=="sparsam" else 4, reserve=1)
            require_budget(environment(True),args.modus,mini=True)
            guard(2 if args.modus=="sparsam" else 4, reserve=1)
            kontrolliere(args.modus,[args.system] if args.system else ("duck","spark"),dest=args.dest)
    except (ValueError,RuntimeError,OSError) as exc:
        raise SystemExit(str(exc)) from exc
