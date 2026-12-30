"""Fetch official historic Direct-plan TER disclosures for the four selected funds."""
import concurrent.futures
import hashlib
import json
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date,timedelta
from pathlib import Path

from .core import DEFAULT_ROOT,archive_source,connect,issue,now
from .parsers import expense_rows,normalize,scaled

FUNDS={
 '3':{'fund_id':1215,'names':['Aditya Birla Sun Life Banking & PSU Debt Fund'],'code':'ABSL/O/D/BPF/00/01/0013'},
 '53':{'fund_id':1216,'names':['Axis Banking and PSU Debt Fund','Axis Banking & PSU Debt Fund'],'code':'AXIS/O/D/BPF/12/03/0015'},
 '48':{'fund_id':1218,'names':['Bandhan Banking and PSU Debt Fund','Bandhan Banking and PSU Fund','IDFC Banking & PSU Debt Fund','IDFC Banking and PSU Debt Fund'],'code':'BNDN/O/D/BPF/12/10/0025'},
 '6':{'fund_id':1220,'names':['DSP Banking and PSU Debt Fund','DSP Banking & PSU Debt Fund','DSP BlackRock Banking & PSU Debt Fund'],'code':'DSPM/O/D/BPF/13/08/0025'},
}


def tasks(root):
    available=set()
    for p in (root/'data/raw').glob('ter_months_????-????.json'):
        year=p.stem.removeprefix('ter_months_')
        for item in json.loads(p.read_text(encoding='utf8')):
            value=item.get('MonthNumber','')
            try:
                month,yr=map(int,value.split('-'))
                date(yr,month,1)
                if date(2018,1,1)<=date(yr,month,1)<=date(2026,11,1): available.add(value)
            except (ValueError,TypeError): continue
    for month in sorted(available,key=lambda m:(int(m[-4:]),int(m[:2]))):
        for amc in FUNDS:
            query=urllib.parse.urlencode({'MF_ID':amc,'Month':month,'strCat':'-1','strType':'-1','excel':'true'})
            url='https://www.amfiindia.com/api/populate-te-rdata-revised?'+query
            yield amc,month,url,root/'data/raw/ter_history_banking'/f'{amc}_{month}.xlsx'


def download(task):
    amc,month,url,path=task
    if path.exists() and zipfile.is_zipfile(path): return task,None
    path.parent.mkdir(parents=True,exist_ok=True)
    error=None
    for attempt in range(3):
        try:
            time.sleep(1)
            req=urllib.request.Request(url,headers={'User-Agent':'NAV Research workspace/0.3'})
            with urllib.request.urlopen(req,timeout=70) as response: data=response.read()
            partial=path.with_suffix('.part');partial.write_bytes(data)
            if not zipfile.is_zipfile(partial): raise ValueError('AMFI did not return a complete XLSX report')
            partial.replace(path);return task,None
        except Exception as exc:
            error=str(exc)
            if attempt<2:time.sleep(2**attempt)
    return task,error


def run(root=DEFAULT_ROOT):
    conn=connect(root);report={'started_at':now(),'completed':0,'failed':[],'inserted':0,'duplicates':0,'conflicts':0,'invalid':0}
    for p in (root/'data/raw').glob('ter_months_????-????.json'):
        year=p.stem.removeprefix('ter_months_')
        archive_source(conn,root,p,'https://www.amfiindia.com/api/populate-ter-month?year='+year,'expense_history_index',{'financial_year':year})
    all_tasks=list(tasks(root))
    offered={task[1] for task in all_tasks}
    expected={f'{month:02d}-{year}' for year in range(2018,2027) for month in range(1,13)
              if (year,month)<=(2026,11)}
    report['months_absent_from_index']=sorted(expected-offered,key=lambda m:(int(m[-4:]),int(m[:2])))
    print(f'Checking {len(all_tasks)} official TER reports',flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        for task,error in executor.map(download,all_tasks):
            amc,month,url,path=task
            if error:
                report['failed'].append({'amc':amc,'month':month,'error':error});print('FAILED',amc,month,error,flush=True);continue
            source=archive_source(conn,root,path,url,'expense_history_banking',{'amc':amc,'month':month})
            target=FUNDS[amc];plan_id=conn.execute('SELECT id FROM plans WHERE fund_id=? AND plan_type=?',(target['fund_id'],'DIRECT')).fetchone()[0]
            aliases={normalize(n) for n in target['names']}
            for row_no,day,r in expense_rows(path):
                if day>'2026-11-15' or day<'2018-01-01':continue
                code=r.get('NSDL Scheme Code','').strip()
                name=normalize(r.get('Scheme Name',''))
                # Non-empty, scheme-shaped codes must agree; names alone cannot override them.
                if code!=target['code'] and (name not in aliases or '/' in code):continue
                components={k:v for k,v in r.items() if k.startswith('Direct Plan - ')}
                try:values={k:scaled(v) for k,v in components.items()}
                except ValueError as exc:
                    report['invalid']+=1;issue(conn,'historical_ter_invalid',target['fund_id'],f'{day}: {exc}',source,row_no);continue
                total_key=next((k for k in components if 'Total TER' in k),None)
                total=values.get(total_key)
                if total is None:continue
                existing=conn.execute('SELECT total_ter_scaled FROM expense_disclosures WHERE plan_id=? AND observation_date=? AND scope=?',(plan_id,day,'plan')).fetchall()
                if any(row[0]==total for row in existing):report['duplicates']+=1;continue
                if existing:
                    report['conflicts']+=1;issue(conn,'ter_conflict',target['fund_id'],f'{day}: differing official expense disclosures require review',source,row_no)
                version='AMFI_BER_2026' if any('BER' in k for k in components) else 'AMFI_LEGACY_TER'
                signature=hashlib.sha256(json.dumps([plan_id,day,version,components],sort_keys=True).encode()).hexdigest()
                raw={k:v for k,v in r.items() if not k.startswith('Regular Plan - ')}
                raw['_mapping_basis']='official scheme code' if code==target['code'] else 'exact official AMC and documented scheme alias'
                if amc=='48' and name.startswith('idfc'):raw['_alias_evidence']='https://assets.bandhanmutual.com/2024/09/Stewardship-Policy-Equity.pdf'
                cur=conn.execute('''INSERT OR IGNORE INTO expense_disclosures(plan_id,scope,observation_date,reference_start,reference_end,reference_basis,frequency,definition_version,total_ter_scaled,total_raw,source_id,source_row,raw_json,fingerprint)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(plan_id,'plan',day,None,None,'Reference period not inferred from historic TER export','daily_disclosure',version,total,components.get(total_key),source,row_no,json.dumps(raw,ensure_ascii=False),signature))
                if cur.rowcount:
                    for label,raw_value in components.items():conn.execute('INSERT INTO expense_components VALUES(?,?,?,?)',(cur.lastrowid,label,values[label],raw_value))
                    report['inserted']+=1
            conn.commit();report['completed']+=1
            if report['completed']%25==0:print(f"Processed {report['completed']}/{len(all_tasks)}; added {report['inserted']} disclosures",flush=True)
    report['finished_at']=now()
    report['coverage']=[dict(r) for r in conn.execute('''SELECT f.name,COUNT(*) observations,MIN(e.observation_date) first_date,MAX(e.observation_date) last_date
        FROM funds f JOIN plans p ON p.fund_id=f.id JOIN expense_disclosures e ON e.plan_id=p.id WHERE f.id IN (1215,1216,1218,1220) GROUP BY f.id''')]
    (root/'reports/banking_ter_backfill.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    conn.close();print(json.dumps(report,indent=2),flush=True);return report


if __name__=='__main__':run()
