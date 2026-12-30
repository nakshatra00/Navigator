"""Load AMFI's NAV, TER and scheme-master files into the complete AMFI store.

Files are parsed in parallel, staged, then merged. Loading the same file twice
changes nothing. When AMFI publishes a different NAV for a day already held, the
most recently retrieved value is used and the earlier one kept in nav_revision.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import re
import sqlite3
from array import array
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .core import now
from .parsers import SCALE, expense_rows, nav_rows, normalize, scaled

LEGACY, CURRENT = 1, 2   # TER layouts: before and from the April 2026 definition


def open_store(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA busy_timeout=10000')
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA cache_size=-1000000')
    conn.executescript(Path(__file__).with_name('amfi_schema.sql').read_text(encoding='utf8'))
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def clean_isin(value):
    value = value.strip().upper()
    return value if re.fullmatch(r'IN[A-Z0-9]{10}', value) else ''


def clean_code(value):
    """AMFI's scheme code without stray spaces, question marks or a lock-in prefix."""
    code = re.sub(r'[\s?]+', '', value.upper())
    code = re.sub(r'^(?:NO)?LOCK-?IN-', '', code)
    return code if re.fullmatch(r'[A-Z0-9]{4}/[OCI]/[A-Z]/[A-Z0-9]{2,4}/\d\d/\d\d/\d{3,4}', code) else ''


def parse_nav(path):
    codes, days, values, lines = array('q'), array('l'), array('q'), array('l')
    labels, rejects, read = {}, [], 0
    for r in nav_rows(Path(path)):
        read += 1
        if 'error' in r:
            rejects.append((r['row'], r['error'], r['raw'][:500])); continue
        key = (int(r['code']), r['name'], r['plan'], r['option'], clean_isin(r['isin']),
               clean_isin(r['reinvest_isin']), r['amc'] or '', r['category'] or '')
        seen = labels.get(key)
        if seen is None: labels[key] = [r['date'], r['date']]
        elif r['date'] < seen[0]: seen[0] = r['date']
        elif r['date'] > seen[1]: seen[1] = r['date']
        try:
            value = scaled(r['nav'].replace(',', ''))
            reason = 'missing NAV' if value is None else None
        except ValueError as exc:
            value, reason = None, str(exc)
        if reason:
            rejects.append((r['row'], reason, f"{r['code']};{r['date']};{r['nav']}")); continue
        codes.append(int(r['code'])); days.append(date.fromisoformat(r['date']).toordinal())
        values.append(value); lines.append(r['row'])
    return dict(read=read, codes=codes, days=days, values=values, lines=lines, labels=labels, rejects=rejects)


def number(raw, signed=False):
    """TER percentage points; spreadsheet noise beyond eight decimals is rounded away.

    AMFI publishes small negative components (corrections); a negative total is refused."""
    raw = str(raw or '').strip().replace(',', '').rstrip('%')
    if raw.lower() in {'', '-', '--', 'na', 'n.a.', 'n/a', 'null'}: return None
    try: value = Decimal(raw)
    except InvalidOperation: raise ValueError(f'not a number: {raw[:40]}') from None
    if not value.is_finite() or not (-1000 if signed else 0) <= value < 1000: raise ValueError(f'out of range: {raw[:40]}')
    return int((value * SCALE).to_integral_value())


def parse_ter(path):
    schemes, rows, rejects, read = {}, [], [], 0
    for line, day, rec in expense_rows(Path(path)):
        read += 1
        raw_code, name = rec['NSDL Scheme Code'].strip(), re.sub(r'\s+', ' ', rec['Scheme Name']).strip()
        if not name:
            rejects.append((line, 'missing scheme name', str(rec)[:500])); continue
        key = (clean_code(raw_code), name)
        s = schemes.setdefault(key, [raw_code, rec.get('Scheme Type', ''), rec.get('Scheme Category', ''), day])
        if day >= s[3]: s[:] = [raw_code, rec.get('Scheme Type', ''), rec.get('Scheme Category', ''), day]
        layout = CURRENT if any('BER' in k for k in rec) else LEGACY
        for plan in ('Regular', 'Direct'):
            cells = [v for k, v in rec.items() if k.startswith(plan + ' Plan')]
            try:
                if len(cells) != 5: raise ValueError('unexpected TER columns')
                parts = [number(v, signed=i < 4) for i, v in enumerate(cells)]
            except ValueError as exc:
                rejects.append((line, f'{plan}: {exc}', str(cells)[:500])); continue
            if all(v is None for v in parts): continue
            rows.append((key, day, plan.upper(), parts[4], *parts[:4], layout, line))
    return dict(read=read, schemes=schemes, rows=rows, rejects=rejects)


def month_of(path):
    m = re.search(r'ter_(\d\d)-(\d{4})', Path(path).name)
    return f'{m[2]}-{m[1]}' if m else ''


def _parse(job):
    kind, path = job
    return (parse_nav if kind == 'nav' else parse_ter)(path)


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 20): h.update(chunk)
    return h.hexdigest()


def add_labels(conn, rows):
    conn.executemany('''INSERT INTO series_label VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT DO UPDATE SET first_seen=min(first_seen,excluded.first_seen),last_seen=max(last_seen,excluded.last_seen)''', rows)


def load_names(conn, path):
    """Names AMFI published until November 2026. Its files since then leave Direct, Regular and the option out of closed funds' names."""
    held = lambda: set(map(tuple, conn.execute('SELECT * FROM series_label')))
    before = held()
    with gzip.open(path, 'rt', encoding='utf8', newline='') as stream:
        rows = csv.reader(stream); next(rows)
        rows = [(int(r[0]), *r[1:]) for r in rows]
    until = {}
    for r in rows: until[r[0]] = max(until.get(r[0], ''), r[-1])
    known = {r[0] for r in before}
    # for the days the saved names cover, they replace the shortened ones
    conn.executemany('DELETE FROM series_label WHERE amfi_code=? AND last_seen<=?', until.items())
    conn.executemany('UPDATE series_label SET first_seen=max(first_seen,?) WHERE amfi_code=?', ((day, code) for code, day in until.items()))
    add_labels(conn, (r for r in rows if r[0] in known))
    conn.commit()
    return held() != before


def load_files(conn, root, files, workers=10, log=print):
    """files: (kind, path, url). Oldest retrieval first, so that later values win."""
    files = sorted(files, key=lambda f: Path(f[1]).stat().st_mtime)
    jobs = []
    for kind, path, url in files:
        sha = digest(path)
        if conn.execute('SELECT 1 FROM source_file WHERE sha256=?', (sha,)).fetchone(): continue
        if any(sha == j[3] for j in jobs): continue
        jobs.append((kind, path, url, sha))
    if not jobs: return dict(files=0)
    conn.executescript('''DROP TABLE IF EXISTS temp.nav_stage; DROP TABLE IF EXISTS temp.ter_stage;
        CREATE TEMP TABLE nav_stage(code INT,day TEXT,value INT,src INT,line INT);
        CREATE TEMP TABLE ter_stage(ts INT,plan TEXT,day TEXT,total INT,base INT,p2 INT,p3 INT,p4 INT,layout INT,src INT,line INT);''')
    iso = {}
    def text(o):
        if o not in iso: iso[o] = date.fromordinal(o).isoformat()
        return iso[o]
    ids = {(r['code'], r['name']): r['id'] for r in conn.execute('SELECT id,code,name FROM ter_scheme')}
    totals = dict(files=len(jobs), nav_rows=0, ter_rows=0, rejected=0)
    with ProcessPoolExecutor(workers) as pool:
        for n, ((kind, path, url, sha), out) in enumerate(zip(jobs, pool.map(_parse, [(j[0], str(j[1])) for j in jobs])), 1):
            path = Path(path)
            stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
            src = conn.execute('INSERT INTO source_file(path,sha256,url,kind,retrieved_at,period,rows_read,rows_rejected,loaded_at) VALUES(?,?,?,?,?,?,?,?,?)',
                (path.resolve().relative_to(Path(root).resolve()).as_posix(), sha, url, kind, stamp, month_of(path), out['read'], len(out['rejects']), now())).lastrowid
            if kind == 'nav':
                conn.executemany('INSERT INTO nav_stage VALUES(?,?,?,?,?)',
                    ((c, text(d), v, src, l) for c, d, v, l in zip(out['codes'], out['days'], out['values'], out['lines'])))
                add_labels(conn, ((*k, *v) for k, v in out['labels'].items()))
                kept = len(out['codes'])
                conn.executemany('INSERT OR IGNORE INTO nav_reject VALUES(?,?,?,?)', ((src, *r) for r in out['rejects']))
                totals['nav_rows'] += kept
            else:
                for (code, name), (raw, structure, category, _) in out['schemes'].items():
                    if (code, name) not in ids:
                        ids[code, name] = conn.execute('INSERT INTO ter_scheme(code,code_raw,name,norm,structure,category) VALUES(?,?,?,?,?,?)',
                            (code, raw, name, normalize(name), structure, category)).lastrowid
                    else:
                        conn.execute('UPDATE ter_scheme SET structure=?,category=? WHERE id=?', (structure, category, ids[code, name]))
                conn.executemany('INSERT INTO ter_stage VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                    ((ids[r[0]], r[2], r[1], *r[3:9], src, r[9]) for r in out['rows']))
                kept = len({r[9] for r in out['rows']})
                conn.executemany('INSERT OR IGNORE INTO ter_reject VALUES(?,?,?,?)', ((src, *r) for r in out['rejects']))
                totals['ter_rows'] += len(out['rows'])
            totals['rejected'] += len(out['rejects'])
            conn.execute('UPDATE source_file SET rows_kept=? WHERE id=?', (kept, src))
            if n % 50 == 0: log(f'  read {n} of {len(jobs)} files')
    log('  merging'); totals.update(merge(conn)); conn.commit()
    return totals


def merge(conn):
    """Add the staged rows. Runs in the caller's transaction, so a crash never marks a file loaded without its rows."""
    # SQLite takes the other columns from the row that holds max(...).
    script = '''
      CREATE TEMP TABLE nav_new AS SELECT code,day,value,src,line,max(src*100000000+line) FROM nav_stage GROUP BY code,day ORDER BY code,day;
      INSERT OR IGNORE INTO nav_revision SELECT s.code,s.day,s.value,s.src,s.line FROM nav_stage s
        JOIN (SELECT code,day FROM nav_stage GROUP BY code,day HAVING min(value)<>max(value)) d ON d.code=s.code AND d.day=s.day
        JOIN nav_new n ON n.code=s.code AND n.day=s.day WHERE s.value<>n.value;
      INSERT OR IGNORE INTO nav_revision SELECT o.amfi_code,o.day,o.value,o.source_id,o.source_row FROM nav_new n
        JOIN nav o ON o.amfi_code=n.code AND o.day=n.day WHERE o.value<>n.value;
      INSERT INTO nav SELECT code,day,value,src,line FROM nav_new WHERE true ORDER BY code,day
        ON CONFLICT(amfi_code,day) DO UPDATE SET value=excluded.value,source_id=excluded.source_id,source_row=excluded.source_row
        WHERE excluded.value<>nav.value;
      CREATE TEMP TABLE ter_new AS SELECT ts,plan,day,total,base,p2,p3,p4,layout,src,line,max(src*100000000+line) FROM ter_stage GROUP BY ts,plan,day ORDER BY ts,plan,day;
      INSERT OR IGNORE INTO ter_conflict SELECT s.ts,s.day,s.plan,s.total,s.src,s.line FROM ter_stage s
        JOIN ter_new n ON n.ts=s.ts AND n.day=s.day AND n.plan=s.plan WHERE s.total IS NOT n.total;
      INSERT OR IGNORE INTO ter_conflict SELECT o.ter_scheme_id,o.day,o.plan,o.total,o.source_id,o.source_row FROM ter_new n
        JOIN ter o ON o.ter_scheme_id=n.ts AND o.plan=n.plan AND o.day=n.day WHERE o.total IS NOT n.total;
      INSERT INTO ter(ter_scheme_id,plan,day,total,base,part2,part3,part4,layout,source_id,source_row)
        SELECT ts,plan,day,total,base,p2,p3,p4,layout,src,line FROM ter_new WHERE true
        ON CONFLICT(ter_scheme_id,plan,day) DO UPDATE SET total=excluded.total,base=excluded.base,part2=excluded.part2,part3=excluded.part3,
          part4=excluded.part4,layout=excluded.layout,source_id=excluded.source_id,source_row=excluded.source_row
        WHERE excluded.total IS NOT ter.total;
      DROP TABLE nav_new; DROP TABLE nav_stage; DROP TABLE ter_new; DROP TABLE ter_stage;
      UPDATE ter_scheme SET (first_day,last_day,days)=(SELECT min(day),max(day),count(DISTINCT day) FROM ter WHERE ter_scheme_id=ter_scheme.id);
    '''
    changed = {}
    for sql in filter(str.strip, script.split(';')):
        n = conn.execute(sql).rowcount
        for table in ('nav', 'ter', 'nav_revision', 'ter_conflict'):
            if re.search(rf'\bINTO {table}\b', sql): changed[table] = changed.get(table, 0) + n
    return dict(nav_added=changed['nav'], ter_added=changed['ter'], nav_revised=changed['nav_revision'], ter_revised=changed['ter_conflict'])


def load_master(conn, root, path, url=''):
    sha = digest(path)
    def iso(v):
        try: return datetime.strptime(v.strip(), '%d-%b-%Y').date().isoformat()
        except ValueError: return None
    with open(path, encoding='utf-8-sig', newline='') as stream:
        rows = [r for r in csv.reader(stream)][1:]
    good = [r for r in rows if len(r) >= 10 and r[1].strip().isdigit()]
    if len(good) < max(1, len(rows) * .99): raise ValueError('AMFI scheme master layout has changed')
    conn.executemany('INSERT OR REPLACE INTO master VALUES(?,?,?,?,?,?,?,?,?)',
        ((int(r[1]), r[0].strip(), r[2].strip(), r[3].strip(), r[4].strip(), r[5].strip(), iso(r[7]), iso(r[8]), r[9].strip()) for r in good))
    conn.execute('INSERT OR IGNORE INTO source_file(path,sha256,url,kind,retrieved_at,rows_read,rows_kept,rows_rejected,loaded_at) VALUES(?,?,?,?,?,?,?,?,?)',
        (Path(path).resolve().relative_to(Path(root).resolve()).as_posix(), sha, url, 'master',
         datetime.fromtimestamp(Path(path).stat().st_mtime, timezone.utc).isoformat(), len(rows), len(good), len(rows) - len(good), now()))
    conn.commit()
    return len(good)
