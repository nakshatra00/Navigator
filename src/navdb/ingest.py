from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

from .collect import FALLBACKS, NAV_BASE, TER_BASE, history_url, months, ter_url, register_supporting
from .core import archive_source, audit, category, issue, now, subcategory
from .parsers import expense_rows, nav_rows, normalize, option_kind, parent_name, plan_kind, scaled, taxonomy


def add_identifier(conn, *, kind, value, source_id, fund_id=None, series_id=None, role=''):
    if not value or value == '-':
        return
    conn.execute('INSERT OR IGNORE INTO identifiers(fund_id,series_id,kind,value,role,source_id) VALUES(?,?,?,?,?,?)',
                 (fund_id, series_id, kind, value, role, source_id))


def usable_scheme_identifier(value, name):
    token = normalize(value)
    return bool(token and token != normalize(name) and not any(x in token for x in ('notalloc', 'notallot', 'notavail', 'pending')))


def ingest_nav(conn, root, start, end, history_sources=None, current_path=None, *, commit=True, only_code=None):
    # Older office databases lack this index. Build it once on the writer,
    # before resolving missing identities and invalid values for each series.
    conn.execute('CREATE INDEX IF NOT EXISTS issue_kind_entity_idx ON data_issues(kind,entity)')
    summary = Counter()
    current = {}
    path = current_path or root / 'data/raw/nav_current.txt'
    if path.exists():
        if history_sources and history_sources[0][1] == path:
            current_source = archive_source(conn, root, path, 'upload:NAVAll.txt', 'nav_update',
                                            {'start': start, 'end': end, 'type': 'snapshot'})
        else:
            current_source = archive_source(conn, root, path, NAV_BASE + '/spages/NAVAll.txt', 'nav_metadata')
        for record in nav_rows(path, only_code=only_code):
            if 'error' not in record:
                current[record['code']] = record
    else:
        current_source = None
    series_cache = {}
    funds_cache = {}
    latest_accepted_date = None
    alias_ranges = {}
    identifiers_seen = set()
    identity_resolved = set()
    zero_resolved = set()
    # A new parser can resolve earlier exclusions without deleting their audit trail.
    sources = history_sources or [(kind, root / f'data/raw/nav_history_{kind}.txt', history_url(kind, start, end), 'nav_history') for kind in (1,2,3)]
    for kind, path, url, source_kind in sources:
        if not path.exists():
            issue(conn, 'source_missing', f'nav_type_{kind}', 'Historical report is absent')
            continue
        source = archive_source(conn, root, path, url, source_kind, {'start': start, 'end': end, 'type': kind})
        if str(path).endswith('.gz'):
            import gzip
            with gzip.open(path, 'rb') as f: found_header = b'Scheme Code;' in f.read(300)
        else:
            with path.open('rb') as f: found_header = b'Scheme Code;' in f.read(300)
        if not found_header:
            raise ValueError(f'Not a NAV report: {path}')
        for r in nav_rows(path, only_code=only_code):
            if only_code and r.get('code') != only_code:
                continue
            summary['source_rows'] += 1
            if 'error' in r:
                issue(conn, 'nav_parse_error', str(r['row']), r['error'], source, r['row'])
                summary['invalid_rows'] += 1
                continue
            if not start <= r['date'] <= end:
                summary['outside_window'] += 1
                continue
            decision = plan_kind(r['plan'], r['name'], r['option'])
            meta = current.get(r['code'])
            current_decision = plan_kind(meta['plan'], meta['name'], meta['option']) if meta else None
            if decision == 'REGULAR':
                summary['regular_rows_excluded'] += 1
                continue
            if decision != 'DIRECT' or current_decision in ('REGULAR', 'AMBIGUOUS'):
                issue(conn, 'plan_ambiguous', r['code'], json.dumps({'historical_plan': r['plan'], 'historical_name': r['name'],
                      'historical_option': r['option'], 'current_plan': meta['plan'] if meta else None}, ensure_ascii=False), source, r['row'])
                summary['ambiguous_rows_excluded'] += 1
                continue
            try:
                nav = scaled(r['nav'])
                if nav is None:
                    raise ValueError('Missing NAV')
            except ValueError as exc:
                issue(conn, 'nav_value_invalid', r['code'], f'{r["date"]}: {exc}', source, r['row'])
                summary['invalid_rows'] += 1
                continue
            if nav == 0:
                issue(conn, 'published_zero_nav', r['code'], f'{r["date"]}: published zero preserved; do not compute returns across it', source, r['row'])
                summary['published_zero_rows'] += 1
            if r['code'] not in series_cache:
                existing = conn.execute('SELECT id FROM nav_series WHERE amfi_code=?', (r['code'],)).fetchone()
                if existing:
                    series_cache[r['code']] = existing['id']
                else:
                    # Current files explicitly publish the parent Scheme Name. Only use it if it
                    # has no plan suffix; otherwise keep this AMFI series provisional and separate.
                    explicit_parent = bool(meta and meta['plan'] and not re.search(r'\bdirect\b|\bregular\s+plan\b', meta['name'], re.I))
                    name = meta['name'] if explicit_parent else parent_name(r['name'])
                    amc = (meta or r)['amc']
                    if not amc or not name:
                        issue(conn, 'fund_identity_missing', r['code'], 'Missing AMC or parent scheme name', source, r['row'])
                        summary['invalid_rows'] += 1
                        continue
                    identity = f'amfi_parent:{amc}:{name}' if explicit_parent else f'provisional_amfi:{r["code"]}'
                    if identity not in funds_cache:
                        conn.execute('INSERT OR IGNORE INTO amcs(name) VALUES(?)', (amc,))
                        amc_id = conn.execute('SELECT id FROM amcs WHERE name=?', (amc,)).fetchone()[0]
                        conn.execute('INSERT OR IGNORE INTO funds(amc_id,identity_key,name,identity_basis,source_id) VALUES(?,?,?,?,?)',
                                     (amc_id, identity, name, 'explicit_AMFI_parent_label' if explicit_parent else 'provisional_per_series', current_source if explicit_parent else source))
                        fund_id = conn.execute('SELECT id FROM funds WHERE identity_key=?', (identity,)).fetchone()[0]
                        conn.execute("INSERT OR IGNORE INTO plans(fund_id,plan_type) VALUES(?,'DIRECT')", (fund_id,))
                        plan_id = conn.execute('SELECT id FROM plans WHERE fund_id=?', (fund_id,)).fetchone()[0]
                        funds_cache[identity] = (fund_id, plan_id)
                        if not explicit_parent:
                            issue(conn, 'provisional_fund_identity', fund_id, 'Series kept separate: no explicit current parent label', source, r['row'])
                    fund_id, plan_id = funds_cache[identity]
                    option = r['option'] or (meta or {}).get('option') or r['name']
                    series_id = conn.execute('INSERT INTO nav_series(plan_id,amfi_code,source_name,option_name,option_type,scheme_type,classification_basis,source_id,source_row) VALUES(?,?,?,?,?,?,?,?,?)',
                         (plan_id, r['code'], r['name'], option, option_kind(option), str(kind),
                          'verified_code_isin' if r.get('verified_pair') else 'explicit_plan' if r['plan'] else 'direct_name_token', source, r['row'])).lastrowid
                    series_cache[r['code']] = series_id
                    add_identifier(conn, kind='AMFI', value=r['code'], series_id=series_id, source_id=source)
                    cat_name, sub_name = taxonomy((meta or r)['category'])
                    class_source = current_source if meta else source
                    observed = conn.execute('SELECT retrieved_at FROM source_documents WHERE id=?', (class_source,)).fetchone()[0][:10]
                    cat_id = category(conn, cat_name, 'official', class_source)
                    sub_id = subcategory(conn, cat_id, sub_name, class_source)
                    conn.execute('INSERT OR IGNORE INTO fund_classifications(fund_id,subcategory_id,observed_date,source_id) VALUES(?,?,?,?)',
                                 (fund_id, sub_id, observed, class_source))
            series_id = series_cache[r['code']]
            latest_accepted_date = max(latest_accepted_date or r['date'], r['date'])
            alias_key = (series_id, r['name'], source)
            if alias_key not in alias_ranges:
                alias_ranges[alias_key] = [r['row'], r['date'], r['date']]
            else:
                alias_ranges[alias_key][1] = min(alias_ranges[alias_key][1],r['date'])
                alias_ranges[alias_key][2] = max(alias_ranges[alias_key][2],r['date'])
            if r['code'] not in identity_resolved:
                conn.execute("UPDATE data_issues SET status='resolved' WHERE kind='fund_identity_missing' AND entity=?", (r['code'],))
                identity_resolved.add(r['code'])
            if nav == 0 and (r['code'],r['date']) not in zero_resolved:
                conn.execute("UPDATE data_issues SET status='resolved' WHERE kind='nav_value_invalid' AND entity=? AND detail LIKE ?", (r['code'], r['date'] + ':%'))
                zero_resolved.add((r['code'],r['date']))
            for field, role in [('isin', 'growth_or_payout'), ('reinvest_isin', 'reinvestment')]:
                identifier_key=(series_id,role,r[field],source)
                if identifier_key not in identifiers_seen:
                    add_identifier(conn, kind='ISIN', value=r[field], series_id=series_id, role=role, source_id=source)
                    identifiers_seen.add(identifier_key)
            existing = conn.execute('SELECT nav_scaled FROM nav_observations WHERE series_id=? AND valuation_date=?', (series_id, r['date'])).fetchone()
            if existing and existing[0] != nav:
                conn.execute('INSERT OR IGNORE INTO nav_conflicts(series_id,valuation_date,existing_value,candidate_value,raw_value,source_id,source_row) VALUES(?,?,?,?,?,?,?)',
                             (series_id, r['date'], existing[0], nav, r['nav'], source, r['row']))
                issue(conn, 'nav_conflict', r['code'], f'{r["date"]}: {existing[0]} vs {nav}; first accepted value retained', source, r['row'])
                summary['conflicts'] += 1
            elif existing:
                summary['unchanged'] += 1
            else:
                conn.execute('INSERT INTO nav_observations VALUES(?,?,?,?,?,?)', (series_id, r['date'], nav, r['nav'], source, r['row']))
                summary['inserted'] += 1
        for (series_id, name, alias_source), (row, first, last) in alias_ranges.items():
            conn.execute('''INSERT INTO series_aliases(series_id,name,source_id,source_row,first_seen,last_seen)
                VALUES(?,?,?,?,?,?) ON CONFLICT(series_id,name,source_id) DO UPDATE SET
                first_seen=MIN(first_seen,excluded.first_seen),last_seen=MAX(last_seen,excluded.last_seen)''',
                (series_id,name,alias_source,row,first,last))
        alias_ranges.clear()
        if commit: conn.commit()
    # Clear an automatic representative when new Growth variants are discovered.
    # Preserve a current, audited explicit user choice.
    manual_plans = {row[0] for row in conn.execute("SELECT s.plan_id FROM audit_events a JOIN nav_series s ON s.id=json_extract(a.details_json,'$.series_id') WHERE a.action='representative' AND s.representative=1")}
    for row in conn.execute("SELECT plan_id FROM nav_series WHERE option_type='GROWTH' GROUP BY plan_id HAVING COUNT(*)>1").fetchall():
        if row[0] not in manual_plans:
            conn.execute('UPDATE nav_series SET representative=0 WHERE plan_id=?', (row[0],))
    # Select automatically only where the published parent has exactly one Growth series.
    conn.execute("UPDATE nav_series SET representative=1 WHERE option_type='GROWTH' AND plan_id IN (SELECT plan_id FROM nav_series GROUP BY plan_id HAVING SUM(option_type='GROWTH')=1) AND NOT EXISTS(SELECT 1 FROM nav_series r WHERE r.plan_id=nav_series.plan_id AND r.representative=1)")
    for row in conn.execute("SELECT p.fund_id,COUNT(*) n FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE s.option_type='GROWTH' GROUP BY p.fund_id HAVING COUNT(*)>1 AND SUM(s.representative)=0"):
        issue(conn, 'multiple_growth_variants', row['fund_id'], f'{row["n"]} Growth series; choose representative explicitly')
    if commit: conn.commit()
    result=dict(summary)
    if latest_accepted_date:result['latest_accepted_date']=latest_accepted_date
    return result


def ingest_ter(conn, root, start, end):
    summary = Counter()
    for row in conn.execute("SELECT i.id,i.value,f.name FROM identifiers i JOIN funds f ON f.id=i.fund_id WHERE i.kind='SEBI_SCHEME'").fetchall():
        if not usable_scheme_identifier(row['value'], row['name']):
            conn.execute('DELETE FROM identifiers WHERE id=?', (row['id'],))
            audit(conn, 'remove_invalid_source_identifier', dict(row))
    candidates = defaultdict(set)
    for row in conn.execute('SELECT f.id,f.name,p.id plan_id FROM funds f JOIN plans p ON p.fund_id=f.id'):
        candidates[normalize(row['name'])].add((row['id'], row['plan_id']))
    # Read complete monthly snapshots first to detect homonymous but distinct official schemes.
    records = []
    code_candidates = defaultdict(set)
    sources = [(f'ter_{month.replace("-", "_")}.xlsx', ter_url(month), 'expense') for month in months(start, end)]
    sources += [(name, url, 'expense_fallback') for name, url in FALLBACKS if (root / 'data/raw' / name).exists()]
    for filename, url, source_kind in sources:
        path = root / 'data/raw' / filename
        if not path.exists():
            issue(conn, 'source_missing', filename, 'Complete monthly expense export is absent')
            continue
        source = archive_source(conn, root, path, url, source_kind)
        for row_no, day, record in expense_rows(path):
            summary['source_rows'] += 1
            if not start <= day <= end:
                summary['outside_window'] += 1
                continue
            if re.fullmatch(r'[A-Za-z0-9]+(?:/[A-Za-z0-9]+){5,}', record['NSDL Scheme Code']):
                code_candidates[normalize(record['Scheme Name'])].add(record['NSDL Scheme Code'])
            elif source_kind == 'expense':
                # Preserve test/legacy opaque identifiers as long as they are not a fund name.
                if normalize(record['NSDL Scheme Code']) != normalize(record['Scheme Name']):
                    code_candidates[normalize(record['Scheme Name'])].add(record['NSDL Scheme Code'])
            records.append((source, row_no, day, source_kind, record))
    matched = {}
    for name, codes in code_candidates.items():
        options = candidates.get(name, set())
        if len(codes) == 1 and len(options) == 1:
            fund_id, plan_id = next(iter(options))
            code = next(iter(codes))
            if not code:
                continue
            other = conn.execute("SELECT fund_id FROM identifiers WHERE kind='SEBI_SCHEME' AND value=? AND fund_id!=?", (code, fund_id)).fetchone()
            if not other:
                matched[name] = (fund_id, plan_id)
    resolved_entities = set()
    for source, row_no, day, source_kind, record in records:
        name = normalize(record['Scheme Name'])
        if name not in matched:
            if source_kind == 'expense_fallback':
                summary['fallback_rows_outside_matched_universe'] += 1
                continue
            issue(conn, 'ter_fund_unmatched', record['NSDL Scheme Code'] or record['Scheme Name'],
                  f"{record['Scheme Name']}: no unique normalized full-name match, or conflicting official codes; no fuzzy mapping", source, row_no)
            summary['unmatched_rows'] += 1
            continue
        fund_id, plan_id = matched[name]
        entity_key = (source, record['NSDL Scheme Code'])
        if entity_key not in resolved_entities:
            conn.execute("UPDATE data_issues SET status='resolved' WHERE kind='ter_fund_unmatched' AND entity=? AND source_id=?", (entity_key[1], entity_key[0]))
            resolved_entities.add(entity_key)
        if source_kind == 'expense_fallback' and conn.execute('SELECT 1 FROM expense_disclosures WHERE plan_id=? AND observation_date=? LIMIT 1', (plan_id, day)).fetchone():
            summary['fallback_rows_already_covered'] += 1
            continue
        components = {k: v for k, v in record.items() if k.startswith('Direct Plan - ')}
        try:
            values = {k: scaled(v) for k, v in components.items()}
            total_key = next((k for k in components if 'Total TER' in k), None)
            total = values.get(total_key)
        except ValueError as exc:
            issue(conn, 'ter_value_invalid', record['NSDL Scheme Code'], f'{day}: {exc}', source, row_no)
            summary['invalid_rows'] += 1
            continue
        if not any(v is not None for v in values.values()):
            summary['no_direct_expense_rows'] += 1
            continue
        if usable_scheme_identifier(record['NSDL Scheme Code'], record['Scheme Name']):
            add_identifier(conn, kind='SEBI_SCHEME', value=record['NSDL Scheme Code'], fund_id=fund_id, source_id=source)
        else:
            issue(conn, 'invalid_published_scheme_code', fund_id, f'{day}: unavailable/malformed identifier kept in raw source, not identifiers table; unique full-name mapping retained', source, row_no)
        version = 'AMFI_BER_2026' if any('BER' in k for k in components) else 'AMFI_LEGACY_TER'
        signature = json.dumps([plan_id, day, version, components], sort_keys=True)
        fingerprint = hashlib.sha256(signature.encode()).hexdigest()
        previous = conn.execute('SELECT fingerprint FROM expense_disclosures WHERE plan_id=? AND observation_date=? AND definition_version=?', (plan_id, day, version)).fetchall()
        if any(row[0] == fingerprint for row in previous):
            summary['unchanged'] += 1
            continue
        if previous:
            issue(conn, 'ter_conflict', fund_id, f'{day}: differing disclosure retained alongside existing value', source, row_no)
            summary['conflicts'] += 1
        year, month_num = map(int, day[:7].split('-'))
        # AMFI disclaimer: May-March components use financial-YTD through prior month end.
        from datetime import date, timedelta
        prior_month_end = date(year, month_num, 1) - timedelta(days=1)
        ref_start = f'{year if month_num > 4 else year-1}-04-01' if month_num != 4 else f'{year-1}-04-01'
        reference_basis = 'AMFI page reference period for annualized cumulative cost components; not a TER effective date'
        direct_raw = {k: v for k, v in record.items() if not k.startswith('Regular Plan - ')}
        disclosure = conn.execute('INSERT INTO expense_disclosures(plan_id,scope,observation_date,reference_start,reference_end,reference_basis,frequency,definition_version,total_ter_scaled,total_raw,source_id,source_row,raw_json,fingerprint) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
             (plan_id, 'plan', day, ref_start, prior_month_end.isoformat(), reference_basis, 'daily_disclosure', version,
              total, components.get(total_key), source, row_no, json.dumps(direct_raw, ensure_ascii=False), fingerprint)).lastrowid
        for label, raw in components.items():
            conn.execute('INSERT INTO expense_components VALUES(?,?,?,?)', (disclosure, label, values[label], raw))
        summary['inserted'] += 1
    conn.commit()
    return dict(summary)


def ingest(conn, root, start, end, kind='all'):
    register_supporting(conn, root)
    run = conn.execute('INSERT INTO ingestion_runs(started_at,kind,status) VALUES(?,?,?)', (now(), kind, 'running')).lastrowid
    conn.commit()
    summary = {}
    errors = []
    for name, function in [('nav', ingest_nav), ('ter', ingest_ter)]:
        if kind not in ('all', name):
            continue
        print(f'Importing {name}', flush=True)
        try:
            summary[name] = function(conn, root, start, end)
        except Exception as exc:
            conn.rollback()
            errors.append(f'{name}: {exc}')
            issue(conn, 'import_failed', name, str(exc))
    summary['errors'] = errors
    conn.execute('UPDATE ingestion_runs SET finished_at=?,status=?,summary_json=? WHERE id=?',
                 (now(), 'partial' if errors else 'finished', json.dumps(summary), run))
    conn.commit()
    return summary
