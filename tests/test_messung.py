from pathlib import Path
import collections
import itertools
import json
import sys
import unittest

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"image/programme"))
import abruf
from warnfaelle import criteria,expected,make_parts
from messen import duck_metrics, digest


class Checks(unittest.TestCase):
    def test_duckdb_2(self):
        actual=duck_metrics({"system":{"peak_buffer_memory":3,"peak_temp_dir_size":0,"total_bytes_spilled":20},
                             "query":{"total_time":1.5}})
        self.assertEqual([actual[k] for k in ("peak_buffer_memory_B","peak_temp_dir_size_B","total_bytes_spilled_B")],[3,0,20])
        self.assertEqual(actual["profiled_sql_s"],1.5)

    def test_legacy_and_missing(self):
        metric=duck_metrics({"system_peak_buffer_memory":10,"system_peak_temp_dir_size":2})
        self.assertIsNone(metric["total_bytes_spilled_B"])
        with self.assertRaisesRegex(ValueError,"peak_temp_dir_size"):
            duck_metrics({"system":{"peak_buffer_memory":0}})

    def test_control_cases(self):
        cases=criteria()["cases"]
        self.assertEqual({tuple(x["warn30_warn15_late"]) for x in cases},set(itertools.product([0,1],repeat=3)))
        for h in ("30","15"):
            self.assertEqual(collections.Counter(c["expected"+h] for c in cases),{"TP":2,"FP":2,"FN":2,"TN":2})
        self.assertEqual(digest(expected()),"937981c1005c54eb4fdd31952930c0fc58346faf5a2a9d89a658944474cf7890")
        folder=make_parts()
        manifest=json.loads((folder/"eingabeteile.json").read_text())
        self.assertEqual(len(manifest[0]["parts"]),22)

    def test_same_mix_when_rows_permuted(self):
        rows=[[d,"A",str(i),["Bus","Tram"][i%2],1,0,0,0,1,1,0,0,1,0,0,1]
              for d in ("2024-07-14","2024-07-15","2024-07-16") for i in range(60)]
        a=abruf.requests(rows)
        b=abruf.requests(rows[::-1])
        self.assertEqual(list(a.items()),list(b.items()))
        self.assertEqual(len(a),48)
        self.assertEqual({k[-1] for k in a},{"Bus","Tram"})
        k=next(iter(a))
        results=abruf.benchmark(lambda key:a[key],rows,k,a[k])
        self.assertEqual(collections.Counter(results["mix"]["sequence"]),{i:2 for i in range(48)})
        for n in ("1","8"):
            self.assertEqual(results["mix"]["latency"][n]["queries"],96)
            self.assertEqual(results["latency"][n]["queries"],32)
        with self.assertRaises(ValueError):
            abruf.benchmark(lambda key:[],rows,k,a[k])


if __name__=="__main__":
    unittest.main()
