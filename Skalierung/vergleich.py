"""Lesbare Übersicht über vollständig geprüfte Läufe. Es wird kein Test gestartet."""
import csv
from collections import defaultdict
import io
import os
from pathlib import Path
import statistics
from quellen import ROOT,WINDOWS,read,sha,check,save

def de(v,digits=2):
    return f"{v:,.{digits}f}".translate(str.maketrans(",.",".,"))
def report(results):
    resultset=[]
    for f in results.glob("*/ergebnis.json"):
        rec=read(f)
        if not rec.get('profil_gleich'):continue
        row=rec["versuch"]
        resultset.append((list(WINDOWS).index(row['zeitraum']),row['modus'],row['runde'],rec))
    if not resultset:
        print("Noch kein vollständig geprüfter Lauf.")
        return
    lines=["# KV8 · vollständig geprüfte Messungen","",
           "Pro Zeile stehen die SQL-Zeiten eines Vergleichs. Der Download und die gemeinsame Aufbereitung sind separat erfasst. Der Faktor ist Spark-Zeit geteilt durch DuckDB-Zeit.","",
           "| Fenster | Modus | Runde | Meldungen | DuckDB (s) | Spark SQL (s) | Faktor | Profilzeilen |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    csvtext=io.StringIO()
    table=csv.writer(csvtext,delimiter=";")
    table.writerow("Fenster Modus Runde Tage Meldungen System Teilstaende_s Zusammenfuehren_s SQL_s Mit_Start_s CPU_Container_s RAM_anon_GiB Auslagerung_MB Shuffle_MB Zeilen SHA256".split())
    hashes=defaultdict(set)
    medians=defaultdict(list)
    for _,mode,r,rec in sorted(resultset,key=lambda item:item[:3]):
        key=rec["versuch"]["zeitraum"]
        metrics=rec['messung']
        hashes[key].add(rec["sha256"])
        x,y=metrics["duck"]["sql_s"],metrics["spark"]["sql_s"]
        lines.append(f"| {key} | {mode} | {r} | {de(rec['daten']['updates'],0)} | {de(x)} | {de(y)} | {de(y/x)} | {de(rec['profile_rows'],0)} |")
        for eng in ("duck","spark"):
            m=metrics[eng]
            medians[(key,mode,eng)].append(m["sql_s"])
            data=[key,mode,r,rec["versuch"]["scope"]["archivtage"],rec["daten"]["updates"],eng,m["teil_s"],
                  m["profil_s"],m["sql_s"],m["mit_start_s"],m["container_cpu_s"],round(m["peak_anon_B"]/2**30,3),
                  round(m["spill_kumuliert_B"]/1e6,3),round(m["shuffle_write_B"]/1e6,3) if eng=="spark" else "",rec["profile_rows"],rec["sha256"]]
            table.writerow([str(v).replace(".",",") if isinstance(v,float) else str(v) for v in data])
    lines+=["","## Vergleich über Varianten und Wiederholungen",""]
    for key,s in hashes.items():
        n=sum(1 for _,_,_,v in resultset if v["versuch"]["zeitraum"]==key)
        note="Nur eine Runde vorhanden." if n==1 else ("Alle Profil-Prüfsummen stimmen überein." if len(s)==1 else "**Achtung, unterschiedliche Profile. Abweichung vor dem Vergleich klären.**")
        lines.append(f"- **{key}** · {note}")
    for (key,mode,engine),lst in sorted(medians.items()):
        if len(lst)>=3 and len(hashes[key])==1:
            lines.append(f"- {key} / {mode} / {engine} · Median aus {len(lst)} Runden {de(statistics.median(lst))} s.")
    lines+=["","RAM-Werte bezeichnen den höchsten beobachteten anonymen Speicher pro Prozesscontainer. Die Messung beim verteilten Spark erfasst hier nur den Treiber. Auslagerungszähler stammen aus den jeweiligen Systemen. Ein einzelner Durchlauf ist kein Median.",""]
    for name,value,encoding in (("Vergleich.md","\n".join(lines),"utf8"),("Vergleich.csv",csvtext.getvalue(),"utf-8-sig")):
        dest=results/name
        tmp=dest.with_name(name+f".{os.getpid()}.new")
        with tmp.open("w",encoding=encoding,newline="") as stream:stream.write(value)
        tmp.replace(dest)
    print("\n".join(lines))
    print("Dateien:",results/"Vergleich.md","und",results/"Vergleich.csv")
    if Path(results).resolve() == (ROOT / "Ergebnisse").resolve():
        try:
            from bericht import generate as generate_report
            out_html = generate_report(base_root=results.parent, mode_label="Messvergleich aktualisiert")
            print("HTML-Bericht:", out_html)
        except Exception:
            pass

if __name__=="__main__":report(ROOT/"Ergebnisse")
