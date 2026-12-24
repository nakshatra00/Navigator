"""Build a self-contained office folder without copying a live WAL database."""
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime

from .core import DEFAULT_ROOT


def counts(db):
    return {table: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
            for table in ('nav_observations', 'expense_disclosures', 'peer_sets', 'peer_set_memberships')}


def verify(root):
    manifest = json.loads((root / 'transfer.json').read_text())
    with closing(sqlite3.connect((root / 'data/nav.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        if counts(db) != manifest['counts'] or db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('Database verification failed. Copy the folder again.')
        for name, digest in db.execute('SELECT path,sha256 FROM source_documents'):
            with (root / name).open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                    raise ValueError(f'Source verification failed for {name}')
    print('Verified', manifest['counts'], flush=True)


def export(root):
    target = root / 'reports' / datetime.now().strftime('NAV-Office-%Y%m%d-%H%M%S')
    print(target, flush=True)
    (target / 'data').mkdir(parents=True)
    with closing(sqlite3.connect((root / 'data/nav.sqlite').as_uri() + '?mode=ro', uri=True)) as src, \
            closing(sqlite3.connect(target / 'data/nav.sqlite')) as dst:
        src.execute('BEGIN')
        manifest = {'counts': counts(src)}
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
