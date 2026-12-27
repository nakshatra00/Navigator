from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import date
from pathlib import Path

from .collect import collect
from .core import DEFAULT_ROOT, START, END, audit, category, export_csv, subcategory, window
from .ingest import ingest
from .reporting import reports, validate
from .workspace import connect


def parser():
    p = argparse.ArgumentParser(description='Manual Direct-plan NAV and TER pilot')
    p.add_argument('--root', type=Path, default=DEFAULT_ROOT, help='Project/data root; use a separate root for another window')
    commands = p.add_subparsers(dest='command', required=True)
    for name in ('init', 'collect', 'ingest'):
        c = commands.add_parser(name)
        c.add_argument('--start', default=START)
        c.add_argument('--end', default=END)
        if name != 'init':
            c.add_argument('--kind', choices=['nav', 'ter', 'all'], default='all')
        if name == 'collect':
            c.add_argument('--fallbacks', action='store_true', help='Also download the pilot Carnelian/quant expense sources')
    commands.add_parser('report')
    commands.add_parser('validate')
    commands.add_parser('test')
    c = commands.add_parser('update', help='Manually fetch fresh AMFI NAV and TER data')
    c.add_argument('--start', help='First date, YYYY-MM-DD; defaults to a 14-calendar-day lookback')
    c.add_argument('--end', help='Last date, YYYY-MM-DD; defaults to today in India')
    c = commands.add_parser('serve'); c.add_argument('--port', type=int, default=8001)
    c = commands.add_parser('category-add'); c.add_argument('name')
    c = commands.add_parser('subcategory-add'); c.add_argument('category_id', type=int); c.add_argument('name')
    c = commands.add_parser('classify'); c.add_argument('fund_id', type=int); c.add_argument('subcategory_id', type=int); c.add_argument('--observed', required=True)
    c = commands.add_parser('peer-add'); c.add_argument('subcategory_id', type=int); c.add_argument('name'); c.add_argument('--description', default='')
    c = commands.add_parser('member-add'); c.add_argument('peer_set_id', type=int); c.add_argument('fund_id', type=int); c.add_argument('--from', dest='valid_from', required=True); c.add_argument('--to', dest='valid_to'); c.add_argument('--reason', default='')
    c = commands.add_parser('member-remove'); c.add_argument('peer_set_id', type=int); c.add_argument('fund_id', type=int); c.add_argument('--on', required=True); c.add_argument('--reason', default='')
    c = commands.add_parser('representative'); c.add_argument('series_id', type=int)
    c = commands.add_parser('archive'); c.add_argument('entity', choices=['category', 'subcategory', 'peer']); c.add_argument('id', type=int)
    c = commands.add_parser('list'); c.add_argument('entity', choices=['funds', 'categories', 'subcategories', 'peers', 'members']); c.add_argument('--search', default=''); c.add_argument('--as-of')
    c = commands.add_parser('export'); c.add_argument('dataset', choices=['nav', 'expenses', 'members', 'classifications']); c.add_argument('output', type=Path)
    c.add_argument('--fund-id', type=int); c.add_argument('--peer-id', type=int); c.add_argument('--subcategory-id', type=int); c.add_argument('--category-id', type=int); c.add_argument('--start', default=START); c.add_argument('--end', default=END)
    c = commands.add_parser('backup'); c.add_argument('output', type=Path)
    c = commands.add_parser('amfi-build', help='Load every saved AMFI file into the complete database, data/amfi.sqlite'); c.add_argument('--download', action='store_true', help="First download AMFI's whole history")
    c = commands.add_parser('amfi-update', help='Fetch the newest AMFI NAV and TER files into data/amfi.sqlite'); c.add_argument('--days', type=int, default=14)
    commands.add_parser('amfi-check', help='Test data/amfi.sqlite for gaps and inconsistencies')
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    root = args.root.resolve()
    if args.command == 'serve':
        from .api import serve
        serve(root, args.port)
        return
    if args.command.startswith('amfi-'):
        amfi(root, args)
        return
    conn = connect(root)
    try:
        result = execute(conn, root, args)
        conn.commit()
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=False))
            if isinstance(result, dict) and (result.get('errors') or result.get('failed_sources') or result.get('passed') is False):
                raise SystemExit(1)
    except (ValueError, sqlite3.Error, OSError) as exc:
        conn.rollback()
        raise SystemExit(f'Error: {exc}')
    finally:
        conn.close()


def amfi(root, args):
    from . import amfi_store as store
    try:
        if args.command == 'amfi-build':
            if args.download: store.download(root, lambda m: print(m, flush=True))
            result = store.build(root)
        elif args.command == 'amfi-update': result = store.update(root, args.days)
        else:
            if not store.store_path(root).exists(): raise ValueError('Run amfi-build first')
            conn = store.open_store(store.store_path(root))
            try: result = store.check(conn, full=True)
            finally: conn.close()
    except (ValueError, sqlite3.Error, OSError) as exc:
        raise SystemExit(f'Error: {exc}')
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result.get('errors') or result.get('problems') or result.get('check', {}).get('problems'): raise SystemExit(1)


def execute(conn, root, args):
    command = args.command
    if getattr(conn, 'amfi', False) and command in ('init', 'collect', 'ingest', 'report', 'validate'):
        raise ValueError(f'{command} belongs to the earlier data/nav.sqlite. Use amfi-update to refresh data and amfi-check to test it.')
    if command in ('classify', 'member-add') and not conn.execute('SELECT 1 FROM funds WHERE id=?', (args.fund_id,)).fetchone():
        raise ValueError('Fund does not exist')
    if command == 'update':
        from .manual_update import update
        return update(conn,root,start=args.start,end=args.end)
    if command == 'test':
        import unittest
        suite = unittest.defaultTestLoader.discover(str(DEFAULT_ROOT / 'tests'), pattern='test_*.py')
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return {'tests_run': result.testsRun, 'passed': result.wasSuccessful()}
    if command in ('init', 'collect', 'ingest'):
        window(conn, args.start, args.end)
        if command == 'init':
            return {'database': str(root / 'data/nav.sqlite'), 'schema_version': 5, 'start': args.start, 'end': args.end}
        if command == 'collect':
            failed = collect(conn, root, args.start, args.end, args.kind, args.fallbacks)
            return {'failed_sources': failed}
        result = ingest(conn, root, args.start, args.end, args.kind)
        reports(conn, root)
        return result
    if command in ('report', 'validate'):
        return reports(conn, root) if command == 'report' else validate(conn, root)
    if command == 'category-add':
        result = {'category_id': category(conn, args.name)}
    elif command == 'subcategory-add':
        parent = conn.execute('SELECT origin FROM categories WHERE id=?', (args.category_id,)).fetchone()
        if not parent or parent[0] != 'custom':
            raise ValueError('Create custom subcategories under a custom category to keep official taxonomy unchanged')
        result = {'subcategory_id': subcategory(conn, args.category_id, args.name)}
    elif command == 'classify':
        date.fromisoformat(args.observed)
        row = conn.execute('SELECT c.origin FROM subcategories s JOIN categories c ON c.id=s.category_id WHERE s.id=? AND s.archived=0 AND c.archived=0', (args.subcategory_id,)).fetchone()
        if not row or row[0] != 'custom':
            raise ValueError('Manual assignments require an active custom subcategory')
        conn.execute('INSERT OR IGNORE INTO fund_classifications(fund_id,subcategory_id,observed_date) VALUES(?,?,?)', (args.fund_id, args.subcategory_id, args.observed))
        result = {'classified': args.fund_id}
    elif command == 'peer-add':
        if not conn.execute('SELECT 1 FROM subcategories s JOIN categories c ON c.id=s.category_id WHERE s.id=? AND s.archived=0 AND c.archived=0', (args.subcategory_id,)).fetchone():
            raise ValueError('Subcategory does not exist or is archived')
        peer = conn.execute('INSERT INTO peer_sets(subcategory_id,name,description) VALUES(?,?,?)', (args.subcategory_id, args.name, args.description)).lastrowid
        result = {'peer_set_id': peer}
    elif command == 'member-add':
        date.fromisoformat(args.valid_from)
        if args.valid_to: date.fromisoformat(args.valid_to)
        if not conn.execute('SELECT 1 FROM peer_sets WHERE id=? AND archived=0', (args.peer_set_id,)).fetchone():
            raise ValueError('Peer set does not exist or is archived')
        membership = conn.execute('INSERT INTO peer_set_memberships(peer_set_id,fund_id,valid_from,valid_to,reason) VALUES(?,?,?,?,?)', (args.peer_set_id, args.fund_id, args.valid_from, args.valid_to, args.reason)).lastrowid
        result = {'membership_id': membership}
    elif command == 'member-remove':
        date.fromisoformat(args.on)
        cursor = conn.execute("UPDATE peer_set_memberships SET valid_to=?,reason=reason||? WHERE peer_set_id=? AND fund_id=? AND valid_from<? AND (valid_to IS NULL OR valid_to>?)", (args.on, '; removed: ' + args.reason, args.peer_set_id, args.fund_id, args.on, args.on))
        if not cursor.rowcount:
            raise ValueError('No membership began before and was active on the removal date')
        result = {'closed_memberships': cursor.rowcount}
    elif command == 'representative':
        series = conn.execute("SELECT plan_id FROM nav_series WHERE id=? AND option_type='GROWTH'", (args.series_id,)).fetchone()
        if not series: raise ValueError('Series is not a Direct Growth series')
        conn.execute('UPDATE nav_series SET representative=0 WHERE plan_id=?', (series[0],))
        conn.execute('UPDATE nav_series SET representative=1 WHERE id=?', (args.series_id,))
        conn.execute("UPDATE data_issues SET status='resolved' WHERE kind='multiple_growth_variants' AND entity=(SELECT CAST(fund_id AS TEXT) FROM plans WHERE id=?)", (series[0],))
        result = {'representative_series_id': args.series_id}
    elif command == 'archive':
        table = {'category': 'categories', 'subcategory': 'subcategories', 'peer': 'peer_sets'}[args.entity]
        if table == 'categories':
            if not conn.execute("SELECT 1 FROM categories WHERE id=? AND origin='custom'", (args.id,)).fetchone(): raise ValueError('Only custom categories may be archived manually')
        if table == 'subcategories':
            if not conn.execute("SELECT 1 FROM subcategories s JOIN categories c ON c.id=s.category_id WHERE s.id=? AND c.origin='custom'", (args.id,)).fetchone(): raise ValueError('Only custom subcategories may be archived manually')
        cursor = conn.execute(f'UPDATE {table} SET archived=1 WHERE id=?', (args.id,))
        if not cursor.rowcount: raise ValueError('Entity not found')
        result = {'archived': args.id}
    elif command == 'list':
        queries = {'funds': 'SELECT * FROM funds WHERE name LIKE ? ORDER BY name', 'categories': 'SELECT * FROM categories WHERE name LIKE ? ORDER BY origin,name',
                   'subcategories': 'SELECT * FROM subcategories WHERE name LIKE ? ORDER BY category_id,name', 'peers': 'SELECT * FROM peer_sets WHERE name LIKE ? ORDER BY name',
                   'members': 'SELECT * FROM v_peer_set_members WHERE fund_name LIKE ?'}
        query, params = queries[args.entity], ['%' + args.search + '%']
        if args.as_of:
            if args.entity != 'members': raise ValueError('--as-of applies to memberships')
            date.fromisoformat(args.as_of)
            query += ' AND valid_from<=? AND (valid_to IS NULL OR valid_to>?)'
            params.extend([args.as_of, args.as_of])
        return [dict(row) for row in conn.execute(query, params)]
    elif command == 'export':
        date.fromisoformat(args.start); date.fromisoformat(args.end)
        if args.start > args.end: raise ValueError('Start must not exceed end')
        query = {
            'nav': '''SELECT f.id fund_id,f.name fund_name,s.amfi_code,s.option_type,s.option_name,
                n.valuation_date,n.raw_value nav,n.nav_scaled,n.source_id,n.source_row
                FROM nav_observations n JOIN nav_series s ON s.id=n.series_id JOIN plans p ON p.id=s.plan_id
                JOIN funds f ON f.id=p.fund_id WHERE n.valuation_date BETWEEN ? AND ?''',
            'expenses': '''SELECT e.*,f.id fund_id,f.name fund_name FROM expense_disclosures e
                JOIN plans p ON p.id=e.plan_id JOIN funds f ON f.id=p.fund_id WHERE e.observation_date BETWEEN ? AND ?''',
            'members': '''SELECT m.*,f.id filter_fund_id FROM v_peer_set_members m JOIN funds f ON f.id=m.fund_id
                WHERE m.valid_from<=? AND (m.valid_to IS NULL OR m.valid_to>?)''',
            'classifications': '''SELECT fc.*,f.id filter_fund_id FROM v_fund_classifications fc JOIN funds f ON f.id=fc.fund_id
                WHERE fc.observed_date BETWEEN ? AND ?''',
        }[args.dataset]
        params = [args.start, args.end] if args.dataset != 'members' else [args.end, args.start]
        if args.fund_id:
            query += ' AND f.id=?'; params.append(args.fund_id)
        if args.peer_id:
            query += ' AND EXISTS(SELECT 1 FROM peer_set_memberships pm WHERE pm.fund_id=f.id AND pm.peer_set_id=? AND pm.valid_from<=? AND (pm.valid_to IS NULL OR pm.valid_to>?))'
            params.extend([args.peer_id, args.end, args.start])
            if args.dataset in ('nav', 'expenses'):
                day_col = 'n.valuation_date' if args.dataset == 'nav' else 'e.observation_date'
                query += f' AND EXISTS(SELECT 1 FROM peer_set_memberships pt WHERE pt.fund_id=f.id AND pt.peer_set_id=? AND pt.valid_from<={day_col} AND (pt.valid_to IS NULL OR pt.valid_to>{day_col}))'
                params.append(args.peer_id)
        for key, column in [('subcategory_id', 'sc.id'), ('category_id', 'sc.category_id')]:
            if getattr(args, key):
                query += f' AND EXISTS(SELECT 1 FROM fund_classifications fc JOIN subcategories sc ON sc.id=fc.subcategory_id WHERE fc.fund_id=f.id AND {column}=?)'
                params.append(getattr(args, key))
        export_csv(conn, query, args.output.resolve(), params)
        return {'exported': str(args.output.resolve())}
    elif command == 'backup':
        target = args.output.resolve()
        if target.exists(): raise ValueError('Backup target must be a new file')
        target.parent.mkdir(parents=True, exist_ok=True)
        backup = sqlite3.connect(target)
        try:
            conn.backup(backup)
        finally:
            backup.close()
        return {'backup': str(target)}
    else:
        raise ValueError('Unknown command')
    audit(conn, command, vars(args) | {'root': str(root), **{k: str(v) for k, v in vars(args).items() if isinstance(v, Path)}})
    return result
