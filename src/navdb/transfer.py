"""Build a folder that runs on a server without internet, and set it up there."""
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


AMFI_TABLES = ('nav', 'ter', 'scheme', 'series')     # counted to check that a copied folder is complete


def read_only(path):
    return closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True))


def counts(db, tables):
    return {table: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] for table in tables}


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
    with read_only(target / 'data/amfi.sqlite') as db: (target / 'server.json').write_text(json.dumps(counts(db, AMFI_TABLES)))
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
        if counts(db, AMFI_TABLES) != json.loads((root / 'server.json').read_text()) or db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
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
    if sys.argv[1:] == ['setup']:
        try: setup(DEFAULT_ROOT)
        except (ValueError, OSError, sqlite3.Error) as error: sys.exit(f'\nNot set up: {error}')
    elif sys.argv[1:2] == ['server']:
        server(DEFAULT_ROOT, sys.argv[2])
    else: sys.exit('Use npm run server.')
