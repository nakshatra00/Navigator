"""Loopback-only JSON API and static Vue application for the local dataset."""
from __future__ import annotations

import csv
import io
import json
import mimetypes
import re
import secrets
import sqlite3
from datetime import date, datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, unquote, quote

from .amfi_store import links
from .core import DEFAULT_ROOT, audit
from .returns import months_before
from .workspace import components, connect, summary


class APIError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def today():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()


def text(value, name='Name', maximum=200, required=True):
    if not isinstance(value, str) or len(value.strip()) > maximum or (required and not value.strip()):
        raise APIError(f'{name} must contain {1 if required else 0}–{maximum} characters.')
    return value.strip()


def day(value, label='Date', optional=False):
    if optional and value in ('', None):
        return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError()
        return value
    except (ValueError, TypeError):
        raise APIError(f'{label} must be a valid YYYY-MM-DD date.') from None


def integer(value, label='ID', minimum=1, maximum=2**31-1):
    try:
        if isinstance(value, bool) or str(int(value)) != str(value):
            raise ValueError()
        result = int(value)
        if not minimum <= result <= maximum:
            raise ValueError()
        return result
    except (TypeError, ValueError, OverflowError):
        raise APIError(f'{label} must be an integer between {minimum} and {maximum}.') from None


def boolean(value):
    if type(value) is not bool:
        raise APIError('Archived must be true or false.')
    return int(value)


def rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params)]


def require(conn, table, record_id):
    item = conn.execute(f'SELECT * FROM {table} WHERE id=?', (record_id,)).fetchone()
    if not item:
        raise APIError('This record no longer exists. Refresh and try again.', 404)
    return dict(item)


def active_subcategory(conn, record_id, custom=False):
    sub = require(conn, 'subcategories', record_id)
    parent = require(conn, 'categories', sub['category_id'])
    if sub['archived'] or parent['archived']:
        raise APIError('Restore the parent category and subcategory first.')
    if custom and parent['origin'] != 'custom':
        raise APIError('Official classifications are read-only. Choose a custom subcategory.', 403)
    return sub


def taxonomy(conn):
    return {
        'categories': rows(conn, '''SELECT c.*,(SELECT COUNT(*) FROM subcategories s WHERE s.category_id=c.id AND s.archived=0) subcategory_count
            FROM categories c ORDER BY c.origin,c.name'''),
        'subcategories': rows(conn, '''SELECT s.*,c.name category_name,c.origin,c.archived parent_archived,
            (SELECT COUNT(DISTINCT fc.fund_id) FROM fund_classifications fc WHERE fc.subcategory_id=s.id) fund_count,
            (SELECT COUNT(*) FROM peer_sets ps WHERE ps.subcategory_id=s.id AND ps.archived=0) peer_count
            FROM subcategories s JOIN categories c ON c.id=s.category_id ORDER BY c.name,s.name'''),
    }


def bootstrap(conn):
    if getattr(conn, 'amfi', False):
        known = summary(conn)
        stats = known['stats'] | {'peer_sets': conn.execute('SELECT COUNT(*) FROM peer_sets WHERE archived=0').fetchone()[0]}
        return {'settings': dict(conn.execute('SELECT key,value FROM settings')), 'today': today(), 'stats': stats,
                'downloads': links(known['latest_nav_date'], known['latest_ter_date'] or known['latest_nav_date']),
                **{k: known[k] for k in ('latest_nav_date', 'latest_ter_date', 'newest_nav_date', 'newest_ter_date', 'publication_range', 'publications', 'issue_counts')},
                'nav_export_start': nav_export_start(known['latest_nav_date']),
                'amcs': rows(conn, 'SELECT id,name FROM amcs ORDER BY name'), **taxonomy(conn)}
    stats = {table: conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
             for table in ['funds', 'nav_series', 'nav_observations', 'expense_disclosures']}
    stats['peer_sets'] = conn.execute('SELECT COUNT(*) FROM peer_sets WHERE archived=0').fetchone()[0]
    stats['funds_with_expenses'] = conn.execute('SELECT COUNT(DISTINCT plan_id) FROM expense_disclosures').fetchone()[0]
    stats['open_issues'] = conn.execute("SELECT COUNT(*) FROM data_issues WHERE status='open'").fetchone()[0]
    settings=dict(conn.execute('SELECT key,value FROM settings'))
    latest_nav=conn.execute('SELECT MAX(valuation_date) FROM nav_observations').fetchone()[0] or settings.get('end')
    range_start=(date.fromisoformat(latest_nav)-timedelta(days=30)).isoformat()
    latest_ter=conn.execute('SELECT MAX(observation_date) FROM expense_disclosures').fetchone()[0]
    return {'settings': settings, 'today': today(), 'stats': stats,
            'latest_nav_date':latest_nav, 'latest_ter_date':latest_ter,
            'nav_export_start':nav_export_start(latest_nav),
            'publication_range':{'start':range_start,'end':latest_nav},
            'amcs': rows(conn, 'SELECT id,name FROM amcs ORDER BY name'), **taxonomy(conn),
            'publications': rows(conn, 'SELECT valuation_date date,COUNT(*) count FROM nav_observations WHERE valuation_date BETWEEN ? AND ? GROUP BY valuation_date ORDER BY valuation_date',(range_start,latest_nav)),
            'issue_counts': rows(conn, "SELECT kind,COUNT(*) count FROM data_issues WHERE status='open' GROUP BY kind ORDER BY count DESC")}


FUND_FIELDS = '''f.id,f.name,f.identity_basis,a.name amc,a.id amc_id,
 (SELECT COUNT(*) FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE p.fund_id=f.id) series_count,
 (SELECT s.amfi_code FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE p.fund_id=f.id AND s.representative=1 LIMIT 1) amfi_code,
 (SELECT s.source_name FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE p.fund_id=f.id AND s.representative=1 LIMIT 1) amfi_name,
 (SELECT n.raw_value FROM nav_observations n JOIN nav_series s ON s.id=n.series_id JOIN plans p ON p.id=s.plan_id
  WHERE p.fund_id=f.id AND s.representative=1 AND n.valuation_date<=:as_of ORDER BY n.valuation_date DESC LIMIT 1) latest_nav,
 (SELECT n.valuation_date FROM nav_observations n JOIN nav_series s ON s.id=n.series_id JOIN plans p ON p.id=s.plan_id
  WHERE p.fund_id=f.id AND s.representative=1 AND n.valuation_date<=:as_of ORDER BY n.valuation_date DESC LIMIT 1) nav_date,
 (SELECT e.total_raw FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
  WHERE p.fund_id=f.id AND p.plan_type='DIRECT' AND e.scope='plan' AND e.total_ter_scaled IS NOT NULL AND e.observation_date<=:as_of ORDER BY e.observation_date DESC,e.id DESC LIMIT 1) latest_ter,
 (SELECT e.observation_date FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
  WHERE p.fund_id=f.id AND p.plan_type='DIRECT' AND e.scope='plan' AND e.total_ter_scaled IS NOT NULL AND e.observation_date<=:as_of ORDER BY e.observation_date DESC,e.id DESC LIMIT 1) ter_date,
 (SELECT COUNT(DISTINCT e.total_ter_scaled)>1 FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
  WHERE p.fund_id=f.id AND p.plan_type='DIRECT' AND e.scope='plan' AND e.total_ter_scaled IS NOT NULL
  AND e.observation_date=(SELECT MAX(e2.observation_date) FROM expense_disclosures e2 JOIN plans p2 ON p2.id=e2.plan_id
    WHERE p2.fund_id=f.id AND p2.plan_type='DIRECT' AND e2.scope='plan' AND e2.total_ter_scaled IS NOT NULL AND e2.observation_date<=:as_of)) ter_conflict,
 (SELECT GROUP_CONCAT(DISTINCT sc.name) FROM v_fund_classifications fc JOIN subcategories sc ON sc.name=fc.subcategory
  JOIN categories c ON c.id=sc.category_id AND c.name=fc.category AND c.origin=fc.origin
  WHERE fc.fund_id=f.id AND c.origin='official') official_subcategory,
 (SELECT COUNT(*) FROM peer_set_memberships m JOIN peer_sets ps ON ps.id=m.peer_set_id
  WHERE m.fund_id=f.id AND ps.archived=0 AND m.valid_from<=:as_of AND (m.valid_to IS NULL OR m.valid_to>:as_of)) peer_count'''


def funds(conn, query):
    as_of = day(query.get('as_of', today()))
    params = {'as_of': as_of}
    conditions = []
    # Match words independently, so “HDFC PSU” finds “HDFC Banking and PSU”.
    # The uncorrelated code lookup scans the series once rather than once per fund.
    terms = query.get('q', '').strip()[:200].split()
    short_search = 'short' in {term.casefold() for term in terms}
    for index,term in enumerate(terms):
        key=f'search_{index}'
        params[key]='%'+term.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        matches=[f"f.name LIKE :{key} ESCAPE '\\'",f"f.amc_id IN (SELECT id FROM amcs WHERE name LIKE :{key} ESCAPE '\\')"]
        if short_search and term.casefold() == 'duration':
            # HSBC previously published its current Short Term series under Short Duration.
            matches.append("f.id IN (SELECT p.fund_id FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE s.amfi_code='151067')")
        if term.isdigit():
            matches.append(f"f.id IN (SELECT p.fund_id FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE s.amfi_code LIKE :{key} ESCAPE '\\')")
        conditions.append('('+' OR '.join(matches)+')')
    if query.get('amc_id'):
        params['amc_id'] = integer(query['amc_id'])
        conditions.append('f.amc_id=:amc_id')
    if query.get('subcategory_id'):
        params['subcategory_id'] = integer(query['subcategory_id'])
        conditions.append('EXISTS(SELECT 1 FROM fund_classifications fc WHERE fc.fund_id=f.id AND fc.subcategory_id=:subcategory_id)')
    if query.get('peer_id'):
        params['peer_id'] = integer(query['peer_id'])
        conditions.append('EXISTS(SELECT 1 FROM peer_set_memberships m WHERE m.fund_id=f.id AND m.peer_set_id=:peer_id AND m.valid_from<=:as_of AND (m.valid_to IS NULL OR m.valid_to>:as_of))')
    where = ' AND '.join(conditions) or '1=1'
    total = conn.execute(f'SELECT COUNT(*) FROM funds f WHERE {where}', params).fetchone()[0]
    page = integer(query.get('page', '1'), 'Page')
    limit = integer(query.get('limit', '30'), 'Page size', maximum=100)
    params.update(limit=limit, offset=(page-1)*limit)
    order = 'nav_date DESC, f.name, f.id' if short_search else 'f.name, f.id'
    # Work out the page before the costly columns, unless they decide the order.
    source = 'funds f' if short_search else f'(SELECT f.* FROM funds f WHERE {where} ORDER BY {order} LIMIT :limit OFFSET :offset) f'
    ending = f'WHERE {where} ORDER BY {order} LIMIT :limit OFFSET :offset' if short_search else f'ORDER BY {order}'
    data = rows(conn, f'SELECT {FUND_FIELDS} FROM {source} JOIN amcs a ON a.id=f.amc_id {ending}', params)
    return {'items': data, 'total': total, 'page': page, 'limit': limit, 'as_of': as_of}


def fund_detail(conn, fund_id):
    fund = require(conn, 'funds', fund_id)
    fund['amc'] = require(conn, 'amcs', fund['amc_id'])['name']
    fund['series'] = rows(conn, '''SELECT s.*,
        (SELECT n.raw_value FROM nav_observations n WHERE n.series_id=s.id ORDER BY n.valuation_date DESC LIMIT 1) latest_nav,
        (SELECT n.valuation_date FROM nav_observations n WHERE n.series_id=s.id ORDER BY n.valuation_date DESC LIMIT 1) nav_date,
        (SELECT COUNT(*) FROM nav_observations n WHERE n.series_id=s.id) observation_count
        FROM nav_series s JOIN plans p ON p.id=s.plan_id
        WHERE p.fund_id=? ORDER BY s.representative DESC,s.option_type,s.amfi_code''', (fund_id,))
    fund['classifications'] = rows(conn, '''SELECT fc.*,s.name subcategory,c.name category,c.origin
        FROM fund_classifications fc JOIN subcategories s ON s.id=fc.subcategory_id
        JOIN categories c ON c.id=s.category_id WHERE fc.fund_id=? ORDER BY c.origin,fc.observed_date DESC''', (fund_id,))
    expenses = rows(conn, '''SELECT e.id,e.observation_date,e.effective_date,e.scope,e.definition_version,e.total_raw,
        e.reference_start,e.reference_end,d.url source_url,d.path source_path,e.source_row
        FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id JOIN source_documents d ON d.id=e.source_id
        WHERE p.fund_id=? ORDER BY e.observation_date DESC,e.id LIMIT 10''', (fund_id,))
    for item in expenses:
        item['components'] = components(conn, item['id']) if getattr(conn, 'amfi', False) else rows(conn, 'SELECT source_label,raw_value FROM expense_components WHERE disclosure_id=?', (item['id'],))
    fund['expenses'] = expenses
    fund['memberships'] = rows(conn, '''SELECT m.*,ps.name peer_name,s.name subcategory FROM peer_set_memberships m
        JOIN peer_sets ps ON ps.id=m.peer_set_id JOIN subcategories s ON s.id=ps.subcategory_id
        WHERE m.fund_id=? ORDER BY m.valid_from DESC''', (fund_id,))
    return fund


def peers(conn, query):
    as_of = day(query.get('as_of', today()))
    return rows(conn, '''SELECT ps.*,s.name subcategory,c.name category,c.origin,
        s.archived subcategory_archived,c.archived category_archived,
        (SELECT COUNT(*) FROM peer_set_memberships m WHERE m.peer_set_id=ps.id AND m.valid_from<=? AND (m.valid_to IS NULL OR m.valid_to>?)) member_count
        FROM peer_sets ps JOIN subcategories s ON s.id=ps.subcategory_id JOIN categories c ON c.id=s.category_id
        ORDER BY ps.archived,ps.name''', (as_of, as_of))


def peer_detail(conn, peer_id, query):
    peer = require(conn, 'peer_sets', peer_id)
    as_of = day(query.get('as_of', today()))
    peer['memberships'] = rows(conn, '''SELECT m.*,f.name fund_name,a.name amc,
        CASE WHEN m.valid_from<=? AND (m.valid_to IS NULL OR m.valid_to>?) THEN 1 ELSE 0 END active
        FROM peer_set_memberships m JOIN funds f ON f.id=m.fund_id JOIN amcs a ON a.id=f.amc_id
        WHERE m.peer_set_id=? ORDER BY active DESC,f.name,m.valid_from DESC''', (as_of, as_of, peer_id))
    peer['as_of'] = as_of
    return peer


def mutate(conn, method, path, body):
    parts = path.strip('/').split('/')
    resource = parts[1] if len(parts) > 1 else ''
    record_id = integer(parts[2]) if len(parts) > 2 else None
    before, result = None, None
    if resource == 'categories':
        before = require(conn, 'categories', record_id) if record_id else None
        if before and before['origin'] != 'custom':
            raise APIError('Official categories are read-only. Create a custom category instead.', 403)
        if method == 'POST' and not record_id:
            name = text(body.get('name'))
            record_id = conn.execute("INSERT INTO categories(name,origin) VALUES(?,'custom')", (name,)).lastrowid
        elif method == 'PATCH' and record_id:
            conn.execute('UPDATE categories SET name=?,archived=? WHERE id=?',
                         (text(body.get('name', before['name'])), boolean(body.get('archived', bool(before['archived']))), record_id))
        elif method == 'DELETE' and record_id:
            conn.execute('UPDATE categories SET archived=1 WHERE id=?', (record_id,))
        else:
            raise APIError('Unsupported category operation.', 405)
        result = require(conn, 'categories', record_id)
    elif resource == 'subcategories':
        before = require(conn, 'subcategories', record_id) if record_id else None
        if before and require(conn, 'categories', before['category_id'])['origin'] != 'custom':
            raise APIError('Official subcategories are read-only.', 403)
        if method in ('POST', 'PATCH'):
            parent_id = integer(body.get('category_id', before['category_id'] if before else None))
            parent = require(conn, 'categories', parent_id)
            if parent['origin'] != 'custom' or parent['archived']:
                raise APIError('Choose an active custom parent category.')
            name = text(body.get('name', before['name'] if before else None))
            if method == 'POST' and not record_id:
                record_id = conn.execute('INSERT INTO subcategories(category_id,name) VALUES(?,?)', (parent_id, name)).lastrowid
            elif method == 'PATCH' and record_id:
                conn.execute('UPDATE subcategories SET name=?,category_id=?,archived=? WHERE id=?', (name, parent_id, boolean(body.get('archived', bool(before['archived']))), record_id))
            else:
                raise APIError('Unsupported subcategory operation.', 405)
        elif method == 'DELETE' and record_id:
            conn.execute('UPDATE subcategories SET archived=1 WHERE id=?', (record_id,))
        else:
            raise APIError('Unsupported subcategory operation.', 405)
        result = require(conn, 'subcategories', record_id)
    elif resource == 'peers':
        before = require(conn, 'peer_sets', record_id) if record_id else None
        if method in ('POST', 'PATCH'):
            sub_id = integer(body.get('subcategory_id', before['subcategory_id'] if before else None))
            active_subcategory(conn, sub_id)
            name = text(body.get('name', before['name'] if before else None))
            description = text(body.get('description', before['description'] if before else ''), 'Description', 2000, False)
            if method == 'POST' and not record_id:
                record_id = conn.execute('INSERT INTO peer_sets(subcategory_id,name,description) VALUES(?,?,?)', (sub_id, name, description)).lastrowid
            elif method == 'PATCH' and record_id:
                conn.execute('UPDATE peer_sets SET name=?,description=?,subcategory_id=?,archived=? WHERE id=?', (name, description, sub_id, boolean(body.get('archived', bool(before['archived']))), record_id))
            else:
                raise APIError('Unsupported peer-set operation.', 405)
        elif method == 'DELETE' and record_id:
            conn.execute('UPDATE peer_sets SET archived=1 WHERE id=?', (record_id,))
        else:
            raise APIError('Unsupported peer-set operation.', 405)
        result = require(conn, 'peer_sets', record_id)
    elif resource == 'memberships':
        if method == 'POST' and not record_id:
            peer_id = integer(body.get('peer_set_id'))
            peer = require(conn, 'peer_sets', peer_id)
            if peer['archived']:
                raise APIError('Restore this peer set before adding funds.')
            active_subcategory(conn, peer['subcategory_id'])
            fund_ids = body.get('fund_ids')
            if not isinstance(fund_ids, list) or not 1 <= len(fund_ids) <= 200:
                raise APIError('Choose between 1 and 200 funds.')
            fund_ids = [integer(value, 'Fund ID') for value in fund_ids]
            if len(set(fund_ids)) != len(fund_ids):
                raise APIError('The same fund was selected twice.')
            start = day(body.get('valid_from'), 'Membership start')
            end = day(body.get('valid_to'), 'Membership end', True)
            reason = text(body.get('reason', ''), 'Reason', 1000, False)
            ids = []
            for fund_id in fund_ids:
                require(conn, 'funds', fund_id)
                ids.append(conn.execute('INSERT INTO peer_set_memberships(peer_set_id,fund_id,valid_from,valid_to,reason) VALUES(?,?,?,?,?)', (peer_id, fund_id, start, end, reason)).lastrowid)
            result = {'ids': ids, 'added': len(ids)}
        elif method in ('PATCH', 'DELETE') and record_id:
            before = require(conn, 'peer_set_memberships', record_id)
            if method == 'DELETE':
                end = day(body.get('on', today()), 'Removal date')
                if end <= before['valid_from']:
                    raise APIError('The end date must be after the membership start. Edit its dates to correct an interval.')
                if before['valid_to'] and end > before['valid_to']:
                    raise APIError('This membership already ended before the chosen removal date.')
                conn.execute('UPDATE peer_set_memberships SET valid_to=? WHERE id=?', (end, record_id))
            else:
                start = day(body.get('valid_from', before['valid_from']), 'Membership start')
                end = day(body.get('valid_to', before['valid_to']), 'Membership end', True)
                reason = text(body.get('reason', before['reason']), 'Reason', 1000, False)
                conn.execute('UPDATE peer_set_memberships SET valid_from=?,valid_to=?,reason=? WHERE id=?', (start, end, reason, record_id))
            result = require(conn, 'peer_set_memberships', record_id)
        else:
            raise APIError('Unsupported membership operation.', 405)
    elif resource == 'classifications':
        if method == 'POST' and not record_id:
            fund_id = integer(body.get('fund_id')); require(conn, 'funds', fund_id)
            sub_id = integer(body.get('subcategory_id')); active_subcategory(conn, sub_id, True)
            observed = day(body.get('observed_date', today()), 'Observation date')
            record_id = conn.execute('INSERT INTO fund_classifications(fund_id,subcategory_id,observed_date) VALUES(?,?,?)', (fund_id, sub_id, observed)).lastrowid
            result = require(conn, 'fund_classifications', record_id)
        elif method == 'DELETE' and record_id:
            before = require(conn, 'fund_classifications', record_id)
            sub = require(conn, 'subcategories', before['subcategory_id'])
            if require(conn, 'categories', sub['category_id'])['origin'] != 'custom':
                raise APIError('Official assignments are read-only.', 403)
            conn.execute('DELETE FROM fund_classifications WHERE id=?', (record_id,))
            result = {'removed': record_id}
        else:
            raise APIError('Unsupported classification operation.', 405)
    elif resource == 'representatives' and method == 'PUT' and record_id:
        series = require(conn, 'nav_series', record_id)
        if series['option_type'] != 'GROWTH':
            raise APIError('Choose a Direct Growth series.')
        conn.execute('UPDATE nav_series SET representative=0 WHERE plan_id=?', (series['plan_id'],))
        conn.execute('UPDATE nav_series SET representative=1 WHERE id=?', (record_id,))
        conn.execute("UPDATE data_issues SET status='resolved' WHERE kind='multiple_growth_variants' AND entity=(SELECT CAST(fund_id AS TEXT) FROM plans WHERE id=?)", (series['plan_id'],))
        audit(conn, 'representative', {'series_id': record_id})
        result = {'series_id': record_id}
    else:
        raise APIError('This resource is not editable.', 404)
    audit(conn, f'web_{method.lower()}_{resource}', {'id': record_id, 'before': before, 'request': body, 'result': result})
    return result


def nav_export_start(end):
    return months_before(date.fromisoformat(end), 2).isoformat()


def attachment(filename):
    fallback = filename.encode('ascii', 'replace').decode().replace('?', '_')
    return f"""attachment; filename="{fallback}"; filename*=UTF-8''{quote(filename, safe='')}"""


def export_data(conn, query):
    peer_id = integer(query.get('peer_id'), 'Peer set')
    peer = require(conn, 'peer_sets', peer_id)
    settings = dict(conn.execute('SELECT key,value FROM settings'))
    dataset = query.get('dataset', 'nav')
    if dataset in ('nav', 'nav_matrix'):
        end = day(query.get('end') or bootstrap(conn)['latest_nav_date'], 'End date')
        start = day(query.get('start') or nav_export_start(end), 'Start date')
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]+', '_', peer['name']).strip(' .') or f'peer-{peer_id}'
        name = name.encode('utf8')[:180].decode('utf8', 'ignore')
        filename = f'{name}_NAV_{start}_to_{end}.csv'
    else:
        start = day(query.get('start', settings.get('start')), 'Start date')
        end = day(query.get('end', settings.get('end')), 'End date')
        filename = f'peer-{peer_id}-{dataset}.csv'
    if start > end:
        raise APIError('Start must be on or before end.')
    if dataset == 'nav_matrix':
        mode = query.get('membership', 'fixed')
        if mode not in ('fixed', 'historical'):
            raise APIError('Choose fixed or historical membership.')
        as_of = day(query.get('as_of', end), 'Membership date')
        if mode == 'fixed':
            membership_clause = 'm.valid_from<=? AND (m.valid_to IS NULL OR m.valid_to>?)'
            membership_params = (as_of, as_of)
        else:
            membership_clause = 'm.valid_from<=? AND (m.valid_to IS NULL OR m.valid_to>?)'
            membership_params = (end, start)
        members = conn.execute(f'''SELECT DISTINCT f.id,f.name,s.id series_id,s.amfi_code
            FROM peer_set_memberships m JOIN funds f ON f.id=m.fund_id
            LEFT JOIN plans p ON p.fund_id=f.id AND p.plan_type='DIRECT'
            LEFT JOIN nav_series s ON s.plan_id=p.id AND s.representative=1 AND s.option_type='GROWTH'
            WHERE m.peer_set_id=? AND {membership_clause} ORDER BY f.name COLLATE NOCASE,f.id''',
            (peer_id, *membership_params)).fetchall()
        def safe(value):
            return "'" + value if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')) else value
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        writer.writerow(['Date', *(safe(m['name']) for m in members)])
        isins = []
        for member in members:
            values = conn.execute("SELECT DISTINCT value FROM identifiers WHERE series_id=? AND kind='ISIN' AND role='growth_or_payout' AND value<>'' AND value<>'-' ORDER BY value", (member['series_id'],)).fetchall()
            isins.append(values[0][0] if len(values)==1 else '')
        writer.writerow(['ISIN', *(safe(value) for value in isins)])
        writer.writerow(['AMFI code', *(m['amfi_code'] or '' for m in members)])
        values_by_date = {}
        for index, member in enumerate(members):
            if member['series_id'] is None:
                continue
            sql = 'SELECT n.valuation_date,n.raw_value FROM nav_observations n WHERE n.series_id=? AND n.valuation_date BETWEEN ? AND ?'
            params = [member['series_id'], start, end]
            if mode == 'historical':
                sql += ''' AND EXISTS(SELECT 1 FROM peer_set_memberships m WHERE m.peer_set_id=? AND m.fund_id=?
                    AND m.valid_from<=n.valuation_date AND (m.valid_to IS NULL OR m.valid_to>n.valuation_date))'''
                params.extend([peer_id, member['id']])
            for record in conn.execute(sql, params):
                values_by_date.setdefault(record['valuation_date'], ['']*len(members))[index] = record['raw_value']
        for date in sorted(values_by_date):
            writer.writerow([date, *values_by_date[date]])
        return ('\ufeff' + output.getvalue()).encode('utf-8'), filename
    if dataset == 'nav':
        sql = '''SELECT f.name fund_name,s.amfi_code,s.option_name,n.valuation_date,n.raw_value nav,
            n.source_id,n.source_row FROM nav_observations n JOIN nav_series s ON s.id=n.series_id
            JOIN plans p ON p.id=s.plan_id JOIN funds f ON f.id=p.fund_id
            WHERE s.representative=1 AND s.option_type='GROWTH' AND n.valuation_date BETWEEN ? AND ?
            AND EXISTS(SELECT 1 FROM peer_set_memberships m WHERE m.peer_set_id=? AND m.fund_id=f.id
             AND m.valid_from<=n.valuation_date AND (m.valid_to IS NULL OR m.valid_to>n.valuation_date))
            ORDER BY f.name,n.valuation_date'''
    elif dataset == 'expenses':
        sql = '''SELECT f.name fund_name,e.observation_date,e.total_raw total_ter_percent,e.scope,e.definition_version,
            e.source_id,e.source_row FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
            JOIN funds f ON f.id=p.fund_id WHERE e.observation_date BETWEEN ? AND ?
            AND EXISTS(SELECT 1 FROM peer_set_memberships m WHERE m.peer_set_id=? AND m.fund_id=f.id
              AND m.valid_from<=e.observation_date AND (m.valid_to IS NULL OR m.valid_to>e.observation_date))
            ORDER BY f.name,e.observation_date'''
    else:
        raise APIError('Choose nav or expenses for export.')
    cursor = conn.execute(sql, (start, end, peer_id))
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow([x[0] for x in cursor.description])
    for record in cursor:
        writer.writerow([("'" + v if isinstance(v, str) and v.startswith(('=', '+', '-', '@')) else v) for v in record])
    return ('\ufeff' + output.getvalue()).encode('utf-8'), filename


class Handler(BaseHTTPRequestHandler):
    server_version = 'NAVWorkspace/0.1'

    def respond(self, status, data, content_type='application/json; charset=utf-8', headers=None):
        payload = json.dumps(data, ensure_ascii=False).encode() if content_type.startswith('application/json') else data
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'")
        for key, value in (headers or {}).items(): self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)

    def dispatch(self):
        port = self.server.server_port
        allowed_hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
        if self.headers.get('Host') not in allowed_hosts:
            raise APIError('Use the local server address.', 403)
        url = urlparse(self.path)
        path = unquote(url.path).rstrip('/') or '/'
        query = {k: v[-1] for k, v in parse_qs(url.query).items()}
        if not path.startswith('/api/'):
            if self.command != 'GET': raise APIError('Method not allowed.', 405)
            static = (self.server.root / 'frontend/dist').resolve()
            asset = (static / ('index.html' if path == '/' else path.lstrip('/'))).resolve()
            if not asset.is_relative_to(static) or not asset.is_file():
                raise APIError('Frontend not built. Run pnpm build in frontend, then refresh.', 404)
            return self.respond(200, asset.read_bytes(), mimetypes.guess_type(asset.name)[0] or 'application/octet-stream')
        if self.command != 'GET':
            origin = self.headers.get('Origin')
            origins = {f'http://{h}' for h in allowed_hosts} | {'http://127.0.0.1:8081', 'http://localhost:8081'}
            if origin and origin not in origins:
                raise APIError('Cross-origin writes are not allowed.', 403)
            if not secrets.compare_digest(self.headers.get('X-Navdb-Token', ''), self.server.token):
                return self.respond(403, {'error':'The local connection needs to be refreshed.','code':'TOKEN_RENEWAL_REQUIRED'})
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise APIError('Send a JSON request.', 415)
            length = integer(self.headers.get('Content-Length', '0'), 'Body length', minimum=0, maximum=1_000_000)
            try:
                body = json.loads(self.rfile.read(length) or b'{}')
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise APIError('Invalid JSON body.') from None
            if not isinstance(body, dict): raise APIError('Expected a JSON object.')
        if self.command == 'GET' and path == '/api/security-token':
            return self.respond(200, {'csrf_token': self.server.token})
        conn = connect(self.server.root)
        try:
            if self.command != 'GET':
                with conn:
                    result = mutate(conn, self.command, path, body)
                return self.respond(201 if self.command == 'POST' else 200, result)
            if path == '/api/bootstrap':
                result = bootstrap(conn) | {'csrf_token': self.server.token}
            elif path == '/api/funds': result = funds(conn, query)
            elif path.startswith('/api/funds/'): result = fund_detail(conn, integer(path.split('/')[-1]))
            elif path == '/api/taxonomy': result = taxonomy(conn)
            elif path == '/api/peers': result = peers(conn, query)
            elif path.startswith('/api/peers/'): result = peer_detail(conn, integer(path.split('/')[-1]), query)
            elif path == '/api/nav':
                series_id = integer(query.get('series_id'))
                require(conn, 'nav_series', series_id)
                result = rows(conn, 'SELECT valuation_date date,raw_value value,source_id,source_row FROM nav_observations WHERE series_id=? ORDER BY valuation_date', (series_id,))
            elif path == '/api/issues':
                page = integer(query.get('page', '1'), 'Page')
                kind = query.get('kind', '')
                where, params = "status='open'", []
                if kind: where += ' AND kind=?'; params.append(kind)
                total = conn.execute(f'SELECT COUNT(*) FROM data_issues WHERE {where}', params).fetchone()[0]
                result = {'items': rows(conn, f'SELECT id,kind,entity,detail,source_id,source_row FROM data_issues WHERE {where} ORDER BY id DESC LIMIT 30 OFFSET ?', [*params, (page-1)*30]), 'total': total, 'page': page}
            elif path == '/api/export':
                payload, filename = export_data(conn, query)
                return self.respond(200, payload, 'text/csv; charset=utf-8', {'Content-Disposition': attachment(filename)})
            else: raise APIError('API endpoint not found.', 404)
            return self.respond(200, result)
        finally:
            conn.close()

    def handle_request(self):
        try:
            self.dispatch()
        except APIError as exc:
            self.respond(exc.status, {'error': str(exc)})
        except sqlite3.IntegrityError as exc:
            message = str(exc)
            if 'UNIQUE' in message: message = 'This name or assignment already exists in the selected location.'
            elif 'CHECK' in message: message = 'The end date must be after the start date.'
            elif 'overlapping membership' in message: message = 'A selected fund already has a membership overlapping these dates. No changes were saved.'
            self.respond(409, {'error': message})
        except (ConnectionResetError, BrokenPipeError): pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.respond(500, {'error': 'The request could not be completed. No partial changes were saved.'})

    do_GET = handle_request
    do_POST = handle_request
    do_PATCH = handle_request
    do_DELETE = handle_request
    do_PUT = handle_request


def make_server(root=DEFAULT_ROOT, port=8001):
    conn = connect(root)
    conn.close()
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.root = Path(root)
    server.token = secrets.token_urlsafe(32)
    server.daemon_threads = True
    return server


def serve(root=DEFAULT_ROOT, port=8001):
    server = make_server(root, port)
    print(f'NAV workspace: http://127.0.0.1:{server.server_port}', flush=True)
    print('Local access only. Press Ctrl+C to stop.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
