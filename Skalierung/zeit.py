"""Gemeinsames SQL, nur die Parser für den Archivzeitstempel sind dialektspezifisch."""
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from quellen import check

HERE=Path(__file__).parent
KEYS="opday owner line mode".split()
COUNTS="stops changed cancel multiday n15 tp15 fp15 fn15 n30 tp30 fp30 fn30".split()
FINAL=(HERE/"profil.sql").read_text("utf8").strip().rstrip(";")

def seconds(name):
    return (f"CASE WHEN regexp_extract({name},'^[0-9]{{2}}:[0-5][0-9]:[0-5][0-9]',0) <> '' "
            f"THEN CAST(substr({name},1,2) AS INT)*3600 + CAST(substr({name},4,2) AS INT)*60 "
            f"+ CAST(substr({name},7,2) AS INT) END")

def shift(start,seconds):
    local=start+timedelta(seconds=seconds)
    tz=ZoneInfo("Europe/Amsterdam")
    possible=set()
    for flag in [0,1]:
        t=int(local.replace(tzinfo=tz,fold=flag).timestamp())
        if datetime.fromtimestamp(t,tz).replace(tzinfo=None)==local:
            possible.add(t)
    return possible.pop()-seconds if len(possible)==1 else None

def clock(day,field):
    # KV8 enthält Stunden 00..99. In NL 2020–25 wechseln die Offsets zur vollen Stunde.
    start=datetime.fromisoformat(day)
    check(start.date().isoformat()==day,"Datum")
    offsets=[shift(start,i*3600) for i in range(100)]
    def sqlval(v):return "NULL" if v is None else str(v)
    # BIGINT vor der Multiplikation mit einer Million.
    expr=f"CAST({sqlval(offsets[-1])} AS BIGINT)"
    if len(set(offsets))>1:
        changes=[f"WHEN {field} < {i*3600} THEN {sqlval(offsets[i-1])}"
                 for i in range(1,len(offsets)) if offsets[i]!=offsets[i-1]]
        expr="(CASE "+" ".join(changes)+" ELSE "+expr+" END)"
    return f"{expr} + {field}"

def timestamp(days,field):
    return "CASE opday "+" ".join(f"WHEN '{day}' THEN {clock(day,field)}" for day in sorted(days))+" END"

def state_query(engine,dates):
    check(dates and len(dates)<=500,"Ungewöhnliche Zahl von Betriebstagen")
    template=(HERE/"teilstand.sql").read_text("utf8")
    fields={
        "stamp": ("epoch_us(CAST(ArchiveReceipt AS TIMESTAMPTZ))" if engine=="duck" else
                  "unix_micros(CAST(ArchiveReceipt AS TIMESTAMP_LTZ))"),
        "plan":seconds("TargetDepartureTime"),"expected":seconds("ExpectedDepartureTime"),
        "recorded":seconds("RecordedDepartureTime"),
        "utcplan":timestamp(dates,"plan_s"),"utcexp":timestamp(dates,"expected_s"),
        "utcrec":timestamp(dates,"recorded_s")}
    for name,value in fields.items():template=template.replace("{{"+name+"}}",value)
    check("{{" not in template,"Nicht ersetzter Ausdruck")
    return template.strip().rstrip(";")
