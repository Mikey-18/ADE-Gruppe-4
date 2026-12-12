from pathlib import Path
import json
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from dokumentieren import load_data,STEM,NAMES,ENG,MIB,GIB

HERE=Path(__file__).resolve().parent
def read(n):
    return json.loads((HERE/n).read_text(encoding="utf-8-sig"))
def integer(z):
    return f"{z:,}".replace(",",".")
def decimal(n, places=1):
    return f"{n:,.{places}f}".replace(",","X").replace(".",",").replace("X",".")
def percent(x,p=1):
    return decimal(100*x,p)+" %"
def clock(s):
    return ("+" if s>0 else "−" if s<0 else "")+str(abs(s)//60)+":"+f"{abs(s)%60:02}"
d=load_data()
m=d["median"]
t=d["totals"]
queries=d["lookup_summary"]
b=d["budget"]
c=d["faults"]["cassandra"]
u=d["matched"]["both_horizons"]
j=d["matched"]["both_july15"]
hot=d["htm3"]
labels={"duck1":"DuckDB · 1","duck3":"DuckDB · 3","spark1":"Spark · 1","spark3":"Spark · 3"}
MATRIX=[v for rnd in d["rounds"] for v in rnd.values()]
earliest=min(MATRIX,key=lambda x:x["started_utc"])["started_utc"]
if len(MATRIX)!=12: raise ValueError("Zwölf reguläre Läufe benötigt")
for k,file in [("R","segoeui"),("M","seguisb"),("B","segoeuib"),("Code","consola")]:
    pdfmetrics.registerFont(TTFont(k,"C:/Windows/Fonts/"+file+".ttf"))
W,H=A4
L,R=42,W-42
B=R-L
NAVY="#102D43"
BODY="#203D50"
GRAY="#506778"
LIGHT="#E9EFF2"
RULE="#D5DFE5"
WHITE="#FFFFFF"
TEAL="#006E65"
TINT="#E5F5F0"
ORANGE="#955308"
WARM="#FFF3E1"
BLUE="#315E83"
PALE="#F2F6F9"
BISON="https://bison.dova.nu/sites/default/files/bestanden/Kv78turbo%20-%20definities%20v8.5.1_0.pdf#page=3"
STATUS="https://bison.dova.nu/sites/default/files/bestanden/TMI8%20Geplande%20en%20Actuele%20Reisinformatie%20op%20Halteniveau%20%28kv%207-8%29%20v8.5.1.1%20release.pdf#page=27"
ARCHIVE="https://trein.fwrite.org/idx.html"
INVENTORY="https://trein.fwrite.org/idx/dedup_KV8passtimes.html"
DOCKER="https://docs.docker.com/engine/containers/resource_constraints/"
SPARK="https://spark.apache.org/docs/4.0.1/configuration.html#scheduling"
CASS="https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html"
METRICS="https://duckdb.org/docs/2.0/dev/metrics"
CGROUP="https://docs.kernel.org/admin-guide/cgroup-v2.html"
WSL="https://docs.docker.com/desktop/features/wsl/"
RIGHTS="https://creativecommons.org/licenses/by/4.0/"
output=HERE/(STEM+".pdf")
pdf=canvas.Canvas(str(output),pagesize=A4,pageCompression=1)
pdf.setAuthor("ADE · Gruppe 4")
pdf.setTitle("Verspätungswarnungen im Nahverkehr | Drei Archivtage unter Docker")
pdf.setSubject("Rechenzeit, Profilabruf und Ausfälle bei DuckDB, Spark und Cassandra")
pdf.setCreator("ADE Gruppe 4 · Auswertung mit Codex und ReportLab")
errors=[]
def color(s):return HexColor(s)
def width(s,font,size):
    return pdfmetrics.stringWidth(s,font,size)
def box(x,y,w,h,fill,r=0):
    pdf.setFillColor(color(fill))
    pdf.roundRect(x,H-y-h,w,h,r,fill=1,stroke=0)
def line(x1,y1,x2,y2,c=RULE,w=.65):
    pdf.setLineWidth(w);pdf.setStrokeColor(color(c));pdf.line(x1,H-y1,x2,H-y2)
def circle(x,y,r,c):
    pdf.setFillColor(color(c));pdf.circle(x,H-y,r,fill=1,stroke=0)
def txt(x,y,s,size=10,font="R",c=BODY,align="left",limit=None):
    s=str(s)
    span=width(s,font,size)
    xx=x if align=="left" else x-span if align=="right" else x-span/2
    if xx<L-.01 or xx+span>R+.01 or limit and span>limit or y>H-18:
        errors.append((page,round(y),round(span,1),limit,str(s)[:110]))
    pdf.setFillColor(color(c));pdf.setFont(font,size);pdf.drawString(xx,H-y,s)
    return span
def paragraph(x,y,s,w=B,size=10.6,leading=15.4,font="R",c=BODY,lines=None):
    words=s.split()
    out=[]
    current=""
    for v in words:
        t=(current+" "+v).strip()
        if current and width(t,font,size)>w:
            out.append(current)
            current=v
        else:current=t
    if current:out.append(current)
    for i,t in enumerate(out):
        txt(x,y+leading*i,t,size,font,c,limit=w)
    if lines and len(out)>lines:
        errors.append((page,round(y),"lines",len(out),lines,str(s)[:100]))
    return y+len(out)*leading
def label(x,y,s,c=TEAL):
    txt(x,y,s,8.7,"B",c)
def section(y,s):
    txt(L,y,s,14.4,"B",NAVY)
def link(x,y,label,url,size=8.5):
    n=txt(x,y,label,size,"M",TEAL)
    line(x,y+2,x+n,y+2,TEAL,.35)
    pdf.linkURL(url,(x,H-y-3,x+n,H-y+size+2),relative=0,thickness=0)
    return n
def header(i,name,title,lead):
    global page
    page=i
    pdf.bookmarkPage("s"+str(i))
    pdf.addOutlineEntry(title,"s"+str(i),0)
    box(L,31,9,9,TEAL,1.3)
    txt(L+16,39,"ADE    /    GRUPPE 4",9.0,"B",NAVY)
    txt(186,39,name.upper(),8.9,"M",GRAY)
    txt(R,39,"12. DEZEMBER 2026",8.5,"M",GRAY,"right")
    line(L,52,R,52)
    txt(L,90,title,23.5,"B",NAVY)
    paragraph(L,116,lead,size=11.2,leading=16.7,c=BODY,lines=3)
def footer(s,links):
    line(L,770,R,770)
    txt(L,785,s,8.3,"R",GRAY,limit=B)
    x=L
    for name,url in links:
        x+=link(x,802,name,url,8.2)+15
    if x-15>R-62:errors.append((page,"footlinks",round(x)))
    txt(R,802,f"{page:02d}   /   07",9.4,"B",NAVY,"right")
    pdf.showPage()
def callout(y,head,s,h=83,kind="ok",sz=10.3,lines=3):
    bg,fg=(TINT,TEAL) if kind=="ok" else (WARM,ORANGE)
    box(L,y,B,h,bg,5)
    box(L,y,3.2,h,fg,1)
    txt(L+14,y+20,head,11,"B",fg,limit=B-26)
    paragraph(L+14,y+38,s,B-28,size=sz,leading=14.5,lines=lines)
def table(y,cols,labels,rows,align=None,height=25,selected=None,sz=10.4):
    assert abs(sum(cols)-B)<.02
    align = align or ["left"]+["right"]*(len(cols)-1)
    for i,row in enumerate([labels]+list(rows)):
        yy=y+i*height
        if not i or selected==i or i%2==0:
            box(L,yy,B,height,NAVY if not i else TINT if i==selected else PALE)
        x=L
        for j,(s,w) in enumerate(zip(row,cols,strict=True)):
            side=align[j]
            xx=x+8 if side=="left" else x+w-8 if side=="right" else x+w/2
            txt(xx,yy+height*.5+(3.0 if i==0 else 3.4),s,9 if i==0 else sz,
                "M" if i==0 else "M" if j==0 or i==selected else "R",
                WHITE if not i else TEAL if i==selected else BODY,side,w-15)
            x+=w
    line(L,y+height*(len(rows)+1),R,y+height*(len(rows)+1))
def numbered(y,k,title,description,lines=3):
    circle(L+11,y-4,10.5,TEAL)
    txt(L+11,y-.65,k,9.3,"B",WHITE,"center")
    txt(L+32,y,title,11.6,"B",NAVY)
    paragraph(L+32,y+17,description,B-32,size=10.2,leading=14.3,lines=lines)

def footnote(y,s,n=2):
    paragraph(L,y,s,B,9.15,12.7,c=GRAY,lines=n)

def headnum(x,y,n,name,color=TEAL):
    txt(x,y,n,19,"B",color)
    txt(x,y+17,name,9.4,"M",GRAY)

def center(x,y,w,title,desc,col=TEAL):
    txt(x+w/2,y,title,10.7,"B",col,"center",w-8)
    txt(x+w/2,y+15,desc,9.15,"R",BODY,"center",w-8)


def strip(y,label_n,description):
    txt(L,y,label_n,10.1,"M",NAVY)
    paragraph(L+119,y,description,B-119,10.0,13.4,lines=3)

# 1 · Overview
header(1,"Dreitageversuch   /   Ergebnis","Drei Archivtage im Docker-Vergleich",
       "Wie früh war eine Abfahrtsverspätung von mindestens fünf Minuten erkennbar? Für den niederländischen Nahverkehr haben wir dieselben Meldungen mit DuckDB und Spark ausgewertet. Jede der zwölf regulären Berechnungen lieferte dasselbe Profil.")
line(L,167,R,167)
headnum(L,196,"151.254.522","Meldungszeilen")
headnum(L+191,196,integer(t["stops"]),"unterschiedliche Fahrthalte")
headnum(L+394,196,"4.209","Profilzeilen")
line(L,232,R,232)
section(260,"Wie lange dauert der Profilaufbau?")
txt(L,279,"Median von je drei Läufen in Sekunden. Kürzere Balken bedeuten weniger Zeit.",10,"R",GRAY)
max_time=max(a["median_s"] for a in m.values())
tick=50 if max_time>=130 else 25
ceiling=(int(max_time/tick)+1)*tick
x0=L+118
x1=R-61
for time in range(0,ceiling+1,tick):
    x=x0+(x1-x0)*time/ceiling
    line(x,297,x,413,RULE,.65)
    txt(x,426,str(time),8.7,"R",GRAY,"center")
for i,(k,name) in enumerate(NAMES.items()):
    y=300+i*29
    val=m[k]["median_s"]
    hue=TEAL if k.startswith("duck") else BLUE
    txt(L,y+13,name,10,"M",BODY,limit=110)
    box(x0,y,(x1-x0)*val/ceiling,17,hue,1.8)
    txt(R,y+13,decimal(val,2)+" s",10,"B",hue,"right",59)
table(451,[131,70,70,70,91,B-432],["Workerzahl","Runde 1","Runde 2","Runde 3","Median in s","MB/s"],
      [[labels[k],*[decimal(v,2) for v in m[k]["wall_s"]],decimal(m[k]["median_s"],2),
        decimal(m[k]["input_MB_s"],0)] for k in NAMES],height=23,selected=1+list(NAMES).index(min(m,key=lambda k:m[k]["median_s"])))
footnote(582,"Alle Zeiten in Sekunden. Der Durchsatz bezieht sich auf 67,47 GB entpackte Eingaben je Lauf. Die Dienste waren bereits gestartet. Die Messung umfasst die Dekodierung bis zum fertigen Profil.")
paragraph(L,625,f"Mit drei Workern sank die Zeit bei DuckDB um {percent(d['relative']['duck']['time_reduction'])} und bei Spark um {percent(d['relative']['spark']['time_reduction'])}. Die Worker hatten zusammen dreimal so viel CPU und RAM. In einem Zusatztest nutzte DuckDB dieses Budget in einem großen Worker und brauchte nur {decimal(b['median_s']['einzeln'],2)} s (Seite 3).",size=10.4,leading=14.9,lines=3)
callout(681,"Einordnung für den ADE-Versuch",
        "Der Profilaufbau auf einem Worker dauerte wenige Minuten. Eine Laufzeit von 18 bis 24 Stunden für das mehrjährige Archiv ist damit noch nicht belegt. Für den lokalen Betrieb spricht viel für einen großen DuckDB-Worker. Für Spark spricht die beobachtete Wiederholung unterbrochener Aufgaben.",h=76,sz=10.0)
footer("KV8passtimes · 14.–16. Juli 2024   /   je 64 Eingabeteile   /   4 Schlüsselspalten und 12 Zähler pro Profilzeile",
       [("Archiv und Rechte",ARCHIVE),("KV8-Dateiliste",INVENTORY),("Docker Desktop mit WSL 2",WSL)])

# 2 · Meaning
header(2,"Verspätungen   /   Fachliche Frage","Wann war die Verspätung erkennbar?",
       "Wir vergleichen die bis zum jeweiligen Stichtag im Archiv eingegangene Prognose mit der später registrierten Abfahrt. Gezählt wird jeder Fahrthalt einmal, unabhängig davon, wie viele Menschen mitfahren.")
section(185,"Ein Halt der HTM-Tram 3 am 15. Juli")
txt(L,205,"Fahrt 30001  ·  Position 27  ·  Halt 1122  ·  Planabfahrt um 05:48:11 Uhr",10.1,"M",GRAY)
box(L,221,B,104,PALE,5)
xs=[L+B*(i+.5)/3 for i in range(3)]
line(xs[0],268,xs[2],268,"#A6BFC9",1.3)
for i,(pre,clocktxt,desc,col) in enumerate([
        ("30 MIN VOR PLAN","05:48:39","28 s später · keine Warnung",BLUE),
        ("15 MIN VOR PLAN","05:53:40","5 min 29 s später · Warnung",TEAL),
        ("REGISTRIERT","05:56:49","8 min 38 s später · verspätet",TEAL)]):
    x=xs[i]
    txt(x,243,pre,8.5,"B",col,"center")
    circle(x,268,6.1,col)
    circle(x,268,2.2,WHITE)
    txt(x,293,clocktxt,13.2,"B",NAVY,"center")
    txt(x,311,desc,9.3,"M",col,"center",B/3-14)
footnote(343,"Gezeigt sind die jeweils erwarteten und die registrierte Abfahrtszeit. Ab 300 Sekunden Differenz zur Planzeit zählt die Prognose als Warnung und die registrierte Abfahrt als Verspätung.")
section(397,"Wie viele verspätete Halte wurden erkannt?")
paragraph(L,417,f"Für beide Vorlaufzeiten sind {integer(u['15']['n'])} von {integer(t['stops'])} Halten auswertbar ({percent(u['15']['n']/t['stops'],2)}). Davon waren {integer(u['15']['late'])} mindestens fünf Minuten verspätet. Die Tabelle vergleicht dieselben Halte.",size=10.2,leading=14.5,lines=3)
table(460,[114,68,80,81,84,B-427],["Fenster · Vorlauf","Treffer","Fehlalarm","Übersehen","Erkannt","Präzision"],
      [[nm+" · "+h+" min",integer(v["tp"]),integer(v["fp"]),integer(v["fn"]),percent(v["recall"],2),percent(v["precision"],2)]
       for nm,item in [("Alle",u),("15. Juli",j)] for h in ("30","15") for v in [item[h]]],height=23.5,selected=2)
footnote(594,"Erkannt = Treffer / (Treffer + übersehene Verspätungen). Präzision = Treffer / (Treffer + Fehlalarme). Die Zusatzabfrage beschränkt beide Vorläufe auf die gemeinsame Grundgesamtheit. Der 15. Juli liegt im Inneren des Archivfensters.")
paragraph(L,637,f"Bei {integer(u['late_by_warning']['01'])} verspäteten Halten gab es nur am späteren Stichtag eine Warnung. Bei {integer(u['late_by_warning']['10'])} verschwand sie wieder. Auch 15 Minuten vor Plan blieb der größte Teil der späteren Verspätungen unerkannt.",size=10.35,leading=14.3,lines=3)
callout(685,"Was die Quote beschreibt",
        f"Auch Planwerte können als „keine Warnung“ zählen. Was eine App anzeigte, wissen wir nicht. Auf Busse entfielen am 15. Juli {percent(j['modes'].get('Bus',0)/j['15']['n'],2)} der gemeinsam bewertbaren Halte.",h=72,kind="warn",sz=9.9)
footer("Beispiel aus den acht Kontrollfällen · Für den 15. Juli sind beide Stichtage bei 1.417.695 Halten auswertbar.",
       [("KV8-Felder",BISON),("BISON · Status und Zeitangaben",STATUS),("Quelle der Meldungen",INVENTORY)])

# 3 · Architecture
header(3,"Aufbau   /   Ressourcenbudget","Ein PC, mehrere Worker",
       "Python steuert die Messungen unter Windows. Docker startet für jede Phase die benötigten Container in derselben WSL-2-VM. DuckDB und Spark laufen nacheinander. Vor dem Cassandra-Test stoppen die Rechenworker.")
box(L,169,B,195,PALE,6)
txt(L+15,189,"Windows  ·  versuch.py und versuchsreihe.py",10.3,"B",NAVY)
txt(R-15,189,"Docker Desktop  ·  WSL 2  ·  8 vCPU  ·  bis 12 GiB",9.6,"M",NAVY,"right")
box(L+15,204,B-30,30,NAVY,3.8)
txt(W/2,224,"Gateway  ·  Steuerung und Zusammenführung  ·  2 vCPU und 3 GiB",10.4,"M",WHITE,"center")
ww=(B-50)/3
xw=[L+15+i*(ww+10) for i in range(3)]
line(W/2,234,W/2,245,BLUE,1.1)
line(xw[0]+ww/2,245,xw[2]+ww/2,245,BLUE,1.1)
for i,x in enumerate(xw):
    line(x+ww/2,245,x+ww/2,255,BLUE,1.1)
    box(x,255,ww,45,TINT if i==2 else WHITE,3)
    center(x,273,ww,"Worker "+str(i+1),"2 vCPU · 3 GiB",TEAL if i==2 else BLUE)
    line(x+ww/2,300,x+ww/2,310,BLUE,1.1)
line(xw[0]+ww/2,310,xw[2]+ww/2,310,BLUE,1.1)
line(W/2,310,W/2,320,BLUE,1.1)
box(L+15,320,B-30,29,WHITE,4)
txt(W/2,339,"SSD E  ·  gemeinsames Datenvolume  ·  eigene temporäre Dateien je Container",10.2,"M",NAVY,"center")
footnote(382,"Im Einzelversuch arbeitet Worker 3. Im Dreierbetrieb sind alle drei aktiv. Für die spätere Abfrage nutzt Cassandra drei eigene Container mit je 2 vCPU und 3 GiB. Sie teilen sich die physische Hardware.")
strip(427,"DuckDB 2.0.1","Bei drei Workern teilen die Skripte die Eingabe auf drei eigenständige Prozesse auf. Jeder fasst seine Halte zusammen. Das Gateway vereint die Teilergebnisse mit SQL.")
strip(478,"Spark 4.0.1","Der Scheduler verteilt die Aufgaben auf die Worker. Spark SQL führt die Halte zusammen und verteilt dafür Daten nach Schlüsseln neu. Beide Systeme nutzen denselben C++-Decoder.")
section(546,"Hilft die Aufteilung bei gleichem Budget?")
footnote(564,"Zusatzversuch mit drei Messpaaren. Das gesamte Workerbudget liegt jeweils bei 6 vCPU und 9 GiB. Das Gateway steht in beiden Varianten zusätzlich zur Verfügung.")
table(596,[140,71,71,71,83,B-436],["DuckDB","1 in s","2 in s","3 in s","Median in s","CPU-s"],
      [[name,*[decimal(v[k]["wall_s"],2) for v in b["runs"]],decimal(b["median_s"][k],2),decimal(b["median_cpu_s"][k])]
       for k,name in [("einzeln","1 × 6 vCPU / 9 GiB"),("geteilt","3 × 2 vCPU / 3 GiB")]],height=23,selected=1 if b["median_s"]["einzeln"]<b["median_s"]["geteilt"] else 2)
big,small=b["median_s"]["einzeln"],b["median_s"]["geteilt"]
answer=(f"Der Einzelworker benötigte {percent(1-big/small)} weniger Zeit." if big<small else
        f"Die drei Worker benötigten {percent(1-small/big)} weniger Zeit.")
callout(682,answer,
        f"Der Einzelworker hatte sechs SQL-Threads und 5.250 MB DuckDB-Speicherlimit. Die drei Worker erhielten je ein Drittel davon. Die gemeldete Auslagerung betrug im Median {decimal(b['median_spill_B']['einzeln']/1e6)} MB beim Einzelworker und {decimal(b['median_spill_B']['geteilt']/1e6)} MB bei den drei Workern. Alle sechs Profile stimmten überein.",h=75,sz=9.95)
footer("Der große Einzelworker gehört nur zum Zusatzversuch. Der Hauptvergleich verwendet pro Worker 2 vCPU und 3 GiB.",
       [("WSL-2-Backend",WSL),("Docker-Ressourcenlimits",DOCKER),("Spark-Konfiguration",SPARK)])

# 4 · Resources
header(4,"Aufwand   /   Vorhersage","Wo die Rechenzeit anfällt",
       f"Das erstmalige Bereitstellen der bereits heruntergeladenen Archive dauerte {decimal(d['initial_prepare']['seconds'])} s. Die Wiederverwendung mit erneuter Prüfung dauerte {decimal(d['recheck_s'])} s. Beide Zeiten sind von der Berechnung getrennt.")
label(L,177,"MEDIAN DER REGULÄREN LÄUFE   /   ZEITEN IN SEKUNDEN")
table(190,[101,87,83,75,78,B-424],["Workerzahl","Erste Phase","Endphase","CPU-s","RAM GiB","Lesen GB"],
      [[labels[k],decimal(v["median_parallel_phase_s" if k=="duck3" else "median_map_s"],2),
        decimal(v["median_finish_sql_s" if k=="duck3" else "median_score_s"],2),decimal(v["median_cpu_s"]),
        decimal(v["median_anon_peak_B"]/GIB,2),decimal(v["median_io_read_B"]/1e9,2)] for k,v in m.items()],height=22.8)
footnote(320,"Die erste Phase liest und dekodiert. Bei DuckDB mit drei Workern umfasst sie auch das lokale Verdichten. Die Endphase führt die Teilstände zusammen. Start und Abschluss kommen hinzu. Mediane sind nicht additiv.",3)
paragraph(L,363,"CPU-Sekunden summieren die Rechenzeit der beteiligten Container. Der RAM-Wert zeigt die größte ungefähr gleichzeitige Belegung durch anonyme Speicherseiten. Die Abtastung erfolgt etwa alle 0,5 s. Der Dateicache kommt hinzu.",size=10.1,leading=14.1,lines=3)
section(422,"Wie viel wurde ausgelagert?")
table(438,[112,91,92,102,B-397],["Workerzahl","Spill MB","Shuffle MB","Temp.-Max. MB","Schreiben GB"],
      [[labels[k],decimal(v.get("median_duck_spill_sum_B",v.get("median_disk_spill_B"))/1e6),
        decimal(v["median_shuffle_write_B"]/1e6) if k.startswith("spark") else "–",
        decimal(v["median_duck_max_temp_single_B"]/1e6) if k.startswith("duck") else "–",
        decimal(v["median_io_write_B"]/1e9,2)] for k,v in m.items()],height=21.4)
footnote(562,"Spill ist die vom jeweiligen System gemeldete ausgelagerte Datenmenge. Shuffle zählt bei Spark die für die Umverteilung geschriebenen Bytes. Temp.-Max. ist die größte gleichzeitige Temp-Belegung einer DuckDB-Instanz. Lesen und Schreiben stammen aus der Linux-Containerstatistik.",3)
peak=min(v["host_free_min_B"] for v in MATRIX)
nfits=sum(v["in_forecast"] for v in m.values())
section(623,"Wie gut passten die alten VM-Zeiten?")
txt(L,642,"Alle vier Mediane lagen unter der jeweiligen Untergrenze." if all(v["median_s"]<v["forecast"][0] for v in m.values()) else f"{nfits} von 4 Medianen im vorab festgelegten Bereich",10.1,"M",ORANGE)
for i,(k,v) in enumerate(m.items()):
    x=L+i*B/4
    txt(x,663,labels[k],9.2,"B",NAVY)
    txt(x,680,"Plan "+"–".join(decimal(lim) for lim in v["forecast"])+" s",9.15,"R",GRAY)
    txt(x,695,"Ist "+decimal(v["median_s"])+" s",9.8,"M",NAVY)
paragraph(L,721,f"Die Intervalle beruhen auf früheren QEMU-Läufen. Die Hostlast kann die Zeiten beeinflusst haben. In {integer(sum(v['host_low_samples'] for v in MATRIX))} von {integer(sum(v['host_samples'] for v in MATRIX))} Stichproben standen Windows weniger als 512 MiB zur Verfügung, im Minimum {decimal(peak/MIB,1)} MiB. Kein gemessener Container meldete einen speicherbedingten Prozessabbruch.",size=9.9,leading=13.7,lines=3)
footer("GB und MB sind dezimal. GiB und MiB sind binär. Der Messplan wurde vor der ersten regulären Docker-Berechnung abgelegt.",
       [("DuckDB-Metriken",METRICS),("Linux cgroup v2",CGROUP),("Spark",SPARK)])

# 5 · Query
header(5,"Profilabruf   /   DuckDB, Spark SQL und Cassandra","Wie schnell kommt die Antwort?",
       "Alle drei Systeme erhielten dasselbe fertige Profil. Zuerst haben wir es geladen und vollständig zurückgelesen. Danach haben wir die Antwortzeiten der aufgewärmten Systeme gemessen. Jede Antwort wurde geprüft.")
section(180,"Einmalige Einrichtung je Durchgang")
table(197,[108,232,88,B-428],["System","Arbeitsschritt","Zeilen","Dauer in s"],
      [[ENG[k],desc,"4.209",decimal(queries[k]["profile_setup_s"],3)]
       for k,desc in [("duckdb","Tabelle laden und Index anlegen"),("spark","Eine Cache-Partition materialisieren"),
                      ("cassandra","In die vorbereitete Tabelle schreiben")]],
      align=["left","left","right","right"],height=23.8)
footnote(309,f"Die Tabelle zeigt den Median aus drei Durchgängen mit laufenden Diensten. Im ersten Durchgang dauerte der separate Start der drei Cassandra-Knoten bis zur Bereitschaft rund {decimal(d['start_cass_s'],0)} s. Die Startzeit ist ein Näherungswert.")
section(362,"48 verschiedene Linien im Wechsel")
paragraph(L,383,"Die feste Reihenfolge enthält je zwei Abfragen pro Schlüssel aus Betreiber, Linie und Verkehrsmittel. Enthalten sind 19 Bus-, 18 Tram-, fünf Metro-, vier Boots- und zwei Zuglinien. Jeder Abruf liefert drei Tageswerte.",size=10.2,leading=14.3,lines=3)
table(433,[111,67,103,103,B-384],["System","Clients","Median in ms","P95 in ms","Abfragen/s"],
      [[ENG[k],client,decimal(v["median_ms"],2),decimal(v["p95_ms"],2),decimal(v["queries_per_s"])]
       for client in ("1","8") for k in ("duckdb","spark","cassandra") for v in [queries[k]["mix"][client]]],
      height=22.2)
footnote(606,"Je drei Durchgänge mit 96 Messungen pro System und Clientstufe. Jede Spalte zeigt den Median ihrer drei Werte. Bis zum P95 lagen mindestens 95 % der Antworten vor. In den zwei Zusatzrunden wechselte die Reihenfolge der Systeme.",3)
d8=queries["duckdb"]["mix"]["8"]
c8=queries["cassandra"]["mix"]["8"]
paragraph(L,650,f"Bei acht Clients lagen die Mediane von Cassandra und DuckDB nur {decimal(abs(c8['median_ms']-d8['median_ms']),2)} ms auseinander. Deutlicher war der Unterschied bei den langsamen Antworten. Cassandra erreichte in allen drei Durchgängen ein niedrigeres P95 als DuckDB. Für längere Dauerlast fehlen Messungen.",size=10.25,leading=14.2,lines=3)
label(L,708,"VERGLEICH   /   3 × 32 ABFRAGEN DER HTM-TRAMLINIE 3 JE STUFE")
for i,k in enumerate(("duckdb","spark","cassandra")):
    x=L+i*B/3
    v=queries[k]["hot"]
    txt(x,728,ENG[k],10.0,"B",NAVY)
    txt(x,744,f"{decimal(v['1']['median_ms'],2)} / {decimal(v['8']['median_ms'],2)} ms",10.2,"M",TEAL)
footer("Die Werte für HTM 3 zeigen den Median mit einem bzw. acht Clients. Einzellinie und Linienmix wurden getrennt gemessen.",
       [("Cassandra · Replikation",CASS),("Spark SQL",SPARK),("DuckDB",METRICS)])

# 6 · Resilience
header(6,"Ausfalltests   /   Wiederanlauf","Was beim Ausfall eines Knotens passiert",
       "Cassandra muss eine gespeicherte Antwort liefern. Spark muss eine unterbrochene Berechnung abschließen. Deshalb haben wir für jede Aufgabe einen eigenen Container während des Betriebs gestoppt.")
section(180,"Cassandra 5.0.9  ·  Zwei Kopien pro Partition")
paragraph(L,201,"Eine Partition enthält die Betriebstage für eine Kombination aus Profilversion, Betreiber, Linie und Verkehrsmittel. Die beiden Kopien liegen auf unterschiedlichen Knoten. So waren die 48 getesteten Schlüssel verteilt.",size=10.15,leading=14.3,lines=3)
pairs=d["lookup"]["cassandra"]["pairs"]
for i,(k,v) in enumerate(pairs.items()):
    x=L+i*(B+10)/3
    w=(B-20)/3
    ok=("3" not in k)
    box(x,249,w,54,TINT if ok else WARM,4)
    center(x,270,w,"Knoten "+k,f"{v} Schlüssel",TEAL if ok else ORANGE)
table(323,[167,119,115,B-401],["Zustand","Quorum · OK","Nicht verfügbar","LOCAL_ONE · OK"],
      [[title,rec["LOCAL_QUORUM"]["ok"],rec["LOCAL_QUORUM"]["unavailable"],rec["LOCAL_ONE"]["ok"]]
       for key,title in (("vorher","Drei Knoten aktiv"),("gestoppt","Knoten 3 gestoppt"),("wiederhergestellt","Knoten 3 wieder aktiv"))
       for rec in [c[key]]],height=23.6)
footnote(433,"„Nicht verfügbar“ bezieht sich auf LOCAL_QUORUM. Dort werden bei zwei Replikaten beide Antworten benötigt. Bei LOCAL_ONE reicht eine Antwort. Wir haben die beiden Stufen separat getestet.",3)
paragraph(L,481,"Nach dem Neustart stimmten alle 4.209 Profilzeilen in 1.519 Partitionen. Während der Ausfallprobe blieb das Profil unverändert. Über die Aktualität einer Einzelkopie bei konkurrierenden Änderungen sagt der Test nichts aus.",size=10.0,leading=14.1,lines=3)
section(546,"Spark  ·  Zwei Aufgaben wurden neu vergeben")
evs=d["faults"]["spark_retried"]
timeline=[]
for group in evs:
    for ev in group["attempts"]:
        worker=int(ev["host"].split(".")[-1])-5
        timeline.append([f"{group['stage']} / {group['partition']}",ev["task"],ev["attempt"],worker,
                         integer(ev["end_ms"]-ev["start_ms"]),"Wiederholt und fertig" if ev["result"]=="Success" else "Worker verloren"])
table(562,[105,57,61,57,85,B-365],["Stage / Partition","Task-ID","Versuch","Worker","Dauer in ms","Ereignis"],
      timeline,align=["left","right","right","right","right","left"],height=21.5,sz=9.9)
paragraph(L,696,f"Nach dem Stopp von Worker 2 rechnete Worker 3 die betroffenen Partitionen erneut. Das Profil war vollständig identisch. Die Ausfallprobe dauerte {decimal(d['faults']['spark_wall_s'],2)} s und wurde getrennt ausgewertet. Wie viel Zeit eine Wiederholung zusätzlich kostet, lässt sich aus diesem einzelnen Lauf nicht bestimmen.",size=10.15,leading=14.7,lines=4)
footer("Die Ausfallproben betreffen einzelne Container auf demselben Rechner. Der Ausfall des gesamten PCs wurde nicht getestet.",
       [("Cassandra · Konsistenz und Replikate",CASS),("Spark · Task-Wiederholungen",SPARK)])

# 7 · Appendix and reproducibility
header(7,"Anhang   /   Kontrollen","Wie sich der Versuch prüfen lässt",
       "Die Hauptmessung umfasst den vollständigen Inhalt der drei verfügbaren Tagesdateien. Ein Archivtag beginnt ungefähr um 04:00 Uhr. Er ist daher nicht mit einem Kalendertag oder dem Betriebstag einer Fahrt gleichzusetzen.")
table(170,[136,78,91,67,B-372],["Archivdatum","XZ in GB","Roh in GB","Teile","Meldungszeilen"],
      [[rec["day"],decimal(rec["xz_bytes"]/1e9,3),decimal(rec["raw_bytes"]/1e9,3),
        rec["parts"],integer(rec["updates"])] for rec in d["input"]]+
      [["Gesamt",decimal(sum(rec["xz_bytes"] for rec in d["input"])/1e9,3),"67,472","64","151.254.522"]],
      height=22.6,selected=4)
footnote(298,"Die letzte gespeicherte Meldung stammt vom 17. Juli um 03:52:16 Uhr Ortszeit. Das Fenster enthält auch Teile der Betriebstage 13. und 17. Juli. Vollständig eingelesene Dateien garantieren keine lückenlose Fahrterfassung.",3)
section(350,"Vier Prüfungen vor der Interpretation")
numbered(380,"1","Eingabeteile und Wiederanlauf",
         "Acht Tests im Docker-Image und zwölf unter Windows bestanden. Fehlende, vertauschte oder beschädigte Teile führen zum Neuaufbau des betroffenen Tages. Eine beschädigte Quelle stoppt die Verarbeitung. Alle 64 echten Teile wurden per SHA-256 geprüft.")
numbered(454,"2","Funktion und echte Warnungen",
         "70.422 Meldungszeilen ergaben in allen Varianten 802 Profilzeilen. Zusätzlich deckten 22 echte Meldungszeilen zu acht Halten alle Kombinationen der beiden Warnzeitpunkte und der tatsächlichen Verspätung ab. Die acht Fälle sind gezielt ausgewählt.")
numbered(526,"3","Zeitgrenzen im ausgelieferten Decoder",
         "Acht eindeutige synthetische Fälle bestanden, auch über Mitternacht und bei Zeitumstellungen. Vor einem Mehrjahreslauf brauchen wir Regeln für doppelte und entfallene Ortszeiten. Die drei Julitage liegen außerhalb dieser Übergänge.")
numbered(599,"4","Abgleich mit einer unabhängigen Berechnung",
         "Die separate Python-Kontrolle las alle Archive ohne den C++-Decoder. Die Prüfsumme des Profils und die Zähler für Halte mit beiden Vorlaufzeiten stimmen mit den neuen Ergebnissen überein. 75.380 Halte erstreckten sich über mehrere Archive.")
box(L,668,B,86,PALE,5)
txt(L+13,688,"Offline prüfen  ·  im entpackten Nachweispaket mit Python ab 3.11",10.5,"B",NAVY)
txt(L+13,710,"python -X utf8 Bericht/pruefen.py",10.1,"Code",TEAL)
txt(L+13,729,"Lauf   "+d["tag"],9.25,"Code",BODY)
txt(L+13,744,"SHA-256   9e8224df6ae145ddec165867d0c3e42c44545cffbdd0e08a3202215567209db3",8.65,"Code",BODY)
footer("Sammlung von Adriaan van Natijne und Simon Pellegrom. Eigene Auswahl und Auswertung mit Unterstützung von Codex.",
       [("Archiv und Rechte",ARCHIVE),("CC BY 4.0",RIGHTS),("Dateiliste",INVENTORY),("KV8-Felder",BISON)])

if errors:
    raise ValueError(f"Satzfehler: {errors}")
pdf.save()
print(output.name)
