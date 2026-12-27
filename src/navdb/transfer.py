"""Build a self-contained office folder without copying a live WAL database."""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .core import DEFAULT_ROOT
from .workspace import connect


# database: (tables to count, table of archived source files)
CURRENT = {'amfi.sqlite': (('nav', 'ter', 'scheme', 'series'), 'source_file'),
           'workspace.sqlite': (('peer_sets', 'peer_set_memberships', 'comparison_snapshots', 'anchor_dates'), None)}
EARLIER = {'nav.sqlite': (('nav_observations', 'expense_disclosures', 'peer_sets', 'peer_set_memberships'), 'source_documents')}


def databases(root):
    return CURRENT if (root / 'data/amfi.sqlite').exists() else EARLIER


def read_only(path):
    return closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True))


def counts(db, tables):
    return {table: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] for table in tables}


def verify(root):
    manifest = json.loads((root / 'transfer.json').read_text())
    for file, (tables, sources) in databases(root).items():
        with read_only(root / 'data' / file) as db:
            if counts(db, tables) != manifest['counts'].get(file) or db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError(f'Verification failed for {file}. Copy the folder again.')
            for name, digest in db.execute(f'SELECT path,sha256 FROM {sources}') if sources else ():
                with (root / name).open('rb') as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                        raise ValueError(f'Source verification failed for {name}')
    print('Verified', manifest['counts'], flush=True)


def export(root):
    target = root / 'reports' / datetime.now().strftime('NAV-Office-%Y%m%d-%H%M%S')
    print(target, flush=True)
    (target / 'data').mkdir(parents=True)
    manifest = {'counts': {}}
    if databases(root) is CURRENT: connect(root).close()       # makes workspace.sqlite if the app has not been opened yet
    for file, (tables, _) in databases(root).items():
        with read_only(root / 'data' / file) as src, closing(sqlite3.connect(target / 'data' / file)) as dst:
            src.execute('BEGIN')
            manifest['counts'][file] = counts(src, tables)
            src.backup(dst, pages=2048)
    (target / 'transfer.json').write_text(json.dumps(manifest, indent=2))
    shutil.copytree(root / 'data/raw', target / 'data/raw')
    for folder in ('src', 'frontend', 'tests', 'reports/manual_updates', 'reports/office-wheels'):
        if (root / folder).exists():
            shutil.copytree(root / folder, target / folder,
                            ignore=shutil.ignore_patterns('node_modules', '.pnpm-store', '__pycache__', '.vite', '.env*'))
    for name in ('office.mjs', 'package.json', 'requirements-lock.txt', 'navdb.ps1', 'README.md', 'README-CMD.md', '.gitignore'):
        shutil.copy2(root / name, target / name)
    verify(target)
    print('Ready to copy:', target)


SETUP = r'''@echo off
title Set up NAVigator
set "HERE=%~dp0"
if "%HERE:~0,2%"=="\\" echo Copy this whole folder to a drive on the server itself, such as C: or D:, and run it there. & pause & exit /b 1
cd /d "%HERE%"
set PYTHONHOME=
set PYTHONNOUSERSITE=1
set PYTHONUTF8=1
set PYTHONPATH=src
runtime\python\python.exe -m navdb.transfer setup
pause
'''
START = r'''@echo off
title NAVigator - keep this window open
cd /d "%~dp0"
set PYTHONHOME=
set PYTHONNOUSERSITE=1
set NAVDB_PYTHON=runtime\python\python.exe
runtime\node\node.exe office.mjs start
pause
'''


def backup(source, target):
    with read_only(source) as src, closing(sqlite3.connect(target)) as dst: src.backup(dst, pages=2048)


def server(root, node):
    """A folder that runs on a Windows PC without internet, Python or Node: the app, AMFI's data and both programs."""
    target = root / 'reports' / datetime.now().strftime('NAVigator-Server-%Y%m%d-%H%M')
    (target / 'data').mkdir(parents=True)
    connect(root).close()
    backup(root / 'data/amfi.sqlite', target / 'data/amfi.sqlite')
    backup(root / 'data/workspace.sqlite', target / 'data/workspace-from-other-pc.sqlite')
    with read_only(target / 'data/amfi.sqlite') as db: (target / 'server.json').write_text(json.dumps(counts(db, CURRENT['amfi.sqlite'][0])))
    skip = shutil.ignore_patterns('__pycache__', 'site-packages', 'test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', '_tkinter*', 'tcl*', 'tk8*')
    python = target / 'runtime/python'
    python.mkdir(parents=True)
    for item in Path(sys.base_prefix).iterdir():
        if item.name in ('DLLs', 'Lib'): shutil.copytree(item, python / item.name, ignore=skip)
        elif item.suffix in ('.exe', '.dll', '.txt'): shutil.copy2(item, python / item.name)
    shutil.copytree(Path(sys.prefix) / 'Lib/site-packages', python / 'Lib/site-packages', ignore=shutil.ignore_patterns('__pycache__', 'pip', 'pip-*'))
    (target / 'runtime/node').mkdir()
    for item in Path(node).parent.iterdir():
        if item.name == 'node.exe' or item.suffix == '.dll': shutil.copy2(item, target / 'runtime/node' / item.name)
    for folder in ('src/navdb', 'frontend/dist'): shutil.copytree(root / folder, target / folder, ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('office.mjs', 'README-CMD.md'): shutil.copy2(root / name, target / name)
    for name, text in (('1 Set up NAVigator.cmd', SETUP), ('2 Start NAVigator.cmd', START)):
        (target / name).write_bytes(text.replace('\n', '\r\n').encode())
    print('Ready to copy:', target)
    return target


def adopt(root, old=None):
    """Bring saved work into a new server folder from the server's earlier folder, which is only read. Without one, use the other PC's."""
    path = root / 'data/workspace.sqlite'
    if path.exists(): raise ValueError('This folder is already set up. Start it with "2 Start NAVigator".')
    with read_only(root / 'data/amfi.sqlite') as db:
        if counts(db, CURRENT['amfi.sqlite'][0]) != json.loads((root / 'server.json').read_text()) or db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('The AMFI data did not copy completely. Copy this folder again.')
    current, earlier = (old / 'data/workspace.sqlite', old / 'data/nav.sqlite') if old else (root / 'data/workspace-from-other-pc.sqlite', None)
    try:
        if current.exists():
            backup(current, path); conn = connect(root)
        elif earlier and earlier.exists(): conn = connect(root, earlier)
        else: raise ValueError(f'No NAVigator data was found in {old}. Give the folder that contains "data" and "office.mjs".')
        with closing(conn):
            return [r[0] for r in conn.execute('SELECT name FROM peer_sets WHERE archived=0 ORDER BY name')], counts(conn, ('comparison_snapshots', 'anchor_dates'))
    except BaseException:
        for file in path.parent.glob('workspace.sqlite*'): file.unlink()
        raise


def setup(root):
    if os.name == 'nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(root.anchor) == 4:
            raise ValueError('Copy this whole folder to a drive on the server itself, such as C: or D:, and run it there.')
    print('Close the NAVigator that is running on this server first.\n')
    print('Drag the NAVigator folder used on this server until now into this window and press Enter.')
    print('Its peer sets, snapshots and anchor dates are copied. That folder is not changed.')
    old = input('If this server never had NAVigator, just press Enter: ').strip().strip('"')
    if old and Path(old).resolve() == root: raise ValueError('That is this new folder. Give the earlier one.')
    print('\nChecking and copying. This can take a few minutes...')
    peers, saved = adopt(root, Path(old) if old else None)
    print(f"\nReady, with {len(peers)} peer sets, {saved['comparison_snapshots']} snapshots and {saved['anchor_dates']} anchor dates:")
    for name in peers: print('  ' + name)
    print('\nNow double-click "2 Start NAVigator".')


if __name__ == '__main__':
    if sys.argv[1:] == ['verify']:
        verify(DEFAULT_ROOT)
    elif sys.argv[1:] == ['setup']:
        try: setup(DEFAULT_ROOT)
        except (ValueError, OSError, sqlite3.Error) as error: sys.exit(f'\nNot set up: {error}')
    elif sys.argv[1:2] == ['server']:
        server(DEFAULT_ROOT, sys.argv[2])
    else:
        export(DEFAULT_ROOT)
