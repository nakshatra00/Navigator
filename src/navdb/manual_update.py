"""One serialized, independently committed AMFI import per request."""
from __future__ import annotations

import json
import os
import uuid
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from .backfill_ter_universe import import_month, matching_indexes
from .collect import NAV_BASE, fetch, history_url, months, ter_url
from .core import now
from .ingest import ingest_nav
from .parsers import expense_rows, nav_rows


def india_today():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


class Busy(ValueError):
    pass


class Empty(ValueError):
    pass


@contextmanager
def update_lock(root, run_id):
    path = root / 'data/manual_update.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        stream = path.open('x')
    except FileExistsError:
        raise Busy('Another update is running. Check Update History before retrying.') from None
    try:
        with stream:
            stream.write(f'{os.getpid()} {run_id}\n')
        yield
    finally:
        path.unlink(missing_ok=True)


def upload_window(kind, path):
    today = india_today().isoformat()
    days = set()
    if kind == 'nav':
        for row in nav_rows(path):
            if 'error' in row or not row['name'] or not row['amc'] or not row['category']:
                raise ValueError(f"Invalid AMFI NAV row {row['row']}. Use the original NAVAll.txt.")
            days.add(row['date'])
    else:
        with zipfile.ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > 256 * 1024**2:
                raise ValueError('Expanded Excel file exceeds 256 MB.')
        for _, day, record in expense_rows(path):
            if not any(k.startswith('Direct Plan - ') and 'Total TER' in k for k in record):
                raise ValueError('Missing Direct Plan Total TER column.')
            days.add(day)
    if not days: raise Empty('No dated rows found.')
    if max(days) > today: raise ValueError('The report contains a future date.')
    if kind == 'ter' and min(days)[:7] != max(days)[:7]:
        raise ValueError('Select one monthly AMFI TER workbook.')
    return min(days), max(days)


def detect(name, data):
    """Which AMFI file this is, from its contents."""
    if data[:2] == b'PK': return 'ter'
    head = bytes(data[:300]).decode('utf8', 'replace').lstrip('\ufeff')
    if 'Scheme Code;' in head: return 'nav'
    if head.startswith('AMC,Code,Scheme Name'): return 'master'
    raise ValueError(f'{name} is not an original AMFI NAV, TER or scheme list file. Nothing was loaded.')


def save_uploads(raw, uploads):
    """Check every file before any is loaded. Returns [(kind, path)] and the first and last day they cover."""
    saved, days = [], []
    for i, (name, data) in enumerate(uploads, 1):
        kind = detect(name, data)
        path = raw / {'nav': f'nav_history_{i}.txt', 'ter': f'ter_{i}.xlsx', 'master': f'scheme_master_{i}.csv'}[kind]
        path.write_bytes(data)
        if kind != 'master':
            try: window = upload_window(kind, path)
            except Empty as exc:       # AMFI's TER file has no rows for the first days of a month
                if kind == 'ter' and len(uploads) > 1: continue
                raise ValueError(f'{name}: {exc} Nothing was loaded.') from exc
            except (ValueError, KeyError, zipfile.BadZipFile) as exc: raise ValueError(f'{name}: {exc} Nothing was loaded.') from exc
            days += window
            if kind == 'ter':          # the loader reads the month from the file name
                path = path.rename(raw / f'ter_{window[1][5:7]}-{window[1][:4]}_{i}.xlsx')
        saved.append((kind, path))
    if not saved: raise ValueError('No dated rows found. Nothing was loaded.')
    return saved, (min(days), max(days)) if days else None


def update_store(root, raw, result, save, kind, uploads, start, end):
    """Update data/amfi.sqlite, then refresh the app's own database to match it."""
    from . import amfi_store, workspace
    try:
        files = None
        if uploads is not None:
            save('Checking the files')
            files, window = save_uploads(raw, uploads)
            if window: result['start'], result['end'] = window
        done = amfi_store.update(root, log=save, kind=kind, uploads=files, start=start, end=end)
        if uploads is None: result['start'], result['end'] = done['window']
        result.update(summary=done['summary'], master=done['master'], errors=done['errors'], failed=done['failed'], links=done['links'], problems=done['check']['problems'],
                      sources=[dict(name=p.rsplit('/', 1)[-1], path=p, downloaded=uploads is None) for p in done['sources']])
        save('Refreshing the app')
        workspace.connect(root).close()
    except Exception as exc:
        result['errors'].append(str(exc))
        if uploads is None: result['failed'] = [k for k in (('nav', 'ter') if kind == 'all' else (kind,)) if k not in result['summary']] or result['failed']
    result.update(status='partial' if result['errors'] else 'finished', finished_at=now())
    save('Complete')


def update(conn, root, start=None, end=None, *, kind='all', upload=None):
    """upload: for data/amfi.sqlite a list of (name, bytes); for the earlier nav.sqlite the bytes of one file of that kind."""
    to_store = getattr(conn, 'amfi', False)
    if kind not in ('all','nav','ter') or (upload is not None and kind == 'all' and not to_store):
        raise ValueError('Choose NAV or TER for an upload.')
    explicit = bool(start or end)
    end_day = date.fromisoformat(end) if end else india_today()
    if end_day > india_today():
        raise ValueError('End date cannot be in the future in India.')
    start_day = date.fromisoformat(start) if start else end_day - timedelta(days=13)
    if start_day > end_day or (end_day-start_day).days > 89:
        raise ValueError('Choose an inclusive date range of at most 90 days.')
    start, end = start_day.isoformat(), end_day.isoformat()
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
    raw = root / 'data/raw/manual_updates' / run_id
    report = root / 'reports/manual_updates' / f'{run_id}.json'
    result = dict(run_id=run_id, started_at=now(), start=start, end=end, sources=[], errors=[],
                  nav={}, ter={}, kind=kind, mode='upload' if upload is not None else 'download',
                  failed=[], status='running', summary={})

    def save(stage):
        result.update(stage=stage, updated_at=now())
        temp = report.with_suffix('.tmp')
        temp.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf8')
        temp.replace(report)

    def acquire(name, url):
        save(f'Downloading {name}')
        path = raw / name
        print(result['stage'], flush=True)
        fetch(url, path)
        result['sources'].append(dict(name=name, url=url, path=path.relative_to(root).as_posix(), downloaded=True))
        return path

    with update_lock(root, run_id):
        raw.mkdir(parents=True)
        report.parent.mkdir(parents=True, exist_ok=True)
        save('Preparing update')
        if to_store:
            update_store(root, raw, result, save, kind, upload, start if explicit else None, end if explicit else None)
            return result
        for source in (('nav','ter') if kind == 'all' else (kind,)):
            try:
                if upload is not None:
                    save('Checking ' + source.upper())
                    path = raw / ('NAVAll.txt' if source == 'nav' else 'TER.xlsx')
                    path.write_bytes(upload)
                    start, end = upload_window(source, path)
                    result.update(start=start, end=end)
                    result['sources'].append(dict(name=path.name, path=path.relative_to(root).as_posix()))
                if source == 'nav':
                    if upload is None:
                        current = acquire('nav_current.txt', NAV_BASE + '/spages/NAVAll.txt')
                        sources = []
                        for n in (1,2,3):
                            url = history_url(n, start, end)
                            sources.append((n, acquire(f'nav_history_{n}.txt', url), url, 'nav_update'))
                    else:
                        current = path
                        sources = [('snapshot', path, 'upload:NAVAll.txt', 'nav_update')]
                    save('Importing NAV')
                    stats = ingest_nav(conn, root, start, end, sources, current_path=current, commit=False)
                    latest = stats.get('latest_accepted_date')
                    if not latest:
                        raise ValueError('No Direct-plan NAV values found.')
                    conn.execute("""INSERT INTO settings(key,value) VALUES('latest_nav_date',?)
                        ON CONFLICT(key) DO UPDATE SET value=max(value,excluded.value)""", (latest,))
                    result['nav'] = stats
                    rows = [stats]
                else:
                    indexes = matching_indexes(conn)
                    monthly = {}
                    for month in months(start, end):
                        if upload is None:
                            path = acquire(f'ter_{month}.xlsx', ter_url(month))
                        save('Importing TER ' + month)
                        monthly[month] = import_month(conn, root, month, path, indexes, start=start, end=end,
                            source_kind='expense_update', commit=False)
                    rows = list(monthly.values())
                    if not any(row.get('latest_matched_date') for row in rows):
                        raise ValueError('No matching Direct-plan TER rows. Check the workbook and NAV coverage.')
                    result['ter'] = monthly
                conn.commit()
                added = sum(row.get('inserted', 0) for row in rows)
                result['summary'][source] = dict(added=added,
                    latest=max(row.get('latest_accepted_date') or row.get('latest_matched_date') or '' for row in rows),
                    skipped=sum(row.get('source_rows', 0) for row in rows)-added,
                    conflicts=sum(row.get('conflicts', 0) for row in rows),
                    unmatched=sum(row.get('unmapped_rows', 0) for row in rows),
                    invalid=sum(row.get('invalid_rows', 0) for row in rows))
            except Exception as exc:
                conn.rollback()
                result[source] = {}
                result['failed'].append(source)
                result['errors'].append(f'{source.upper()}: {exc}')
            save('Checked ' + source.upper())
        result.update(status='partial' if result['errors'] else 'finished', finished_at=now(),
                      report=report.relative_to(root).as_posix())
        save('Complete')
        return result
