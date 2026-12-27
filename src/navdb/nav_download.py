"""NAVs of chosen funds for the Download NAV page: between two dates, or for every day."""
from __future__ import annotations

from .returns import calculate, parse_day

SERIES = '''SELECT f.id fund_id,f.name fund_name,a.name amc,s.id series_id,s.amfi_code FROM funds f JOIN amcs a ON a.id=f.amc_id
    LEFT JOIN plans p ON p.fund_id=f.id AND p.plan_type='DIRECT'
    LEFT JOIN nav_series s ON s.plan_id=p.id AND s.representative=1 AND s.option_type='GROWTH' WHERE f.id=?'''
ISIN = "SELECT DISTINCT value FROM identifiers WHERE series_id=? AND kind='ISIN' AND role='growth_or_payout' AND value NOT IN ('','-')"


def chosen(conn, fund_ids):
    """The funds in the order asked for. An ISIN is given only when AMFI has published a single one."""
    try: ids = [int(item) for item in fund_ids.split(',')]
    except ValueError: raise ValueError('Fund IDs must be integers.') from None
    if not 1 <= len(ids) <= 200 or len(set(ids)) != len(ids): raise ValueError('Select between 1 and 200 distinct funds.')
    result = []
    for fund_id in ids:
        found = conn.execute(SERIES, (fund_id,)).fetchall()
        if not found: raise ValueError(f'Fund {fund_id} was not found.')
        fund = dict(next((row for row in found if row['series_id'] is not None), found[0]))
        isins = conn.execute(ISIN, (fund['series_id'],)).fetchall()
        result.append(fund | {'isin': isins[0][0] if len(isins) == 1 else None})
    return result


def point_to_point(conn, fund_ids, start, end):
    funds = chosen(conn, fund_ids)
    if parse_day(start) >= parse_day(end): raise ValueError('The start date must be before the end date.')
    returns = calculate(conn, [fund['fund_id'] for fund in funds], end, [{'key': 'POINT', 'anchor_date': start}])
    for fund, item in zip(funds, returns['funds']):
        period = item['periods'][0]
        for side in ('start', 'end'):
            nav = period[f'{side}_nav'] or {}
            fund.update({f'{side}_nav_date': nav.get('valuation_date'), f'{side}_nav': nav.get('raw_value')})
        fund.update({key: period[key] for key in ('period_return_pct', 'annualised_return_pct', 'unavailable_reason')})
    return {'start': start, 'end': end, 'funds': funds}


def nav_history(conn, fund_ids, start, end):
    funds = chosen(conn, fund_ids)
    if parse_day(start) > parse_day(end): raise ValueError('The first date must be on or before the last date.')
    days = {}
    for index, fund in enumerate(funds):
        for day, nav in conn.execute('SELECT valuation_date,raw_value FROM nav_observations WHERE series_id=? AND valuation_date BETWEEN ? AND ?',
                                     (fund['series_id'], start, end)):
            days.setdefault(day, [None] * len(funds))[index] = nav
    return {'start': start, 'end': end, 'funds': funds, 'days': [[day, *days[day]] for day in sorted(days)]}
