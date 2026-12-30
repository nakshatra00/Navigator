"""Build, update and check the complete AMFI database (data/amfi.sqlite).

The app reads it through workspace.py. What people create in the app is kept apart, in data/workspace.sqlite.
"""
from __future__ import annotations

import gzip
import os
import shutil
import re
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from .amfi_link import relink
from .amfi_load import load_files, load_master, load_names, open_store
from .collect import NAV_BASE, TER_BASE, fetch, history_url, months, online, ter_url
from .core import saved_work
from .manual_update import Busy, india_today

MASTER_URL = NAV_BASE + '/DownloadSchemeData_Po.aspx?mf=0'
PAGES = dict(nav=TER_BASE + '/net-asset-value/nav-download', ter=TER_BASE + '/ter-of-mf-schemes', master=TER_BASE + '/otherdata/scheme-details')
NAV_FILES = ('universe_nav_history/*.gz', 'nav_history_?.txt', 'manual_updates/*/nav_history_*.txt', 'manual_updates/*/nav_current.txt', 'manual_updates/*/NAVAll.txt',
             'amfi_full/nav_*.gz', 'amfi_full/navall*.txt', 'amfi_updates/*/nav*.txt')
TER_FILES = ('universe_ter_history/*.xlsx', 'manual_updates/*/ter_*.xlsx', 'manual_updates/*/TER.xlsx', 'ter_checks/*.xlsx', 'amfi_full/ter_*.xlsx', 'amfi_updates/*/ter_*.xlsx')
MASTER_FILES = ('amfi_full/scheme_master_*.csv', 'amfi_updates/*/scheme_master_*.csv', 'manual_updates/*/scheme_master_*.csv')


FIRST_NAV, FIRST_TER = '2006-04-01', '2018-01-01'      # AMFI serves nothing earlier


def store_path(root):
    return root / 'data/amfi.sqlite'


@contextmanager
def lock(root):
    path = root / 'data/amfi.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    try: stream = path.open('x')
    except FileExistsError:
        raise Busy(f'Another AMFI build or update is running. If none is, delete {path}') from None
    try:
        with stream: stream.write(str(os.getpid()))
        yield
    finally: path.unlink(missing_ok=True)


def download(root, log=print):
    """Fetch AMFI's whole history into data/raw/amfi_full. Files already there are kept, so running it again continues."""
    folder, today = root / 'data/raw/amfi_full', india_today()
    jobs = [(folder / f'nav_{a}_{b}.txt.gz', history_url(None, a, b)) for a, b in nav_windows(date.fromisoformat(FIRST_NAV), today)]
    jobs += [(folder / f'ter_{m}.xlsx', ter_url(m)) for m in months(FIRST_TER, today.isoformat())]
    jobs += [(folder / f'navall_{today}.txt', NAV_BASE + '/spages/NAVAll.txt'), (folder / f'scheme_master_{today}.csv', MASTER_URL)]
    for turn in range(3):
        waiting = [j for j in jobs if not j[0].exists()]
        if turn and waiting: log(f'Trying {len(waiting)} failed files again in a minute'); time.sleep(60)
        for n, (path, url) in enumerate(waiting, 1):
            log(f'Downloading {n} of {len(waiting)}: {path.name}')
            try:
                if path.suffix != '.gz': fetch(url, path)
                else:
                    plain, partial = path.with_suffix(''), path.with_suffix('.gz.part')
                    fetch(url, plain)
                    with plain.open('rb') as source, gzip.open(partial, 'wb', 6) as target: shutil.copyfileobj(source, target)
                    partial.replace(path); plain.unlink()
            except (RuntimeError, OSError) as exc: log(f'  {exc}')
            time.sleep(3)                          # AMFI refuses rapid requests
    missing = [path.name for path, _ in jobs if not path.exists()]
    if missing: raise ValueError(f"{len(missing)} files could not be downloaded: {', '.join(missing[:5])}. Run the same command again to continue.")


def build(root, log=print):
    """Load every saved AMFI file into a new database; files already loaded are skipped."""
    raw = root / 'data/raw'
    find = lambda patterns: sorted({p for x in patterns for p in raw.glob(x)})
    with lock(root):
        conn = open_store(store_path(root))
        try:
            masters = sorted(find(MASTER_FILES), key=lambda p: p.stat().st_mtime)
            for path in masters: load_master(conn, root, path, MASTER_URL)
            result = load_files(conn, root, [('nav', p, '') for p in find(NAV_FILES)] + [('ter', p, '') for p in find(TER_FILES)], workers(), log)
            names = saved_work(root) / 'fund-names.csv.gz'
            renamed = names.exists() and load_names(conn, names)
            if result['files'] or masters or renamed: result['links'] = relink(conn)
            return {**result, 'check': check(conn)}
        finally: conn.close()


def workers():
    return max(1, min(12, (os.cpu_count() or 2) - 2))


def nav_windows(begin, today):
    """AMFI serves at most 90 days a request."""
    while begin <= today:
        last = min(today, begin + timedelta(days=89))
        yield begin.isoformat(), last.isoformat()
        begin = last + timedelta(days=1)


def links(nav_day, ter_day):
    """Direct AMFI downloads, each with AMFI's own web page, that bring the database up to date by hand, given the last complete days held."""
    today = india_today()
    begin = lambda held: min(today - timedelta(days=13), date.fromisoformat(held) - timedelta(days=3))
    found = ([dict(kind='nav', start=a, end=b, url=history_url(None, a, b)) for a, b in nav_windows(begin(nav_day), today)]
            + [dict(kind='ter', month=f'{m[3:]}-{m[:2]}', url=ter_url(m)) for m in months((date.fromisoformat(ter_day) - timedelta(days=3)).isoformat(), today.isoformat())]
            + [dict(kind='master', url=MASTER_URL)])
    return [x | dict(page=PAGES[x['kind']]) for x in found]


def update(root, days=14, log=print, kind='all', uploads=None, start=None, end=None):
    """Download what AMFI has published since the last update and load it.

    The window always reaches back to the newest day held, so a missed week heals itself.
    One failed download never stops the others; failures are reported and retried next time.
    kind limits the run to 'nav' or 'ter'; uploads is a list of (kind, path) to load instead of downloading; a kind may also be 'master'.
    """
    today = date.fromisoformat(end) if end else india_today()
    kinds = ('nav', 'ter') if kind == 'all' else (kind,)
    if uploads: kinds = tuple(k for k in kinds if any(u[0] == k for u in uploads))
    folder = root / 'data/raw/amfi_updates' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    if not uploads and not online(): raise ValueError('This server cannot reach AMFI. Update it from another PC, as shown on the Data page.')
    with lock(root):
        conn = open_store(store_path(root))
        try:
            held = {t: conn.execute(f'SELECT max(day) FROM {t}').fetchone()[0] for t in ('nav', 'ter')}
            if None in held.values(): raise ValueError('Run amfi-build first')
            begin = date.fromisoformat(start) if start else min(today - timedelta(days=days - 1), *(date.fromisoformat(held[k]) - timedelta(days=3) for k in kinds or held))
            files, errors, failed, summary, loaded, master, listed = {k: [] for k in kinds}, [], [], {}, 0, None, 0
            def fail(k, exc): errors.append(f'{k.upper()}: {exc}'); failed.extend([k] if k in kinds and k not in failed else [])
            def get(k, name, url):
                log('Downloading ' + name)
                path = folder / name
                try: fetch(url, path)
                except (RuntimeError, OSError) as exc: fail(k, exc); return None
                if k in files: files[k].append((k, path, url))
                return path
            if uploads:
                for k, path in uploads:
                    if k == 'master': master = path
                    else: files[k].append((k, path, 'upload'))
            elif 'nav' in kinds:
                for a, b in nav_windows(begin, today): get('nav', f'nav_history_{a}.txt', history_url(None, a, b))
                get('nav', 'nav_current.txt', NAV_BASE + '/spages/NAVAll.txt')
                master = get('master', f'scheme_master_{today}.csv', MASTER_URL)
            if not uploads and 'ter' in kinds:
                for month in months(begin.isoformat(), today.isoformat()):
                    get('ter', f'ter_{month}.xlsx', ter_url(month)); time.sleep(3)   # AMFI refuses rapid requests
            for k in kinds:                        # each kind is saved on its own, so a bad file cannot block the other
                if not files[k]: continue
                log('Importing ' + k.upper())
                try: got = load_files(conn, root, files[k], min(6, workers()), log)
                except Exception as exc: conn.rollback(); fail(k, exc); continue
                loaded += got['files']
                read = got.get(k + '_rows', 0)
                summary[k] = dict(added=got.get(k + '_added', 0), skipped=max(0, read - got.get(k + '_added', 0)), invalid=got.get('rejected', 0), revised=got.get(k + '_revised', 0))
            if master:
                log('Importing the scheme list')
                try: listed = load_master(conn, root, master, 'upload' if uploads else MASTER_URL)
                except (ValueError, OSError) as exc: conn.rollback(); fail('master', exc)
            log('Matching TER to funds')
            result = dict(files=loaded, links=relink(conn))
            for k in summary: summary[k]['latest'] = conn.execute(f'SELECT max(day) FROM {k}').fetchone()[0]
            if 'ter' in summary: summary['ter']['unmatched'] = conn.execute(
                "SELECT count(*) FROM ter_link JOIN ter_scheme ON id=ter_scheme_id WHERE status='unlinked' AND last_day>=?", (begin.isoformat(),)).fetchone()[0]
            return {**result, 'window': [begin.isoformat(), today.isoformat()], 'summary': summary, 'master': listed, 'errors': errors, 'failed': failed,
                    'sources': [p.resolve().relative_to(root.resolve()).as_posix() for k in kinds for _, p, _ in files[k]], 'check': check(conn)}
        finally: conn.close()


def check(conn, full=False):
    """Facts about completeness, and problems that need attention."""
    one = lambda sql, *p: conn.execute(sql, p).fetchone()[0]
    latest = one('SELECT max(day) FROM nav')
    out = dict(nav_rows=one('SELECT count(*) FROM nav'), ter_rows=one('SELECT count(*) FROM ter'), schemes=one('SELECT count(*) FROM scheme'),
               series=one('SELECT count(*) FROM series'), first_nav=one('SELECT min(day) FROM nav'), latest_nav=latest,
               first_ter=one('SELECT min(day) FROM ter'), latest_ter=one('SELECT max(day) FROM ter'))
    out['ter_days_by_link'] = dict(conn.execute('SELECT status,sum(days) FROM ter_link JOIN ter_scheme ON id=ter_scheme_id GROUP BY 1').fetchall())
    out['link_test'] = dict(conn.execute('SELECT verdict,count(*) FROM ter_check GROUP BY 1').fetchall())
    recent = (date.fromisoformat(latest) - timedelta(days=15)).isoformat()
    out['live_growth_with_recent_ter'] = {r[0]: f'{r[2]} of {r[1]}' for r in conn.execute('''
        SELECT s.plan,count(*),sum(EXISTS(SELECT 1 FROM ter_link l JOIN ter t ON t.ter_scheme_id=l.ter_scheme_id AND t.plan=CASE s.plan WHEN 'DIRECT' THEN 'DIRECT' ELSE 'REGULAR' END
          AND t.day>=? AND t.total IS NOT NULL WHERE l.scheme_id=s.scheme_id)) FROM series s WHERE s.option='GROWTH' AND s.plan!='OTHER' AND s.segregated=0 AND s.last_nav>=? GROUP BY 1''', (recent, recent))}
    held = {r[0] for r in conn.execute("SELECT DISTINCT substr(first_day,1,7) FROM ter_scheme WHERE days>0 UNION SELECT DISTINCT period FROM source_file WHERE kind='ter' AND rows_kept>0")}
    first, last = out['first_ter'], out['latest_ter']
    wanted = [f'{m[3:]}-{m[:2]}' for m in months(first, last)] if first else []
    out['months_without_ter'] = [m for m in wanted if m not in held]
    problems = []
    def test(name, sql):
        n = one(sql)
        if n: problems.append(f'{name}: {n}')
    test('files whose rows do not add up', "SELECT count(*) FROM source_file WHERE kind='nav' AND rows_read<>rows_kept+rows_rejected")
    test('NAV codes without a series', 'SELECT count(*) FROM (SELECT DISTINCT amfi_code FROM nav) WHERE amfi_code NOT IN(SELECT amfi_code FROM series)')
    test('series without a scheme', 'SELECT count(*) FROM series WHERE scheme_id IS NULL OR scheme_id NOT IN(SELECT id FROM scheme)')
    test('TER identities without a link record', 'SELECT count(*) FROM ter_scheme WHERE days>0 AND id NOT IN(SELECT ter_scheme_id FROM ter_link)')
    test('future NAV dates', f"SELECT count(*) FROM nav WHERE day>'{india_today()}'")
    if full:
        test('scheme, plan and days with two TERs', 'SELECT count(*) FROM (SELECT 1 FROM v_scheme_ter GROUP BY scheme_id,plan,day HAVING count(*)>1)')
        if (r := one('PRAGMA quick_check')) != 'ok': problems.append('database file: ' + r)
    out['problems'] = problems
    return out
