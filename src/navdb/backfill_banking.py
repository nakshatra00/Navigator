"""Backfill official AMFI reports for the four Banking & PSU peer funds."""
import concurrent.futures
import gzip
import json
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from .core import DEFAULT_ROOT, archive_source, connect, issue, now
from .parsers import nav_rows, plan_kind, scaled

TARGETS = {'119550': 3, '120438': 53, '121279': 48, '124175': 6}


def transfer_peer(root=DEFAULT_ROOT):
    source = connect(root / 'reports/ui-test-data')
    target = connect(root)
    try:
        peer = source.execute("SELECT * FROM peer_sets WHERE name=?", ('Banking PSU Debt Fund',)).fetchone()
        if not peer: raise ValueError('The selected peer set is not present in the test database.')
        members = source.execute('SELECT * FROM peer_set_memberships WHERE peer_set_id=? ORDER BY id', (peer['id'],)).fetchall()
        if {m['fund_id'] for m in members} != {1215,1216,1218,1220}:
            raise ValueError('The source peer membership changed; inspect it before transfer.')
        sub = source.execute('SELECT * FROM subcategories WHERE id=?', (peer['subcategory_id'],)).fetchone()
        target_sub = target.execute('SELECT * FROM subcategories WHERE id=?', (sub['id'],)).fetchone()
        if not target_sub or target_sub['name'] != sub['name'] or target_sub['category_id'] != sub['category_id']:
            raise ValueError('Subcategory identity differs between databases.')
        with target:
            existing = target.execute('SELECT id FROM peer_sets WHERE name=? AND subcategory_id=?', (peer['name'], sub['id'])).fetchone()
            if existing:
                peer_id = existing['id']
                found = target.execute('SELECT fund_id,valid_from,valid_to FROM peer_set_memberships WHERE peer_set_id=?', (peer_id,)).fetchall()
                if {(m['fund_id'],m['valid_from'],m['valid_to']) for m in found} != {(m['fund_id'],m['valid_from'],m['valid_to']) for m in members}:
                    raise ValueError('A peer set with the same name has different membership; no changes made.')
            else:
                peer_id = target.execute('INSERT INTO peer_sets(subcategory_id,name,description,archived) VALUES(?,?,?,?)', (sub['id'],peer['name'],peer['description'],peer['archived'])).lastrowid
                for member in members:
                    source_fund = source.execute('SELECT identity_key FROM funds WHERE id=?', (member['fund_id'],)).fetchone()
                    actual = target.execute('SELECT identity_key FROM funds WHERE id=?', (member['fund_id'],)).fetchone()
                    if not actual or actual['identity_key'] != source_fund['identity_key']:
                        raise ValueError('Fund identity differs between databases.')
                    target.execute('INSERT INTO peer_set_memberships(peer_set_id,fund_id,valid_from,valid_to,reason) VALUES(?,?,?,?,?)', (peer_id,member['fund_id'],member['valid_from'],member['valid_to'],member['reason']))
                target.execute('INSERT INTO audit_events(recorded_at,action,details_json) VALUES(?,?,?)', (now(),'transfer_user_peer_set',json.dumps({'source':'reports/ui-test-data/data/nav.sqlite','source_peer_id':peer['id'],'peer_id':peer_id,'fund_ids':[m['fund_id'] for m in members]})))
            setting=target.execute("SELECT value FROM settings WHERE key='banking_comparison_peer_id'").fetchone()
            if setting and setting['value'] != str(peer_id):
                raise ValueError('Another Banking & PSU comparison peer set is already configured.')
            target.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('banking_comparison_peer_id',?)",(str(peer_id),))
        return peer_id
    finally:
        source.close(); target.close()


def requests_for_history(root, end):
    start = date(2013,1,1)
    end = date.fromisoformat(end)
    while start <= end:
        last = min(start + timedelta(days=89), end)
        for code, amc in TARGETS.items():
            fmt=lambda d:d.strftime('%d-%b-%Y')
            query=urllib.parse.urlencode({'mf':amc,'tp':1,'frmdt':fmt(start),'todt':fmt(last)})
            yield code, amc, start.isoformat(), last.isoformat(), 'https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?'+query, root / 'data/raw/banking_history' / f'{amc}_{start}_{last}.txt.gz'
        start=last+timedelta(days=1)


def download(spec):
    code,amc,start,end,url,path=spec
    if path.exists():
        with gzip.open(path,'rb') as f: header=f.read(300)
        if b'Scheme Code;' in header: return spec, None
    path.parent.mkdir(parents=True,exist_ok=True)
    error=None
    for attempt in range(3):
        try:
            request=urllib.request.Request(url,headers={'User-Agent':'NAV Research workspace/0.2'})
            with urllib.request.urlopen(request, timeout=75) as response: data=response.read()
            if b'Scheme Code;' not in data[:300]: raise ValueError('AMFI returned a non-report response')
            temp=path.with_suffix('.part')
            temp.write_bytes(gzip.compress(data,mtime=0)); temp.replace(path)
            return spec,None
        except Exception as exc:
            error=str(exc)
            if attempt<2: time.sleep(2**attempt)
    return spec,error


def run(root=DEFAULT_ROOT, end='2026-10-15'):
    conn=connect(root)
    result={'started_at':now(),'end':end,'completed':0,'failed':[],'rows_inserted':0,'duplicates':0,'conflicts':0}
    series={r['amfi_code']:r['id'] for r in conn.execute("SELECT id,amfi_code FROM nav_series WHERE amfi_code IN ('119550','120438','121279','124175')")}
    if set(series)!=set(TARGETS): raise ValueError('A selected Direct Growth series is missing.')
    for code in TARGETS:
        p=root / 'data/raw' / f'discovery_{code}.json'
        if p.exists(): archive_source(conn,root,p,f'https://api.mfapi.in/mf/{code}','inception_discovery',{'purpose':'inception hint only; accepted values from AMFI'})
    tasks=list(requests_for_history(root,end)); print(f'Checking {len(tasks)} official AMFI windows',flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        for spec,error in executor.map(download,tasks):
            code,amc,start,last,url,path=spec
            if error:
                result['failed'].append({'code':code,'start':start,'end':last,'error':error}); print('FAILED',code,start,error,flush=True); continue
            source=archive_source(conn,root,path,url,'nav_history_banking',{'amc':amc,'start':start,'end':last,'scheme_code':code})
            for r in nav_rows(path):
                if r.get('code') != code or not start<=r['date']<=last: continue
                if plan_kind(r['plan'],r['name'],r['option'])!='DIRECT':
                    issue(conn,'historical_plan_ambiguous',code,r['name'],source,r['row']);continue
                try:
                    value=scaled(r['nav'])
                    if value is None: continue
                except ValueError as exc:
                    issue(conn,'historical_nav_invalid',code,f"{r['date']}: {exc}",source,r['row']);continue
                old=conn.execute('SELECT nav_scaled FROM nav_observations WHERE series_id=? AND valuation_date=?',(series[code],r['date'])).fetchone()
                if old:
                    if old[0]!=value:
                        conn.execute('INSERT OR IGNORE INTO nav_conflicts(series_id,valuation_date,existing_value,candidate_value,raw_value,source_id,source_row) VALUES(?,?,?,?,?,?,?)',(series[code],r['date'],old[0],value,r['nav'],source,r['row']))
                        result['conflicts']+=1
                    else: result['duplicates']+=1
                else:
                    conn.execute('INSERT INTO nav_observations VALUES(?,?,?,?,?,?)',(series[code],r['date'],value,r['nav'],source,r['row']))
                    result['rows_inserted']+=1
            conn.commit();result['completed']+=1
            if result['completed']%20==0: print(f"Processed {result['completed']}/{len(tasks)} windows; {result['rows_inserted']} NAVs added",flush=True)
    result['finished_at']=now()
    result['coverage']=[dict(r) for r in conn.execute("SELECT s.amfi_code,MIN(n.valuation_date) first_date,MAX(n.valuation_date) last_date,COUNT(*) observations FROM nav_series s JOIN nav_observations n ON n.series_id=s.id WHERE s.amfi_code IN ('119550','120438','121279','124175') GROUP BY s.id")]
    (root/'reports/banking_backfill.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    conn.close();print(json.dumps(result,indent=2),flush=True)
    return result


if __name__=='__main__':
    print('Transferred peer set',transfer_peer(),flush=True)
    run()
