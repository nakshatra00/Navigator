"""Resumable, one-time AMFI Direct-plan universe history backfill."""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import json
import time
import urllib.request
from collections import Counter
from datetime import date, timedelta

from .collect import history_url
from .core import DEFAULT_ROOT, connect, now
from .ingest import ingest_nav


def windows(start, end):
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first > last: raise ValueError('Start must not be after end.')
    while last >= first:
        begin=max(first,last-timedelta(days=89))
        for kind in (1,2,3):
            yield kind,begin.isoformat(),last.isoformat()
        last=begin-timedelta(days=1)


def download(url, path):
    if path.exists():
        with gzip.open(path,'rb') as stream:
            if b'Scheme Code;' not in stream.read(300): raise ValueError(f'Invalid archived report: {path}')
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    for attempt in range(4):
        try:
            request=urllib.request.Request(url,headers={'User-Agent':'NAV Research workspace/0.4'})
            with urllib.request.urlopen(request,timeout=180) as response:
                data=response.read()
            if b'Scheme Code;' not in data[:300]: raise ValueError('AMFI response is not a recognized report')
            temporary=path.with_suffix('.part')
            temporary.write_bytes(gzip.compress(data,mtime=0))
            temporary.replace(path)
            return
        except Exception:
            if attempt==3: raise
            time.sleep(3*(2**attempt))


def run(root=DEFAULT_ROOT, start='2013-01-01', end='2026-10-15', max_windows=None):
    specs=list(windows(start,end)); report_path=root/'reports/universe_nav_backfill.json'
    report_path.parent.mkdir(parents=True,exist_ok=True)
    if report_path.exists():
        report=json.loads(report_path.read_text(encoding='utf8'))
        if report['start']!=start or report['end']!=end: raise ValueError('Backfill range differs from saved checkpoint.')
    else:
        report={'start':start,'end':end,'started_at':now(),'completed':{},'failed':{},'status':'running'}
    def save():
        temp=report_path.with_suffix('.tmp')
        temp.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
        temp.replace(report_path)
    conn=connect(root); processed=0
    pending=[spec for spec in specs if f'{spec[0]}:{spec[1]}:{spec[2]}' not in report['completed']]
    # Fetch the larger open-ended reports first; bounded prefetch overlaps their
    # downloads with single-writer SQLite imports. Preserve newest-first order.
    pending.sort(key=lambda spec:spec[0])
    if max_windows is not None: pending=pending[:max_windows]
    def report_path_for(spec):
        kind,begin,last=spec
        return root/'data/raw/universe_nav_history'/f'{kind}_{begin}_{last}.txt.gz'
    prefetch=3
    executor=concurrent.futures.ThreadPoolExecutor(max_workers=prefetch)
    futures={}
    def submit(index):
        if index<len(pending):
            kind,begin,last=pending[index]
            future=executor.submit(download,history_url(kind,begin,last),report_path_for(pending[index]))
            futures[future]=index
    for index in range(prefetch):submit(index)
    next_index=prefetch
    try:
        while futures:
            ready,_=concurrent.futures.wait(futures,return_when=concurrent.futures.FIRST_COMPLETED)
            future=min(ready,key=lambda item:futures[item])
            index=futures.pop(future)
            kind,begin,last=pending[index]
            key=f'{kind}:{begin}:{last}'
            path=report_path_for((kind,begin,last))
            url=history_url(kind,begin,last)
            print(f'Processing {key} ({len(report["completed"])}/{len(specs)} complete)',flush=True)
            try:
                future.result()
                submit(next_index);next_index+=1
                stats=ingest_nav(conn,root,begin,last,[(kind,path,url,'nav_history_universe')])
                report['completed'][key]={'path':path.relative_to(root).as_posix(),'import':stats,'finished_at':now()}
                report['failed'].pop(key,None)
                print(f"  added {stats.get('inserted',0)}; unchanged {stats.get('unchanged',0)}; conflicts {stats.get('conflicts',0)}",flush=True)
            except Exception as exc:
                conn.rollback()
                if next_index<=len(pending) and len(futures)<prefetch:
                    submit(next_index);next_index+=1
                report['failed'][key]={'error':str(exc),'at':now()}
                print(f'  FAILED: {exc}',flush=True)
            processed+=1
            report['last_updated']=now()
            report['total_windows']=len(specs)
            report['status']='complete' if len(report['completed'])==len(specs) else 'partial'
            totals=Counter()
            for item in report['completed'].values(): totals.update({k:v for k,v in item['import'].items() if isinstance(v,int)})
            report['totals']=dict(totals)
            save()
        totals=Counter()
        for item in report['completed'].values(): totals.update({k:v for k,v in item['import'].items() if isinstance(v,int)})
        report['totals']=dict(totals)
        report['coverage']={'nav_observations':conn.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0],
                            'nav_series':conn.execute('SELECT COUNT(*) FROM nav_series').fetchone()[0],
                            'first_date':conn.execute('SELECT MIN(valuation_date) FROM nav_observations').fetchone()[0],
                            'last_date':conn.execute('SELECT MAX(valuation_date) FROM nav_observations').fetchone()[0]}
        report['last_updated']=now();save()
        return report
    finally:
        executor.shutdown(wait=True,cancel_futures=True)
        conn.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start',default='2013-01-01');parser.add_argument('--end',default='2026-10-15')
    parser.add_argument('--max-windows',type=int)
    args=parser.parse_args()
    result=run(start=args.start,end=args.end,max_windows=args.max_windows)
    print(f"Status: {result['status']}; {len(result['completed'])}/{result['total_windows']} reports completed; {len(result['failed'])} failed.",flush=True)
