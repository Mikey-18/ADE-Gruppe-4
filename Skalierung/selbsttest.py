"""Nur lokale Metadaten- und Wiederanlauftests. Keine Netzwerk- oder Docker-Aufrufe."""
import argparse
import contextlib
import csv
from datetime import date,timedelta
from pathlib import Path
import tempfile
import hashlib
from unittest.mock import patch
import unittest
import io
import sys
import start
from quellen import read,save,sha,window,WINDOWS

class Planung(unittest.TestCase):
    def test_tage_und_bytes(self):
        for k,days,count,raw in (("woche",7,7,156304429927),("monat",30,30,642828012381),
                 ("jahr",366,366,9624657231544),("sechs",2192,2142,57131095505698)):
            rows,scope=window(k)
            self.assertEqual((scope["kalendertage"],len(rows),scope["roh_B"]),(days,count,raw))
        self.assertEqual((len(scope["fehlend"]),len(scope["defekt"])),(42,8))
    def test_auswertung(self):
        valid=['x','a','b','c',1,0,0,0,1,1,0,0,0,0,0,0]
        start.same('x',[valid],[valid])
        invalid=valid[:]
        invalid[8]=0
        with self.assertRaises(ValueError):start.same('x',[valid],[invalid])
        with self.assertRaises(ValueError):start.same('x',[invalid],[invalid])
        with self.assertRaises(ValueError):start.same('x',[valid,valid],[valid,valid])
    def test_rollierend(self):
        # Acht Mini-Tage, zwei Blöcke, ein Fehler, Fortsetzung. Keine echten sechs Jahre.
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            root=Path(tmp)
            data=root/"daten";arch=root/"arch";out=root/"out"
            arch.mkdir()
            labels=[(date(2019,1,1)+timedelta(days=i)).isoformat() for i in range(8)]
            for k,v in (("INPUT",data),("ARCH",arch),("RESULT",out),
                        ("environment",lambda start:{"image":"test","vcpus":8,"ram_B":12*2**30}),("guard",lambda *a:None),
                        ("local",lambda row: arch/(row["day"]+".xz") if (arch/(row["day"]+".xz")).is_file() else None),
                        ("window",lambda key:([{"day":d} for d in labels],{"roh_B":80})),
                        ("ram",lambda: 12345)):
                stack.enter_context(patch.object(start,k,v))
            initial=arch/(labels[0]+".xz")
            initial.write_bytes(b"schuetzen")
            def prepare(row,speed):
                day=row["day"];folder=data/day
                if folder.is_dir():return read(folder/"ok.json"),True
                source=arch/(day+".xz")
                if not source.exists():source.write_bytes(b"neu")
                folder.mkdir(parents=True)
                payload=folder/"x.parquet";payload.write_bytes(b"x")
                obj=dict(day=day,updates=3,raw_B=10,parquet_B=1,messages=1,short=0,wall_s=1,dates=[day],
                        source=dict(sha256=sha(source),fetch_s=1),
                        parts=[dict(name=payload.name,sha256=sha(payload))])
                save(folder/"ok.json",obj)
                return obj,False
            stack.enter_context(patch.object(start,"prepare",prepare))
            calls=[]
            def run(engine,phase,variant,jobs,inp,dest):
                calls.append((engine,phase,len(jobs)))
                if len(calls)==2:raise RuntimeError("Simulierte Unterbrechung")
                times=[]
                for task in jobs:
                    d=task["key"]
                    if phase=="teil":
                        piece=dest/"prozess"/(d+"-teile")/("partday="+d)
                        piece.mkdir(parents=True)
                        (piece/"x.parquet").write_bytes(b"stand")
                    else:
                        save(dest/"prozess"/(d+"-profil.json"),dict(columns=start.KEYS+start.COUNTS,
                          rows=[[d,"Betreiber","Linie","Bus",1,0,0,0,1,0,0,1,1,1,0,0]]))
                    times.append(dict(key=d,rows=1,wall_s=1,cpu_s=1,anon_B=2,used_updates=3,
                                      read_B=1,write_B=1,scratch_B=0,duck_peak_tmp_B=0,duck_spill_B=0))
                obj=dict(sql_s=1,wall_s=2,cpu_s=1,phase=phase,reports=[dict(version="dummy",jobs=times,
                    events=dict(tasks=2,shuffle_write_B=0,disk_spill_B=0))])
                save(dest/"fertig.json",obj)
                return obj
            stack.enter_context(patch.object(start,"run",run))
            a=argparse.Namespace(zeitraum="sechs",modus="sparsam",runde=1,stunden=0,rate="6M")
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError,"Simulierte Unterbrechung"):start.measure(a)
                start.measure(a)
                start.measure(a)
            self.assertEqual(len(calls),9)
            self.assertEqual(calls.count(('duck','teil',7)),1)
            self.assertEqual(initial.read_bytes(),b"schuetzen")
            self.assertEqual(len(list(arch.glob("*.xz"))),1)
            self.assertEqual(len(list(data.iterdir())),0)
            res=read(start.launcher("sechs","sparsam",1)/"ergebnis.json")
            self.assertEqual(res["profile_rows"],8)
            self.assertEqual(res["daten"]["used"],24)
if __name__=="__main__":unittest.main(verbosity=2)
