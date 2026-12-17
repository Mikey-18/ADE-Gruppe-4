"""Nur Metadaten und lokale Prüfdaten. Keine Container, Paketmanager oder externen Dienste."""
import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO/"Skalierung")]
import ade
import austausch
import basis
import einrichtung
import nacht
import quellen
import start
from selbsttest import Planung  # Auch Wiederanlauf nach einem simulierten Abbruch prüfen.

REFERENCE = REPO / "Nachweis"/"woche-sparsam-r01"
SMALL = REPO / "Skalierung"/"Beispiele"


class Team(unittest.TestCase):
    def test_no_default_start(self):
        with tempfile.TemporaryDirectory() as td, patch.object(start,"RESULT",Path(td)), \
                patch("ade.child",side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ade.main([]),0)
        self.assertIn("Referenz im Git",out.getvalue())
        self.assertIn("Nachweis im Git",out.getvalue())
        self.assertIn("Kein Messlauf",out.getvalue())

    def test_all_twelve_plans_without_processes(self):
        with patch.object(subprocess,"call",side_effect=AssertionError):
            for key in quellen.WINDOWS:
                for mode in ade.BUDGETS:
                    argv=["nacht.py",key,mode,"8","1","--plan"]
                    with self.subTest(key=key,mode=mode),patch.object(sys,"argv",argv),contextlib.redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(nacht.main(),0)
                        self.assertIn("Kein Download",out.getvalue())

    def test_cli_round_and_storage(self):
        with patch("ade.child",return_value=0) as call:
            ade.main(["lauf","jahr","verteilt","--plan","--rollierend","--runde","2","--stunden","4"])
            call.assert_called_once_with("nacht.py","jahr","verteilt",4.0,2,"--plan","--rollierend")
        for extra in [["--runde","0"],["--runde","100"],["--stunden","-1"],["--stunden","nan"]]:
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                ade.parse(["lauf","monat","gross",*extra])

    def test_independent_offline_data_dir(self):
        with tempfile.TemporaryDirectory() as root:
            data=Path(root)/"Freier Ordner mit Leerzeichen"
            env={**os.environ,"ADE_BASIS":str(data),"PYTHONUTF8":"1"}
            p=subprocess.run([sys.executable,"-B",str(REPO/"ade.py"),"plan"],cwd=root,env=env,
                             capture_output=True,encoding="utf-8",check=True,timeout=45)
            self.assertIn(str(data),p.stdout)
            self.assertFalse(data.exists())

    def test_runtime_budget(self):
        for variant in ade.BUDGETS:
            basis.require_budget({"vcpus":8,"ram_B":12544802816},variant)
        with patch("basis.server",return_value={"vcpus":2,"ram_B":int(3.75*quellen.GiB),"docker":"29","kernel":"linux","arch":"x86_64"}), \
                patch("basis.resolve_image",return_value="sha256:test"):
            self.assertEqual(basis.environment()["image"],"sha256:test")
        with tempfile.TemporaryDirectory() as td:
            fake_bin = Path(td)
            exe = fake_bin / ("docker.exe" if os.name == "nt" else "docker")
            exe.write_bytes(b"")
            if os.name != "nt":
                os.chmod(exe, 0o755)
            with patch.dict(os.environ, {"PATH": ""}, clear=False), \
                    patch("basis._docker_search_dirs", return_value=[str(fake_bin)]):
                found = basis.find_docker()
                self.assertIsNotNone(found)
                self.assertEqual(Path(found).resolve(), exe.resolve())
                self.assertIn(str(fake_bin), os.environ["PATH"])
        with self.assertRaises(ValueError):
            basis.require_budget({"vcpus":2,"ram_B":4*quellen.GiB},"verteilt")
        with patch("basis.disk_free",return_value=34*quellen.GiB),self.assertRaises(ValueError):
            basis.guard()

    def test_lock(self):
        with tempfile.TemporaryDirectory() as directory,patch("basis.ROOT",Path(directory)):
            with basis.lock("probe"),self.assertRaises(RuntimeError):
                with basis.lock("probe"):
                    pass
            with basis.lock("probe"):
                pass

    def test_verified_files_only(self):
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/"test.xz"
            a.write_bytes(b"abc")
            meta={"size":3,"sha256":hashlib.sha256(b"abc").hexdigest()}
            einrichtung.verify(a,meta)
            a.write_bytes(b"abd")
            with self.assertRaises(ValueError):
                einrichtung.verify(a,meta)

    def test_skip_existing_archive(self):
        payload=b"\xfd7zXZ\x00test"
        day="2024-07-14"
        row=dict(day=day,url=quellen.url(day),xz_bytes=len(payload),raw_bytes=42,
                 reference=hashlib.sha256(payload).hexdigest())
        with tempfile.TemporaryDirectory() as td,patch("quellen.ARCH",Path(td)),patch("quellen.BASE",Path(td)):
            f=Path(td)/(day+".xz")
            f.write_bytes(payload)
            with patch.object(subprocess,"run",side_effect=AssertionError):
                self.assertEqual(quellen.fetch(row)[1]["download_B"],0)
                f.write_bytes(payload[:-1]+b"0")
                with self.assertRaises(ValueError):
                    quellen.fetch(row)

    def test_fixture_selection(self):
        truth=quellen.read(SMALL/"extra"/"soll.json")
        self.assertEqual(quellen.read(SMALL/"auszug.json")["updates"],70422)
        self.assertEqual(truth["klein"]["rows"],802)
        for key,meta in truth.items():
            ref=(quellen.read(SMALL/"auszug.json")["rows"] if key=="klein"
                 else quellen.read(SMALL/"extra"/(key+".json")))
            self.assertEqual(len(ref),meta["rows"])
            self.assertEqual(hashlib.sha256(json.dumps(ref,separators=(",",":"),ensure_ascii=True).encode()).hexdigest(),
                             meta["sha256"])
            for rel in meta["files"]:
                raw=(SMALL/rel).read_bytes()
                self.assertEqual((raw[:4],raw[-4:]),(b"PAR1",b"PAR1"))
        for rel,expected in quellen.read(SMALL/"dateien.json").items():
            self.assertEqual(quellen.sha(SMALL/rel),expected,rel)

    def test_two_header_schemas(self):
        # Unabhängige Kontrolle mit csv.reader statt dem schnellen Zeilenparser im Container.
        wanted=("DataOwnerCode OperationDate LinePlanningNumber JourneyNumber FortifyOrderNumber "
                "UserStopOrderNumber UserStopCode TargetDepartureTime ExpectedDepartureTime "
                "RecordedDepartureTime TripStopStatus TransportType CancelledJourney CancelledCall "
                "PredictionInaccurate").split()
        for name,spec in quellen.read(SMALL/"projektion.json").items():
            self.assertEqual(quellen.sha(SMALL/name),spec["sha256"])
            result=[]
            missing=set()
            with (SMALL/name).open(encoding="utf8",newline="") as src:
                for stamp,_,msg,*trailing in csv.reader(src):
                    for line in msg.splitlines():
                        if line.startswith("\\L"):
                            names=line[2:].split("|")
                            missing.update(set(wanted)-set(names))
                        elif line and not line.startswith("\\"):
                            vals=dict(zip(names,line.split("|")))
                            result.append("|".join([spec["day"],stamp]+[vals.get(k,r"\0") for k in wanted])+"\n")
            self.assertEqual(sorted(missing),spec["missing"])
            self.assertEqual(len(result),spec["updates"])
            self.assertEqual(hashlib.sha256("".join(result).encode()).hexdigest(),spec["canonical_sha256"])

    def test_portable_export_and_damaged_profile(self):
        with tempfile.TemporaryDirectory() as td,patch("austausch.ROOT",Path(td)),contextlib.redirect_stdout(io.StringIO()):
            target=Path(td)
            name=austausch.export(REFERENCE,target)
            self.assertEqual(austausch.verify(name)["profile_rows"],9395)
            with zipfile.ZipFile(name) as z:
                self.assertEqual(len(z.namelist()),5)
                entries={n:z.read(n) for n in z.namelist()}
            entries["profil.csv"]=entries["profil.csv"]+b"x"
            other=target/"test.zip"
            with zipfile.ZipFile(other,"w") as w:
                for k,v in entries.items():
                    w.writestr(k,v)
            with self.assertRaisesRegex(ValueError,"Prüfsumme"):
                austausch.verify(other)

    def test_semantics_unchanged(self):
        frozen=quellen.read(REFERENCE/"ergebnis.json")["versuch"]["code"]
        for file in ("arbeit.py","teilstand.sql","profil.sql","zeit.py","aufbereitung.py","inventar.json"):
            self.assertEqual(quellen.sha(REPO/"Skalierung"/file),frozen[file],file)

    def test_demo_cli_and_sha_stream(self):
        with patch("ade.child",return_value=0) as call:
            self.assertEqual(ade.main(["demo","--modus","verteilt","--ohne-docker","--kein-browser"]),0)
            call.assert_called_once_with("demo.py","--modus","verteilt","--ohne-docker","--kein-browser",extra_env={})
        with patch("ade.child",return_value=0) as call:
            self.assertEqual(ade.main(["messlauf"]),0)
            call.assert_called_once_with("nacht.py")
        with patch("ade.child",return_value=0) as call:
            self.assertEqual(ade.main(["bericht","--kein-browser"]),0)
            call.assert_called_once_with("bericht.py","--kein-browser")
        self.assertEqual(quellen.sha_stream(io.BytesIO(b"abc")),hashlib.sha256(b"abc").hexdigest())
        for sh in REPO.glob("*.sh"):
            self.assertNotIn(b"\r",sh.read_bytes(),sh.name)
        for cmd in [*REPO.glob("*.cmd"),*(REPO/"Skalierung").glob("*.cmd")]:
            raw=cmd.read_bytes()
            self.assertNotIn(b"where python",raw,cmd.name)
            self.assertNotIn(b"\n",raw.replace(b"\r\n",b""),cmd.name)

    def test_html_report_generation(self):
        import bericht
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "Ergebnisbericht.html"
            bericht.generate(output=out, base_root=Path(td), mode_label="Testlauf")
            text = out.read_text(encoding="utf-8")
            for needle in ("<!DOCTYPE html>", "350.946.303", "9.395", "101,01 s", "850,63 s", "77,78 s", "506,32 s", "SortAggregate", "HTM", "Bus", "Tram"):
                self.assertIn(needle, text)
        rel_link = bericht.file_link(REPO / "Vorabgabe_Ueberblick.pdf", base_dir=REPO)
        self.assertIn('href="Vorabgabe_Ueberblick.pdf"', rel_link)
        self.assertNotIn("file://", rel_link)


if __name__=="__main__":
    unittest.main()
