"""Im Docker-Gateway auf den vorhandenen Zwischenständen die gemeinsame Grundgesamtheit bilden."""
from pathlib import Path
import json
import sys
sys.path.insert(0,"/var/lib/ade/work/kv8-mehrtag")
from messen import attach,duck
from profil import merged

def main(folder):
    maps=folder/"maps-0"
    inputs=sorted(maps.glob("*.parquet"))
    if len(inputs)!=64:
        raise ValueError(f"{len(inputs)} statt 64 Parquet-Teile")
    db=duck()
    try:
        db.execute("PRAGMA disable_progress_bar")
        attach(db,maps)
        # One stop key appears in several parts and can only be classified after the merge.
        rows=db.execute(f"""
            SELECT split_part(stop_key,'~',2) AS opday, mode, w30, w15, actual, COUNT(*) AS n
            FROM ({merged('parts')}) AS stops
            WHERE plan_min=plan_max AND cancelled=0 AND actual>=0 AND w15>=0 AND w30>=0
            GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5
        """).fetchall()
        print(json.dumps({"columns":["opday","mode","w30","w15","actual","n"],"rows":rows,
                          "parts":len(inputs)},ensure_ascii=True))
    finally:
        db.close()

if __name__=="__main__":
    main(Path(sys.argv[1]))
