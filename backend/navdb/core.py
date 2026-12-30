from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
# The folder that holds data and reports: the backend itself, or the one above it where they were kept before the two parts were separated.
DEFAULT_ROOT = BACKEND.parent if (BACKEND.parent / 'data').is_dir() and not (BACKEND / 'data').is_dir() else BACKEND
START, END = '2026-10-16', '2026-11-15'


def saved_work(root):
    """Saved work and fund names kept with the code."""
    return (BACKEND if Path(root) in (BACKEND, BACKEND.parent) else Path(root)) / 'saved-work'


def now():
    return datetime.now(timezone.utc).isoformat()


def connect(root: Path = DEFAULT_ROOT, db: Path | None = None):
    database = db or root / 'data/nav.sqlite'
    database.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=10000')
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=FULL')
    version = conn.execute('PRAGMA user_version').fetchone()[0]
    if version > 5:
        raise ValueError('Database schema is newer than this program')
    if version == 0:
        conn.executescript(Path(__file__).with_name('schema.sql').read_text())
    elif version == 1:
        # Preserve existing observations while allowing genuine published zero NAVs,
        # e.g. exhausted segregated portfolios. Values remain source-traceable.
        conn.executescript('''BEGIN;
            DROP VIEW IF EXISTS v_latest_nav;
            DROP VIEW IF EXISTS v_peer_growth_nav;
            ALTER TABLE nav_observations RENAME TO nav_observations_v1;
            CREATE TABLE nav_observations(
              series_id INTEGER NOT NULL REFERENCES nav_series, valuation_date TEXT NOT NULL,
              nav_scaled INTEGER NOT NULL CHECK(nav_scaled>=0), raw_value TEXT NOT NULL,
              source_id INTEGER NOT NULL REFERENCES source_documents, source_row INTEGER NOT NULL,
              PRIMARY KEY(series_id,valuation_date));
            INSERT INTO nav_observations SELECT * FROM nav_observations_v1;
            DROP TABLE nav_observations_v1;
            COMMIT;''')
        conn.executescript(Path(__file__).with_name('schema.sql').read_text())
        version = 2
    if version == 2:
        conn.execute('DROP VIEW IF EXISTS v_fund_classifications')
        conn.executescript(Path(__file__).with_name('schema.sql').read_text())
    if version == 3:
        conn.executescript(Path(__file__).with_name('schema.sql').read_text())
    if version == 4:
        conn.executescript('''BEGIN;
            CREATE TABLE IF NOT EXISTS anchor_dates(
              id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
              anchor_date TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN(0,1)),
              created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            PRAGMA user_version=5;
            COMMIT;''')
    return conn


def window(conn, start=START, end=END):
    date.fromisoformat(start)
    date.fromisoformat(end)
    if start > end:
        raise ValueError('Start must not exceed end')
    if (date.fromisoformat(end) - date.fromisoformat(start)).days > 89:
        raise ValueError('Pilot imports are limited to a 90-day window')
    for key, value in [('start', start), ('end', end)]:
        old = conn.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        if old and old[0] != value:
            raise ValueError('This database has a different window. Use --root for a separate pilot.')
        conn.execute('INSERT OR IGNORE INTO settings VALUES(?,?)', (key, value))
    conn.commit()


def issue(conn, kind, entity, detail, source_id=None, row=None):
    key = hashlib.sha256(json.dumps([kind, str(entity), detail, source_id], sort_keys=True).encode()).hexdigest()
    conn.execute('INSERT OR IGNORE INTO data_issues(issue_key,kind,entity,detail,source_id,source_row) VALUES(?,?,?,?,?,?)',
                 (key, kind, str(entity), detail, source_id, row))


def archive_source(conn, root, path, url, kind, params=None):
    path = Path(path).resolve()
    relative = path.relative_to(root.resolve()).as_posix()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    old = conn.execute('SELECT id,sha256 FROM source_documents WHERE path=?', (relative,)).fetchone()
    if old:
        if old['sha256'] != digest:
            raise ValueError(f'Archived file changed: {relative}; save a new version instead')
        return old['id']
    cursor = conn.execute('INSERT INTO source_documents(path,url,sha256,retrieved_at,kind,parameters_json) VALUES(?,?,?,?,?,?)',
                          (relative, url, digest, stamp, kind, json.dumps(params or {}, sort_keys=True)))
    return cursor.lastrowid


def category(conn, name, origin='custom', source_id=None):
    conn.execute('INSERT OR IGNORE INTO categories(name,origin,source_id) VALUES(?,?,?)', (name, origin, source_id))
    return conn.execute('SELECT id FROM categories WHERE name=? AND origin=?', (name, origin)).fetchone()[0]


def subcategory(conn, category_id, name, source_id=None):
    parent = conn.execute('SELECT archived FROM categories WHERE id=?', (category_id,)).fetchone()
    if not parent or parent[0]:
        raise ValueError('Category does not exist or is archived')
    conn.execute('INSERT OR IGNORE INTO subcategories(category_id,name,source_id) VALUES(?,?,?)', (category_id, name, source_id))
    return conn.execute('SELECT id FROM subcategories WHERE category_id=? AND name=?', (category_id, name)).fetchone()[0]


def audit(conn, action, details):
    conn.execute('INSERT INTO audit_events(recorded_at,action,details_json) VALUES(?,?,?)', (now(), action, json.dumps(details, sort_keys=True)))


def export_csv(conn, query, path, parameters=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    cursor = conn.execute(query, parameters)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow([x[0] for x in cursor.description])
        writer.writerows(cursor)
