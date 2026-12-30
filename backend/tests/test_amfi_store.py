import csv
import gzip
import os
import tempfile
import unittest
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path

from unittest import mock

from navdb import amfi_store
from navdb.amfi_link import alike, core, frequency, houses, loose, numbers, option_word, parent, plan_word, relink, trunk
from navdb.amfi_load import clean_code, load_files, load_master, number, open_store

HEAD = 'Scheme Code;Scheme Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date\n\nOpen Ended Schemes ( Debt Scheme - Short Term Fund )\n\nAlpha Mutual Fund\n'
TER = ['NSDL Scheme Code', 'Scheme Name', 'Scheme Type', 'Scheme Category', 'TER Date'] + [f'{p} Plan - {c}' for p in ('Regular', 'Direct') for c in ('Base TER (%)', 'B (%)', 'C (%)', 'GST (%)', 'Total TER (%)')]
CODE = 'ALPH/O/D/STF/10/01/0001'


def day(n):  # serial number of 1 January 2024 is 45292
    return 45292 + n


def iso(n):
    from datetime import date, timedelta
    return (date(2024, 1, 1) + timedelta(days=n)).strftime('%d-%b-%Y')


def workbook(path, rows):
    def cell(col, row, value):
        return f'<c r="{chr(65 + col)}{row}" t="inlineStr"><is><t>{value}</t></is></c>' if not isinstance(value, (int, float)) else f'<c r="{chr(65 + col)}{row}"><v>{value}</v></c>'
    body = ''.join(f'<row r="{i}">' + ''.join(cell(j, i, v) for j, v in enumerate(r)) + '</row>' for i, r in enumerate([TER, *rows], 1))
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.conn = open_store(self.root / 'amfi.sqlite'); self.clock = 1_700_000_000

    def tearDown(self):
        self.conn.close(); self.tmp.cleanup()

    def add(self, *files):
        jobs = []
        for kind, name, content in files:
            path = self.root / name
            if kind == 'nav': path.write_text(content, encoding='utf8')
            else: workbook(path, content)
            self.clock += 60; os.utime(path, (self.clock, self.clock)); jobs.append((kind, path, ''))
        return load_files(self.conn, self.root, jobs, workers=1, log=lambda m: None)

    def nav(self, name='Alpha Short Term Fund', days=range(0, 120), ter=(1.0, .4), start=1):
        lines = []
        for code, plan, option, cost in ((start, 'Regular Plan', 'Growth', ter[0]), (start + 1, 'Direct Plan', 'Growth', ter[1]),
                                         (start + 2, 'Regular Plan', 'IDCW', ter[0]), (start + 3, 'Direct Plan', 'IDCW', ter[1])):
            for d in days: lines.append(f'{code};{name};{plan};{option};INF000A0{code:04d};;{100 * (1 + (7 - cost) / 36500) ** d:.6f};{iso(d)}')
        return HEAD + '\n'.join(lines) + '\n'

    def rows(self, name, code, days, r=1.0, d=.4):
        return [[code, name, 'Open Ended', 'Debt Scheme - Short Term Fund', day(n), r, 0, 0, 0, r, d, 0, 0, 0, d] for n in days]

    def one(self, sql, *p): return tuple(self.conn.execute(sql, p).fetchone())

    def test_every_plan_and_option_is_kept_and_linked_to_its_own_rate(self):
        self.add(('nav', 'n.txt', self.nav()), ('ter', 'ter_01-2024.xlsx', self.rows('Alpha Short Term Fund', CODE, range(120))))
        relink(self.conn)
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT amfi_code,plan,option,nav_count FROM series ORDER BY 1')],
                         [(1, 'REGULAR', 'GROWTH', 120), (2, 'DIRECT', 'GROWTH', 120), (3, 'REGULAR', 'IDCW', 120), (4, 'DIRECT', 'IDCW', 120)])
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT amfi_code,ter_pct,count(*) FROM v_series_ter GROUP BY 1,2')],
                         [(1, 1.0, 120), (2, .4, 120), (3, 1.0, 120), (4, .4, 120)])

    def test_a_name_taken_from_another_live_fund_does_not_move_the_rate(self):
        a, b, other = 'Alpha Short Term Fund', 'Alpha Prime Debt Fund', 'ALPH/O/D/STF/10/01/0002'
        def links(*ter):
            self.tearDown(); self.setUp()
            self.add(('nav', 'a.txt', self.nav(a)), ('nav', 'b.txt', self.nav(b, start=11, ter=(1.5, .2))), ('ter', 'ter_01-2024.xlsx', [r for x in ter for r in x]))
            relink(self.conn)
            return [tuple(r) for r in self.conn.execute('SELECT t.code,t.name,l.scheme_id FROM ter_link l JOIN ter_scheme t ON t.id=l.ter_scheme_id ORDER BY 1,t.first_day')]
        first, rest = range(60), range(60, 120)
        own = self.rows(b, other, range(120), 1.5, .2)
        # The other fund has its own TER throughout, so the code decides.
        self.assertEqual(links(self.rows(a, CODE, first), self.rows(b, CODE, rest), own), [(CODE, a, 1), (CODE, b, 1), (other, b, 11)])
        # AMFI put a wrong code on the row: the code's fund still has its own TER, so the name decides.
        self.assertEqual(links(self.rows(a, CODE, range(120)), self.rows(b, CODE, rest, 1.5, .2), self.rows(b, other, first, 1.5, .2)), [(CODE, a, 1), (CODE, b, 11), (other, b, 11)])
        # Neither has another TER: NAVs decide.
        self.assertEqual(links(self.rows(a, CODE, first), self.rows(b, CODE, rest), self.rows(b, other, first, 1.5, .2)), [(CODE, a, 1), (CODE, b, 1), (other, b, 11)])
        # Too few days for NAVs to tell: held, not guessed.
        self.assertEqual(links(self.rows(a, CODE, first), self.rows(b, CODE, range(60, 65)), self.rows(b, other, first, 1.5, .2)), [(CODE, a, 1), (CODE, b, None), (other, b, 11)])
        self.assertIn('held for review', self.one('SELECT method FROM ter_link WHERE scheme_id IS NULL')[0])

    def test_same_file_twice_and_revised_values(self):
        text = self.nav(days=range(3)); self.add(('nav', 'a.txt', text))
        self.assertEqual(self.add(('nav', 'b.txt', text)), {'files': 0})
        self.add(('nav', 'c.txt', HEAD + f'1;Alpha Short Term Fund;Regular Plan;Growth;;;105;{iso(1)}\n'))
        self.assertEqual(self.one('SELECT value FROM nav WHERE amfi_code=1 AND day=?', '2024-01-02')[0], 105 * 10**8)
        self.assertEqual(self.one('SELECT count(*) FROM nav')[0], 12)
        self.assertEqual(self.one('SELECT count(*),max(value)<>? FROM nav_revision', 105 * 10**8), (1, 1))

    def test_unusable_rows_are_recorded(self):
        self.add(('nav', 'a.txt', HEAD + f'1;Alpha Fund;;;;;N.A.;{iso(1)}\n1;Alpha Fund;;;;;1,234.5;{iso(2)}\n1;Alpha Fund;;;;;abc;{iso(3)}\n1;Alpha Fund;;;;;0;{iso(4)}\n'))
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT day,value FROM nav')], [('2024-01-03', 123450000000), ('2024-01-05', 0)])
        self.assertEqual(self.one('SELECT count(*) FROM nav_reject')[0], 2)

    def test_rename_follows_the_scheme_code(self):
        self.add(('nav', 'n.txt', self.nav()), ('ter', 'ter_01-2024.xlsx', self.rows('Alpha Income Plan', '', range(20)) + self.rows('Alpha Income Plan', CODE, range(20, 60)) + self.rows('Alpha Short Term Fund', CODE, range(60, 120))))
        relink(self.conn)
        self.assertEqual({tuple(r) for r in self.conn.execute('SELECT status,method,scheme_id FROM ter_link')},
                         {('exact', 'name', 1), ('exact', 'scheme code', 1), ('exact', 'name, then scheme code', 1)})
        self.assertEqual(self.one('SELECT count(*) FROM v_series_ter WHERE amfi_code=2')[0], 120)

    def test_rename_without_a_code_needs_nav_proof(self):
        old = self.rows('Alpha Income Plan', '', range(60))
        self.add(('nav', 'n.txt', self.nav()), ('ter', 'ter_01-2024.xlsx', old + self.rows('Alpha Short Term Fund', CODE, range(60, 120))))
        relink(self.conn)
        self.assertEqual(self.one("SELECT l.status,scheme_id FROM ter_link l JOIN ter_scheme t ON t.id=l.ter_scheme_id WHERE name='Alpha Income Plan'"), ('inferred', 1))

    def test_rename_contradicted_by_navs_stays_unlinked(self):
        old = self.rows('Alpha Income Plan', '', range(60), r=2.4, d=.4)
        self.add(('nav', 'n.txt', self.nav()), ('ter', 'ter_01-2024.xlsx', old + self.rows('Alpha Short Term Fund', CODE, range(60, 120))))
        relink(self.conn)
        self.assertEqual(self.one("SELECT l.status FROM ter_link l JOIN ter_scheme t ON t.id=l.ter_scheme_id WHERE name='Alpha Income Plan'")[0], 'unlinked')

    def test_conflicting_ter_rows_are_kept_aside(self):
        self.add(('ter', 'ter_01-2024.xlsx', self.rows('Alpha', CODE, [1]) + self.rows('Alpha', CODE + '?', [1], r=1.2)))
        self.assertEqual(self.one('SELECT total FROM ter WHERE plan="REGULAR"')[0], 120000000)
        self.assertEqual(self.one('SELECT count(*),total FROM ter_conflict'), (1, 100000000))

    def test_codes_published_against_the_wrong_scheme_are_not_followed(self):
        # As AMFI did for JM in April 2026: for a while each name carried its neighbour's code.
        beta = 'ALPH/O/E/VAF/11/01/0002'
        good = self.rows('Alpha Short Term Fund', CODE, range(60)) + self.rows('Beta Value Fund', beta, range(60), 2.0, .5)
        bad = self.rows('Gamma Income Fund', CODE, range(60, 90)) + self.rows('Alpha Short Term Fund', beta, range(60, 90)) + self.rows('Beta Value Fund', 'ALPH/O/E/ELS/12/01/0003', range(60, 90), 2.0, .5)
        self.add(('nav', 'n.txt', self.nav()), ('nav', 'm.txt', self.nav('Beta Value Fund', ter=(2.0, .5), start=11)), ('ter', 'ter_01-2024.xlsx', good + bad))
        relink(self.conn)
        self.assertEqual({(r[0], r[1]) for r in self.conn.execute('SELECT name,scheme_id FROM ter_link JOIN ter_scheme ON id=ter_scheme_id')},
                         {('Alpha Short Term Fund', 1), ('Beta Value Fund', 11), ('Gamma Income Fund', None)})
        self.assertEqual(self.one('SELECT count(*) FROM ter_check WHERE verdict="differs"')[0], 0)

    def test_one_rate_a_day_when_ter_is_published_per_option(self):
        rows = self.rows('Alpha Short Term Fund - Regular Plan - Growth', '', range(60), 1.0, 0) + self.rows('Alpha Short Term Fund - Regular Plan - Dividend', '', range(60), 1.0, 0) + self.rows('Alpha Short Term Fund - Direct Plan', '', range(60), 0, .4)
        self.add(('nav', 'n.txt', self.nav()), ('ter', 'ter_01-2024.xlsx', rows)); relink(self.conn)
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT plan,min(total),max(total),count(*) FROM v_scheme_ter GROUP BY plan')],
                         [('DIRECT', 40000000, 40000000, 60), ('REGULAR', 100000000, 100000000, 60)])

    def test_negative_component_is_kept_and_negative_total_is_not(self):
        fix = self.rows('Alpha', CODE, [1]); fix[0][6] = '-0.01'
        bad = self.rows('Alpha', CODE, [2]); bad[0][9] = '-1'
        self.add(('ter', 'ter_01-2024.xlsx', fix + bad))
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT day,part2 FROM ter WHERE plan="REGULAR"')], [('2024-01-02', -1000000)])
        self.assertEqual(self.one('SELECT count(*) FROM ter_reject')[0], 1)

    def test_old_plan_variants_stay_with_their_scheme(self):
        extra = HEAD + ''.join(f'9;Alpha Short Term Fund - Retail Plan;;Growth;;;50;{iso(d)}\n' for d in range(5))
        self.add(('nav', 'n.txt', self.nav()), ('nav', 'r.txt', extra)); relink(self.conn)
        self.assertEqual(self.one('SELECT scheme_id,plan FROM series WHERE amfi_code=9'), (1, 'OTHER'))

    def test_single_plan_rename_needs_name_date_and_rate(self):
        def etf(code, name): return HEAD + ''.join(f'{code};{name};;;;;{100 + d};{iso(d)}\n' for d in range(120))
        self.add(('nav', 'a.txt', etf(1, 'Alpha Nifty 50 ETF')), ('nav', 'b.txt', etf(2, 'Alpha Gold ETF')), ('ter', 'ter_01-2024.xlsx',
            self.rows('Alpha-ETF Nifty 50', '', range(60), .1, 0) + self.rows('Alpha-ETF Silver', '', range(60), .1, 0)
            + self.rows('Alpha Nifty 50 ETF', '', range(60, 120), .1, 0) + self.rows('Alpha Gold ETF', '', range(60, 120), .6, 0)))
        relink(self.conn)
        self.assertEqual({(r[0], r[1]) for r in self.conn.execute("SELECT name,scheme_id FROM ter_link JOIN ter_scheme ON id=ter_scheme_id WHERE name LIKE 'Alpha-%'")},
                         {('Alpha-ETF Nifty 50', 1), ('Alpha-ETF Silver', None)})

    def test_update_reaches_back_and_survives_a_failed_download(self):
        from datetime import date
        root = self.root / 'site'; raw = root / 'data/raw/amfi_full'; raw.mkdir(parents=True)
        (raw / 'navall.txt').write_text(self.nav(days=range(10)), encoding='utf8')
        workbook(raw / 'ter_01-2024.xlsx', self.rows('Alpha Short Term Fund', CODE, range(10)))
        amfi_store.build(root, log=lambda m: None)
        asked = []
        def fake(url, path):
            asked.append(path.name)
            if 'master' in path.name or path.name == 'ter_02-2024.xlsx': raise RuntimeError('refused')
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == '.xlsx': workbook(path, self.rows('Alpha Short Term Fund', CODE, range(12, 25)))
            else: path.write_text(self.nav(days=range(7, 40)), encoding='utf8')
        with mock.patch.multiple(amfi_store, fetch=fake, india_today=lambda: date(2024, 2, 9)), mock.patch.object(amfi_store.time, 'sleep'):
            result = amfi_store.update(root, days=3, log=lambda m: None)
        self.assertEqual(result['window'][0], '2024-01-07')
        self.assertEqual((len(result['errors']), result['check']['problems'], result['check']['latest_nav']), (2, [], '2024-02-09'))
        self.assertFalse((root / 'data/amfi.lock').exists()); self.assertFalse((root / 'data/nav.sqlite').exists())

    def test_full_download_continues_where_it_stopped(self):
        from datetime import date
        root = self.root / 'fresh'; refused, asked = {'ter_02-2024.xlsx'}, []
        def fake(url, path):
            asked.append(path.name)
            if path.name in refused: raise RuntimeError('refused')
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == '.xlsx': workbook(path, self.rows('Alpha Short Term Fund', CODE, range(12, 25)))
            else: path.write_text(self.nav(days=range(40)), encoding='utf8')
        with mock.patch.multiple(amfi_store, fetch=fake, india_today=lambda: date(2024, 2, 9), FIRST_NAV='2023-10-01', FIRST_TER='2024-01-01'), mock.patch.object(amfi_store.time, 'sleep'):
            with self.assertRaisesRegex(ValueError, '1 files.*again'): amfi_store.download(root, log=lambda m: None)
            self.assertEqual(asked.count('ter_02-2024.xlsx'), 3); refused.clear(); asked.clear()
            amfi_store.download(root, log=lambda m: None)
        self.assertEqual(asked, ['ter_02-2024.xlsx'])
        raw = root / 'data/raw/amfi_full'
        self.assertEqual(sorted(p.name for p in raw.glob('nav_*')), ['nav_2023-10-01_2023-12-29.txt.gz', 'nav_2023-12-30_2024-02-09.txt.gz'])
        next(raw.glob('scheme_master_*')).unlink()
        self.assertEqual(amfi_store.build(root, log=lambda m: None)['check']['nav_rows'], 160)

    def test_saved_names_restore_the_plans_amfi_has_dropped(self):
        root = self.root / 'names'; raw = root / 'data/raw/amfi_full'; raw.mkdir(parents=True); (root / 'saved-work').mkdir()
        (raw / 'navall.txt').write_text(HEAD + ''.join(f'{c};Closed Term Plan;;;INF00000000{c};;10;{iso(d)}\n' for c in (1, 2) for d in range(5)), encoding='utf8')
        amc, category, days = 'Alpha Mutual Fund', 'Open Ended Schemes ( Debt Scheme - Short Duration Fund )', (date(2024, 1, 1).isoformat(), date(2024, 1, 5).isoformat())
        with gzip.open(root / 'saved-work/fund-names.csv.gz', 'wt', encoding='utf8', newline='') as f:
            csv.writer(f).writerows([['header'], *([c, f'Closed Term Plan - {plan} Plan - Growth', '', '', f'INF00000000{c}', '', amc, category, *days] for c, plan in ((1, 'Regular'), (2, 'Direct')))])
        amfi_store.build(root, log=lambda m: None)
        with closing(open_store(root / 'data/amfi.sqlite')) as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT amfi_code,plan,option FROM series ORDER BY 1')], [(1, 'REGULAR', 'GROWTH'), (2, 'DIRECT', 'GROWTH')])

    def test_side_plans_never_become_the_main_growth_code(self):
        side = HEAD + ''.join(f'{c};{n};{p};Growth;;;{v + d};{iso(d)}\n' for d in range(120) for c, n, p, v in (
            (8, 'Alpha Short Term Fund - Segregated Portfolio 1 - Direct Plan - Growth', 'Direct Plan', 1), (9, 'Alpha Short Term Fund - Unclaimed Redemption - Direct Growth', 'Direct Plan', 100)))
        self.add(('nav', 'n.txt', self.nav()), ('nav', 's.txt', side), ('ter', 'ter_01-2024.xlsx', self.rows('Alpha Short Term Fund', CODE, range(120))))
        relink(self.conn)
        self.assertEqual([r[0] for r in self.conn.execute('SELECT amfi_code FROM series WHERE main=1 ORDER BY 1')], [1, 2])

    def test_leftover_codes_join_their_fund_and_the_live_code_is_main(self):
        old = HEAD + ''.join(f'{c};Alpha Low Duration Fund - Weekly Dividend;;Dividend;;;10;{iso(d)}\n' for d in range(20, 40) for c in (30,))
        ended = HEAD + ''.join(f'31;Alpha Short Term Fund;Direct Plan;Growth;;;{100 + d};{iso(d)}\n' for d in range(0, 60))
        self.add(('nav', 'n.txt', self.nav()), ('nav', 'o.txt', old), ('nav', 'e.txt', ended), ('ter', 'ter_01-2024.xlsx',
            self.rows('Alpha Low Duration Fund', CODE, range(100, 110)) + self.rows('Alpha Short Term Fund', CODE, range(110, 120))))
        relink(self.conn)
        self.assertEqual(self.one('SELECT scheme_id FROM series WHERE amfi_code=30')[0], 1)
        self.assertEqual([r[0] for r in self.conn.execute('SELECT amfi_code FROM series WHERE main=1 ORDER BY 1')], [1, 2])

    def test_rename_never_crosses_fund_houses(self):
        old = self.rows('Omega Income Plan', '', range(60))
        self.add(('nav', 'n.txt', self.nav()), ('ter', 'ter_01-2024.xlsx', old + self.rows('Alpha Short Term Fund', CODE, range(60, 120))))
        relink(self.conn)
        self.assertEqual(self.one("SELECT l.status FROM ter_link l JOIN ter_scheme t ON t.id=l.ter_scheme_id WHERE name='Omega Income Plan'")[0], 'unlinked')

    def test_labels(self):
        self.assertEqual(parent('Kotak Arbitrage Fund -Fortnightly - Payout of Income Distribution cum capital withdrawal option- Direct'), 'Kotak Arbitrage Fund')
        self.assertEqual(parent('UTI - Regular Savings Fund - Direct Plan - Growth'), 'UTI - Regular Savings Fund')
        self.assertEqual(parent('Fortis Fixed Term Plan - Series 13 Plan D'), 'Fortis Fixed Term Plan - Series 13 Plan D')
        self.assertEqual(parent('Nippon India Interval Fund-Monthly Interval Fund-Series-I'), 'Nippon India Interval Fund-Monthly Interval Fund-Series-I')
        self.assertEqual(trunk('SBI Liquid Fund - Institutional Weekly IDCW'), 'SBI Liquid Fund')
        self.assertGreater(alike('SBI-ETF Nifty 50', 'SBI Nifty 50 ETF'), alike('SBI-ETF Nifty 50', 'SBI Nifty Next 50 ETF') + .1)
        self.assertEqual(plan_word('ABC Regular Savings Fund', '', 'Growth'), '')
        self.assertEqual(plan_word('ABC Regular Savings Fund - Direct Plan - Growth', '', ''), 'DIRECT')
        self.assertEqual(plan_word('X', 'Direct Plan', 'Regular IDCW'), 'DIRECT')
        self.assertEqual(option_word('ABC Growth Fund - Dividend', ''), 'IDCW')
        self.assertEqual(option_word('ABC Growth Fund', ''), 'OTHER')
        self.assertEqual(option_word('ABC Fund', 'Cumulative'), 'GROWTH')
        self.assertEqual(option_word('ABC Small Cap Fund Direct Plan - IDCW', 'GROWTH'), 'IDCW')
        self.assertEqual(option_word('ABC Dividend Yield Fund', 'Growth'), 'GROWTH')
        self.assertEqual(option_word('ABC Liquid Fund - Unclaimed Dividend Plan', 'Growth'), 'GROWTH')
        self.assertEqual(plan_word('ABC Liquid Fund - Growth Direct', 'Regular Plan', 'Direct'), 'DIRECT')
        self.assertEqual(loose('ABC Fixed Term Plan Series - 152 (1452 DAYS)'), loose('ABC Fixed Term Plan Series 152'))
        self.assertNotEqual(numbers('DHFL Hybrid Fund - Series 11'), numbers('PGIM Hybrid Fund - Series 12'))
        self.assertEqual(numbers('HDFC FMP 1199 January 2017 (1)'), numbers('HDFC FMP 1199D January 2017 (1)'))
        self.assertTrue(houses('IDFC Bond Fund') & houses('Bandhan Bond Fund')); self.assertFalse(houses('Union Multi Cap Fund') & houses('JM Flexi Cap Fund'))
        self.assertEqual(core('Franklin Credit Risk Fund (No. of segregated portfolios-3)'), core('Franklin Credit Risk Fund'))
        self.assertEqual(frequency('Half Yearly IDCW'), 'half-yearly')
        self.assertEqual(clean_code('BFAM/O/D /GIL/24/07/0016'), 'BFAM/O/D/GIL/24/07/0016')
        self.assertEqual(clean_code('NSDL Code not allocated'), '')
        self.assertEqual(number('0.41000000000000003'), 41000000)


if __name__ == '__main__':
    unittest.main()
