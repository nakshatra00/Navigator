import json
import math
import unittest

from fastapi.testclient import TestClient
from navdb.api import create_app
from navdb.returns import VERSION, RunningTer, average_ter, calculate, compare, over_one_year, period_anchors, peer_timeseries, ranked_cutoffs, rolling_anchor, rolling_grid, save_snapshot, ter_history
from datetime import date
import test_web


class ReturnsTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_web.WebTests('test_peer_crud_and_reversible_archive')
        self.fixture.setUp();self.conn=self.fixture.conn
        self.peer=self.fixture.peer()
        self.fixture.change('POST','/api/memberships',{'peer_set_id':self.peer,'fund_ids':[1,2],'valid_from':'2026-10-16'})
        for series,nav in [(1,8),(2,9)]:
            self.conn.execute('INSERT INTO nav_observations VALUES(?,?,?,?,1,1)',(series,'2026-03-31',nav*100000000,str(nav)))
        self.conn.commit()

    def tearDown(self): self.fixture.tearDown()

    def test_daily_history_matches_comparison_and_membership_dates(self):
        self.add_ter(1,'2026-03-31',100000000)
        self.conn.execute("UPDATE peer_set_memberships SET valid_to='2026-11-15' WHERE peer_set_id=? AND fund_id=2",(self.peer,))
        history=peer_timeseries(self.conn,self.peer,'2026-03-31','2026-11-13','2026-11-15')
        self.assertEqual(len(history['days']),3)
        expected=compare(self.conn,self.peer,'2026-11-13',[{'key':'ANCHOR','anchor_date':'2026-03-31'}])
        first=history['days'][0]['funds'][0]
        self.assertEqual(history['days'][0]['net_thresholds'],expected['thresholds'][0])
        self.assertEqual(history['days'][0]['gross_thresholds'],expected['gross_thresholds'][0])
        self.assertEqual(first['annualised_return_pct'],expected['funds'][0]['periods'][0]['annualised_return_pct'])
        self.assertEqual(first['gross_gap_to_q1_pp'],expected['funds'][0]['periods'][0]['gross_gap_to_q1_pp'])
        self.assertEqual(history['days'][1]['funds'][0]['end_nav_date'],'2026-11-13')
        self.assertEqual(history['days'][2]['net_eligible_funds'],1)
        self.assertIsNone(history['days'][2]['funds'][0]['gap_to_q1_pp'])
        self.assertEqual(len(history['days'][2]['funds']),1)
        self.assertIsNone(history['days'][2]['net_thresholds']['q1'])
        with self.assertRaisesRegex(ValueError,'after the anchor'): peer_timeseries(self.conn,self.peer,'2026-11-13','2026-11-13','2026-11-15')
        with self.assertRaisesRegex(ValueError,'366'): peer_timeseries(self.conn,self.peer,'2020-01-01','2021-01-01','2022-01-02')

    def test_daily_history_api_and_missing_members(self):
        self.conn.commit()
        with TestClient(create_app(self.fixture.root,9000),base_url='http://127.0.0.1:9000') as client:
            response=client.get(f'/api/peers/{self.peer}/returns-history',params={'anchor_date':'2026-03-31','start_date':'2026-10-15','end_date':'2026-10-17'})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['days'][0]['funds'],[])
            self.assertEqual(len(response.json()['days'][1]['funds']),2)
            response=client.get(f'/api/peers/{self.peer}/returns-history',params={'anchor_date':'2026-10-17','start_date':'2026-10-15','end_date':'2026-10-17'})
            self.assertEqual(response.status_code,400)

    def test_nav_downloads_give_codes_dates_and_blanks(self):
        self.conn.commit()
        with TestClient(create_app(self.fixture.root,9000),base_url='http://127.0.0.1:9000') as client:
            point=client.get('/api/nav/point-to-point',params={'fund_ids':'2,1','start':'2026-04-02','end':'2026-11-15'}).json()
            self.assertEqual([f['fund_id'] for f in point['funds']],[2,1])
            first=point['funds'][1];expected=calculate(self.conn,[1],'2026-11-15',[{'key':'X','anchor_date':'2026-04-02'}])['funds'][0]
            self.assertEqual((first['start_nav_date'],first['start_nav'],first['amfi_code']),('2026-03-31','8',expected['amfi_code']))
            self.assertEqual(first['period_return_pct'],expected['periods'][0]['period_return_pct'])
            early=client.get('/api/nav/point-to-point',params={'fund_ids':'1','start':'2020-01-01','end':'2026-11-15'}).json()['funds'][0]
            self.assertIsNone(early['start_nav']);self.assertIsNone(early['period_return_pct']);self.assertTrue(early['unavailable_reason'])
            history=client.get('/api/nav/history',params={'fund_ids':'1,2','start':'2026-03-31','end':'2026-03-31'}).json()
            self.assertEqual(history['days'],[['2026-03-31','8','9']])
            for bad in ({'fund_ids':'1,1'},{'fund_ids':'x'},{'fund_ids':'999'},{'fund_ids':'1','start':'2026-12-01'}):
                for path in ('point-to-point','history'): self.assertEqual(client.get('/api/nav/'+path,params={'start':'2026-10-16','end':'2026-11-15'}|bad).status_code,400,bad)

    def test_history_can_apply_later_members_retroactively(self):
        self.add_ter(1,'2026-03-31',100000000)
        self.conn.commit()
        retrospective=peer_timeseries(self.conn,self.peer,'2026-03-31','2026-10-15','2026-10-17','2026-11-15')
        self.assertEqual(retrospective['membership_as_of'],'2026-11-15')
        self.assertEqual(len(retrospective['days'][0]['funds']),2)
        expected=compare(self.conn,self.peer,'2026-10-15',[{'key':'ANCHOR','anchor_date':'2026-03-31'}],membership_as_of='2026-11-15')
        self.assertEqual(retrospective['days'][0]['funds'][0]['annualised_return_pct'],expected['funds'][0]['periods'][0]['annualised_return_pct'])
        with self.assertRaisesRegex(ValueError,'membership date'):
            peer_timeseries(self.conn,self.peer,'2026-03-31','2026-10-15','2026-10-17','2026-10-15')
        with TestClient(create_app(self.fixture.root,9000),base_url='http://127.0.0.1:9000') as client:
            response=client.get(f'/api/peers/{self.peer}/returns-history',params={'anchor_date':'2026-03-31','start_date':'2026-10-15','end_date':'2026-10-15','membership_as_of':'2026-11-15'})
            self.assertEqual(response.status_code,200)
            self.assertEqual(len(response.json()['days'][0]['funds']),2)

    def test_rolling_anchor_calendar_boundaries(self):
        self.assertEqual(rolling_anchor(date(2024,3,31),'1M'),date(2024,2,29))
        self.assertEqual(rolling_anchor(date(2024,2,29),'1Y'),date(2023,2,28))
        self.assertEqual(rolling_anchor(date(2026,11,13),'CUSTOM',28),date(2026,10,16))
        with self.assertRaises(ValueError):rolling_anchor(date(2026,11,13),'CUSTOM',0)
        with self.assertRaises(ValueError):rolling_anchor(date(2026,11,13),'FYTD')

    def test_short_period_anchors_and_month_end(self):
        periods=['1D','1W','2W','1M','2M','3M','6M']
        result=period_anchors('2024-03-31',periods)
        self.assertEqual([a['anchor_date'] for a in result],['2024-03-30','2024-03-24','2024-03-17','2024-02-29','2024-01-31','2023-12-31','2023-09-30'])
        self.assertEqual(rolling_anchor(date(2024,3,31),'2W'),date(2024,3,17))
        self.assertEqual(rolling_anchor(date(2024,3,31),'2M'),date(2024,1,31))

    def test_one_day_uses_previous_published_nav_even_on_weekend(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2026-11-12',1090000000,'10.9',1,1)")
        self.conn.commit()
        anchor=period_anchors('2026-11-15',['1D'])
        p=calculate(self.conn,[1],'2026-11-15',anchor)['funds'][0]['periods'][0]
        self.assertEqual((p['start_nav']['valuation_date'],p['end_nav']['valuation_date']),('2026-11-12','2026-11-13'))
        self.assertAlmostEqual(p['period_return_pct'],(11/10.9-1)*100)
        self.assertAlmostEqual(p['annualised_return_pct'],(11/10.9-1)*365*100)
        rolling=peer_timeseries(self.conn,self.peer,None,'2026-11-15','2026-11-15','2026-11-15','1D')
        self.assertEqual(rolling['days'][0]['funds'][0]['start_nav_date'],'2026-11-12')
        self.assertAlmostEqual(rolling['days'][0]['funds'][0]['annualised_return_pct'],p['annualised_return_pct'])
        self.assertIsNone(rolling['days'][0]['funds'][1]['annualised_return_pct'])

    def test_one_day_fails_safely_when_previous_nav_is_zero(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2026-11-12',0,'0',1,1)")
        p=calculate(self.conn,[1],'2026-11-15',period_anchors('2026-11-15',['1D']))['funds'][0]['periods'][0]
        self.assertIsNone(p['annualised_return_pct'])
        self.assertIn('zero',p['unavailable_reason'])

    def test_one_day_annualises_across_three_calendar_days(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2026-11-27',1000000000,'10',1,1)")
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2026-11-30',1010000000,'10.1',1,1)")
        self.add_ter(1,'2026-11-27',50000000)
        self.conn.commit()
        anchor=period_anchors('2026-11-30',['1D'])
        p=calculate(self.conn,[1],'2026-11-30',anchor)['funds'][0]['periods'][0]
        self.assertEqual((p['start_nav']['valuation_date'],p['end_nav']['valuation_date']),('2026-11-27','2026-11-30'))
        self.assertAlmostEqual(p['period_return_pct'],1)
        self.assertAlmostEqual(p['annualised_return_pct'],365/3)
        self.assertAlmostEqual(p['estimated_gross_return_pct'],(1.01*math.exp(.005*3/365)-1)*365/3*100)
        rolling=peer_timeseries(self.conn,self.peer,None,'2026-11-30','2026-11-30','2026-11-30','1D')
        self.assertAlmostEqual(rolling['days'][0]['funds'][0]['annualised_return_pct'],365/3)

    def test_one_year_rolling_ranks_on_365_days_not_actual_period(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2025-11-14',1000000000,'10',1,1)")
        self.conn.execute("INSERT INTO nav_observations VALUES(2,'2025-11-13',1000000000,'10',1,1)")
        self.conn.execute("UPDATE nav_observations SET nav_scaled=1100100000,raw_value='11.001' WHERE series_id=2 AND valuation_date='2026-11-13'")
        self.add_ter(1,'2025-11-14',0);self.add_ter(2,'2025-11-13',0)
        self.conn.commit()
        data=peer_timeseries(self.conn,self.peer,None,'2026-11-16','2026-11-16','2026-11-16','1Y')
        day=data['days'][0];first,second=day['funds']
        self.assertAlmostEqual(first['period_return_pct'],10)
        self.assertGreater(first['annualised_return_pct'],second['annualised_return_pct'])
        self.assertGreater(second['period_return_pct'],first['period_return_pct'])
        self.assertEqual((first['rank'],second['rank']),(1,2))
        self.assertEqual((first['gross_rank'],second['gross_rank']),(1,2))
        self.assertAlmostEqual(day['net_thresholds']['q1'],first['annualised_return_pct'])
        self.assertAlmostEqual(second['gap_to_q1_pp'],second['annualised_return_pct']-first['annualised_return_pct'])
        self.assertAlmostEqual(second['gross_gap_to_q1_pp'],second['estimated_gross_return_pct']-first['estimated_gross_return_pct'])
        annual=compare(self.conn,self.peer,'2026-11-16',[{'key':'ANCHOR','anchor_date':'2025-11-16'}],membership_as_of='2026-11-16')
        self.assertEqual([f['periods'][0]['rank'] for f in annual['funds']],[1,2])

    def test_rolling_matches_comparison_with_ter_and_weekend(self):
        self.add_ter(1,'2026-10-16',100000000);self.add_ter(2,'2026-10-16',0)
        self.conn.commit()
        data=peer_timeseries(self.conn,self.peer,None,'2026-11-13','2026-11-15','2026-11-15','CUSTOM',28)
        day=data['days'][0]
        direct=compare(self.conn,self.peer,'2026-11-13',[{'key':'ROLLING','anchor_date':'2026-10-16'}],membership_as_of='2026-11-15')
        self.assertEqual(day['requested_start_date'],'2026-10-16')
        self.assertEqual(day['net_thresholds'],direct['thresholds'][0])
        self.assertEqual(day['gross_thresholds'],direct['gross_thresholds'][0])
        self.assertEqual(day['funds'][0]['annualised_return_pct'],direct['funds'][0]['periods'][0]['annualised_return_pct'])
        self.assertEqual(day['funds'][0]['start_nav_value'],direct['funds'][0]['periods'][0]['start_nav']['raw_value'])
        self.assertEqual(day['funds'][0]['end_nav_value'],direct['funds'][0]['periods'][0]['end_nav']['raw_value'])
        self.assertEqual(day['funds'][0]['estimated_gross_return_pct'],direct['funds'][0]['periods'][0]['estimated_gross_return_pct'])
        self.assertEqual(day['funds'][1]['average_ter_pct'],0)
        self.assertEqual(data['days'][2]['funds'][0]['end_nav_date'],'2026-11-13')
        for sample in data['days']:
            expected=compare(self.conn,self.peer,sample['date'],[{'key':'ROLLING','anchor_date':sample['requested_start_date']}],membership_as_of='2026-11-15')
            for displayed,reference in zip(sample['funds'],expected['funds']):
                record=reference['periods'][0]
                for key in ('annualised_return_pct','period_return_pct','estimated_gross_return_pct','rank','gap_to_q1_pp'):
                    self.assertEqual(displayed[key],record[key],(sample['date'],key))
        with TestClient(create_app(self.fixture.root,9000),base_url='http://127.0.0.1:9000') as client:
            r=client.get(f'/api/peers/{self.peer}/rolling-returns',params={'period':'CUSTOM','days':28,'start_date':'2026-11-13','end_date':'2026-11-13','membership_as_of':'2026-11-15'})
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()['days'][0]['funds'][0]['rank'],day['funds'][0]['rank'])
            self.assertEqual(client.get(f'/api/peers/{self.peer}/rolling-returns',params={'period':'CUSTOM','days':0,'start_date':'2026-11-13','end_date':'2026-11-13'}).status_code,400)

    def test_rolling_grid_matches_the_daily_route(self):
        self.add_ter(1,'2026-10-16',100000000);self.add_ter(2,'2026-10-16',0)
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2026-11-12',1000000000,'10',1,1)")
        self.conn.execute("UPDATE peer_set_memberships SET valid_to='2026-11-13' WHERE peer_set_id=? AND fund_id=2",(self.peer,))
        self.conn.commit()
        for members in (None,'2026-11-01'):
            grid=rolling_grid(self.conn,self.peer,'2026-11-10','2026-11-15',['1M','CUSTOM'],28,members)
            self.assertEqual(grid['dates'],['2026-11-12','2026-11-13'])      # no weekend, and no day without a NAV
            for period in ('1M','CUSTOM'):
                part=grid['periods'][period]
                daily={d['date']:d for d in peer_timeseries(self.conn,self.peer,None,'2026-11-10','2026-11-15',members,period,28)['days']}
                for i,day in enumerate(grid['dates']):
                    expected={f['fund_id']:f for f in daily[day]['funds']}
                    self.assertEqual(part['starts'][i],daily[day]['requested_start_date'])
                    for name,limits in (('net','net_thresholds'),('gross','gross_thresholds')):
                        for value,key in zip(part[name+'_cutoffs'][i],('q1','median','q3','q4')):
                            wanted=daily[day][limits][key]
                            self.assertIsNone(value) if wanted is None else self.assertAlmostEqual(value,wanted,5)
                    for k,fund in enumerate(grid['funds']):
                        record=expected.get(fund['id'])
                        self.assertEqual(i in grid['absent'][k],record is None)
                        if record is None: self.assertIsNone(part['net'][k][i]);continue
                        self.assertEqual(i in grid['no_nav'][k],record['end_nav_date']!=day)
                        self.assertEqual((part['rank'][k][i],part['gross_rank'][k][i]),(record['rank'],record['gross_rank']))
                        for name,key in (('net','annualised_return_pct'),('gross','estimated_gross_return_pct'),('ter','average_ter_pct')):
                            self.assertIsNone(part[name][k][i]) if record[key] is None else self.assertAlmostEqual(part[name][k][i],record[key],5)
        with TestClient(create_app(self.fixture.root,9000),base_url='http://127.0.0.1:9000') as client:
            ask=lambda **more:client.get(f'/api/peers/{self.peer}/rolling-grid',params={'periods':'1M','start_date':'2026-11-10','end_date':'2026-11-15'}|more)
            self.assertEqual(ask().json()['periods'].keys(),{'1M'})
            for wrong in ({'periods':'1D'},{'periods':''},{'periods':'1M,1M'},{'periods':'9Z'},{'start_date':'2010-01-01'},{'periods':'CUSTOM','days':0}): self.assertEqual(ask(**wrong).status_code,400,wrong)

    def test_fixed_membership_comparison_snapshot_remains_immutable(self):
        anchors=[{'key':'FYTD','anchor_date':'2026-03-31'}]
        with self.assertRaisesRegex(ValueError,'membership date'):compare(self.conn,self.peer,'2026-10-15',anchors)
        result=compare(self.conn,self.peer,'2026-10-15',anchors,membership_as_of='2026-11-15')
        self.assertEqual(len(result['memberships']),2)
        saved=save_snapshot(self.conn,self.peer,'2026-10-15',anchors,result['signature'],'2026-11-15')
        self.conn.execute('DELETE FROM peer_set_memberships WHERE fund_id=2 AND peer_set_id=?',(self.peer,))
        stored=json.loads(self.conn.execute('SELECT result_json FROM comparison_snapshots WHERE id=?',(saved['id'],)).fetchone()[0])
        self.assertEqual(stored,result)
        self.assertEqual(stored['membership_as_of'],'2026-11-15')
        with self.assertRaisesRegex(ValueError,'changed'):save_snapshot(self.conn,self.peer,'2026-10-15',anchors,result['signature'],'2026-11-15')

    def test_period_boundaries_and_end_of_month(self):
        result=period_anchors('2026-11-15',['FYTD','QTD','1M','3M','6M','1Y','3Y','5Y','CUSTOM'],'2026-05-05')
        self.assertEqual([r['anchor_date'] for r in result],['2026-03-31','2026-09-30','2026-10-15','2026-08-15','2026-05-15','2025-11-15','2023-11-15','2021-11-15','2026-05-05'])
        self.assertEqual(period_anchors('2024-03-31',['1M'])[0]['anchor_date'],'2024-02-29')
        self.assertEqual(period_anchors('2026-02-10',['FYTD','QTD'])[0]['anchor_date'],'2025-03-31')
        with self.assertRaises(ValueError):period_anchors('2026-11-15',['CUSTOM'],'2026-11-15')

    def test_annualisation_and_weekend_lookup(self):
        result=calculate(self.conn,[1],'2026-11-15',[{'key':'FYTD','anchor_date':'2026-03-31'}])
        period=result['funds'][0]['periods'][0]
        self.assertEqual(period['end_nav']['valuation_date'],'2026-11-13')
        expected=(11/8-1)*365/227*100
        self.assertAlmostEqual(period['annualised_return_pct'],expected,places=10)
        self.assertAlmostEqual(period['period_return_pct'],(11/8-1)*100)
        short=calculate(self.conn,[1],'2026-10-17',[{'key':'custom','anchor_date':'2026-03-31'}])
        self.assertEqual(short['funds'][0]['periods'][0]['end_nav']['valuation_date'],'2026-10-16')

    def test_annualised_returns_compound_only_over_one_year(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2020-11-13',500000000,'5',1,1)")
        self.conn.commit()
        data=calculate(self.conn,[1],'2026-11-15',[{'key':'3Y','anchor_date':'2020-11-13'},{'key':'short','anchor_date':'2026-10-16'}])
        long,short=data['funds'][0]['periods']
        self.assertAlmostEqual(long['annualised_return_pct'],((11/5)**(365/2191)-1)*100,places=9)
        self.assertAlmostEqual(short['annualised_return_pct'],(11/10-1)*365/28*100,places=9)
        self.assertEqual(data['calculation_version'],VERSION)

    def test_one_year_stays_simple_even_when_a_nav_is_carried_forward(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2025-11-12',1000000000,'10',1,1)");self.conn.execute("INSERT INTO nav_observations VALUES(2,'2025-11-14',1000000000,'10',1,1)");self.conn.commit()
        year,longer=(calculate(self.conn,[1],'2026-11-15',[{'key':'X','anchor_date':day}])['funds'][0]['periods'][0] for day in ('2025-11-15','2025-11-14'))
        self.assertAlmostEqual(year['annualised_return_pct'],year['period_return_pct']*365/366,places=9)
        self.assertAlmostEqual(longer['annualised_return_pct'],((1+longer['period_return_pct']/100)**(365/366)-1)*100,places=9)
        self.assertFalse(over_one_year('2024-02-29','2025-02-28'));self.assertTrue(over_one_year('2024-02-27','2025-02-28'))
        self.assertFalse(over_one_year('2023-03-01','2024-02-29'));self.assertTrue(over_one_year('2023-02-27','2024-02-29'))
        rolling=peer_timeseries(self.conn,self.peer,None,'2026-11-13','2026-11-15','2026-11-15','CUSTOM',400)
        self.assertEqual(rolling['calculation_version'],VERSION)

    def test_gross_puts_back_ter_taken_from_the_nav_every_day(self):
        # A portfolio that earns 40% in 2,191 days, with 1% a year taken from the NAV each day.
        days=2191;end=round(5*1.4*(1-.01/365)**days*100000000)
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2020-11-13',500000000,'5',1,1)")
        self.conn.execute("UPDATE nav_observations SET nav_scaled=? WHERE series_id=1 AND valuation_date='2026-11-13'",(end,))
        self.add_ter(1,'2020-11-13',100000000);self.conn.commit()
        p=calculate(self.conn,[1],'2026-11-13',[{'key':'long','anchor_date':'2020-11-13'}])['funds'][0]['periods'][0]
        self.assertAlmostEqual(p['estimated_gross_period_return_pct'],40,places=3)
        self.assertAlmostEqual(p['estimated_gross_return_pct'],(1.4**(365/days)-1)*100,places=3)

    def add_ter(self, fund, day, rate, suffix=''):
        self.conn.execute('''INSERT INTO expense_disclosures(plan_id,scope,observation_date,reference_basis,frequency,
            definition_version,total_ter_scaled,total_raw,source_id,source_row,raw_json,fingerprint)
            VALUES(?,'plan',?,'test','daily','test',?,?,1,1,'{}',?)''',
            (fund,day,rate,str(rate),f'{fund}-{day}-{suffix}'))

    def test_calendar_weighted_ter_zero_and_missing(self):
        self.add_ter(1,'2026-09-30',100000000)
        self.add_ter(1,'2026-10-03',200000000)
        average,coverage,reason=average_ter(self.conn,1,'2026-09-30','2026-10-05')
        self.assertIsNone(reason)
        self.assertEqual(coverage['days'],5)
        self.assertAlmostEqual(average,(2*1+3*2)/5)
        self.assertIsNone(average_ter(self.conn,1,'2026-09-25','2026-10-05')[0])
        self.add_ter(2,'2026-09-30',0)
        self.assertEqual(average_ter(self.conn,2,'2026-09-30','2026-10-05')[0],0)
        self.add_ter(1,'2026-10-03',300000000,'conflict')
        self.assertIn('Conflicting',average_ter(self.conn,1,'2026-09-30','2026-10-05')[2])

    def test_running_ter_matches_adding_up_every_disclosure(self):
        for day,rate in [('2026-08-01',50000000),('2026-08-10',70000000),('2026-08-11',0),('2026-09-20',90000000),('2026-09-21',30000000)]: self.add_ter(1,day,rate)
        running=RunningTer(ter_history(self.conn,1,'2026-12-31'))
        days=[date(2026,7,28).fromordinal(date(2026,7,28).toordinal()+n).isoformat() for n in range(0,75,2)]
        for i,start in enumerate(days):
            for end in days[i:]:
                (a,cover,why),(b,quick,reason)=average_ter(self.conn,1,start,end),running.average(start,end)
                self.assertEqual((why,a is None),(reason,b is None),(start,end))
                if a is not None: self.assertAlmostEqual(a,b,places=12);self.assertEqual(cover['warnings'],quick['warnings'],(start,end))
        self.assertEqual(RunningTer([]).average('2026-08-01','2026-08-05'),average_ter(self.conn,2,'2026-08-01','2026-08-05'))

    def test_ter_weights_leap_day_and_missing_gross_does_not_hide_net(self):
        self.add_ter(1,'2024-02-28',100000000)
        self.add_ter(1,'2024-03-01',200000000)
        avg,coverage,_=average_ter(self.conn,1,'2024-02-28','2024-03-02')
        self.assertAlmostEqual(avg,5/3)
        self.assertEqual(coverage['days'],3)
        result=compare(self.conn,self.peer,'2026-11-15',[{'key':'FYTD','anchor_date':'2026-03-31'}])
        self.assertEqual(result['thresholds'][0]['eligible_funds'],2)
        self.assertEqual(result['gross_thresholds'][0]['eligible_funds'],1)
        self.assertIsNone(result['gross_thresholds'][0]['q1'])

    def test_gross_thresholds_and_snapshot_ter_immutability(self):
        self.add_ter(1,'2026-03-31',100000000)
        self.add_ter(2,'2026-03-31',200000000)
        anchors=[{'key':'FYTD','anchor_date':'2026-03-31'}]
        result=compare(self.conn,self.peer,'2026-11-15',anchors)
        period=result['funds'][0]['periods'][0]
        gross=(1+period['period_return_pct']/100)*math.exp(.01*227/365)
        self.assertAlmostEqual(period['estimated_gross_period_return_pct'],(gross-1)*100)
        self.assertAlmostEqual(period['estimated_gross_return_pct'],(gross-1)*36500/227)
        self.assertEqual(result['gross_thresholds'][0]['eligible_funds'],2)
        lowest=min(f['periods'][0]['estimated_gross_return_pct'] for f in result['funds'])
        self.assertEqual(result['gross_thresholds'][0]['q4'],lowest)
        self.assertAlmostEqual(period['gross_gap_to_q4_pp'],period['estimated_gross_return_pct']-lowest)
        self.assertTrue(period['ter_coverage']['warnings'])
        saved=save_snapshot(self.conn,self.peer,'2026-11-15',anchors,result['signature'])
        self.conn.execute('UPDATE expense_disclosures SET total_ter_scaled=300000000 WHERE plan_id=1')
        self.assertEqual(json.loads(self.conn.execute('SELECT result_json FROM comparison_snapshots WHERE id=?',(saved['id'],)).fetchone()[0]),result)
        with self.assertRaisesRegex(ValueError,'changed'): save_snapshot(self.conn,self.peer,'2026-11-15',anchors,result['signature'])

    def test_qtd_matches_known_44_day_simple_return(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2026-09-30',40396300000,'403.9630',1,1)")
        self.conn.execute("UPDATE nav_observations SET nav_scaled=40513880000,raw_value='405.1388' WHERE series_id=1 AND valuation_date='2026-11-13'")
        result=calculate(self.conn,[1],'2026-11-15',[{'key':'QTD','anchor_date':'2026-09-30'}])
        period=result['funds'][0]['periods'][0]
        self.assertEqual(period['end_nav']['valuation_date'],'2026-11-13')
        self.assertAlmostEqual(period['annualised_return_pct'],2.4145269379981693,places=10)

    def test_legacy_compounded_snapshot_is_retrieved_unchanged(self):
        legacy={'calculation_version':'annualised-actual-365.25-linear-quartile-v1','funds':[{'annualised_return_pct':2.44201158711486}]}
        self.conn.execute('INSERT INTO comparison_snapshots(peer_set_id,created_at,end_date,calculation_version,request_json,result_json) VALUES(?,?,?,?,?,?)',
                          (self.peer,'2026-11-16T00:00:00+00:00','2026-11-15',legacy['calculation_version'],'{}',json.dumps(legacy)))
        self.conn.commit()
        app=create_app(self.fixture.root,9000)
        with TestClient(app,base_url='http://127.0.0.1:9000') as client:
            saved=client.get(f'/api/peers/{self.peer}/comparisons/1')
            self.assertEqual(saved.status_code,200)
            self.assertEqual(saved.json()['result'],legacy)

    def test_missing_zero_and_same_actual_date_are_unavailable(self):
        missing=calculate(self.conn,[1],'2026-11-15',[{'key':'MISSING','anchor_date':'2025-03-31'}])
        self.assertIsNone(missing['funds'][0]['periods'][0]['annualised_return_pct'])
        same=calculate(self.conn,[1],'2026-11-15',[{'key':'CUSTOM','anchor_date':'2026-11-14'}])
        self.assertIn('positive period',same['funds'][0]['periods'][0]['unavailable_reason'])
        self.conn.execute("UPDATE nav_observations SET nav_scaled=0,raw_value='0' WHERE series_id=1 AND valuation_date='2026-03-31'")
        zero=calculate(self.conn,[1],'2026-11-15',[{'key':'FYTD','anchor_date':'2026-03-31'}])
        self.assertIn('zero',zero['funds'][0]['periods'][0]['unavailable_reason'])

    def test_ranked_quartiles_ties_and_small_samples(self):
        thirteen=ranked_cutoffs(list(range(1,14)))
        self.assertEqual(thirteen['cutoff_ranks'],{'q1':3,'median':7,'q3':10,'q4':13})
        self.assertEqual((thirteen['q1'],thirteen['median'],thirteen['q3']),(11,7,4))
        self.assertEqual(thirteen['q4'],1)
        four=ranked_cutoffs([1,2,3,4])
        self.assertEqual((four['q1'],four['median'],four['q3']),(4,3,2))
        self.assertEqual(ranked_cutoffs([4,4,4,4])['q1'],4)
        self.assertIsNone(ranked_cutoffs([1])['median'])
        self.assertEqual(ranked_cutoffs([1,2])['cutoff_ranks'],{'q1':1,'median':1,'q3':2,'q4':2})
        result=compare(self.conn,self.peer,'2026-11-15',[{'key':'FYTD','anchor_date':'2026-03-31'}])
        self.assertEqual(result['thresholds'][0]['eligible_funds'],2)
        self.assertAlmostEqual(result['funds'][0]['periods'][0]['gap_to_q1_pp'],result['funds'][0]['periods'][0]['annualised_return_pct']-result['thresholds'][0]['q1'])
        self.assertAlmostEqual(result['funds'][0]['periods'][0]['gap_to_q4_pp'],result['funds'][0]['periods'][0]['annualised_return_pct']-result['thresholds'][0]['q4'])

    def test_equal_returns_share_rank_and_missing_returns_have_no_rank(self):
        self.conn.execute("UPDATE nav_observations SET nav_scaled=800000000 WHERE series_id=2 AND valuation_date='2026-03-31'")
        result=compare(self.conn,self.peer,'2026-11-15',[{'key':'FYTD','anchor_date':'2026-03-31'}, {'key':'missing','anchor_date':'2024-03-31'}])
        self.assertEqual([f['periods'][0]['rank'] for f in result['funds']],[1,1])
        self.assertEqual([f['periods'][1]['rank'] for f in result['funds']],[None,None])
        self.assertIsNone(result['thresholds'][1]['q1'])

    def test_snapshot_is_immutable_and_stale_save_rejected(self):
        anchors=[{'key':'FYTD','anchor_date':'2026-03-31'}]
        original=compare(self.conn,self.peer,'2026-11-15',anchors)
        saved=save_snapshot(self.conn,self.peer,'2026-11-15',anchors,original['signature'])
        self.conn.commit()
        stored=json.loads(self.conn.execute('SELECT result_json FROM comparison_snapshots WHERE id=?',(saved['id'],)).fetchone()[0])
        self.conn.execute("UPDATE nav_observations SET nav_scaled=1200000000,raw_value='12' WHERE series_id=1 AND valuation_date='2026-11-13'")
        self.conn.execute('DELETE FROM peer_set_memberships WHERE peer_set_id=? AND fund_id=2',(self.peer,))
        self.assertEqual(stored,json.loads(self.conn.execute('SELECT result_json FROM comparison_snapshots WHERE id=?',(saved['id'],)).fetchone()[0]))
        with self.assertRaisesRegex(ValueError,'changed'): save_snapshot(self.conn,self.peer,'2026-11-15',anchors,original['signature'])
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM comparison_snapshots').fetchone()[0],1)

    def test_fastapi_calculate_snapshot_and_existing_crud(self):
        self.conn.commit()
        app=create_app(self.fixture.root,9000)
        with TestClient(app,base_url='http://127.0.0.1:9000') as client:
            boot=client.get('/api/bootstrap');self.assertEqual(boot.status_code,200)
            headers={'X-Navdb-Token':boot.json()['csrf_token']}
            self.add_ter(1,'2026-10-16',0);self.conn.commit()
            freshness=client.get('/api/freshness',params={'fund_ids':'1,2','as_of':'2026-11-15'})
            self.assertEqual(freshness.status_code,200)
            self.assertEqual(freshness.json()['funds'][0]['ter_date'],'2026-10-16')
            self.assertEqual(freshness.json()['funds'][0]['nav_date'],'2026-11-13')
            self.assertIsNone(freshness.json()['funds'][1]['ter_date'])
            self.assertEqual(client.get('/api/freshness',params={'fund_ids':'1,1','as_of':'2026-11-15'}).status_code,400)
            self.assertEqual(client.get('/api/security-token').json()['csrf_token'],headers['X-Navdb-Token'])
            self.assertEqual(client.post('/api/categories',json={'name':'No token'}).json()['code'],'TOKEN_RENEWAL_REQUIRED')
            anchors=client.get('/api/returns/anchors',params={'end_date':'2026-11-15','periods':'FYTD,QTD'}).json()
            direct=client.post('/api/returns/calculate',headers=headers,json={'fund_ids':[1,2],'end_date':'2026-11-15','anchors':anchors})
            self.assertEqual(direct.status_code,200)
            preview=client.post(f'/api/peers/{self.peer}/comparisons/calculate',headers=headers,json={'end_date':'2026-11-15','anchors':anchors})
            self.assertEqual(preview.status_code,200)
            data=preview.json();self.assertEqual(len(data['funds']),2)
            saved=client.post(f'/api/peers/{self.peer}/comparisons',headers=headers,json={'end_date':'2026-11-15','anchors':anchors,'expected_signature':data['signature']})
            self.assertEqual(saved.status_code,201)
            snap_id=saved.json()['id'];self.assertEqual(client.get(f'/api/peers/{self.peer}/comparisons/{snap_id}').json()['result'],data)
            self.assertEqual(len(client.get(f'/api/peers/{self.peer}/comparisons').json()),1)
            self.assertEqual(client.get('/api/funds?q=Alpha').json()['total'],1)
            self.assertEqual(client.post('/api/categories',headers=headers,json={'name':'Research'}).status_code,201)
            self.assertEqual(client.post('/api/categories',json={'name':'Not allowed'}).status_code,403)

    def test_freshness_flags_conflicting_latest_ter(self):
        self.add_ter(1,'2026-11-13',0,'zero')
        self.add_ter(1,'2026-11-13',100000000,'conflict')
        self.conn.commit()
        with TestClient(create_app(self.fixture.root,9000),base_url='http://127.0.0.1:9000') as client:
            response=client.get('/api/freshness',params={'fund_ids':'1','as_of':'2026-11-15'})
            record=response.json()['funds'][0]
            self.assertTrue(record['ter_conflict'])
            self.assertIsNone(record['ter_value'])
            self.assertEqual(record['ter_date'],'2026-11-13')
            fund=client.get('/api/funds',params={'q':'Alpha','as_of':'2026-11-15'}).json()['items'][0]
            self.assertEqual(fund['ter_conflict'],1)

    def test_saved_anchor_dates_create_edit_archive_and_retain_snapshots(self):
        self.conn.commit()
        app=create_app(self.fixture.root,9000)
        with TestClient(app,base_url='http://127.0.0.1:9000') as client:
            headers={'X-Navdb-Token':client.get('/api/bootstrap').json()['csrf_token']}
            created=client.post('/api/anchor-dates',headers=headers,json={'name':'Launch','anchor_date':'2026-03-31'})
            self.assertEqual(created.status_code,201)
            aid=created.json()['id']
            self.assertEqual(len(client.get('/api/anchor-dates').json()),1)
            self.assertEqual(client.post('/api/anchor-dates',headers=headers,json={'name':'launch','anchor_date':'2026-04-01'}).status_code,409)
            self.assertEqual(client.post('/api/anchor-dates',headers=headers,json={'name':'Invalid','anchor_date':'2026-02-30'}).status_code,400)
            saved=client.post(f'/api/peers/{self.peer}/comparisons/calculate',headers=headers,json={'end_date':'2026-11-15','anchors':[{'key':f'@{aid}:Launch','anchor_date':'2026-03-31'}]}).json()
            snapshot=client.post(f'/api/peers/{self.peer}/comparisons',headers=headers,json={'end_date':'2026-11-15','anchors':saved['anchors'],'expected_signature':saved['signature']}).json()
            changed=client.patch(f'/api/anchor-dates/{aid}',headers=headers,json={'name':'Launch','anchor_date':'2026-04-01','archived':True})
            self.assertEqual(changed.status_code,200)
            self.assertEqual(client.get('/api/anchor-dates').json(),[])
            self.assertEqual(len(client.get('/api/anchor-dates?include_archived=true').json()),1)
            restored=client.get(f'/api/peers/{self.peer}/comparisons/{snapshot["id"]}').json()['result']
            self.assertEqual(restored['anchors'][0]['anchor_date'],'2026-03-31')


if __name__=='__main__': unittest.main()
