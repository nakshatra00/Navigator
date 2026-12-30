"""The app's database connection.

data/workspace.sqlite holds what people create (peer sets, snapshots, anchor dates, custom classifications).
data/amfi.sqlite holds everything from AMFI and is attached read-only; workspace_views.sql presents it under
the table names the app's queries use. AMFI codes never change, so each saved record keeps one and follows its
fund when an update regroups schemes.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from datetime import date, timedelta
from pathlib import Path

from . import core
from .core import audit, now
from .parsers import taxonomy as parse_category

VERSION = 100
COUNTED = 2                                    # raise when overview() changes, so that saved counts are made again
SAVED = ('peer_set_memberships', 'fund_classifications', 'growth_choice', 'legacy_fund')
PARTS = {1: ('Base TER (%)', 'Additional expense as per Regulation 52(6A)(b) (%)', 'Additional expense as per Regulation 52(6A)(c) (%)', 'GST (%)', 'Total TER (%)'),
         2: ('Base Expense Ratio (BER) (%)', 'Brokerage cost (%)', 'Transaction Cost incurred for the purpose of execution of trade (%)', 'Statutory Levies (including GST) (%)', 'Total TER (%)')}
guard = threading.Lock()


class Workspace(sqlite3.Connection):
    amfi = True


def script(conn, name):
    """Run a file of statements inside the current transaction, which executescript would commit."""
    statement = ''
    for line in Path(__file__).with_name(name).read_text(encoding='utf8').splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            conn.execute(statement); statement = ''


def shared(root):
    """The copy of saved work kept with the code. It only starts a folder that has none of its own."""
    return core.saved_work(root) / 'workspace.sqlite'


def save_shared(root):
    path, partial = shared(root), shared(root).with_suffix('.part')
    path.parent.mkdir(exist_ok=True); partial.unlink(missing_ok=True)
    conn = connect(root)
    try: conn.execute('VACUUM main INTO ?', (str(partial),))
    finally: conn.close()
    partial.replace(path)
    return path


def connect(root: Path = core.DEFAULT_ROOT, earlier: Path | None = None):
    """earlier: a nav.sqlite outside this folder to copy saved work from, when the workspace is made."""
    root = Path(root).resolve()
    store, path = root / 'data/amfi.sqlite', root / 'data/workspace.sqlite'
    if not store.exists():
        if path.exists(): raise ValueError('data/amfi.sqlite is missing. Restore it, or run amfi-build.')
        return core.connect(root)              # a folder from before the AMFI database existed
    if not (path.exists() or earlier or (root / 'data/nav.sqlite').exists()) and shared(root).exists():
        with guard:
            if not path.exists():
                partial = path.with_suffix('.part'); shutil.copyfile(shared(root), partial); partial.replace(path)
    conn = sqlite3.connect(path, uri=True, factory=Workspace)
    try:
        conn.row_factory = sqlite3.Row
        for setting in ('foreign_keys=ON', 'busy_timeout=30000', 'journal_mode=WAL', 'synchronous=FULL'): conn.execute('PRAGMA ' + setting)
        conn.execute('ATTACH ? AS amfi', (store.as_uri() + '?mode=ro',))
        version = conn.execute('PRAGMA main.user_version').fetchone()[0]
        if version > VERSION: raise ValueError('Database schema is newer than this program')
        linked = conn.execute("SELECT value FROM amfi.build_info WHERE key='linked_at'").fetchone()
        if not linked: raise ValueError('data/amfi.sqlite is not complete yet. Wait for amfi-build to finish.')
        if version == 0:
            with guard: create(conn, earlier or root / 'data/nav.sqlite')
        script(conn, 'workspace_views.sql')
        conn.commit()
        stamp = f'{linked[0]} {COUNTED}'
        if seen(conn) != stamp:
            with guard:
                if seen(conn) != stamp: refresh(conn, stamp)
        return conn
    except BaseException:
        conn.close()
        raise


def seen(conn):
    row = conn.execute("SELECT value FROM cache WHERE key='linked_at'").fetchone()
    return row[0] if row else None


def create(conn, old):
    """Make the workspace once, copying saved work from the earlier database when there is one. nav.sqlite is only read."""
    if old.exists(): conn.execute('ATTACH ? AS old', (old.as_uri() + '?mode=ro',))
    try:
        conn.execute('BEGIN IMMEDIATE')
        with conn:
            if conn.execute('PRAGMA main.user_version').fetchone()[0]: return
            script(conn, 'workspace_schema.sql')
            if old.exists(): copy_saved_work(conn)
    finally:
        if old.exists(): conn.execute('DETACH old')


def copy_saved_work(conn):
    conn.execute('''INSERT INTO legacy_fund SELECT x.old,s.scheme_id,x.code FROM (
        SELECT p.fund_id old,CAST(s.amfi_code AS INTEGER) code,row_number() OVER (PARTITION BY p.fund_id
          ORDER BY s.representative DESC,s.option_type='GROWTH' DESC,CAST(s.amfi_code AS INTEGER)) n
        FROM old.nav_series s JOIN old.plans p ON p.id=s.plan_id) x JOIN amfi.series s ON s.amfi_code=x.code WHERE x.n=1''')
    lost = conn.execute('''SELECT f.name FROM old.funds f WHERE f.id NOT IN(SELECT old_id FROM legacy_fund) AND f.id IN(
        SELECT fund_id FROM old.peer_set_memberships UNION SELECT fund_id FROM old.comparison_results UNION SELECT fc.fund_id FROM old.fund_classifications fc
        JOIN old.subcategories s ON s.id=fc.subcategory_id JOIN old.categories c ON c.id=s.category_id WHERE c.origin='custom')''').fetchall()
    if lost: raise ValueError('Funds in saved work are missing from data/amfi.sqlite: ' + ', '.join(r[0] for r in lost))
    for sql in ('''INSERT INTO settings SELECT key,value FROM old.settings WHERE key<>'latest_nav_date' ''',
                'INSERT INTO categories(id,name,origin,archived) SELECT id,name,origin,archived FROM old.categories',
                'INSERT INTO subcategories(id,category_id,name,archived) SELECT id,category_id,name,archived FROM old.subcategories',
                '''INSERT INTO fund_classifications(id,fund_id,subcategory_id,observed_date,effective_from,effective_to,amfi_code)
                   SELECT fc.id,l.fund_id,fc.subcategory_id,fc.observed_date,fc.effective_from,fc.effective_to,l.amfi_code FROM old.fund_classifications fc
                   JOIN legacy_fund l ON l.old_id=fc.fund_id JOIN old.subcategories s ON s.id=fc.subcategory_id JOIN old.categories c ON c.id=s.category_id WHERE c.origin='custom' ''',
                'INSERT INTO peer_sets(id,subcategory_id,name,description,archived) SELECT id,subcategory_id,name,description,archived FROM old.peer_sets',
                '''INSERT INTO peer_set_memberships(id,peer_set_id,fund_id,valid_from,valid_to,reason,amfi_code)
                   SELECT m.id,m.peer_set_id,l.fund_id,m.valid_from,m.valid_to,m.reason,l.amfi_code FROM old.peer_set_memberships m JOIN legacy_fund l ON l.old_id=m.fund_id''',
                'INSERT INTO audit_events SELECT id,recorded_at,action,details_json FROM old.audit_events',
                '''INSERT INTO comparison_snapshots(id,peer_set_id,created_at,end_date,calculation_version,request_json,result_json,legacy)
                   SELECT id,peer_set_id,created_at,end_date,calculation_version,request_json,result_json,1 FROM old.comparison_snapshots''',
                '''INSERT INTO comparison_results SELECT r.snapshot_id,l.fund_id,(SELECT CAST(s.amfi_code AS INTEGER) FROM old.nav_series s WHERE s.id=r.series_id),r.anchor_date,r.data_json
                   FROM old.comparison_results r JOIN legacy_fund l ON l.old_id=r.fund_id''',
                'INSERT INTO anchor_dates SELECT id,name,anchor_date,archived,created_at,updated_at FROM old.anchor_dates',
                # Growth codes chosen by hand, where the automatic choice differs.
                '''INSERT INTO growth_choice SELECT CAST(s.amfi_code AS INTEGER),n.scheme_id FROM old.nav_series s JOIN amfi.series n ON n.amfi_code=CAST(s.amfi_code AS INTEGER)
                   WHERE s.representative=1 AND n.main=0 AND n.option='GROWTH' AND n.plan='DIRECT'
                   AND s.id IN(SELECT json_extract(details_json,'$.series_id') FROM old.audit_events WHERE action='representative')'''):
        conn.execute(sql)
    counts = {}
    for table in ('categories', 'subcategories', 'peer_sets', 'peer_set_memberships', 'comparison_snapshots', 'comparison_results', 'anchor_dates', 'audit_events'):
        a, b = (conn.execute(f'SELECT COUNT(*) FROM {db}.{table}').fetchone()[0] for db in ('old', 'main'))
        if a != b: raise ValueError(f'Copying {table} from nav.sqlite kept {b} of {a} records')
        counts[table] = b
    audit(conn, 'moved_to_amfi_database', counts | {'growth_choices': [r[0] for r in conn.execute('SELECT amfi_code FROM growth_choice')]})


def refresh(conn, linked):
    """After AMFI data changes: keep saved records on their funds, copy AMFI's categories, and count once for the overview."""
    known = overview(conn)                     # slow, so before the write lock
    conn.execute('BEGIN IMMEDIATE')
    with conn:
        for table in SAVED: follow(conn, table)
        official(conn)
        for key, value in (('linked_at', linked), ('overview', json.dumps(known))): conn.execute('INSERT OR REPLACE INTO cache VALUES(?,?)', (key, value))


def follow(conn, table):
    moved = conn.execute(f'''SELECT t.rowid id,t.*,s.scheme_id new FROM main.{table} t JOIN amfi.series s ON s.amfi_code=t.amfi_code
        WHERE s.scheme_id<>t.fund_id''').fetchall()
    for row in moved:
        if table == 'peer_set_memberships':    # two funds became one: keep one membership covering both periods
            far = '9999-12-31'
            for other in conn.execute('''SELECT * FROM peer_set_memberships WHERE peer_set_id=? AND fund_id=? AND id<>? AND valid_from<? AND COALESCE(valid_to,?)>?''',
                    (row['peer_set_id'], row['new'], row['id'], row['valid_to'] or far, far, row['valid_from'])).fetchall():
                conn.execute('DELETE FROM peer_set_memberships WHERE id=?', (other['id'],))
                start, end = min(row['valid_from'], other['valid_from']), max(row['valid_to'] or far, other['valid_to'] or far)
                conn.execute('UPDATE peer_set_memberships SET valid_from=?,valid_to=? WHERE id=?', (start, None if end == far else end, row['id']))
                audit(conn, 'memberships_joined', {'kept': row['id'], 'joined': dict(other)})
        # A second choice or assignment for the same fund says nothing new.
        if not conn.execute(f'UPDATE OR IGNORE {table} SET fund_id=? WHERE rowid=?', (row['new'], row['id'])).rowcount:
            conn.execute(f'DELETE FROM {table} WHERE rowid=?', (row['id'],))
    if moved and table != 'legacy_fund':
        audit(conn, 'funds_regrouped', {'table': table, 'moves': [[r['amfi_code'], r['fund_id'], r['new']] for r in moved]})


def official(conn):
    """One official classification per fund: the category in AMFI's latest NAV file."""
    subs, rows = {}, []
    for fund, category, seen_on in conn.execute('SELECT m.id,m.category,m.last_nav FROM amfi.scheme m WHERE m.id IN(SELECT id FROM funds)').fetchall():
        if category not in subs:
            top, name = parse_category(f'({category})')
            subs[category] = core.subcategory(conn, core.category(conn, top, 'official'), name)
        rows.append((fund, subs[category], seen_on or ''))
    conn.execute("DELETE FROM fund_classifications WHERE subcategory_id IN(SELECT s.id FROM subcategories s JOIN categories c ON c.id=s.category_id WHERE c.origin='official')")
    conn.executemany('INSERT INTO fund_classifications(fund_id,subcategory_id,observed_date,amfi_code) VALUES(?,?,?,0)', rows)


def complete_day(counts):
    """The last day nearly every fund has a value for. On weekends and holidays only a few funds publish, and the newest days fill up late."""
    return max(day for day, n in counts if n >= .9 * max(x[1] for x in counts))


def overview(conn):
    one = lambda sql, *p: conn.execute(sql, p).fetchone()[0]
    latest = one("SELECT max(last_nav) FROM amfi.series WHERE plan='DIRECT'")
    first = (date.fromisoformat(latest) - timedelta(days=30)).isoformat()
    issues = [dict(r) for r in conn.execute('SELECT kind,COUNT(*) count FROM data_issues GROUP BY kind ORDER BY count DESC')]
    disclosures, funds, last_ter = conn.execute('SELECT count(*),count(DISTINCT plan_id),max(observation_date) FROM expense_disclosures WHERE plan_id IN(SELECT id FROM funds)').fetchone()
    published = [dict(r) for r in conn.execute('''SELECT n.day date,count(*) count FROM amfi.series s CROSS JOIN amfi.nav n ON n.amfi_code=s.amfi_code
                AND n.day BETWEEN ? AND ? WHERE s.plan='DIRECT' AND s.last_nav>=? GROUP BY 1 ORDER BY 1''', (first, latest, first))]
    rates = [tuple(r) for r in conn.execute('SELECT observation_date,count(DISTINCT plan_id) FROM expense_disclosures WHERE observation_date>=? AND plan_id IN(SELECT id FROM funds) GROUP BY 1',
        ((date.fromisoformat(last_ter) - timedelta(days=30)).isoformat(),))] if last_ter else []
    return {'latest_nav_date': complete_day([(p['date'], p['count']) for p in published]), 'latest_ter_date': complete_day(rates) if rates else None,
            'newest_nav_date': latest, 'newest_ter_date': last_ter, 'publication_range': {'start': first, 'end': latest}, 'issue_counts': issues,
            'publications': published,
            'stats': {'funds': one('SELECT count(*) FROM funds'), 'nav_series': one('SELECT count(*) FROM nav_series'),
                      'nav_observations': one("SELECT sum(nav_count) FROM amfi.series WHERE plan='DIRECT'"),
                      'expense_disclosures': disclosures, 'funds_with_expenses': funds, 'open_issues': sum(r['count'] for r in issues)}}


def summary(conn):
    return json.loads(conn.execute("SELECT value FROM cache WHERE key='overview'").fetchone()[0])


def components(conn, disclosure_id):
    row = conn.execute("SELECT * FROM amfi.ter WHERE ter_scheme_id=? AND plan='DIRECT' AND day=date(?+2400000.5)", (disclosure_id // 100000, disclosure_id % 100000)).fetchone()
    return [{'source_label': 'Direct Plan - ' + label, 'raw_value': f'{row[key] / 1e8:.8f}'.rstrip('0').rstrip('.')}
            for label, key in zip(PARTS[row['layout']], ('base', 'part2', 'part3', 'part4', 'total')) if row[key] is not None]


def snapshot_result(conn, row):
    """A saved comparison as it was stored. Those from the earlier database get today's fund ids; no figure changes."""
    result = json.loads(row['result_json'])
    if getattr(conn, 'amfi', False) and row['legacy']:
        ids = dict(conn.execute('SELECT old_id,fund_id FROM legacy_fund'))
        for item in result.get('funds', []) + result.get('memberships', []):
            item['fund_id'] = ids.get(item['fund_id'], item['fund_id'])
            if item.get('amfi_code'): item['series_id'] = int(item['amfi_code'])
    return result
