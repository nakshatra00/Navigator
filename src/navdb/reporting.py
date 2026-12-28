from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date, timedelta

from .core import export_csv, now


def validate(conn, root):
    start = conn.execute("SELECT value FROM settings WHERE key='start'").fetchone()[0]
    end = conn.execute("SELECT value FROM settings WHERE key='end'").fetchone()[0]
    checks = {
        'integrity_check': conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok',
        'foreign_keys': not conn.execute('PRAGMA foreign_key_check').fetchall(),
        'nav_dates_in_window_or_authorised_backfill': conn.execute('''SELECT COUNT(*) FROM nav_observations n JOIN nav_series s ON s.id=n.series_id
            JOIN source_documents d ON d.id=n.source_id WHERE
            (n.valuation_date>? AND NOT (d.kind='nav_update' AND COALESCE(n.valuation_date BETWEEN json_extract(d.parameters_json,'$.start') AND json_extract(d.parameters_json,'$.end'),0))) OR
            (n.valuation_date<? AND NOT ((s.amfi_code IN ('119550','120438','121279','124175') AND d.kind='nav_history_banking') OR d.kind='nav_history_universe' OR (d.kind='nav_update' AND COALESCE(n.valuation_date BETWEEN json_extract(d.parameters_json,'$.start') AND json_extract(d.parameters_json,'$.end'),0))))''', (end,start)).fetchone()[0] == 0,
        'ter_dates_in_window_or_authorised_backfill': conn.execute('''SELECT COUNT(*) FROM expense_disclosures e
            JOIN plans p ON p.id=e.plan_id JOIN source_documents d ON d.id=e.source_id
            WHERE (e.observation_date>? AND NOT (d.kind='expense_update' AND COALESCE(e.observation_date BETWEEN json_extract(d.parameters_json,'$.start') AND json_extract(d.parameters_json,'$.end'),0))) OR (e.observation_date<? AND NOT
            ((p.fund_id IN (1215,1216,1218,1220) AND d.kind='expense_history_banking') OR d.kind='expense_history_universe' OR (d.kind='expense_update' AND COALESCE(e.observation_date BETWEEN json_extract(d.parameters_json,'$.start') AND json_extract(d.parameters_json,'$.end'),0))))''', (end,start)).fetchone()[0] == 0,
        'only_direct_plans': conn.execute("SELECT COUNT(*) FROM plans WHERE plan_type!='DIRECT'").fetchone()[0] == 0,
        'nonnegative_exact_navs': conn.execute("SELECT COUNT(*) FROM nav_observations WHERE typeof(nav_scaled)!='integer' OR nav_scaled<0").fetchone()[0] == 0,
        'unique_nav_keys': not conn.execute('SELECT series_id,valuation_date FROM nav_observations GROUP BY 1,2 HAVING COUNT(*)>1 LIMIT 1').fetchone(),
        'source_rows_present': conn.execute('SELECT COUNT(*) FROM nav_observations WHERE source_row<1').fetchone()[0] == 0,
        'membership_no_overlap': not conn.execute("SELECT 1 FROM peer_set_memberships a JOIN peer_set_memberships b ON a.id<b.id AND a.peer_set_id=b.peer_set_id AND a.fund_id=b.fund_id WHERE a.valid_from<COALESCE(b.valid_to,'9999-12-31') AND b.valid_from<COALESCE(a.valid_to,'9999-12-31') LIMIT 1").fetchone(),
        'growth_representatives_valid': not conn.execute("SELECT 1 FROM nav_series WHERE representative=1 AND option_type!='GROWTH' LIMIT 1").fetchone(),
    }
    mismatches = []
    for row in conn.execute('SELECT id,path,sha256 FROM source_documents'):
        path = root / row['path']
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            mismatches.append(row['id'])
    checks['source_hashes_match'] = not mismatches
    return {'checked_at': now(), 'checks': checks, 'passed': all(checks.values()), 'source_hash_mismatches': mismatches}


def reports(conn, root):
    directory = root / 'reports'
    directory.mkdir(parents=True, exist_ok=True)
    (root / 'data/raw').mkdir(parents=True, exist_ok=True)
    counts = {name: conn.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0] for name in
              ['amcs', 'funds', 'plans', 'nav_series', 'nav_observations', 'expense_disclosures', 'expense_components', 'categories', 'subcategories', 'peer_sets', 'source_documents', 'data_issues', 'nav_conflicts']}
    start, end = [conn.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()[0] for key in ('start', 'end')]
    nav_range = list(conn.execute('SELECT MIN(valuation_date),MAX(valuation_date),COUNT(DISTINCT valuation_date) FROM nav_observations').fetchone())
    ter_range = list(conn.execute('SELECT MIN(observation_date),MAX(observation_date),COUNT(DISTINCT observation_date) FROM expense_disclosures').fetchone())
    ter_funds = conn.execute('SELECT COUNT(DISTINCT plan_id) FROM expense_disclosures').fetchone()[0]
    issues = dict(conn.execute("SELECT kind,COUNT(*) FROM data_issues WHERE status='open' GROUP BY kind"))
    options = dict(conn.execute('SELECT option_type,COUNT(*) FROM nav_series GROUP BY option_type'))
    result = {'generated_at': now(), 'requested_start': start, 'requested_end': end,
              'counts': counts, 'nav_range': nav_range, 'expense_range': ter_range, 'funds_with_expenses': ter_funds,
              'funds_without_expenses': counts['funds'] - ter_funds, 'series_by_option': options, 'open_issues': issues,
              'limitations': ['Not a claim of complete historical universe: ambiguous plans and unavailable source records are excluded.',
                'Classification observation dates do not establish classification throughout the NAV window.',
                'Missing NAV dates are not automatically trading-day gaps; no business-day calendar is assumed.',
                'Expense history uses exact fund names or documented series aliases, with nonconflicting official scheme codes where available. Ambiguous mappings remain unresolved; no fuzzy matches.',
                'No expense is interpolated in the stored observations and no NAV is forward-filled; estimated gross returns carry disclosed TER rates forward as documented.',
                'Fund status and launch dates remain unknown unless supported by source evidence.']}
    validation = validate(conn, root)
    (directory / 'coverage.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    (directory / 'validation.json').write_text(json.dumps(validation, indent=2), encoding='utf-8')
    runs = [dict(row) for row in conn.execute('SELECT * FROM ingestion_runs ORDER BY id')]
    (directory / 'import_summary.json').write_text(json.dumps(runs, indent=2), encoding='utf-8')
    manifest = [dict(row) for row in conn.execute('SELECT * FROM source_documents ORDER BY id')]
    (root / 'data/raw/manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    export_csv(conn, 'SELECT * FROM data_issues ORDER BY kind,entity', directory / 'unresolved_records.csv')
    export_csv(conn, '''SELECT f.id fund_id,f.name,a.name amc,COUNT(DISTINCT s.id) nav_series,
        MIN(n.valuation_date) first_nav,MAX(n.valuation_date) last_nav,COUNT(*) observations,
        (SELECT COUNT(*) FROM expense_disclosures e WHERE e.plan_id=p.id) expense_disclosures
        FROM funds f JOIN amcs a ON a.id=f.amc_id JOIN plans p ON p.fund_id=f.id
        JOIN nav_series s ON s.plan_id=p.id JOIN nav_observations n ON n.series_id=s.id GROUP BY f.id''', directory / 'fund_coverage.csv')
    export_csv(conn, '''SELECT f.id fund_id,f.name,a.name amc,f.identity_basis FROM funds f
        JOIN amcs a ON a.id=f.amc_id JOIN plans p ON p.fund_id=f.id
        WHERE NOT EXISTS(SELECT 1 FROM expense_disclosures e WHERE e.plan_id=p.id)''', directory / 'ter_missing_funds.csv')
    export_csv(conn, '''SELECT f.id fund_id,f.name fund_name,a.name amc,f.identity_basis,
        MIN(e.observation_date) first_ter,MAX(e.observation_date) last_ter,
        COUNT(e.id) disclosure_count,COUNT(DISTINCT e.observation_date) disclosure_dates,
        SUM(CASE WHEN e.id IS NOT NULL AND e.total_ter_scaled IS NULL THEN 1 ELSE 0 END) missing_published_total
        FROM funds f JOIN amcs a ON a.id=f.amc_id JOIN plans p ON p.fund_id=f.id
        LEFT JOIN expense_disclosures e ON e.plan_id=p.id GROUP BY f.id ORDER BY f.name''', directory / 'ter_coverage_by_fund.csv')
    export_csv(conn, '''SELECT s.amfi_code,s.option_type,s.option_name,f.name fund_name,a.name amc,
        MIN(n.valuation_date) first_date,MAX(n.valuation_date) last_date,COUNT(*) observation_count
        FROM nav_series s JOIN plans p ON p.id=s.plan_id JOIN funds f ON f.id=p.fund_id
        JOIN amcs a ON a.id=f.amc_id JOIN nav_observations n ON n.series_id=s.id GROUP BY s.id''', directory / 'series_coverage.csv')
    export_csv(conn, 'SELECT valuation_date,COUNT(*) observations,COUNT(DISTINCT series_id) series FROM nav_observations GROUP BY valuation_date', directory / 'nav_dates.csv')
    export_csv(conn, 'SELECT p.fund_id,e.observation_date,COUNT(*) disclosures FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id GROUP BY p.fund_id,e.observation_date', directory / 'ter_dates.csv')
    export_csv(conn, '''SELECT s.id series_id,s.amfi_code,f.id fund_id,f.name FROM nav_series s
        JOIN plans p ON p.id=s.plan_id JOIN funds f ON f.id=p.fund_id WHERE s.option_type='GROWTH'
        AND NOT EXISTS(SELECT 1 FROM nav_series r WHERE r.plan_id=s.plan_id AND r.representative=1)''', directory / 'growth_representative_review.csv')
    # Calendar absence is descriptive only. A missing date is never labeled a market holiday.
    daily_nav = dict(conn.execute('SELECT valuation_date,COUNT(*) FROM nav_observations GROUP BY valuation_date'))
    daily_ter = dict(conn.execute('SELECT observation_date,COUNT(*) FROM expense_disclosures GROUP BY observation_date'))
    import csv
    with (directory / 'calendar_coverage.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['date', 'nav_observations', 'expense_disclosures', 'note'])
        day = date.fromisoformat(start)
        while day <= date.fromisoformat(end):
            iso = day.isoformat()
            writer.writerow([iso, daily_nav.get(iso, 0), daily_ter.get(iso, 0), 'No NAV published in imported source' if iso not in daily_nav else ''])
            day += timedelta(days=1)
    md = ['# Actual pilot coverage', '', f'Requested window: **{start} through {end}**, inclusive.', '',
          '| Measure | Actual |', '|---|---:|']
    md += [f'| {name} | {value:,} |' for name, value in counts.items()]
    md += ['', f'NAV dates: {nav_range[0]} to {nav_range[1]} ({nav_range[2]} distinct dates).',
           f'Expense dates: {ter_range[0]} to {ter_range[1]} ({ter_range[2]} distinct dates).',
           f'Funds with mapped expenses: {ter_funds:,}; without mapped expenses: {counts["funds"]-ter_funds:,}.',
           '', '## Open issues', '', '| Kind | Count |', '|---|---:|']
    md += [f'| {kind} | {number:,} |' for kind, number in issues.items()]
    md += ['', '## Verification', ''] + [f'- {name}: {"PASS" if ok else "FAIL"}' for name, ok in validation['checks'].items()]
    md += ['', '## Coverage limits', ''] + [f'- {text}' for text in result['limitations']]
    (directory / 'coverage.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    readme = root / 'docs/DATA-NOTES.md'
    if readme.exists():
        text = readme.read_text(encoding='utf-8')
        begin, finish = '<!-- BEGIN ACTUAL RESULTS -->', '<!-- END ACTUAL RESULTS -->'
        if begin in text and finish in text:
            section = ['| Measure | Actual |', '|---|---:|']
            section += [f'| {name} | {counts[name]:,} |' for name in ['amcs', 'funds', 'nav_series', 'nav_observations', 'expense_disclosures', 'categories', 'subcategories', 'peer_sets']]
            section += ['', f'Funds with expense data: **{ter_funds:,} / {counts["funds"]:,}**. This means at least one disclosure, not complete daily coverage.',
                        f'NAV dates: **{nav_range[0]}–{nav_range[1]}**; expense dates: **{ter_range[0]}–{ter_range[1]}**.',
                        f'Distinct published NAV dates: {nav_range[2]}; expense dates: {ter_range[2]}.',
                        f'Growth series: {options.get("GROWTH",0):,}; IDCW series: {options.get("IDCW",0):,}; other published variants: {options.get("OTHER",0):,}.',
                        '', 'Funds without mapped expense data:', '']
            missing = conn.execute('SELECT f.name FROM funds f JOIN plans p ON p.fund_id=f.id WHERE NOT EXISTS(SELECT 1 FROM expense_disclosures e WHERE e.plan_id=p.id) ORDER BY f.name LIMIT 30').fetchall()
            section += [f'- {row[0]}' for row in missing] or ['- None.']
            if counts['funds']-ter_funds > len(missing):
                section += [f'- Showing {len(missing):,} of {counts["funds"]-ter_funds:,}; see `reports/ter_missing_funds.csv` for the full list.']
            section += ['', 'Open issue counts (issues may represent a series, fund, or source/date; they are not all missing funds):', '']
            section += [f'- `{kind}`: {number:,}' for kind, number in issues.items()]
            section += ['', f'Integrity, date, relationship and source-hash verification: **{"PASS" if validation["passed"] else "FAIL"}**. See `reports/validation.json`.', '']
            readme.write_text(text.split(begin)[0] + begin + '\n\n' + '\n'.join(section) + '\n' + finish + text.split(finish, 1)[1], encoding='utf-8')
    return result
