"""Recover verified Kotak Gilt Direct Growth history from archived AMFI reports.

The old scheme label contains 'Investment Regular', despite the explicit Direct
plan and the same scheme code and ISIN as the current Direct Growth series.
"""
import csv
import gzip
import json
import re
from collections import Counter
from datetime import datetime

from .core import DEFAULT_ROOT, connect, issue, now
from .parsers import scaled


def run():
    root = DEFAULT_ROOT
    conn = connect(root)
    stats = Counter()
    series = conn.execute("SELECT id FROM nav_series WHERE amfi_code='119759'").fetchone()
    if not series:
        raise ValueError('Expected Kotak Direct Growth series is absent')
    series_id = series[0]
    sources = conn.execute("SELECT id,path FROM source_documents WHERE kind LIKE 'nav%' ORDER BY id").fetchall()
    for source in sources:
        path = root / source['path']
        if not path.is_file() or path.suffix not in ('.txt', '.gz'):
            continue
        opener = gzip.open if path.suffix == '.gz' else open
        header = None
        try:
            with opener(path, 'rt', encoding='utf-8-sig', errors='strict') as stream:
                for line_no, line in enumerate(stream, 1):
                    if line.lower().startswith('scheme code;'):
                        header = [re.sub(r'[^a-z]', '', x.lower()) for x in line.strip().split(';')]
                    elif line.startswith('119759;') and header:
                        fields = dict(zip(header, next(csv.reader([line.strip()], delimiter=';'))))
                        name = fields.get('schemename', fields.get('navname', ''))
                        plan = fields.get('plan', '').strip().casefold()
                        isin = fields.get('isindivpayoutisingrowth', '').strip()
                        if isin != 'INF174K01KE4' or not (plan == 'direct plan' or (not plan and re.search(r'\bdirect\b', name, re.I))):
                            stats['unverified'] += 1
                            continue
                        try:
                            day = datetime.strptime(fields['date'].strip(), '%d-%b-%Y').date().isoformat()
                            raw = fields['netassetvalue'].strip()
                            value = scaled(raw)
                            if value is None: raise ValueError('missing NAV')
                        except (ValueError, KeyError):
                            stats['invalid'] += 1
                            continue
                        existing = conn.execute('SELECT nav_scaled FROM nav_observations WHERE series_id=? AND valuation_date=?', (series_id, day)).fetchone()
                        if existing and existing[0] != value:
                            conn.execute('INSERT OR IGNORE INTO nav_conflicts(series_id,valuation_date,existing_value,candidate_value,raw_value,source_id,source_row) VALUES(?,?,?,?,?,?,?)', (series_id, day, existing[0], value, raw, source['id'], line_no))
                            issue(conn, 'nav_conflict', '119759', f'{day}: {existing[0]} vs {value}; first accepted value retained', source['id'], line_no)
                            stats['conflicts'] += 1
                        elif existing:
                            stats['unchanged'] += 1
                        else:
                            conn.execute('INSERT INTO nav_observations VALUES(?,?,?,?,?,?)', (series_id, day, value, raw, source['id'], line_no))
                            stats['inserted'] += 1
        except (UnicodeError, OSError) as exc:
            raise RuntimeError(f'Unable to read {path}') from exc
    bounds = conn.execute('SELECT MIN(valuation_date),MAX(valuation_date),COUNT(*) FROM nav_observations WHERE series_id=?', (series_id,)).fetchone()
    conn.commit()
    report = {'completed_at': now(), 'scheme_code': '119759', 'isin': 'INF174K01KE4', 'series_id': series_id, 'counts': dict(stats), 'first_date': bounds[0], 'last_date': bounds[1], 'observations': bounds[2], 'method': 'Archived AMFI rows matching scheme code, ISIN and Direct plan evidence; Investment Regular is part of the historic option name.'}
    (root / 'reports/kotak_gilt_nav_recovery.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    conn.close()
    return report


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
