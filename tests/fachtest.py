"""Optionale Linux-Fachprüfung in einer vorhandenen Python-Umgebung, ohne Docker.
Benötigt dieselben Pakete wie das Image. Keine Messung, keine Downloads, keine Datenbankdienste.
"""
from pathlib import Path
import lzma
import os
import sys
import tempfile

sys.dont_write_bytecode=True
CODE=Path(__file__).resolve().parents[1]/"Skalierung"
sys.path.insert(0,str(CODE))
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
os.environ["SPARK_LOCAL_IP"]="127.0.0.1"
os.environ["PYSPARK_PYTHON"]=sys.executable
os.environ["PYSPARK_SUBMIT_ARGS"]="--driver-memory 512m pyspark-shell"

from zeit import KEYS, COUNTS, FINAL, state_query
from quellen import check, read, sha
from aufbereitung import project
from arbeit import digest
import duckdb
import pyarrow.parquet as pq
from pyspark.sql import SparkSession

EX=CODE/"Beispiele"


def inputs(tmp):
    samples={}
    for name,spec in read(EX/"projektion.json").items():
        raw=EX/name
        check(sha(raw)==spec["sha256"],name)
        source=tmp/(name+".xz")
        source.write_bytes(lzma.compress(raw.read_bytes(),preset=1))
        out=tmp/name
        out.mkdir()
        project(source,spec["day"],raw.stat().st_size,out)
        got=read(out/"eingabe.json")
        check(got["updates"]==spec["updates"] and sorted(got["missing_optional_headers"])==spec["missing"]
              and got["canonical_sha256"]==spec["canonical_sha256"],"Rohzeilen "+name)
        path=out/got["parts"][0]["name"]
        for field in spec["missing"]:
            col=pq.read_table(path,columns=[field],use_threads=False).column(0)
            check(col.null_count==spec["updates"],"Fehlendes Feld "+field)
        samples[name]=([str(path)],got["dates"])
    for key,spec in read(EX/"extra"/"soll.json").items():
        samples[key]=([str(EX/a) for a in spec["files"]],spec["dates"])
    return samples


def check_rows(key, rows):
    expected=read(EX/"extra"/"soll.json")
    if key=="warnmeldungen.raw":
        key="kontrolle"
    if key in expected:
        check(len(rows)==expected[key]["rows"] and digest(rows)==expected[key]["sha256"],key)
    else:
        check(bool(rows) and all(r[3]=="Unknown" for r in rows),key)


def norm(data):
    return sorted([*map(str,r[:4]),*map(int,r[4:])] for r in data)


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        files=inputs(tmp)
        reference={}
        with duckdb.connect(config={"threads":1,"memory_limit":"384MiB","temp_directory":str(tmp/"spill")}) as db:
            db.execute("SET TimeZone='Europe/Amsterdam'")
            for key,(paths,dates) in files.items():
                db.read_parquet(paths,hive_partitioning=False).create_view("kv8",replace=True)
                db.execute("CREATE OR REPLACE TEMP VIEW staende AS "+state_query("duck",dates))
                cur=db.execute(FINAL)
                check([x[0] for x in cur.description]==KEYS+COUNTS,"DuckDB-Spalten")
                reference[key]=norm(cur.fetchall())
                check_rows(key,reference[key])
                print("DuckDB",key,len(reference[key]),"OK",flush=True)
        spark=(SparkSession.builder.master("local[1]").appName("KV8-Fachtest")
               .config("spark.ui.enabled","false").config("spark.ui.showConsoleProgress","false")
               .config("spark.sql.session.timeZone","Europe/Amsterdam")
               .config("spark.sql.shuffle.partitions","2").config("spark.driver.host","127.0.0.1")
               .config("spark.driver.bindAddress","127.0.0.1").config("spark.sql.warehouse.dir",str(tmp/"sql"))
               .config("spark.driver.extraJavaOptions","-XX:ActiveProcessorCount=1").getOrCreate())
        try:
            spark.sparkContext.setLogLevel("ERROR")
            for key,(paths,dates) in files.items():
                spark.read.parquet(*paths).createOrReplaceTempView("kv8")
                spark.sql(state_query("spark",dates)).createOrReplaceTempView("staende")
                cur=spark.sql(FINAL)
                check(cur.columns==KEYS+COUNTS,"Spark-Spalten")
                rows=norm(cur.collect())
                check_rows(key,rows)
                check(rows==reference[key],"Unterschied "+key)
                print("Spark",key,len(rows),"OK",flush=True)
        finally:
            spark.stop()


if __name__=="__main__":
    main()
