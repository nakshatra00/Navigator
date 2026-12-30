"""Manual acceptance verification against the real delivered snapshots.

Run from the backend folder: python -m tests.verify_pilot. Does not add user peer sets.
It repeats the import, checks exact source rows, and creates a temporary backup.
"""
import json
import sqlite3
import tempfile
from collections import defaultdict
from pathlib import Path
from time import perf_counter

from navdb.core import DEFAULT_ROOT, connect, now
from navdb.ingest import ingest
from navdb.parsers import expense_rows, nav_rows, scaled
from navdb.reporting import reports, validate


def verify(root=DEFAULT_ROOT):
    conn = connect(root)
    start, end = [conn.execute('SELECT value FROM settings WHERE key=?', (k,)).fetchone()[0] for k in ('start', 'end')]
    tables = ['funds', 'plans', 'nav_series', 'nav_observations', 'expense_disclosures', 'expense_components', 'peer_sets', 'peer_set_memberships']
    before = {t: conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in tables}
    rerun = ingest(conn, root, start, end)
    after = {t: conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in tables}
    errors = []
    if before != after: errors.append('Canonical table counts changed on repeat import')
    if rerun['errors']: errors.extend(rerun['errors'])
    source_paths = {r['id']: root / r['path'] for r in conn.execute('SELECT id,path FROM source_documents')}
    nav_by_source = defaultdict(dict)
    for r in conn.execute('SELECT n.*,s.amfi_code FROM nav_observations n JOIN nav_series s ON s.id=n.series_id'):
        nav_by_source[r['source_id']][r['source_row']] = dict(r)
    nav_checked = 0
    for source_id, expected in nav_by_source.items():
        for raw in nav_rows(source_paths[source_id]):
            if raw['row'] in expected:
                row = expected.pop(raw['row'])
                if 'error' in raw or (raw['code'], raw['date'], scaled(raw['nav']), raw['nav']) != (row['amfi_code'], row['valuation_date'], row['nav_scaled'], row['raw_value']):
                    errors.append(f'NAV source mismatch: document {source_id}, row {raw["row"]}')
                nav_checked += 1
        if expected: errors.append(f'Missing NAV source rows: document {source_id}')
    expense_by_source = defaultdict(dict)
    for r in conn.execute('SELECT * FROM expense_disclosures'):
        expense_by_source[r['source_id']][r['source_row']] = dict(r)
    components = defaultdict(dict)
    for r in conn.execute('SELECT * FROM expense_components'):
        components[r['disclosure_id']][r['source_label']] = r['value_scaled']
    expenses_checked = 0
    for source_id, expected in expense_by_source.items():
        for line, day, raw in expense_rows(source_paths[source_id]):
            if line in expected:
                row = expected.pop(line)
                raw_components = {k: scaled(v) for k, v in raw.items() if k.startswith('Direct Plan - ')}
                total = next((v for k, v in raw_components.items() if 'Total TER' in k), None)
                if day != row['observation_date'] or total != row['total_ter_scaled'] or raw_components != components[row['id']]:
                    errors.append(f'Expense source mismatch: document {source_id}, row {line}')
                if row['scope'] != 'plan' or row['series_id'] is not None:
                    errors.append(f'Unexpected expense scope: {row["id"]}')
                expenses_checked += 1
        if expected: errors.append(f'Missing expense source rows: document {source_id}')
    timings = {}
    for name, query in [('latest_nav', 'SELECT * FROM v_latest_nav'), ('latest_expenses', 'SELECT * FROM v_latest_expenses')]:
        started = perf_counter()
        size = len(conn.execute(query).fetchall())
        timings[name] = {'rows': size, 'seconds': round(perf_counter() - started, 4)}
    with tempfile.TemporaryDirectory(prefix='nav-pilot-restore-') as directory:
        backup = sqlite3.connect(Path(directory) / 'restore.sqlite')
        try:
            conn.backup(backup)
            restored = {t: backup.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in tables}
            backup_ok = backup.execute('PRAGMA integrity_check').fetchone()[0] == 'ok' and restored == after
            original_sample = [tuple(r) for r in conn.execute('SELECT series_id,valuation_date,nav_scaled FROM nav_observations ORDER BY series_id,valuation_date LIMIT 50')]
            backup_ok &= backup.execute('SELECT series_id,valuation_date,nav_scaled FROM nav_observations ORDER BY series_id,valuation_date LIMIT 50').fetchall() == original_sample
        finally:
            backup.close()
    if not backup_ok: errors.append('Backup restore verification failed')
    checks = validate(conn, root)
    if not checks['passed']: errors.append('Database validation failed')
    result = {'verified_at': now(), 'passed': not errors, 'idempotent_counts_before': before,
              'idempotent_counts_after': after, 'rerun': rerun,
              'nav_source_rows_reconciled': nav_checked, 'expense_source_rows_reconciled': expenses_checked,
              'all_canonical_nav_rows_reconciled': nav_checked == after['nav_observations'],
              'all_canonical_expense_rows_reconciled': expenses_checked == after['expense_disclosures'],
              'backup_restore_passed': backup_ok, 'query_timings': timings,
              'database_bytes': (root / 'data/nav.sqlite').stat().st_size, 'errors': errors}
    if nav_checked != after['nav_observations'] or expenses_checked != after['expense_disclosures']:
        result['passed'] = False
        result['errors'].append('Source row counts did not reconcile fully')
    (root / 'reports/pilot_verification.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    reports(conn, root)
    conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    conn.close()
    print(json.dumps(result, indent=2))
    return result['passed']


if __name__ == '__main__':
    raise SystemExit(0 if verify() else 1)
