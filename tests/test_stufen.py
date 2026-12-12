"""Regression tests for the XZ -> raw staging boundary, before any engine starts."""
from pathlib import Path
import tempfile
import hashlib
import unittest
from unittest.mock import patch
import json
import lzma
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"image/programme"))
import stufen


class Staging(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name)
        self.parts=self.root/"input"
        self.parts.mkdir()
        (self.root/"archive").mkdir()
        self.source=self.root/"archive"/"day.xz"
        self.raw=b"".join(f'2024-07-15 05:12:{i:02}.123456+02:00,,"message {i}\nbody"\n'.encode() for i in range(8))
        data=lzma.compress(self.raw)
        self.source.write_bytes(data)
        self.rec={"day":"2024-07-15","raw_bytes":len(self.raw),"sha256_xz":hashlib.sha256(data).hexdigest(),
                  "filename":"day.xz"}
        self.manifest=self.parts/"2024-07-15.json"
        made=self.stage("created")
        self.paths=[self.parts/p["name"] for p in made["parts"]]
        self.assertGreater(len(self.paths),2)

    def stage(self, mode):
        with patch.object(stufen,"TARGET",72),patch.object(stufen,"BLOCK",21):
            report=stufen.stage(self.root,self.rec)
        self.assertEqual(report["stage_mode"],mode)
        joined=b""
        for p in report["parts"]:
            data=(self.parts/p["name"]).read_bytes()
            self.assertTrue(stufen.HEADER.match(data))
            self.assertEqual(hashlib.sha256(data).hexdigest(),p["sha256"])
            joined+=data
        self.assertEqual(joined,self.raw)
        self.assertEqual(hashlib.sha256(joined).hexdigest(),report["sha256_raw"])
        return report

    def test_intact(self):
        self.stage("reused")

    def test_missing(self):
        self.paths[1].unlink()
        self.stage("rebuilt")
        self.stage("reused")

    def test_short(self):
        self.paths[1].write_bytes(b"x")
        self.stage("rebuilt")

    def test_same_size_corrupt(self):
        self.paths[1].write_bytes(b"x"*self.paths[1].stat().st_size)
        self.stage("rebuilt")

    def test_bad_manifest(self):
        self.manifest.write_bytes(b"{")
        self.stage("rebuilt")

    def test_missing_manifest(self):
        self.manifest.unlink()
        self.stage("created")

    def test_swap_parts(self):
        meta=json.loads(self.manifest.read_text())
        meta["parts"].reverse()
        self.manifest.write_text(json.dumps(meta))
        self.stage("rebuilt")

    def test_corrupt_source_fails_closed(self):
        old=self.manifest.read_bytes()
        self.paths[1].unlink()
        self.source.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError,"Prüfsumme"):
            self.stage("rebuilt")
        self.assertEqual(self.manifest.read_bytes(),old)
        self.assertFalse(self.paths[1].exists())


if __name__=="__main__":
    unittest.main()
