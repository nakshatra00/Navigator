"""Explicit manual downloads. Existing successful snapshots are reused."""
from __future__ import annotations

import json
import subprocess
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date

from .core import archive_source, issue

NAV_BASE = 'https://portal.amfiindia.com'
TER_BASE = 'https://www.amfiindia.com'
FALLBACKS = [
    ('carnelian_ter_2026.xlsx', 'https://carnelianmf.com/ter/download?year=2026&block=6ad379a56164f9000815b736'),
    ('quant_ter_october.xlsx', 'https://quantmutual.com/Admin/disclouser/Oct_2026.xlsx'),
    ('quant_ter_november.xlsx', 'https://quantmutual.com/Admin/disclouser/NOV_2026.xlsx'),
]
SUPPORTING_SOURCES = [
    ('ter_app.js', TER_BASE + '/_next/static/chunks/app/ter-of-mf-schemes/page-ba6132da42c6006a.js'),
    ('ter_months.json', TER_BASE + '/api/populate-ter-month?year=2026-2027'),
    ('ter_probe.json', TER_BASE + '/api/populate-te-rdata-revised?MF_ID=All&Month=10-2026&strCat=-1&strType=-1&page=1&pageSize=10'),
    ('ter_10_2026.json', TER_BASE + '/api/populate-te-rdata-revised?MF_ID=All&Month=10-2026&strCat=-1&strType=-1&page=1&pageSize=100000'),
    ('ter_11_2026.json', TER_BASE + '/api/populate-te-rdata-revised?MF_ID=All&Month=11-2026&strCat=-1&strType=-1&page=1&pageSize=100000'),
    ('quant_disclosures.html', 'https://quantmutual.com/statutory-disclosures'),
    ('quant_ter_listing.json', 'https://quantmutual.com/statutorydisclosures.aspx/displaydisclouser'),
    ('quant_ter_request.json', 'https://quantmutual.com/statutorydisclosures.aspx/displaydisclouser'),
    ('carnelian_disclosures.html', 'https://carnelianmf.com/statutory-disclosures'),
    ('carnelian_daily_ter.html', 'https://carnelianmf.com/daily-ter'),
    ('carnelian_dashboard_october.xlsx', 'https://carnelianmf.com/api/documents/file/Carnelian_MF_Scheme_Dashboard_October_2026%20(1).xlsx?prefix=documents%2F01a0c7ec-70f3-7059-a143-544f8e604e61'),
]


def register_supporting(conn, root):
    for name, url in SUPPORTING_SOURCES:
        path = root / 'data/raw' / name
        if path.exists():
            params = {'method': 'POST', 'body': {'id': '2026', 'cat': 'TOTAL EXPENSE RATIO'}} if name.startswith('quant_ter_') and name.endswith('.json') else {}
            archive_source(conn, root, path, url, 'source_discovery', params)
    conn.commit()


def history_url(kind, start, end):
    """kind 1, 2 or 3 limits the report to open, close-ended or interval funds; None gives them all in one file."""
    fmt = lambda d: date.fromisoformat(d).strftime('%d-%b-%Y')
    return NAV_BASE + '/DownloadNAVHistoryReport_Po.aspx?' + urllib.parse.urlencode(
        ({'tp': kind} if kind else {}) | {'frmdt': fmt(start), 'todt': fmt(end)})


def ter_url(month, *, excel=True):
    return TER_BASE + '/api/populate-te-rdata-revised?' + urllib.parse.urlencode(
        {'MF_ID': 'All', 'Month': month, 'strCat': '-1', 'strType': '-1',
         **({'excel': 'true'} if excel else {'page': 1, 'pageSize': 100000})})


def months(start, end):
    value = date.fromisoformat(start).replace(day=1)
    finish = date.fromisoformat(end).replace(day=1)
    while value <= finish:
        yield value.strftime('%m-%Y')
        value = date(value.year + (value.month == 12), value.month % 12 + 1, 1)


def online():
    """Whether AMFI answers at all, so that a server without internet says so at once."""
    try:
        urllib.request.urlopen(urllib.request.Request(NAV_BASE + '/', method='HEAD', headers={'User-Agent': 'NAV-pilot/0.1 (+manual research)'}), timeout=10).close()
    except urllib.error.HTTPError: pass
    except OSError: return False
    return True


def fetch(url, path):
    if path.exists():
        if path.suffix != '.xlsx' or zipfile.is_zipfile(path):
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + '.part')
    last = None
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'NAV-pilot/0.1 (+manual research)'})
            with urllib.request.urlopen(request, timeout=90) as response, partial.open('wb') as stream:
                while chunk := response.read(1024 * 1024):
                    stream.write(chunk)
            if path.suffix == '.xlsx' and not zipfile.is_zipfile(partial):
                raise ValueError('Expense export is not a complete XLSX file')
            if path.suffix == '.txt' and b'Scheme Code;' not in partial.read_bytes()[:300]:
                raise ValueError('NAV response is not a recognized report')
            partial.replace(path)
            return
        except Exception as exc:
            last = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f'Download failed: {url}: {last}')


def collect(conn, root, start, end, kind='all', fallbacks=False):
    requests = []
    if kind in ('all', 'nav'):
        requests.append(('nav_current.txt', NAV_BASE + '/spages/NAVAll.txt', 'nav_metadata'))
        requests.extend((f'nav_history_{i}.txt', history_url(i, start, end), 'nav_history') for i in (1, 2, 3))
    if kind in ('all', 'ter'):
        requests.append(('ter_page.html', TER_BASE + '/ter-of-mf-schemes', 'expense_metadata'))
        requests.extend((f'ter_{m.replace("-", "_")}.xlsx', ter_url(m), 'expense') for m in months(start, end))
        if fallbacks:
            requests.extend((name, url, 'expense_fallback') for name, url in FALLBACKS)
    failures = []
    for filename, url, source_kind in requests:
        print(f'Fetching {filename}', flush=True)
        try:
            path = root / 'data/raw' / filename
            fetch(url, path)
            archive_source(conn, root, path, url, source_kind, {'start': start, 'end': end})
            conn.commit()
        except Exception as exc:
            issue(conn, 'source_unavailable', filename, str(exc))
            conn.commit()
            failures.append(filename)
    return failures
