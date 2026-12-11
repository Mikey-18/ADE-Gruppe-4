"""Merge partial stop histories and derive one warning profile per service day and line."""
import hashlib
import json

STATES = (("t15","w15"),("t30","w30"),("ta","actual"),("tc","cancelled"))
KEYS = ["opday","owner","line","mode"]
COUNTS = ["stops","changed","cancel","multiday","n15","tp15","fp15","fn15","n30","tp30","fp30","fn30"]


def merged(view):
    base = ["stop_key","MIN(mode) AS mode","MIN(plan_min) AS plan_min","MAX(plan_max) AS plan_max",
            "MIN(src_min) AS src_min","MAX(src_max) AS src_max"]
    output = ["stop_key","mode","plan_min","plan_max","src_min","src_max"]
    # Offset makes the unknown timestamp (-1) a valid nonnegative key. The upper
    # bits order by time. The two lower bits order the status in both directions
    # so simultaneous conflicting observations remain unknown after ANY merge.
    for ts, val in STATES:
        base += [f"MAX({ts}) AS {ts}",
                 f"MAX(({ts}+1)*4 + ({val}+1)) AS high_{val}",
                 f"MAX(({ts}+1)*4 + (1-{val})) AS low_{val}"]
        output += [ts, f"CASE WHEN (high_{val}%4)-1 = 1-(low_{val}%4) THEN (high_{val}%4)-1 ELSE -1 END AS {val}"]
    return f"SELECT {','.join(output)} FROM (SELECT {','.join(base)} FROM {view} GROUP BY stop_key) AS states"


def scoring(view):
    dims = ["split_part(stop_key,'~',2) AS opday","split_part(stop_key,'~',1) AS owner",
            "split_part(stop_key,'~',3) AS line","mode"]
    def tally(test, name):
        return f"SUM(CASE WHEN {test} THEN 1 ELSE 0 END) AS {name}"
    counts = ["COUNT(*) AS stops",tally("plan_min<>plan_max","changed"),tally("cancelled=1","cancel"),
              tally("src_min<>src_max","multiday")]
    for h in (15,30):
        w = f"w{h}"
        good = "plan_min=plan_max AND cancelled=0 AND actual>=0 AND "
        for label, cond in (("n",w+">=0"),("tp",w+"=1 AND actual=1"),("fp",w+"=1 AND actual=0"),("fn",w+"=0 AND actual=1")):
            counts.append(tally(good+cond,label+str(h)))
    return f"SELECT {','.join(dims+counts)} FROM ({merged(view)}) AS merged GROUP BY 1,2,3,4"


def normalize(rows):
    return sorted([*[str(v) for v in x[:len(KEYS)]],*[int(v) for v in x[len(KEYS):]]] for x in rows)


def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()
