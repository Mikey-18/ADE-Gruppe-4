"""Prüfproben für die Auswertung. Nur zum regenerieren der kleinen Zusatzdaten."""
import csv, io, json
from pathlib import Path
import pyarrow.parquet as pq
import pyarrow as pa
from aufbereitung import SCHEMA
from arbeit import digest
from quellen import read

path=Path("/code/Beispiele")
dest=Path("/ziel")
raw=path/"warnmeldungen.raw"
labels=read(path/"warnfaelle.json")
config={}

def save(name,rows):
    # Verteile die Einträge auf drei Dateien, auch identische Zeitstempel.
    names=[]
    for idx in range(3):
        file=dest/(name+f"-{idx}.parquet")
        pq.write_table(pa.Table.from_pylist(rows[idx::3],schema=SCHEMA),file)
        names.append("extra/"+file.name)
    config[name]=dict(files=names,dates=sorted(set(r["OperationDate"] for r in rows)))
    return name

def verify(name,want):
    config[name].update(sha256=digest(sorted(want)),rows=len(want))
    (dest/(name+".json")).write_text(json.dumps(sorted(want)),"utf8")

def main():
    examples=[]
    for receipt,_,msg,*trailing in csv.reader(io.StringIO(raw.read_text('utf-8-sig'))):
        keys=None
        for line in msg.splitlines():
            if line.startswith('\\L'):
                keys=line[2:].split('|')
            elif line and not line.startswith('\\') and keys:
                values=dict(zip(keys,line.split('|')))
                row={k:(None if v==r'\0' else v) for k,v in values.items()}
                row.update(ArchiveReceipt=receipt,ArchiveDay='2024-07-15')
                examples.append(row)
    expected={}
    for c in labels['cases']:
        owner,day,line,*_=c['key'].split('|')
        group=(day,owner,line,c["mode"])
        counts=expected.setdefault(group,[0]*12)
        counts[0]+=1
        for h,pos in (("15",4),("30",8)):
            counts[pos]+=1
            label=c["expected"+h]
            if label!="TN":counts[pos+{"TP":1,"FP":2,"FN":3}[label]]+=1
    if len(examples)!=22 or len(labels['cases'])!=8:
        raise ValueError("Unvollständige Kontrolldaten")
    print(len(labels['cases']),'echte Kontrollfälle aus',len(examples),'Meldungen')
    verify(save('kontrolle',examples), [[*k,*v] for k,v in expected.items()])
    # Künstliche Grenzfälle, pro Fall eine eigene Linie und ein Fahrthalt.
    # Abend des Betriebstags 14. Juli. 28:01 Uhr ist der Folgetag um 04:01 Uhr.
    base = dict(OperationDate='2024-07-14', DataOwnerCode='TEST', TransportType='Bus',
                JourneyNumber='01', FortifyOrderNumber='0', UserStopOrderNumber='1',
                UserStopCode='001', TargetDepartureTime='28:01:00',
                TripStopStatus='DRIVING', PredictionInaccurate='0',
                CancelledCall='0', CancelledJourney='0', ArchiveDay='2024-07-14')
    def msg(t, pred=None, **changes):
        return {**base, 'ArchiveReceipt': '2024-07-15 '+t+'+02:00',
                'ExpectedDepartureTime': pred, **changes}
    early = msg('03:31:00', '28:05:59')   # exakt T-30, noch 1 s unter der Schwelle
    point = msg('03:46:00', '28:06:00')   # exakt T-15, exakt 5 min Verspätung
    after = msg('03:46:00.000001', '28:01:00')
    passed = msg('04:06:03', TripStopStatus='PASSED', RecordedDepartureTime='28:06:00',
                 ArchiveDay='2024-07-15')
    cases = []
    want = []
    def add(name, messages, t15='TP', t30='FN', changed=0, cancelled=0, multi=1):
        for row in messages:
            cases.append(dict(row, LinePlanningNumber=name))
        def counts(label):
            return [int(label is not None), int(label=='TP'), int(label=='FP'), int(label=='FN')]
        want.append(['2024-07-14','TEST',name,'Bus',1,changed,cancelled,multi,
                     *counts(t15),*counts(t30)])
    add('Stichtage', [early, point, after, passed])
    add('Ausfall', [early, point, passed, msg('04:07:00', ArchiveDay='2024-07-15',
                                              CancelledCall='TRUE')], None, None, cancelled=1)
    add('Planwechsel', [early, point, dict(passed, TargetDepartureTime='28:02:00')],
        None, None, changed=1)
    add('Ungenau', [early, dict(point, PredictionInaccurate='1'), passed], None)
    add('Fehlt', [early, dict(point, ExpectedDepartureTime=None), passed], None)
    add('Konflikt', [early, point, dict(point, ExpectedDepartureTime='28:01:00'), passed], None)
    add('KeinPassed', [early, point, dict(passed, TripStopStatus='DRIVING')], None, None)
    add('Doppelt', [early, point, point, passed, passed])
    add('Fehlalarm', [early, point, dict(passed, RecordedDepartureTime='28:05:59')], 'FP', 'TN')
    add('Nur15', [point, passed], 'TP', None)
    verify(save('grenzen',cases), want)
    # Realer Zeitwechsel, Betrieb nach Mitternacht und Einschluss der Frist auf die Mikrosekunde.
    checks=read(path/'zeitregeln.json')['cases']
    data=[]
    expected=[]
    for i,c in enumerate(checks):
        tag=c['date']
        name='Zeit'+str(i)
        data.append(dict(base,DataOwnerCode='ZEIT',OperationDate=tag,ArchiveDay=tag,
                         ArchiveReceipt=c["receipt"],LinePlanningNumber=name,TargetDepartureTime=c["plan"],
                         ExpectedDepartureTime=c["prediction"],RecordedDepartureTime=c["actual"],TripStopStatus="PASSED"))
        a,b,ist=c['verified']
        def cnt(warn):
            if ist<0 or warn<0:return [0,0,0,0]
            return [1,int(ist==warn==1),int(ist==0 and warn==1),int(ist==1 and warn==0)]
        expected.append([tag,'ZEIT',name,'Bus',1,0,0,0,*cnt(a),*cnt(b)])
    verify(save("zeit",data),expected)
    rows=read(path/"auszug.json")['rows']
    files=sorted((path/"klein").glob("*.parquet"))
    days=set()
    for f in files:
        days.update(pq.read_table(f,columns=["OperationDate"]).column(0).unique().to_pylist())
    config["klein"]=dict(files=["klein/"+f.name for f in files],dates=sorted(days),
                         rows=len(rows),sha256=digest(rows))
    import json
    (dest/"soll.json").write_text(json.dumps(config,indent=2),"utf8")

if __name__=="__main__":
    main()
