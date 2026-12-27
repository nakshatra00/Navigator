"""Build a self-contained office folder without copying a live WAL database."""
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime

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


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['verify']:
        verify(DEFAULT_ROOT)
    else:
        export(DEFAULT_ROOT)
