"""Manueller Start. Der aufrufende Thread hält den PC nur für die Dauer des Laufs wach."""
from __future__ import annotations
import argparse
import ctypes
import os
import subprocess
import sys
from pathlib import Path
from quellen import WINDOWS,window,SETTINGS
from dockerjobs import BUDGETS

def main():
    menu=len(sys.argv)==1
    if menu:
        from start import plan
        plan()
        print("\nStart per Hand. Eingabetaste ohne Auswahl schließt das Fenster.")
        key=input("Zeitraum (woche / monat / jahr / sechs): ").strip().lower()
        if not key:return 0
        mode=input("Variante (sparsam / gross / verteilt) [sparsam]: ").strip() or "sparsam"
        h=input("Stunden bis zum nächsten Stopp-Punkt [8]: ").strip() or "8"
        rep=input("Runde [1, gleiche Nummer für Fortsetzung]: ").strip() or "1"
        argv=[key,mode,h,rep]
        if key in ("monat","jahr") and input("Eigene neue Eingabekopien nach der Prüfung freigeben (ja/nein) [nein]? ").strip().lower()=="ja":
            argv.append("--rollierend")
    else:argv=sys.argv[1:]
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("zeitraum",choices=WINDOWS)
    ap.add_argument("modus",nargs="?",choices=BUDGETS,default="sparsam")
    ap.add_argument("stunden",nargs="?",type=float,default=8)
    ap.add_argument("runde",nargs="?",type=int,default=1)
    ap.add_argument("--plan",action="store_true",help="Nur Befehl prüfen, nichts ausführen")
    ap.add_argument("--rollierend",action="store_true")
    args=ap.parse_args(argv)
    if not (0<=args.stunden<=10000 and 1<=args.runde<=99):ap.error("Zeitbudget oder Rundennummer ungültig")
    days,scope=window(args.zeitraum)
    cmd=[sys.executable,"-X","utf8","-B",str(Path(__file__).with_name("start.py")),"lauf",args.zeitraum,
         "--modus",args.modus,"--stunden",str(args.stunden),"--runde",str(args.runde)]
    if args.rollierend:cmd.append("--rollierend")
    print(f"{len(days)} von {scope['kalendertage']} Tagen, maximal {scope['xz_B']/1e9:.2f} GB Download. Modus {args.modus}.")
    print("Nach erfolgreicher Prüfung werden neue Eingabekopien blockweise freigegeben."
          if args.zeitraum=="sechs" or args.rollierend else "Eingaben bleiben für Wiederholungen erhalten.")
    print(f"Start oder Fortsetzung: python ade.py lauf {args.zeitraum} {args.modus} "
          f"--stunden {args.stunden:g} --runde {args.runde}"+(" --rollierend" if args.rollierend else ""),flush=True)
    if args.plan:
        print("Nur Planung. Kein Download und kein Docker-Start.")
        return 0
    if menu and input("Diesen Lauf jetzt starten (ja)? ").strip().lower()!="ja":return 0
    if not SETTINGS.is_file() and not os.getenv("ADE_IMAGE"):
        print("Erststart erkannt: Richte Docker-Laufzeitumgebung einmalig automatisch ein ...",flush=True)
        rc=subprocess.call([sys.executable,"-X","utf8","-B","-u",str(Path(__file__).with_name("einrichtung.py"))])
        if rc!=0:return rc
    if os.name=="nt":
        keep=ctypes.windll.kernel32.SetThreadExecutionState
        if not keep(0x80000001):print("Windows-Standby konnte nicht verhindert werden.")
    try:return subprocess.call(cmd)
    finally:
        if os.name=="nt":keep(0x80000000)

if __name__=="__main__":raise SystemExit(main())
