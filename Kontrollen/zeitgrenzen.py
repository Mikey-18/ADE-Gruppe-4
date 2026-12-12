"""Synthetische Zeitfälle für genau den Decoder im Docker-Image. Ohne Projektarchive."""
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

ZONE=ZoneInfo("Europe/Amsterdam")
DECODER=Path("/opt/ade/bin/kv8-worker")
COLUMNS=("DataOwnerCode|OperationDate|LinePlanningNumber|JourneyNumber|FortifyOrderNumber|"
         "UserStopOrderNumber|UserStopCode|TargetDepartureTime|ExpectedDepartureTime|"
         "RecordedDepartureTime|TripStopStatus|TransportType|CancelledJourney|CancelledCall|"
         "PredictionInaccurate|JourneyStopType")


def fmt(seconds):
    return f"{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}"


def envelope(received,date,plan,predicted,actual=None):
    seen=received.astimezone(ZONE).isoformat(" ",timespec="microseconds")
    arrival="\\0" if actual is None else fmt(plan+actual)
    status="DRIVING" if actual is None else "PASSED"
    data=f"A|{date}|1|1|0|1|X|{fmt(plan)}|{fmt(plan+predicted)}|{arrival}|{status}|Bus|0|0|0|INTERMEDIATE"
    return f'{seen},,"\\GKV8test\n\\TDATEDPASSTIME|DATEDPASSTIME|start object\n\\L{COLUMNS}\n{data}\n\\Z"\n'


def decode(text):
    with TemporaryDirectory() as work:
        source=Path(work)/"test.raw"
        destination=Path(work)/"state.psv"
        source.write_text(text,encoding="utf-8")
        run=subprocess.run([DECODER,source,destination,"0","1"],capture_output=True,check=True)
        if int(run.stdout.split()[2])!=0:raise ValueError("Header")
        with destination.open(encoding="utf-8") as stream:
            record,=list(csv.DictReader(stream,delimiter="|"))
        return {k:int(record[k]) for k in ("w30","w15","actual","t30","t15","cancelled")}


def test(name,date,plan,planned,late):
    when=datetime.fromisoformat(planned).astimezone(timezone.utc)
    local=when.astimezone(ZONE)
    nominal=datetime.fromisoformat(date)+timedelta(seconds=plan)
    if local.replace(tzinfo=None)!=nominal:raise ValueError("Referenzzeit")
    at30=when-timedelta(minutes=30)
    at15=when-timedelta(minutes=15)
    tick=timedelta(microseconds=1)
    records=[envelope(at30,date,plan,300),envelope(at30+tick,date,plan,299),
             envelope(at15,date,plan,299),envelope(at15+tick,date,plan,300),
             envelope(when+timedelta(minutes=10),date,plan,0,late)]
    observed=decode("".join(records))
    expected={"w30":1,"w15":0,"actual":int(late>=300),"t30":int(at30.timestamp())*10**6,
              "t15":int(at15.timestamp())*10**6,"cancelled":0}
    if expected!=observed:
        raise ValueError(f"{name} {observed} != {expected}")
    return {"case":name,"opday":date,"nominal":fmt(plan),"instant":planned,
            "cutoff_30":at30.astimezone(ZONE).isoformat(),"cutoff_15":at15.astimezone(ZONE).isoformat(),
            "observed":observed,"expected":expected,"actual_delta_s":late}


def ambiguous():
    # 02:30 occurs twice. There is no UTC offset in TargetDepartureTime.
    a=datetime.fromisoformat("2024-10-27T02:00:00+02:00")
    b=datetime.fromisoformat("2024-10-27T02:00:00+01:00")
    x=decode(envelope(a,"2024-10-27",9000,299)+envelope(b,"2024-10-27",9000,300))
    return {"nominal":"2024-10-27 02:30:00","tested_cutoffs":[a.isoformat(),b.isoformat()],
            "observed":x,"selection_without_reliable_ground_truth":a.isoformat() if x["w30"]==0 else b.isoformat(),
            "verified_as_unambiguous":False}


def main():
    checks=[
        ("Winter","2024-01-15",18000,"2024-01-15T05:00:00+01:00",299),
        ("Sommer","2024-07-15",18000,"2024-07-15T05:00:00+02:00",300),
        ("Mitternacht","2024-07-15",420,"2024-07-15T00:07:00+02:00",300),
        ("Betriebstag über 24 Uhr","2024-07-14",28*3600+60,"2024-07-15T04:01:00+02:00",299),
        ("Frühjahr","2024-03-31",3*3600+600,"2024-03-31T03:10:00+02:00",300),
        ("Herbst","2024-10-27",3*3600+600,"2024-10-27T03:10:00+01:00",299),
        ("Frühjahr über 24 Uhr","2024-03-30",27*3600+600,"2024-03-31T03:10:00+02:00",299),
        ("Herbst über 24 Uhr","2024-10-26",27*3600+600,"2024-10-27T03:10:00+01:00",300)]
    print(json.dumps({"decoder_sha256":hashlib.sha256(DECODER.read_bytes()).hexdigest(),
                      "timezone":str(ZONE),"checks":[test(*c) for c in checks],
                      "ambiguous":ambiguous()},ensure_ascii=True))


if __name__=="__main__":
    main()
