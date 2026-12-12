r"""Unabhängige Kontrolle der KV8-Profile vom 14. bis 16. Juli 2024.

Python >= 3.11, nur Standardbibliothek. Liest die Originale ohne Docker.
Aufruf: python rohkontrolle.py E:\ADE-KV8\Docker-WSL2 [--tage]
Keine Zeitmessung. Ohne --tage werden die neun .raw-Ausschnitte gelesen.
Für --tage liegen die geprüften XZ-Archive im Nachbarordner Daten.
"""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import cache
import hashlib
import json
import lzma
from operator import itemgetter
from pathlib import Path
import sys

KEY = ("DataOwnerCode", "OperationDate", "LinePlanningNumber", "JourneyNumber",
       "FortifyOrderNumber", "UserStopOrderNumber", "UserStopCode")
COLUMNS = ("TargetDepartureTime", "ExpectedDepartureTime", "RecordedDepartureTime",
           "TripStopStatus", "TransportType", "CancelledJourney", "CancelledCall",
           "PredictionInaccurate", "Monitored", "GetIn", "JourneyStopType")
YES = {"1", "TRUE", "true", "J"}
DAYS = ("2024-07-14", "2024-07-15", "2024-07-16")
BASE = datetime(2024, 7, 1, tzinfo=timezone(timedelta(hours=2)))
UNKNOWN = -1
US = timedelta(microseconds=1)
FIELD_NAMES = ("stops", "changed", "cancel", "multiday",
               "n15", "tp15", "fp15", "fn15", "n30", "tp30", "fp30", "fn30")


@cache
def layout(header):
    fields = header[2:].split("|")
    if tuple(fields[:7]) != KEY:
        raise ValueError(f"Unbekannter Schlüssel: {fields[:7]}")
    return len(fields), itemgetter(*(fields.index(c) for c in COLUMNS))


@cache
def seconds(value):
    if not value or value == r"\0":
        return None
    h, m, s = map(int, value.split(":"))
    if h < 0 or not 0 <= m < 60 or not 0 <= s < 60:
        raise ValueError(f"Uhrzeit ungültig: {value}")
    return 3600*h + 60*m + s


@cache
def midnight(day):
    date = datetime.fromisoformat(day)
    if (date.year, date.month) != (2024, 7):
        raise ValueError("Diese unabhängige Kontrolle gilt nur für Juli 2024.")
    return (date.day - 1)*86400


@cache
def details(status, monitored, plan_equal):
    return status, monitored, plan_equal


@dataclass(slots=True)
class Stop:
    plan: int
    mode: str
    file_bits: int = 0
    changed: bool = False
    mode_changed: bool = False
    last: int = -1
    cancelled: int = UNKNOWN
    departed: int = -1
    late: int = UNKNOWN
    boarding: str = "?"
    stop_type: str = "?"
    t15: int = -1
    t30: int = -1
    w15: int = UNKNOWN
    w30: int = UNKNOWN
    info15: tuple | None = None
    info30: tuple | None = None


def update_history(stop, row, plan, stamp, file_bit, plan_us):
    _, expected, recorded, status, mode, trip_cancel, call_cancel, inaccurate, monitored, get_in, kind = row
    stop.file_bits |= file_bit
    if stop.mode != mode:
        stop.mode_changed = True
    if stop.plan != plan:
        stop.changed = True
    cancel = trip_cancel in YES or call_cancel in YES or status in ("CANCEL", "CANCELLED")
    if stamp > stop.last:
        stop.last, stop.cancelled = stamp, int(cancel)
    elif stamp == stop.last and stop.cancelled != cancel:
        stop.cancelled = UNKNOWN

    if status == "PASSED" and stamp >= stop.departed:
        departure = seconds(recorded)
        if departure is not None:
            late = int(departure >= plan + 300)
            if stamp > stop.departed:
                stop.departed, stop.late = stamp, late
                stop.boarding, stop.stop_type = sys.intern(get_in), sys.intern(kind)
            elif stop.late != late:
                stop.late = UNKNOWN

    lead = plan_us - stamp
    if lead < 900_000_000:
        return
    forecast = seconds(expected)
    available = forecast is not None and not cancel and inaccurate not in YES
    warning = int(forecast >= plan + 300) if available else UNKNOWN
    info = details(status, monitored, forecast == plan)
    if stamp > stop.t15:
        stop.t15, stop.w15, stop.info15 = stamp, warning, info
    elif stamp == stop.t15:
        if stop.w15 != warning:
            stop.w15 = UNKNOWN
        if stop.info15 != info:
            stop.info15 = details("MIXED", "?", False)
    if lead >= 1_800_000_000:
        if stamp > stop.t30:
            stop.t30, stop.w30, stop.info30 = stamp, warning, info
        elif stamp == stop.t30:
            if stop.w30 != warning:
                stop.w30 = UNKNOWN
            if stop.info30 != info:
                stop.info30 = details("MIXED", "?", False)


def parse_file(source, bit, stops):
    csv.field_size_limit(128*1024**2)
    open_file = lzma.open if source.suffix == ".xz" else open
    counts = Counter()
    earliest = None
    latest = None
    with open_file(source, "rt", encoding="utf-8-sig", newline="") as stream:
        for record in csv.reader(stream, strict=True):
            if len(record) < 3:
                raise ValueError(f"Fehlender Nachrichteninhalt in {source.name}")
            received = datetime.fromisoformat(record[0])
            if received.utcoffset() != timedelta(hours=2):
                raise ValueError(f"Unerwartete Zeitzone in {source.name}")
            stamp = (received - BASE) // US
            if earliest is None or received < earliest:
                earliest = received
            if latest is None or received > latest:
                latest = received
            counts["envelopes"] += 1
            if counts["envelopes"] % 100000 == 0:
                print(source.name, counts["envelopes"], "Umschläge,", len(stops), "Halte", flush=True)
            extract = None
            for line in record[2].splitlines():
                if line.startswith("\\L"):
                    field_count, extract = layout(line)
                    counts["headers"] += 1
                    continue
                if not line or line.startswith("\\") or extract is None:
                    continue
                counts["updates"] += 1
                fields = line.split("|")
                if len(fields) != field_count:
                    counts["different_field_count"] += 1
                    if len(fields) < field_count:
                        fields.extend([""]*(field_count-len(fields)))
                row = extract(fields)
                plan = seconds(row[0])
                if plan is None or not fields[0] or not fields[6]:
                    counts["skipped"] += 1
                    continue
                plan_us = (midnight(fields[1]) + plan)*1_000_000
                key = "|".join(fields[:7])
                stop = stops.get(key)
                if stop is None:
                    stop = Stop(plan, sys.intern(row[4]))
                    stops[key] = stop
                update_history(stop, row, plan, stamp, bit, plan_us)
    return dict(counts, first=earliest.isoformat(), last=latest.isoformat())


def add(counters, start, warn, actual):
    counters[start] += 1
    if warn == 1:
        counters[start + (1 if actual else 2)] += 1
    elif actual:
        counters[start + 3] += 1


def summarize(stops):
    profile = defaultdict(lambda: [0]*12)
    subgroups = defaultdict(lambda: [0]*4)
    ctr = Counter()
    for key, stop in stops.items():
        owner, day, line, _ = key.split("|", 3)
        dest = profile[day, owner, line, stop.mode or "Unknown"]
        dest[0] += 1
        dest[1] += stop.changed
        dest[2] += stop.cancelled == 1
        dest[3] += stop.file_bits.bit_count() > 1
        if stop.mode_changed:
            ctr["mode_changed"] += 1
        if stop.changed or stop.cancelled != 0 or stop.late == UNKNOWN:
            continue
        ctr["registered_stable_uncancelled"] += 1
        if stop.w15 >= 0 and stop.w30 >= 0 and stop.late == 1:
            ctr[f"joint_late_w30_{stop.w30}_w15_{stop.w15}"] += 1
        both = stop.w15 >= 0 and stop.w30 >= 0
        for minutes, offset, warn, meta in ((15, 4, stop.w15, stop.info15), (30, 8, stop.w30, stop.info30)):
            if warn == UNKNOWN:
                continue
            add(dest, offset, warn, stop.late)
            status, monitored, equal = meta
            groups = ["all", "status/"+status, "get_in/"+stop.boarding, "stop_type/"+stop.stop_type,
                      "monitored/"+monitored, "opday/"+day]
            if equal:
                groups.append("exactly_as_scheduled")
            if status in ("PLANNED", "UNKNOWN") and equal:
                groups.append("planned_or_unknown_equal")
            if status in ("DRIVING", "ARRIVED"):
                groups.append("driving_or_arrived")
            if both:
                groups.append("both_horizons")
                if day == "2024-07-15":
                    groups.append("both_july15")
                if stop.info15[0] in ("DRIVING","ARRIVED") and stop.info30[0] in ("DRIVING","ARRIVED"):
                    groups.append("both_driving_or_arrived")
            if day == "2024-07-15":
                groups.append("july15_status/"+status)
            if stop.boarding == "1" and stop.stop_type != "LAST":
                groups.append("boarding_and_not_last")
                if both:
                    groups.append("boarding_and_not_last_both")
            if owner == "HTM" and line == "3" and stop.mode == "Tram" and day == "2024-07-15":
                groups.append("htm3_july15")
                groups.append("htm3_july15_status/"+status)
            for group in groups:
                add(subgroups[group, minutes], 0, warn, stop.late)
    rows = sorted([*k,*v] for k,v in profile.items())
    groups = {}
    for (name, horizon), vector in sorted(subgroups.items()):
        groups.setdefault(name, {})[str(horizon)] = dict(zip(("n","tp","fp","fn"),vector))
    return rows, groups, ctr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--tage", action="store_true", help="Drei vollständige Tagesarchive vom Juli 2024")
    args = parser.parse_args()
    base = args.project.resolve()
    manifest = json.loads((base/"Eingaben/archivtage.json").read_text(encoding="utf-8-sig"))
    if tuple(x["day"] for x in manifest) != DAYS:
        raise ValueError("Falscher Zeitraum")
    stops = {}
    file_stats = {}
    if args.tage:
        inputs = [(base.parent/"Daten"/item["filename"],item["day"],item["sha256_xz"]) for item in manifest]
        reference = base.parent/"Ergebnisse/profil.json"
        expected = "9e8224df6ae145ddec165867d0c3e42c44545cffbdd0e08a3202215567209db3"
        name = "drei-tage"
    else:
        folder = base/"Eingaben/ausschnitt"
        parts = json.loads((folder/"eingabeteile.json").read_text(encoding="utf-8-sig"))
        inputs = [(folder/"input"/p["name"],item["day"],p["sha256"]) for item in parts for p in item["parts"]]
        reference = base/"Ergebnisse/20261211t084127444229z-funktion/duck1-profil.json"
        expected = "55b030e161c7ee5a12117bb7056c272146cb1e7854c6aeb04257588b8cdef2b0"
        name = "ausschnitt"
    for path, day, checksum in inputs:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
                raise ValueError(f"Abweichende Datei: {path.name}")
        print("Prüfe", path.name, flush=True)
        stats = parse_file(path, 1 << DAYS.index(day), stops)
        file_stats[path.name] = dict(stats, sha256=checksum)
        print(path.name, stats, flush=True)
    rows, groups, diagnostics = summarize(stops)
    digest = hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()
    result = {"scope":name, "files":file_stats, "updates":sum(x["updates"] for x in file_stats.values()),
              "stops":len(stops), "profile_rows":len(rows), "profile_sha256":digest,
              "reference_hash_matches":digest == expected, "diagnostics":diagnostics,
              "totals":dict(zip(FIELD_NAMES, map(sum,zip(*(r[4:] for r in rows))))), "groups":groups}
    if reference.is_file():
        source = json.loads(reference.read_text(encoding="utf-8-sig"))
        if source["columns"][4:] != list(FIELD_NAMES):
            raise ValueError("Abweichende Spaltenbelegung")
        original = {tuple(r[:4]):r[4:] for r in source["rows"]}
        found = {tuple(r[:4]):r[4:] for r in rows}
        delta = [[*k, original.get(k),found.get(k)] for k in sorted(original.keys()|found.keys()) if original.get(k)!=found.get(k)]
        result["different_rows"] = len(delta)
        result["first_differences"] = delta[:10]
    output = Path(__file__).with_name(f"pruefung-{name}.json")
    output.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n", encoding="utf-8")
    print(output.name, len(rows), result["totals"], "SHA-256", digest, flush=True)
    if digest != expected or result.get("different_rows",0):
        raise SystemExit("Das Ergebnis weicht von der Referenz ab.")


if __name__ == "__main__":
    main()
