#!/usr/bin/env python3
"""Einstieg für den KV8-Vergleich. Ohne Angabe eines Befehls nur planen."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

if sys.version_info < (3, 9):
    sys.exit("Dieses Projekt benötigt Python 3.9 oder neuer.")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
CODE = HERE / "Skalierung"
sys.path.insert(0, str(CODE))

from quellen import WINDOWS, check, read
from dockerjobs import BUDGETS


def parse(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = cli.add_subparsers(dest="action", title="Befehle")
    demo = sub.add_parser("demo", help="Ein-Befehl-Demo: Offline-Prüfung, automatisches Setup und Live-Vergleich")
    demo.add_argument("--modus", choices=BUDGETS, default="sparsam",
                      help="Ressourcenmodus für den Live-Test (verteilt startet 3 echte Spark-Worker)")
    demo.add_argument("--ohne-docker", action="store_true", help="Nur Offline-Referenzprüfung und Unit-Tests")
    demo.add_argument("--basis", type=Path, help="Optionaler SSD-Datenordner (standardmäßig .ade im Projekt)")
    demo.add_argument("--kein-browser", action="store_true", help="Ergebnisbericht.html erzeugen, aber nicht im Browser öffnen")
    rep = sub.add_parser("bericht", help="Ergebnisbericht.html im Projektordner erzeugen und im Browser öffnen")
    rep.add_argument("--kein-browser", action="store_true", help="Bericht erzeugen, ohne den Browser zu öffnen")
    sub.add_parser("plan", help="Datenfenster, freie Kapazität und offene Versuche, ohne Download")
    sub.add_parser("pruefen", help="Wochenreferenz und lokale Tests ohne Docker und Internet")
    setup = sub.add_parser("einrichten", help="Lokales Laufzeit-Image bauen, keine Verkehrsarchive laden")
    setup.add_argument("--basis", type=Path, help="SSD-Ordner, standardmäßig .ade im Projekt")
    setup.add_argument("--pakete", type=Path, help="Ordner für die drei Offline-Installationspakete")
    setup.add_argument("--offline-pakete", action="store_true",
                       help="Bau aus den drei SHA-256-geprüften Offline-Paketen erzwingen")
    setup.add_argument("--nur-pakete", action="store_true", help="Nur Pakete beschaffen und prüfen")
    setup.add_argument("--image", help="Bereits vorhandenes, kompatibles ADE-Image prüfen und verwenden")
    test = sub.add_parser("test", help="Kleine Docker-Prüfung mit mitgelieferten Daten")
    test.add_argument("modus", choices=BUDGETS, nargs="?", default="sparsam")
    sub.add_parser("messlauf", aliases=["nacht"], help="Interaktive Auswahl für große Messläufe (Woche/Monat/Jahr/6 Jahre)")
    for action,desc in [("lauf","Beide Systeme starten oder am Prüfpunkt fortsetzen"),
                        ("export","Abgeschlossenen Lauf prüfen und kompakt für die Gruppe verpacken")]:
        p = sub.add_parser(action, help=desc)
        p.add_argument("zeitraum", choices=WINDOWS)
        p.add_argument("modus", choices=BUDGETS)
        p.add_argument("--runde", type=int, default=1, metavar="1..99")
        if action == "lauf":
            p.add_argument("--stunden", type=float, default=8, help="Weiches Budget in Stunden, 0 bedeutet unbegrenzt")
            p.add_argument("--plan",action="store_true",help="Nur Auswahl prüfen")
            p.add_argument("--rollierend",action="store_true",help="Neue Eingabekopien nach der Blockprüfung freigeben. Bei sechs Jahren voreingestellt.")
    status = sub.add_parser("status", help="Lokale Arbeit und Restplatz anzeigen")
    status.add_argument("--live", action="store_true", help="Anzeige alle 20 Sekunden aktualisieren")
    sub.add_parser("vergleich", help="Vergleich.md und Vergleich.csv aus eigenen abgeschlossenen Läufen erzeugen")
    checkzip = sub.add_parser("paket", help="Exportdatei offline prüfen und mit lokaler Referenz vergleichen")
    checkzip.add_argument("datei",type=Path)
    args = cli.parse_args(argv)
    if not 1 <= getattr(args, "runde", 1) <= 99:
        cli.error("--runde muss zwischen 1 und 99 liegen")
    if not 0 <= getattr(args, "stunden", 8) <= 10000:
        cli.error("Ungültiges Zeitbudget")
    return args


def child(script, *args, extra_env=None):
    return subprocess.call([sys.executable, "-B", "-X", "utf8", "-u", str(CODE/script), *map(str,args)],
                           env={**os.environ, **(extra_env or {})})


def main(argv=None):
    a = parse(argv)
    if a.action in (None, "plan"):
        from start import plan, launcher
        plan()
        print("\nJe Zelle ein Vergleich zwischen DuckDB und Spark SQL. Stand der eigenen Runde 1.")
        print(f"{'Zeitraum':12}" + "".join(f"{m:>18}" for m in BUDGETS))
        for key in WINDOWS:
            def cell(m):
                path = launcher(key,m,1)
                if (path/"ergebnis.json").exists():
                    return "lokal fertig"
                if (path/"plan.json").exists():
                    return "begonnen"
                if (key,m)==("woche","sparsam"):
                    return "Referenz im Git"
                if (HERE/"Nachweis"/"woche-modi-2026-12-15"/f"{key}-{m}-r01-ergebnis.json").is_file():
                    return "Nachweis im Git"
                return "offen"
            print(f"{key:12}" + "".join(f"{cell(m):>18}" for m in BUDGETS))
        print("\nJe Rechner und Variante getrennt messen. Kein Messlauf gestartet.")
        return 0
    if a.action == "demo":
        env = {"ADE_BASIS": str(a.basis.expanduser().resolve())} if a.basis else {}
        args = ["--modus", a.modus]
        if a.ohne_docker:
            args.append("--ohne-docker")
        if a.basis:
            args += ["--basis", a.basis.expanduser().resolve()]
        if a.kein_browser:
            args.append("--kein-browser")
        return child("demo.py", *args, extra_env=env)
    if a.action == "bericht":
        return child("bericht.py", *(["--kein-browser"] if a.kein_browser else []))
    if a.action == "einrichten":
        # Der Unterprozess lädt Pfade und Konfiguration genau einmal, nach Auswahl des Zielordners.
        env = {"ADE_BASIS":str(a.basis.expanduser().resolve())} if a.basis else {}
        args = []
        if a.pakete:
            args += ["--pakete", a.pakete.expanduser().resolve()]
        if a.offline_pakete:
            args.append("--offline-pakete")
        if a.image:
            args += ["--image", a.image]
        if a.nur_pakete:
            args += ["--nur-pakete"]
        return child("einrichtung.py", *args, extra_env=env)
    if a.action == "pruefen":
        from nachpruefen import inspect
        inspect(HERE / "Nachweis" / "woche-sparsam-r01")
        return subprocess.call([sys.executable, "-X", "utf8", "-B", "-m", "unittest", "discover",
                                "-s", "tests", "-v"],cwd=HERE)
    if a.action == "test":
        return child("kontrolle.py", a.modus)
    if a.action in ("messlauf", "nacht"):
        return child("nacht.py")
    if a.action == "lauf":
        flags = (["--plan"] if a.plan else []) + (["--rollierend"] if a.rollierend else [])
        return child("nacht.py", a.zeitraum, a.modus, a.stunden, a.runde, *flags)
    if a.action == "status":
        return child("fortschritt.py", *(["--live"] if a.live else []))
    if a.action == "vergleich":
        return child("vergleich.py")
    if a.action == "export":
        from austausch import export
        from start import launcher
        export(launcher(a.zeitraum, a.modus, a.runde))
        return 0
    if a.action == "paket":
        from austausch import verify
        verify(a.datei)
        return 0


if __name__ == "__main__":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")
        sys.exit(main())
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Abgebrochen: {exc}")
