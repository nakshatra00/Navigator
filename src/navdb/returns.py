"""Deterministic NAV returns and immutable peer-comparison snapshots."""
from __future__ import annotations

import calendar
import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from datetime import date, timedelta

from .core import now

VERSION = 'compounded-over-one-year-daily-ter-gross-ranked-quartiles-v7'
CARRIED = 'A disclosed rate was carried forward for more than seven days; check for missing source reports.'
REDEFINED = 'The published TER definition changed during this period.'


def parse_day(value):
    try:
        day = date.fromisoformat(value)
        if day.isoformat() != value: raise ValueError()
        return day
    except (ValueError, TypeError):
        raise ValueError('Dates must use YYYY-MM-DD.') from None


def months_before(day, months):
    month = day.year * 12 + day.month - 1 - months
    year, month = divmod(month, 12)
    month += 1
    return date(year,month,min(day.day,calendar.monthrange(year,month)[1]))


def period_anchors(end, periods, custom=None):
    end = parse_day(end)
    fy_year = end.year if end.month >= 4 else end.year - 1
    quarter_month = ((end.month - 1) // 3) * 3 + 1
    previous_quarter = date(end.year, quarter_month, 1) - timedelta(days=1)
    mapping = {'FYTD': date(fy_year,3,31), 'QTD': previous_quarter,
               '1D':end-timedelta(days=1),'1W':end-timedelta(days=7),'2W':end-timedelta(days=14),
               '1M':months_before(end,1),'2M':months_before(end,2),'3M':months_before(end,3),'6M':months_before(end,6),
               '1Y':months_before(end,12),'3Y':months_before(end,36),'5Y':months_before(end,60)}
    if not periods or len(periods)>20: raise ValueError('Choose between 1 and 20 periods.')
    result=[]
    for period in periods:
        if period == 'CUSTOM':
            anchor=parse_day(custom)
        elif period in mapping: anchor=mapping[period]
        else: raise ValueError(f'Unknown period: {period}')
        if anchor >= end: raise ValueError(f'{period} anchor must be before the end date.')
        result.append({'key':period,'anchor_date':anchor.isoformat()})
    return result


def percentile(values, probability):
    values=sorted(values)
    if len(values)<2: return None
    pos=(len(values)-1)*probability; lower=math.floor(pos); upper=math.ceil(pos)
    return values[lower]+(values[upper]-values[lower])*(pos-lower)


def ranked_cutoffs(values):
    """Descending one-based cutoff positions, rounded to nearest with halves up."""
    ordered=sorted(values,reverse=True); count=len(ordered)
    if count<2:
        return {'eligible_funds':count,'q1':None,'median':None,'q3':None,'q4':None,'cutoff_ranks':None}
    # Integer arithmetic avoids floating-point and Python's ties-to-even rounding.
    ranks=[max(1,(count*numerator+2)//4) for numerator in (1,2,3)]
    return {'eligible_funds':count,'q1':ordered[ranks[0]-1],'median':ordered[ranks[1]-1],
            'q3':ordered[ranks[2]-1],'q4':ordered[-1], 'cutoff_ranks':dict(zip(('q1','median','q3','q4'),ranks+[count]))}


def nav_at(conn, series_id, target):
    day=parse_day(target)
    result=conn.execute('''SELECT n.valuation_date,n.raw_value,n.nav_scaled,n.source_id,n.source_row,d.sha256
        FROM nav_observations n JOIN source_documents d ON d.id=n.source_id
        WHERE n.series_id=? AND n.valuation_date BETWEEN ? AND ? ORDER BY n.valuation_date DESC LIMIT 1''',
        (series_id,(day-timedelta(days=7)).isoformat(),target)).fetchone()
    return dict(result) if result else None


def ter_history(conn, fund_id, end):
    """A fund's Direct-plan TER disclosures up to a date, oldest first."""
    return conn.execute('''SELECT e.id,e.observation_date,e.total_ter_scaled,e.total_raw,
        e.definition_version,e.source_id,e.source_row,d.sha256
        FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
        JOIN source_documents d ON d.id=e.source_id
        WHERE p.fund_id=? AND p.plan_type='DIRECT' AND e.scope='plan'
          AND e.total_ter_scaled IS NOT NULL AND e.observation_date<=?
        ORDER BY e.observation_date,e.id''',(fund_id,end)).fetchall()


def average_ter(conn, fund_id, start, end, preloaded=None):
    """Weight observed Direct-plan TER over (start NAV date, end NAV date].

    preloaded is the fund's ter_history up to end or later."""
    first=parse_day(start)+timedelta(days=1); last=parse_day(end)
    days=(last-first).days+1
    history=ter_history(conn,fund_id,end) if preloaded is None else preloaded
    # Only the disclosures in the period count, and the last one on or before its first day.
    published=lambda row:row['observation_date']
    before=bisect_right(history,first.isoformat(),key=published)
    begin=bisect_left(history,history[before-1]['observation_date'],key=published) if before else 0
    grouped={}
    for row in history[begin:bisect_right(history,end,key=published)]: grouped.setdefault(row['observation_date'],[]).append(row)
    dates=sorted(grouped)
    prior=[d for d in dates if d<=first.isoformat()]
    if days<=0 or not prior:
        return None, None, 'No Direct-plan TER disclosure on or before the first covered day.'
    selected=[prior[-1]]+[d for d in dates if first.isoformat()<d<=end]
    segments=[]; weighted=0; max_age=0
    for index,day in enumerate(selected):
        observations=grouped[day]
        if len({r['total_ter_scaled'] for r in observations})>1:
            return None, None, f'Conflicting Direct-plan TER disclosures on {day}.'
        row=observations[0]
        begin=max(first,parse_day(day))
        finish=min(last,parse_day(selected[index+1])-timedelta(days=1)) if index+1<len(selected) else last
        length=(finish-begin).days+1
        if length<=0: continue
        weighted+=row['total_ter_scaled']*length
        max_age=max(max_age,(finish-parse_day(day)).days)
        segment={'start_date':begin.isoformat(),'end_date':finish.isoformat(),'days':length,
                 'disclosure_date':day,'rate_scaled':row['total_ter_scaled'],
                 'source_id':row['source_id'],'source_row':row['source_row'],
                 'sha256':row['sha256'],'definition_version':row['definition_version']}
        # Keep provenance at every disclosure: saved snapshots remain independently auditable.
        segments.append(segment)
    versions=sorted({s['definition_version'] for s in segments})
    warnings=[]
    if max_age>7: warnings.append(CARRIED)
    if len(versions)>1: warnings.append(REDEFINED)
    coverage={'start_date':first.isoformat(),'end_date':end,'days':days,'max_carry_days':max_age,
              'last_disclosure_date':selected[-1], 'segments':segments,'definition_versions':versions,'warnings':warnings}
    return weighted/days/100000000, coverage, None


def over_one_year(anchor, end_date):
    """Whether a requested period is longer than a year. All funds in it then compound, whatever their own NAV dates."""
    return parse_day(anchor)<rolling_anchor(parse_day(end_date),'1Y')


def annualise(ratio, elapsed, compound):
    """Percent a year from end NAV / start NAV: compounded over a year, otherwise simple."""
    return ((ratio**(365/elapsed) if compound else 1+(ratio-1)*365/elapsed)-1)*100


def before_ter(ratio, average_ter, elapsed):
    """End NAV / start NAV had no TER been taken. TER leaves the NAV a little every day, so it compounds."""
    return ratio*math.exp(average_ter*elapsed/36500)


def calculate(conn, fund_ids, end_date, anchors, lookup=None):
    parse_day(end_date)
    if not isinstance(fund_ids,list) or not 1<=len(fund_ids)<=200 or len(set(fund_ids))!=len(fund_ids):
        raise ValueError('Select between 1 and 200 distinct funds.')
    if not isinstance(anchors,list) or not 1<=len(anchors)<=20: raise ValueError('Supply between 1 and 20 anchor dates.')
    checked=[]
    for item in anchors:
        if not isinstance(item,dict) or not isinstance(item.get('key'),str) or not item['key'].strip(): raise ValueError('Each anchor needs a label and date.')
        anchor=parse_day(item.get('anchor_date')).isoformat()
        if anchor>=end_date: raise ValueError('Each anchor date must be before the end date.')
        checked.append({'key':item['key'][:80],'anchor_date':anchor})
    compound={a['anchor_date']:over_one_year(a['anchor_date'],end_date) for a in checked}
    output=[]
    for fund_id in fund_ids:
        if isinstance(fund_id,bool) or not isinstance(fund_id,int): raise ValueError('Fund IDs must be integers.')
        fund=conn.execute('SELECT id,name FROM funds WHERE id=?',(fund_id,)).fetchone()
        if not fund: raise ValueError(f'Fund {fund_id} was not found.')
        series=conn.execute("SELECT s.id,s.amfi_code FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE p.fund_id=? AND p.plan_type='DIRECT' AND s.option_type='GROWTH' AND s.representative=1",(fund_id,)).fetchone()
        end_nav=(lookup.nav(series['id'],end_date) if lookup else nav_at(conn,series['id'],end_date)) if series else None
        periods=[]; expenses=None
        for anchor in checked:
            # A one-day change compares the last two published NAVs, including
            # when the requested end date falls on a weekend or holiday.
            end_actual=parse_day(end_nav['valuation_date']) if end_nav else None
            start_target=(end_actual-timedelta(days=1)).isoformat() if anchor['key']=='1D' and end_actual and end_actual>date.min else anchor['anchor_date']
            start_nav=(lookup.nav(series['id'],start_target) if lookup else nav_at(conn,series['id'],start_target)) if series else None
            result={**anchor,'start_nav':start_nav,'end_nav':end_nav,'annualised_return_pct':None,'unavailable_reason':None,
                    'period_return_pct':None,'average_ter_pct':None,'estimated_gross_return_pct':None,
                    'estimated_gross_period_return_pct':None,'ter_coverage':None,'ter_unavailable_reason':None}
            if not series: result['unavailable_reason']='No representative Direct Growth series selected.'
            elif not start_nav: result['unavailable_reason']='No previous published NAV within seven days.' if anchor['key']=='1D' else 'No NAV within seven days of anchor.'
            elif not end_nav: result['unavailable_reason']='No NAV within seven days of end date.'
            elif start_nav['nav_scaled']<=0 or end_nav['nav_scaled']<=0: result['unavailable_reason']='A published NAV is zero or invalid.'
            else:
                elapsed=(parse_day(end_nav['valuation_date'])-parse_day(start_nav['valuation_date'])).days
                if elapsed<=0: result['unavailable_reason']='NAV dates do not span a positive period.'
                else:
                    try:
                        ratio=end_nav['nav_scaled']/start_nav['nav_scaled']
                        value=annualise(ratio,elapsed,compound[anchor['anchor_date']])
                        if not math.isfinite(value): raise OverflowError()
                        result['annualised_return_pct']=value
                        result['period_return_pct']=(ratio-1)*100
                        if lookup: avg,coverage,reason=lookup.ter(fund_id,start_nav['valuation_date'],end_nav['valuation_date'])
                        else:
                            if expenses is None: expenses=ter_history(conn,fund_id,end_nav['valuation_date'])
                            avg,coverage,reason=average_ter(conn,fund_id,start_nav['valuation_date'],end_nav['valuation_date'],preloaded=expenses)
                        gross=before_ter(ratio,avg,elapsed) if avg is not None else None
                        result.update(average_ter_pct=avg,ter_coverage=coverage,ter_unavailable_reason=reason,
                                      estimated_gross_return_pct=annualise(gross,elapsed,compound[anchor['anchor_date']]) if avg is not None else None,
                                      estimated_gross_period_return_pct=(gross-1)*100 if avg is not None else None)
                    except (OverflowError,ValueError): result['unavailable_reason']='Annualised value is outside the supported range.'
            periods.append(result)
        output.append({'fund_id':fund_id,'fund_name':fund['name'],'series_id':series['id'] if series else None,
                       'amfi_code':series['amfi_code'] if series else None,'periods':periods})
    return {'end_date':end_date,'anchors':checked,'funds':output,'calculation_version':VERSION}


def compare(conn, peer_id, end_date, anchors, membership_as_of=None, lookup=None, sign=True):
    # Annualised even over 1Y: funds' own NAV dates can differ, and an extra day of return must not win a rank.
    net_field,gross_field='annualised_return_pct','estimated_gross_return_pct'
    peer=conn.execute('SELECT id,name FROM peer_sets WHERE id=?',(peer_id,)).fetchone()
    if not peer: raise ValueError('Peer set not found.')
    member_date=parse_day(membership_as_of).isoformat() if membership_as_of is not None else end_date
    members=conn.execute('''SELECT fund_id,valid_from,valid_to FROM peer_set_memberships
        WHERE peer_set_id=? AND valid_from<=? AND (valid_to IS NULL OR valid_to>?) ORDER BY fund_id''',(peer_id,member_date,member_date)).fetchall()
    if not members: raise ValueError('No peer-set members are active on the selected membership date. Choose a different membership date or use a fixed peer set.')
    result=calculate(conn,[m['fund_id'] for m in members],end_date,anchors,lookup=lookup)
    result['peer_set']={'id':peer['id'],'name':peer['name']}
    if membership_as_of is not None: result['membership_as_of']=member_date
    result['memberships']=[dict(m) for m in members]
    result['thresholds']=[]
    result['gross_thresholds']=[]
    for index,anchor in enumerate(result['anchors']):
        values=[f['periods'][index][net_field] for f in result['funds'] if f['periods'][index][net_field] is not None]
        net_threshold=ranked_cutoffs(values)
        result['thresholds'].append({**anchor,**net_threshold})
        q1,q2,q3=(net_threshold[k] for k in ('q1','median','q3'))
        gross=[f['periods'][index][gross_field] for f in result['funds'] if f['periods'][index][gross_field] is not None]
        gross_threshold=ranked_cutoffs(gross)
        result['gross_thresholds'].append({**anchor,**gross_threshold})
        g1,g2,g3=(gross_threshold[k] for k in ('q1','median','q3'))
        for fund in result['funds']:
            record=fund['periods'][index]; value=record[net_field]
            record['rank']=1+sum(other>value for other in values) if value is not None else None
            record['gap_to_q1_pp']=value-q1 if value is not None and q1 is not None else None
            record['gap_to_median_pp']=value-q2 if value is not None and q2 is not None else None
            record['gap_to_q3_pp']=value-q3 if value is not None and q3 is not None else None
            record['gap_to_q4_pp']=value-net_threshold['q4'] if value is not None and net_threshold['q4'] is not None else None
            value=record[gross_field]
            record['gross_rank']=1+sum(other>value for other in gross) if value is not None else None
            record['gross_gap_to_q1_pp']=value-g1 if value is not None and g1 is not None else None
            record['gross_gap_to_median_pp']=value-g2 if value is not None and g2 is not None else None
            record['gross_gap_to_q3_pp']=value-g3 if value is not None and g3 is not None else None
            record['gross_gap_to_q4_pp']=value-gross_threshold['q4'] if value is not None and gross_threshold['q4'] is not None else None
    if sign: result['signature']=hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    return result


class RunningTer:
    """average_ter for many periods of one fund. Running totals replace adding up every disclosure again for each day.

    The average, warnings and reasons are the same. The coverage leaves out the disclosures behind them."""
    def __init__(self,history):
        grouped={}
        for row in history: grouped.setdefault(row['observation_date'],[]).append(row)
        reports=list(grouped.values())
        self.days=[parse_day(day).toordinal() for day in grouped]
        self.rates=[rows[0]['total_ter_scaled'] for rows in reports]
        self.conflicts=[len({row['total_ter_scaled'] for row in rows})>1 for rows in reports]
        versions=[rows[0]['definition_version'] for rows in reports]
        # Totals before each disclosure: rate x days, days carried beyond a week, conflicts and definition changes.
        self.weighted=[0];self.late=[0];self.conflicting=[0];self.changes=[0]
        for i,rate in enumerate(self.rates):
            length=self.days[i+1]-self.days[i] if i+1<len(self.days) else 0
            self.weighted.append(self.weighted[-1]+rate*length)
            self.late.append(self.late[-1]+max(0,length-8))
            self.conflicting.append(self.conflicting[-1]+self.conflicts[i])
            self.changes.append(self.changes[-1]+(i>0 and versions[i]!=versions[i-1]))

    def before(self,day):
        """Rate x days, and days carried beyond a week, up to the day before."""
        i=bisect_right(self.days,day-1)-1
        if i<0: return 0,0
        length=day-self.days[i]
        return self.weighted[i]+self.rates[i]*length,self.late[i]+max(0,length-8)

    def average(self,start,end):
        first=parse_day(start).toordinal()+1;last=parse_day(end).toordinal()
        i=bisect_right(self.days,first)-1;j=bisect_right(self.days,last)-1
        if last<first or i<0: return None,None,'No Direct-plan TER disclosure on or before the first covered day.'
        if self.conflicting[j+1]>self.conflicting[i]:
            day=date.fromordinal(self.days[self.conflicts.index(True,i)]).isoformat()
            return None,None,f'Conflicting Direct-plan TER disclosures on {day}.'
        (weighted_before,late_before),(weighted,late)=self.before(first),self.before(last+1)
        warnings=[]
        if late>late_before: warnings.append(CARRIED)
        if self.changes[j+1]>self.changes[i+1]: warnings.append(REDEFINED)
        return (weighted-weighted_before)/(last-first+1)/100000000,{'warnings':warnings},None


class HistoryLookup:
    """Load each fund's relevant NAV and TER reports once per batch of days."""
    def __init__(self,conn,peer_id,first_anchor,last_day):
        self.navs={};self.expenses={};self.ter_cache={}
        members=conn.execute('''SELECT DISTINCT f.id,s.id series_id FROM peer_set_memberships m
            JOIN funds f ON f.id=m.fund_id LEFT JOIN plans p ON p.fund_id=f.id AND p.plan_type='DIRECT'
            LEFT JOIN nav_series s ON s.plan_id=p.id AND s.option_type='GROWTH' AND s.representative=1
            WHERE m.peer_set_id=?''',(peer_id,)).fetchall()
        for row in members:
            fund,series=row['id'],row['series_id']
            if series:
                navrows=[dict(r) for r in conn.execute('''SELECT n.valuation_date,n.raw_value,n.nav_scaled,n.source_id,n.source_row,d.sha256
                    FROM nav_observations n JOIN source_documents d ON d.id=n.source_id
                    WHERE n.series_id=? AND n.valuation_date BETWEEN ? AND ? ORDER BY n.valuation_date''',
                    (series,(first_anchor-timedelta(days=7)).isoformat(),last_day))]
                self.navs[series]=([r['valuation_date'] for r in navrows],navrows)
            self.expenses[fund]=RunningTer(ter_history(conn,fund,last_day))

    def nav(self,series,target):
        dates,rows=self.navs.get(series,([],[]));i=bisect_right(dates,target)-1
        return rows[i] if i>=0 and (parse_day(target)-parse_day(dates[i])).days<=7 else None

    def ter(self,fund,start,end):
        key=(fund,start,end)
        if key not in self.ter_cache:
            self.ter_cache[key]=self.expenses[fund].average(start,end)
        return self.ter_cache[key]


def rolling_anchor(day,period,custom_days=None):
    if period=='CUSTOM':
        if isinstance(custom_days,bool) or not isinstance(custom_days,int) or not 1<=custom_days<=36500:
            raise ValueError('Custom rolling period must be between 1 and 36,500 days.')
        try: return day-timedelta(days=custom_days)
        except OverflowError: raise ValueError('Rolling period is outside the supported date range.') from None
    if period not in ('1D','1W','2W','1M','2M','3M','6M','1Y','3Y','5Y'): raise ValueError('Choose a valid rolling period.')
    try: return parse_day(period_anchors(day.isoformat(),[period])[0]['anchor_date'])
    except (OverflowError,ValueError) as exc: raise ValueError('Rolling period is outside the supported date range.') from exc


def peer_timeseries(conn, peer_id, anchor_date, start_date, end_date, membership_as_of=None, rolling_period=None, rolling_days=None):
    """Calculate daily comparisons against a fixed or rolling anchor."""
    anchor=parse_day(anchor_date) if rolling_period is None else None; start=parse_day(start_date); end=parse_day(end_date)
    if anchor is not None and start<=anchor: raise ValueError('The first history date must be after the anchor date.')
    if end<start: raise ValueError('The history end date must be on or after the start date.')
    if (end-start).days>=366: raise ValueError('Choose a history range of at most 366 calendar days.')
    peer=conn.execute('SELECT id,name FROM peer_sets WHERE id=?',(peer_id,)).fetchone()
    if not peer: raise ValueError('Peer set not found.')
    member_date=parse_day(membership_as_of).isoformat() if membership_as_of is not None else None
    if member_date and not conn.execute('''SELECT 1 FROM peer_set_memberships WHERE peer_set_id=? AND valid_from<=?
        AND (valid_to IS NULL OR valid_to>?) LIMIT 1''',(peer_id,member_date,member_date)).fetchone():
        raise ValueError('No peer-set members are active on the selected membership date.')
    first_anchor=rolling_anchor(start,rolling_period,rolling_days) if rolling_period is not None else anchor
    if rolling_period=='1D': first_anchor=date.fromordinal(max(1,first_anchor.toordinal()-7))
    lookup=HistoryLookup(conn,peer_id,first_anchor,end_date)
    fields=('annualised_return_pct','period_return_pct','average_ter_pct','estimated_gross_return_pct',
            'estimated_gross_period_return_pct','rank','gross_rank','gap_to_q1_pp','gap_to_median_pp',
            'gap_to_q3_pp','gap_to_q4_pp','gross_gap_to_q1_pp','gross_gap_to_median_pp',
            'gross_gap_to_q3_pp','gross_gap_to_q4_pp')
    days=[]; funds={}
    for offset in range((end-start).days+1):
        day=(start+timedelta(days=offset)).isoformat()
        requested_anchor=rolling_anchor(start+timedelta(days=offset),rolling_period,rolling_days).isoformat() if rolling_period is not None else anchor_date
        applicable_date=member_date or day
        has_members=conn.execute('''SELECT 1 FROM peer_set_memberships WHERE peer_set_id=? AND valid_from<=?
            AND (valid_to IS NULL OR valid_to>?) LIMIT 1''',(peer_id,applicable_date,applicable_date)).fetchone()
        if not has_members:
            days.append({'date':day,'requested_start_date':requested_anchor,'funds':[],'net_eligible_funds':0,'gross_eligible_funds':0,'net_thresholds':None,'gross_thresholds':None})
            continue
        result=compare(conn,peer_id,day,[{'key':'1D' if rolling_period=='1D' else 'ROLLING' if rolling_period else 'ANCHOR','anchor_date':requested_anchor}],membership_as_of=member_date,lookup=lookup,sign=False)
        records=[]
        for fund in result['funds']:
            funds[fund['fund_id']]={'id':fund['fund_id'],'name':fund['fund_name'],'amfi_code':fund['amfi_code']}
            p=fund['periods'][0]
            records.append({'fund_id':fund['fund_id'],'requested_start_date':requested_anchor,**{field:p[field] for field in fields},
                'start_nav_date':p['start_nav']['valuation_date'] if p['start_nav'] else None,
                'end_nav_date':p['end_nav']['valuation_date'] if p['end_nav'] else None,
                'start_nav_value':p['start_nav']['raw_value'] if p['start_nav'] else None,
                'end_nav_value':p['end_nav']['raw_value'] if p['end_nav'] else None,
                'unavailable_reason':p['unavailable_reason'],'ter_unavailable_reason':p['ter_unavailable_reason'],
                'ter_warnings':p['ter_coverage']['warnings'] if p['ter_coverage'] else []})
        days.append({'date':day,'requested_start_date':requested_anchor,'funds':records,'net_eligible_funds':result['thresholds'][0]['eligible_funds'],
                     'gross_eligible_funds':result['gross_thresholds'][0]['eligible_funds'],
                     'net_thresholds':result['thresholds'][0],'gross_thresholds':result['gross_thresholds'][0]})
    return {'peer_set':dict(peer),'anchor_date':anchor_date,'start_date':start_date,'end_date':end_date,
            'funds':list(funds.values()),'days':days,'calculation_version':VERSION,'membership_as_of':member_date,
            'rolling_period':rolling_period,'rolling_days':rolling_days if rolling_period=='CUSTOM' else None}


def rolling_grid(conn, peer_id, start_date, end_date, periods, rolling_days=None, membership_as_of=None):
    """peer_timeseries for several rolling periods at once, with NAVs and TER read a single time.

    Only days on which a member published a NAV are given, as lists in the order of `dates` and `funds`."""
    start=parse_day(start_date);end=parse_day(end_date)
    if end<start: raise ValueError('The last date must be on or after the first date.')
    if (end-start).days>=3660: raise ValueError('Choose at most ten years at a time.')
    if not periods or len(periods)>12 or len(set(periods))!=len(periods) or '1D' in periods: raise ValueError('Choose between 1 and 12 different rolling periods, 1W or longer.')
    peer=conn.execute('SELECT id,name FROM peer_sets WHERE id=?',(peer_id,)).fetchone()
    if not peer: raise ValueError('Peer set not found.')
    member_date=parse_day(membership_as_of).isoformat() if membership_as_of is not None else None
    members=[dict(r) for r in conn.execute("""SELECT m.fund_id,m.valid_from,m.valid_to,f.name,s.id series_id,s.amfi_code FROM peer_set_memberships m
        JOIN funds f ON f.id=m.fund_id LEFT JOIN plans p ON p.fund_id=f.id AND p.plan_type='DIRECT'
        LEFT JOIN nav_series s ON s.plan_id=p.id AND s.option_type='GROWTH' AND s.representative=1
        WHERE m.peer_set_id=? ORDER BY m.fund_id""",(peer_id,))]
    active=lambda m,day: m['valid_from']<=day and (m['valid_to'] is None or m['valid_to']>day)
    if member_date:
        members=[m for m in members if active(m,member_date)]
        if not members: raise ValueError('No peer-set members are active on the selected membership date.')
    else: members=[m for m in members if m['valid_from']<=end_date and (m['valid_to'] is None or m['valid_to']>start_date)]
    funds={m['fund_id']:m for m in members};spans={}
    for m in members: spans.setdefault(m['fund_id'],[]).append(m)
    first=min(rolling_anchor(start,p,rolling_days) for p in periods)
    lookup=HistoryLookup(conn,peer_id,first,end_date)
    published={f:lookup.navs.get(m['series_id'],([],[]))[0] for f,m in funds.items()}
    dates=sorted({d for days in published.values() for d in days[bisect_left(days,start_date):]})
    belongs={f:[bool(member_date) or any(active(m,d) for m in spans[f]) for d in dates] for f in funds}
    result={}
    for period in periods:
        starts=[rolling_anchor(parse_day(d),period,rolling_days).isoformat() for d in dates]
        rows={name:{f:[None]*len(dates) for f in funds} for name in ('net','gross','ter','elapsed','rank','gross_rank')}
        cutoffs={'net':[],'gross':[]}
        for i,(day,anchor) in enumerate(zip(dates,starts)):
            compound=over_one_year(anchor,day);values={'net':{},'gross':{}}
            for f,m in funds.items():
                if not belongs[f][i] or m['series_id'] is None: continue
                begin,finish=lookup.nav(m['series_id'],anchor),lookup.nav(m['series_id'],day)
                if not begin or not finish or begin['nav_scaled']<=0 or finish['nav_scaled']<=0: continue
                elapsed=(parse_day(finish['valuation_date'])-parse_day(begin['valuation_date'])).days
                if elapsed<=0: continue
                # The same steps as calculate, which gives the working behind one day.
                try:
                    ratio=finish['nav_scaled']/begin['nav_scaled'];net=annualise(ratio,elapsed,compound)
                    if not math.isfinite(net): continue
                    ter=lookup.ter(f,begin['valuation_date'],finish['valuation_date'])[0]
                    gross=None if ter is None else annualise(before_ter(ratio,ter,elapsed),elapsed,compound)
                except (OverflowError,ValueError): continue
                values['net'][f]=net;rows['elapsed'][f][i]=elapsed
                if gross is not None: values['gross'][f]=gross;rows['ter'][f][i]=round(ter,6)
            for basis,rank in (('net','rank'),('gross','gross_rank')):
                found=list(values[basis].values());cut=ranked_cutoffs(found)
                cutoffs[basis].append([cut[k] if cut[k] is None else round(cut[k],6) for k in ('q1','median','q3','q4')])
                for f,value in values[basis].items():
                    rows[basis][f][i]=round(value,6);rows[rank][f][i]=1+sum(other>value for other in found)
        result[period]={'starts':starts,**{name:[row[f] for f in funds] for name,row in rows.items()},'net_cutoffs':cutoffs['net'],'gross_cutoffs':cutoffs['gross']}
    own={f:set(days) for f,days in published.items()}
    return {'peer_set':dict(peer),'start_date':start_date,'end_date':end_date,'membership_as_of':member_date,'calculation_version':VERSION,'dates':dates,
            'rolling_days':rolling_days if 'CUSTOM' in periods else None,
            'funds':[{'id':f,'name':m['name'],'amfi_code':m['amfi_code']} for f,m in funds.items()],
            # Days on which a fund was not in the peer set, and days on which it published no NAV of its own.
            'absent':[[i for i,here in enumerate(belongs[f]) if not here] for f in funds],
            'no_nav':[[i for i,d in enumerate(dates) if d not in own[f]] for f in funds],'periods':result}


def save_snapshot(conn, peer_id, end_date, anchors, expected_signature=None, membership_as_of=None):
    result=compare(conn,peer_id,end_date,anchors,membership_as_of=membership_as_of)
    if expected_signature is not None and result['signature'] != expected_signature:
        raise ValueError('The NAV, TER data or peer membership changed. Recalculate before saving.')
    data=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    snapshot_id=conn.execute('INSERT INTO comparison_snapshots(peer_set_id,created_at,end_date,calculation_version,request_json,result_json) VALUES(?,?,?,?,?,?)',
        (peer_id,now(),end_date,VERSION,json.dumps({'end_date':end_date,'anchors':anchors,'membership_as_of':membership_as_of}),data)).lastrowid
    for fund in result['funds']:
        grouped={}
        for period in fund['periods']: grouped.setdefault(period['anchor_date'],[]).append(period)
        for anchor,periods in grouped.items():
            conn.execute('INSERT INTO comparison_results VALUES(?,?,?,?,?)',(snapshot_id,fund['fund_id'],fund['series_id'],anchor,json.dumps(periods,ensure_ascii=False)))
    return {'id':snapshot_id,'result':result}
