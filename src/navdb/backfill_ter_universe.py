"""Backfill official AMFI Direct-plan TER reports with conservative fund matching."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import shutil
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import date

from .backfill_ter import FUNDS, tasks as banking_tasks
from .collect import ter_url
from .core import DEFAULT_ROOT, archive_source, connect, issue, now
from .parsers import expense_rows, normalize, parent_name, scaled, xlsx_rows

SBI_BANKING_CODE='SBIM/O/D/BPF/09/10/0034'
SBI_BANKING_NAMES={normalize('SBI BANKING & PSU FUND'),normalize('SBI BANKING & PSU DEBT FUND')}
SBI_BANKING_EVIDENCE='https://www.sbimf.com/docs/default-source/scheme-factsheets/all-sbimf-schemes-factsheet-october-2026.pdf'
ABSL_GILT_CODE='ABSL/O/D/GIL/99/10/0011'
ABSL_GILT_NAMES={normalize('Aditya Birla Sun Life Government Securities Fund'),normalize('Aditya Birla Sun Life Gilt Fund')}
ABSL_GILT_EVIDENCE='https://mutualfund.adityabirlacapital.com/-/media/bsl/files/resources/forms/statementofadditionalinformation/statement_of_additional_information-301026.pdf'
VERIFIED_RENAMES={SBI_BANKING_CODE:(SBI_BANKING_NAMES,SBI_BANKING_EVIDENCE),ABSL_GILT_CODE:(ABSL_GILT_NAMES,ABSL_GILT_EVIDENCE)}
# AMFI's August 2026 disclosures show these names on successive dates under
# the same scheme code. Each pair was checked for date overlap and a unique
# Direct-plan identity; the archived workbook remains the evidence.
AMFI_AUG_2026_RENAMES={
    'ABSL/O/D/FLF/03/05/0021':('Aditya Birla Sun Life Floating Rate Fund','Aditya Birla Sun Life Floating Interest Rate Fund','Aditya Birla Sun Life Floating Interest Rates Fund'),
    'ABSL/O/D/MLD/95/10/0003':('Aditya Birla Sun Life Income Fund','Aditya Birla Sun Life Medium to Long Term Fund'),
    'BNDN/O/D/MLD/00/06/0001':('Bandhan Medium to Long Duration Fund','Bandhan Medium to Long Term Fund'),
    'HDFC/O/D/MLD/00/07/0005':('HDFC Income Fund','HDFC Medium to Long Term Fund'),
    'ICIC/O/D/MLD/08/05/0033':('ICICI Prudential Bond Fund','ICICI Prudential Medium to Long Term Fund'),
    'KOTM/O/D/MLD/99/10/0005':('Kotak Bond Fund','Kotak Medium to Long Term Fund'),
    'NIMF/O/D/MLD/97/12/0003':('Nippon India Medium to Long Duration Fund','Nippon India Medium to Long Term Fund'),
    'AXIS/O/D/LOW/09/09/0001':('Axis Treasury Advantage Fund','Axis Ultra Short to Short Term Fund'),
    'BNDN/O/D/LOW/05/07/0012':('Bandhan Low Duration Fund','Bandhan Ultra Short to Short Term Fund'),
    'HDFC/O/D/LOW/18/03/0032':('HDFC Low Duration Fund','HDFC Ultra Short to Short Term Fund'),
    'ICIC/O/D/LOW/98/05/0005':('ICICI Prudential Savings Fund','ICICI Prudential Ultra Short to Short Term Fund'),
    'KOTM/O/D/LOW/08/03/0024':('Kotak Low Duration Fund','Kotak Ultra Short to Short Term Fund'),
    'NIMF/O/D/LOW/06/10/0029':('Nippon India Low Duration Fund','Nippon India Ultra Short to Short Term Fund'),
    'SBIM/O/D/LOW/07/08/0030':('SBI Low Duration Fund','SBI Ultra Short to Short Term Fund'),
    'UTIM/O/D/LOW/99/07/0010':('UTI Low Duration Fund','UTI Ultra Short to Short Term Fund'),
}
for _code,_names in AMFI_AUG_2026_RENAMES.items():
    VERIFIED_RENAMES[_code]=({normalize(name) for name in _names},ter_url('08-2026'))
# Earlier AMFI workbooks establish an additional link in two name histories.
AMFI_EARLIER_RENAMES={
    'BNDN/O/D/MLD/00/06/0001':('Bandhan Bond Fund - Income Plan','11-2025'),
    'NIMF/O/D/MLD/97/12/0003':('Nippon India Income Fund','06-2025'),
}
for _code,(_name,_month) in AMFI_EARLIER_RENAMES.items():
    VERIFIED_RENAMES[_code][0].add(normalize(_name))
DSP_LOW_CODE='DSPM/O/D/LOW/14/11/0029'
DSP_LOW_EVIDENCE='https://www.dspim.com/media/pages/mandatory-disclosures/disclosures-under-offer-documents/scheme-comparison/7829f34555-1775818175/debt.pdf'
DSP_LOW_NAMES={normalize('DSP Low Duration Fund'),normalize('DSP Ultra Short to Short Term Fund')}
VERIFIED_RENAMES[DSP_LOW_CODE]=(DSP_LOW_NAMES,DSP_LOW_EVIDENCE)

def official_code(value):
    value=(value or '').strip()
    return value if re.fullmatch(r'[A-Za-z0-9]+(?:/[A-Za-z0-9]+){5,}',value) else ''


def matching_indexes(conn):
    names=defaultdict(set);codes=defaultdict(set);fund_codes=defaultdict(set)
    for f,p,name in conn.execute("SELECT f.id,p.id,f.name FROM funds f JOIN plans p ON p.fund_id=f.id WHERE p.plan_type='DIRECT'"):
        names[normalize(name)].add((f,p))
    # Historical scheme aliases are linked to a stable accepted AMFI series;
    # retain all candidates and refuse names shared by different fund identities.
    for fund,plan,name in conn.execute('''SELECT DISTINCT p.fund_id,p.id,a.name FROM series_aliases a
        JOIN nav_series s ON s.id=a.series_id JOIN plans p ON p.id=s.plan_id WHERE p.plan_type='DIRECT' '''):
        parent=parent_name(name)
        if parent:names[normalize(parent)].add((fund,plan))
    for fund,plan,code in conn.execute("SELECT i.fund_id,p.id,i.value FROM identifiers i JOIN plans p ON p.fund_id=i.fund_id WHERE i.kind='SEBI_SCHEME' AND p.plan_type='DIRECT'"):
        if official_code(code): codes[code].add((fund,plan));fund_codes[fund].add(code)
    # Previously researched AMC-specific aliases, including IDFC -> Bandhan.
    aliases=defaultdict(set)
    for info in FUNDS.values():
        row=conn.execute("SELECT id FROM plans WHERE fund_id=? AND plan_type='DIRECT'",(info['fund_id'],)).fetchone()
        if row:
            for name in info['names']: aliases[normalize(name)].add((info['fund_id'],row[0]))
    # Resolve documented names through unique official scheme codes.
    for code,(verified_names,_) in VERIFIED_RENAMES.items():
        if len(codes.get(code,set()))==1:
            for name in verified_names: aliases[name].update(codes[code])
    return names,codes,fund_codes,aliases


def match_record(record,name_codes,code_names,indexes):
    names,codes,fund_codes,aliases=indexes
    name=normalize(record.get('Scheme Name',''));code=official_code(record.get('NSDL Scheme Code',''))
    verified_names=VERIFIED_RENAMES.get(code,(set(),None))[0]
    if code and len(code_names.get(code,set()))>1 and not (code_names[code]<=verified_names and name in verified_names and len(codes.get(code,set()))==1):
        return None,'official scheme code is shared by different source names'
    if code and code in codes:
        if len(codes[code])==1:
            candidate=next(iter(codes[code]))
            if candidate in names.get(name,set()) or candidate in aliases.get(name,set()):
                return candidate,'verified official code and exact fund name or documented alias'
            return None,'official code maps to a differently named fund without verified alias'
        return None,'official scheme code maps to multiple funds'
    # A historic AMC/alias match is accepted only when an explicit published code
    # agrees with its known code, or when the source has no scheme-shaped code.
    if name in aliases and len(aliases[name])==1:
        fund,plan=next(iter(aliases[name]))
        if not code or code in fund_codes[fund]: return (fund,plan),'documented exact historical alias'
    matches=names.get(name,set())
    if len(matches)!=1: return None,'no unique exact fund name'
    fund,plan=next(iter(matches))
    if len(name_codes.get(name,set()))>1: return None,'same source name has multiple official scheme codes'
    if code and fund_codes[fund] and code not in fund_codes[fund]: return None,'scheme code conflicts with known fund identifier'
    return (fund,plan),'unique exact fund name with no conflicting code'


def download(month,path):
    if path.exists():
        if not zipfile.is_zipfile(path): raise ValueError(f'Invalid archived XLSX: {path}')
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    pilot=path.parent.parent/f'ter_{month.replace("-","_")}.xlsx'
    if pilot.exists() and zipfile.is_zipfile(pilot):
        shutil.copyfile(pilot,path)
        return
    for attempt in range(4):
        try:
            time.sleep(1)
            req=urllib.request.Request(ter_url(month),headers={'User-Agent':'NAV Research workspace/0.5'})
            with urllib.request.urlopen(req,timeout=120) as response: data=response.read()
            part=path.with_suffix('.part');part.write_bytes(data)
            if not zipfile.is_zipfile(part): raise ValueError('AMFI response is not a complete XLSX')
            part.replace(path);return
        except Exception:
            if attempt==3: raise
            time.sleep(4*(2**attempt))


def import_month(conn,root,month,path,indexes,start='2018-01-01',end='2026-11-15',source_kind='expense_history_universe',only_names=None,*,commit=True):
    valid_header=False
    for _,cells in xlsx_rows(path):
        if 'NSDL Scheme Code' in cells and ('TER Date' in cells or 'Date' in cells) and any(c.startswith('Direct Plan - ') for c in cells):
            valid_header=True;break
    if not valid_header:raise ValueError('TER workbook has no recognized Direct-plan disclosure header.')
    source=archive_source(conn,root,path,ter_url(month),source_kind,{'month':month,'start':start,'end':end})
    name_codes=defaultdict(set);code_names=defaultdict(set); selected=[]
    for row,day,record in expense_rows(path):
        code=official_code(record.get('NSDL Scheme Code',''))
        if code:
            name=normalize(record.get('Scheme Name',''))
            name_codes[name].add(code);code_names[code].add(name)
        if only_names is not None and normalize(record.get('Scheme Name','')) in only_names: selected.append((row,day,record))
    stats=Counter(); decisions={}; flagged=set();latest_matched_date=None
    for row,day,record in (selected if only_names is not None else expense_rows(path)):
        if not start<=day<=end: continue
        stats['source_rows']+=1
        components={k:v for k,v in record.items() if k.startswith('Direct Plan - ')}
        try: values={k:scaled(v) for k,v in components.items()}
        except ValueError as exc:
            stats['invalid_rows']+=1
            key=('invalid',record.get('Scheme Name',''),str(exc))
            if key not in flagged: issue(conn,'historical_ter_invalid',key[1],str(exc),source,row);flagged.add(key)
            continue
        if not any(v is not None for v in values.values()):stats['no_direct_values']+=1;continue
        key=(normalize(record.get('Scheme Name','')),official_code(record.get('NSDL Scheme Code','')))
        if key not in decisions: decisions[key]=match_record(record,name_codes,code_names,indexes)
        target,basis=decisions[key]
        if target is None:
            stats['unmapped_rows']+=1
            if key not in flagged:
                issue(conn,'historical_ter_unmapped',record.get('NSDL Scheme Code') or record.get('Scheme Name'),
                      f"{record.get('Scheme Name')}: {basis}; see archived source for all affected rows",source,row)
                flagged.add(key)
            continue
        fund,plan=target
        latest_matched_date=max(latest_matched_date or day,day)
        total_key=next((k for k in components if 'Total TER' in k),None)
        total=values.get(total_key)
        version='AMFI_BER_2026' if any('BER' in k for k in components) else 'AMFI_LEGACY_TER'
        fingerprint=hashlib.sha256(json.dumps([plan,day,version,components],sort_keys=True).encode()).hexdigest()
        old=conn.execute("SELECT fingerprint,total_ter_scaled FROM expense_disclosures WHERE plan_id=? AND scope='plan' AND observation_date=?",(plan,day)).fetchall()
        if any(r[0]==fingerprint for r in old):stats['duplicates']+=1;continue
        if old:
            stats['conflicts']+=1
            issue(conn,'ter_conflict',fund,f'{day}: multiple different disclosures retained for review',source,row)
        raw={k:v for k,v in record.items() if not k.startswith('Regular Plan - ')}
        raw['_mapping_basis']=basis
        if key[1] in AMFI_AUG_2026_RENAMES:
            raw['_alias_evidence']=ter_url('08-2026')
            raw['_alias_evidence_archive']='data/raw/universe_ter_history/ter_08-2026.xlsx'
        if key[0] in DSP_LOW_NAMES and (not key[1] or key[1]==DSP_LOW_CODE):
            raw['_alias_evidence']=DSP_LOW_EVIDENCE
        for evidence_code,(evidence_name,evidence_month) in AMFI_EARLIER_RENAMES.items():
            if key[0]==normalize(evidence_name) and (not key[1] or key[1]==evidence_code):
                raw['_alias_evidence']=ter_url(evidence_month)
                raw['_alias_evidence_archive']=f'data/raw/universe_ter_history/ter_{evidence_month}.xlsx'
        if basis=='documented exact historical alias' and key[0].startswith('idfc'):
            raw['_alias_evidence']='https://assets.bandhanmutual.com/2024/09/Stewardship-Policy-Equity.pdf'
        if key[0] in SBI_BANKING_NAMES and key[0]==normalize('SBI BANKING & PSU FUND'):
            raw['_alias_evidence']=SBI_BANKING_EVIDENCE
        if key[0]==normalize('Aditya Birla Sun Life Government Securities Fund'):
            raw['_alias_evidence']=ABSL_GILT_EVIDENCE
        cur=conn.execute('''INSERT OR IGNORE INTO expense_disclosures(plan_id,scope,observation_date,reference_start,reference_end,
            reference_basis,frequency,definition_version,total_ter_scaled,total_raw,source_id,source_row,raw_json,fingerprint)
            VALUES(?,'plan',?,NULL,NULL,'Reference period not inferred from historical export','daily_disclosure',?,?,?,?,?,?,?)''',
            (plan,day,version,total,components.get(total_key),source,row,json.dumps(raw,ensure_ascii=False),fingerprint))
        if cur.rowcount:
            conn.executemany('INSERT INTO expense_components VALUES(?,?,?,?)',[(cur.lastrowid,k,values[k],v) for k,v in components.items()])
            stats['inserted']+=1
        else:stats['duplicates']+=1
    if commit: conn.commit()
    result=dict(stats)
    if latest_matched_date:result['latest_matched_date']=latest_matched_date
    return result


def run(root=DEFAULT_ROOT,max_months=None):
    months=sorted({task[1] for task in banking_tasks(root)},key=lambda m:(int(m[-4:]),int(m[:2])),reverse=True)
    expected={f'{month:02d}-{year}' for year in range(2018,2027) for month in range(1,13) if (year,month)<=(2026,11)}
    report_path=root/'reports/universe_ter_backfill.json';report_path.parent.mkdir(parents=True,exist_ok=True)
    report=json.loads(report_path.read_text(encoding='utf8')) if report_path.exists() else {'started_at':now(),'completed':{},'failed':{}}
    report.update(total_months=len(months),months_absent_from_index=sorted(expected-set(months),key=lambda m:(int(m[-4:]),int(m[:2]))))
    pending=[m for m in months if m not in report['completed']]
    if max_months is not None:pending=pending[:max_months]
    def path_for(m):return root/'data/raw/universe_ter_history'/f'ter_{m}.xlsx'
    def save():
        report['totals']=dict(sum((Counter({k:v for k,v in x['import'].items() if isinstance(v,int)}) for x in report['completed'].values()),Counter()))
        report['status']='complete' if len(report['completed'])==len(months) else 'partial'
        report['last_updated']=now()
        temp=report_path.with_suffix('.tmp');temp.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8');temp.replace(report_path)
    conn=connect(root);indexes=matching_indexes(conn)
    # A single worker downloads one report ahead, limiting load on AMFI.
    executor=concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future=executor.submit(download,pending[0],path_for(pending[0])) if pending else None
    try:
        for i,month in enumerate(pending):
            print(f'Processing TER {month} ({len(report["completed"])}/{len(months)} complete)',flush=True)
            try:
                current=future;future=None
                current.result()
                future=executor.submit(download,pending[i+1],path_for(pending[i+1])) if i+1<len(pending) else None
                stats=import_month(conn,root,month,path_for(month),indexes)
                report['completed'][month]={'path':path_for(month).relative_to(root).as_posix(),'import':stats,'finished_at':now()}
                report['failed'].pop(month,None)
                print(f"  added {stats.get('inserted',0)}; unmapped {stats.get('unmapped_rows',0)}; conflicts {stats.get('conflicts',0)}",flush=True)
            except Exception as exc:
                conn.rollback();report['failed'][month]={'error':str(exc),'at':now()};print(f'  FAILED: {exc}',flush=True)
                if i+1<len(pending) and future is None:future=executor.submit(download,pending[i+1],path_for(pending[i+1]))
            save()
        save();return report
    finally:
        executor.shutdown(wait=True,cancel_futures=True);conn.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--max-months',type=int)
    args=parser.parse_args();r=run(max_months=args.max_months)
    print(f"Status: {r['status']}; {len(r['completed'])}/{r['total_months']} months completed; {len(r['failed'])} failed.",flush=True)
