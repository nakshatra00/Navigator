import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

import httpx

from navdb import core, workspace
from navdb.amfi_link import relink
from navdb.amfi_load import open_store
from navdb.api import create_app
from navdb.transfer import CURRENT, adopt, backup, counts, export
from test_amfi_store import CODE, HEAD, Store, iso, workbook


class Workspace(Store):
    """The app on a small AMFI database: Alpha (codes 1-4) and Beta (codes 11-14), 120 days from 1 January 2024."""

    def setUp(self):
        super().setUp(); self.conn.close(); self.opened = []
        (self.root / 'data').mkdir()
        self.conn = open_store(self.root / 'data/amfi.sqlite')
        self.add(('nav', 'n.txt', self.nav()), ('nav', 'b.txt', self.nav('Beta Short Term Fund', start=11, ter=(1.2, .5))),
                 ('ter', 'ter_01-2024.xlsx', self.rows('Alpha Short Term Fund', CODE, range(120)) + self.rows('Beta Short Term Fund', 'ALPH/O/D/STF/10/01/0002', range(120), 1.2, .5)))
        relink(self.conn)

    def earlier(self, code='11', choice=None):
        """A nav.sqlite with a peer set of two funds, whose ids differ from the new ones."""
        with closing(core.connect(self.root)) as c, c:
            c.execute("INSERT INTO source_documents(id,path,url,sha256,retrieved_at,kind) VALUES(1,'x','x','x','x','x')")
            c.execute("INSERT INTO amcs(id,name) VALUES(1,'Alpha')")
            for i, series in ((501, '2'), (502, code)):
                c.execute("INSERT INTO funds(id,amc_id,identity_key,name,identity_basis,source_id) VALUES(?,1,?,?,'t',1)", (i, str(i), f'Old {i}'))
                c.execute("INSERT INTO plans(id,fund_id,plan_type) VALUES(?,?,'DIRECT')", (i, i))
                c.execute("""INSERT INTO nav_series(id,plan_id,amfi_code,source_name,option_name,option_type,scheme_type,classification_basis,source_id,source_row,representative)
                    VALUES(?,?,?,'n','Growth','GROWTH','1','t',1,1,1)""", (i + 100, i, series))
            c.execute("INSERT INTO categories(id,name,origin) VALUES(3,'Debt Scheme','official'),(4,'Mine','custom')")
            c.execute("INSERT INTO subcategories(id,category_id,name) VALUES(7,3,'Short Term Fund'),(8,4,'Own')")
            c.execute("INSERT INTO fund_classifications(fund_id,subcategory_id,observed_date) VALUES(501,7,'2024-01-01'),(502,8,'2024-01-01')")
            c.execute("INSERT INTO peer_sets(id,subcategory_id,name) VALUES(5,7,'Set')")
            c.execute("INSERT INTO peer_set_memberships(id,peer_set_id,fund_id,valid_from,valid_to) VALUES(9,5,501,'2024-01-01',NULL),(10,5,502,'2024-01-01','2024-04-01')")
            c.execute("INSERT INTO comparison_snapshots VALUES(1,5,'x','2024-03-01','v','{}',?)", (json.dumps({'signature': 's', 'funds': [{'fund_id': 502, 'series_id': 602, 'amfi_code': code}]}),))
            c.execute("INSERT INTO comparison_results VALUES(1,502,602,'2024-01-01','{}')")
            c.execute("INSERT INTO anchor_dates VALUES(1,'Day','2024-01-05',0,'x','x')")
            c.execute("INSERT INTO settings VALUES('start','2024-01-01'),('latest_nav_date','2020-01-01')")

    def tearDown(self):
        for c in self.opened: c.close()
        super().tearDown()

    def open(self):
        c = workspace.connect(self.root); self.opened.append(c); return c

    def test_saved_work_moves_to_the_same_funds(self):
        self.earlier('12')
        before = (self.root / 'data/nav.sqlite').read_bytes()
        c = self.open()
        self.assertEqual([tuple(r) for r in c.execute('SELECT id,peer_set_id,fund_id,valid_from,valid_to,amfi_code FROM peer_set_memberships')],
                         [(9, 5, 1, '2024-01-01', None, 2), (10, 5, 11, '2024-01-01', '2024-04-01', 12)])
        self.assertEqual([tuple(r) for r in c.execute('SELECT fund_id,subcategory_id FROM fund_classifications ORDER BY 1,2')], [(1, 7), (11, 7), (11, 8)])
        self.assertEqual(c.execute('SELECT name FROM anchor_dates').fetchone()[0], 'Day')
        self.assertEqual([r[0] for r in c.execute('SELECT key FROM settings')], ['start'])
        row = c.execute('SELECT * FROM comparison_snapshots').fetchone()
        shown = workspace.snapshot_result(c, row)
        self.assertEqual((shown['funds'][0]['fund_id'], shown['funds'][0]['series_id'], shown['signature']), (11, 12, 's'))
        self.assertEqual(json.loads(row['result_json'])['funds'][0]['fund_id'], 502)      # stored bytes stay as they were
        self.assertEqual((self.root / 'data/nav.sqlite').read_bytes(), before)

    def test_saved_fund_that_amfi_data_lacks_stops_the_move(self):
        self.earlier('999')
        with self.assertRaisesRegex(ValueError, 'Old 502'): workspace.connect(self.root)
        with closing(sqlite3.connect(self.root / 'data/workspace.sqlite')) as c: self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 0)

    def test_members_follow_their_fund_when_schemes_are_regrouped(self):
        self.earlier('12'); self.open().close()
        # AMFI adds an older code to Beta, so its lowest code, and so its id, changes. Then both funds become one.
        self.conn.execute('PRAGMA foreign_keys=OFF')
        def move(old, new, stamp):
            self.conn.execute('UPDATE scheme SET id=? WHERE id=?', (new, old)) if new != 1 else self.conn.execute('DELETE FROM scheme WHERE id=?', (old,))
            self.conn.execute('UPDATE series SET scheme_id=? WHERE scheme_id=?', (new, old)); self.conn.execute('UPDATE ter_link SET scheme_id=? WHERE scheme_id=?', (new, old))
            self.conn.execute("UPDATE build_info SET value=? WHERE key='linked_at'", (stamp,)); self.conn.commit()
        move(11, 10, 'a'); c = self.open()
        self.assertEqual(c.execute('SELECT fund_id FROM peer_set_memberships WHERE id=10').fetchone()[0], 10)
        self.assertEqual(c.execute('SELECT fund_id FROM fund_classifications WHERE subcategory_id=8').fetchone()[0], 10)
        move(10, 1, 'b'); c = self.open()
        self.assertEqual([tuple(r) for r in c.execute('SELECT fund_id,valid_from,valid_to FROM peer_set_memberships')], [(1, '2024-01-01', None)])
        self.assertEqual(c.execute("SELECT count(*) FROM audit_events WHERE action='memberships_joined'").fetchone()[0], 1)

    def test_missing_or_unfinished_amfi_database_is_an_error(self):
        self.open().close(); self.conn.execute('DELETE FROM build_info'); self.conn.commit()
        with self.assertRaisesRegex(ValueError, 'not complete'): workspace.connect(self.root)
        self.conn.close(); (self.root / 'data/amfi.sqlite').unlink()
        with self.assertRaisesRegex(ValueError, 'missing'): workspace.connect(self.root)
        self.conn = open_store(self.root / 'x.sqlite')

    def test_readers_keep_the_old_schemes_until_relinking_finishes(self):
        c = self.open(); seen = []
        with mock.patch('navdb.amfi_link.Links.exact', side_effect=lambda: seen.append(c.execute('SELECT count(*) FROM funds').fetchone()[0]) or 1 / 0):
            with self.assertRaises(ZeroDivisionError): relink(self.conn)
        self.conn.rollback()
        self.assertEqual((seen, self.one('SELECT count(*) FROM scheme')[0]), ([2], 2))

    def test_a_failed_load_leaves_nothing_marked_as_loaded(self):
        before = self.one('SELECT count(*) FROM source_file')
        with mock.patch('navdb.amfi_load.merge', side_effect=OSError('disk full')):
            with self.assertRaises(OSError): self.add(('nav', 'late.txt', self.nav(days=range(120, 125))))
        self.conn.rollback(); self.assertEqual(self.one('SELECT count(*) FROM source_file'), before)
        self.assertEqual(self.add(('nav', 'late.txt', self.nav(days=range(120, 125))))['nav_added'], 20)

    def test_office_copy_holds_both_databases(self):
        self.earlier('12'); (self.root / 'data/raw').mkdir()
        for name in ('n.txt', 'b.txt', 'ter_01-2024.xlsx'):
            (self.root / name).rename(self.root / 'data/raw' / name); self.conn.execute("UPDATE source_file SET path='data/raw/'||path WHERE path=?", (name,))
        self.conn.commit()
        for name in ('office.mjs', 'package.json', 'requirements-lock.txt', 'navdb.ps1', 'README.md', 'README-CMD.md', '.gitignore'): (self.root / name).write_text('x')
        export(self.root)
        copy = next((self.root / 'reports').glob('NAV-Office-*'))
        self.assertEqual(json.loads((copy / 'transfer.json').read_text())['counts']['workspace.sqlite']['peer_set_memberships'], 2)
        self.assertFalse((copy / 'data/nav.sqlite').exists())

    def test_shared_saved_work_only_starts_a_folder_without_its_own(self):
        self.earlier('12'); self.open().close()
        clone = self.root / 'clone'; (clone / 'data').mkdir(parents=True); backup(self.root / 'data/amfi.sqlite', clone / 'data/amfi.sqlite')
        saved = workspace.save_shared(self.root); (clone / 'saved-work').mkdir(); (clone / 'saved-work/workspace.sqlite').write_bytes(saved.read_bytes())
        names = lambda c: [r[0] for r in c.execute('SELECT name FROM peer_sets')]
        with closing(workspace.connect(clone)) as c:
            self.assertTrue(names(c)); c.execute("UPDATE peer_sets SET name='Mine'"); c.commit()
        with closing(workspace.connect(clone)) as c: self.assertEqual(names(c), ['Mine'])
        self.assertEqual((clone / 'saved-work/workspace.sqlite').read_bytes(), saved.read_bytes())

    def test_a_new_server_folder_keeps_the_servers_saved_work(self):
        self.earlier('12'); self.open().close()
        def package(name):
            root = self.root / name; (root / 'data').mkdir(parents=True)
            backup(self.root / 'data/amfi.sqlite', root / 'data/amfi.sqlite')
            backup(self.root / 'data/workspace.sqlite', root / 'data/workspace-from-other-pc.sqlite')
            with closing(sqlite3.connect(root / 'data/workspace-from-other-pc.sqlite')) as db: db.execute("UPDATE peer_sets SET name='Other PC'"); db.commit()
            with closing(sqlite3.connect(root / 'data/amfi.sqlite')) as db: (root / 'server.json').write_text(json.dumps(counts(db, CURRENT['amfi.sqlite'][0])))
            return root
        old = self.root / 'old'; (old / 'data').mkdir(parents=True); (old / 'data/nav.sqlite').write_bytes((self.root / 'data/nav.sqlite').read_bytes())
        first = package('first'); names, _ = adopt(first, old)
        self.assertTrue(names); self.assertNotIn('Other PC', names)
        self.assertFalse((old / 'data/workspace.sqlite').exists())
        with closing(sqlite3.connect(first / 'data/workspace.sqlite')) as db: db.execute("UPDATE peer_sets SET name='Renamed on the server'"); db.commit()
        self.assertEqual(adopt(package('second'), first)[0], ['Renamed on the server'])
        third = package('third')
        with self.assertRaisesRegex(ValueError, 'No NAVigator data'): adopt(third, self.root / 'nowhere')
        self.assertEqual(adopt(third)[0], ['Other PC'])
        with self.assertRaisesRegex(ValueError, 'already set up'): adopt(third)


class WorkspaceAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.base = Workspace(); self.base.setUp(); self.addCleanup(self.base.doCleanups); self.addCleanup(self.base.tearDown)
        self.base.earlier('12'); self.root = self.base.root
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(self.root)), base_url='http://127.0.0.1:9000')
        self.addAsyncCleanup(self.client.aclose)
        self.client.headers['x-navdb-token'] = (await self.client.get('/api/security-token')).json()['csrf_token']

    async def get(self, path, **params):
        r = await self.client.get(path, params=params); self.assertEqual(r.status_code, 200, r.text); return r.json()

    async def test_pages(self):
        b = await self.get('/api/bootstrap')
        self.assertEqual((b['stats']['funds'], b['stats']['nav_series'], b['stats']['nav_observations'], b['stats']['expense_disclosures'], b['latest_nav_date'], b['latest_ter_date']),
                         (2, 4, 480, 240, '2024-04-29', '2024-04-29'))
        f = await self.get('/api/funds', q='beta')
        self.assertEqual([(i['id'], i['latest_ter'], i['official_subcategory']) for i in f['items']], [(11, '0.5', 'Short Term Fund')])
        d = await self.get('/api/funds/11')
        self.assertEqual([s['amfi_code'] for s in d['series']], ['12', '14'])
        self.assertEqual([(c['source_label'], c['raw_value']) for c in d['expenses'][0]['components']][-1], ('Direct Plan - Total TER (%)', '0.5'))
        self.assertTrue(d['expenses'][0]['source_url'].startswith('https://www.amfiindia.com/api/'))
        self.assertEqual(len(await self.get('/api/nav', series_id=12)), 120)
        self.assertEqual((await self.client.get('/api/nav', params={'series_id': 1})).status_code, 404)      # Regular plans stay out of the app for now
        self.assertEqual((await self.get('/api/peers/5/comparisons/1'))['result']['funds'][0]['fund_id'], 11)
        self.assertEqual((await self.get('/api/funds', peer_id=5, as_of='2024-03-01'))['items'][-1]['amfi_code'], '12')
        self.assertEqual((await self.get('/api/issues'))['total'], b['stats']['open_issues'])
        with closing(sqlite3.connect(self.root / 'data/amfi.sqlite')) as c, c: c.execute("INSERT INTO nav_revision VALUES(12,'2024-03-01',1050000000,1,7)")
        issue = (await self.get('/api/issues', kind='nav_revised_by_amfi'))['items'][0]
        self.assertEqual(issue['detail'], '2024-03-01: earlier value 10.5 was later replaced'); self.assertIn('(12)', issue['entity'])
        matrix = (await self.client.get('/api/export', params={'peer_id': 5, 'dataset': 'nav_matrix', 'as_of': '2024-03-01'})).text
        self.assertIn('AMFI code,2,12', matrix)

    async def test_compare_save_and_edit(self):
        body = {'end_date': '2024-03-29', 'anchors': [{'key': '1M', 'anchor_date': '2024-02-29'}]}
        r = (await self.client.post('/api/peers/5/comparisons/calculate', json=body)).json()
        self.assertEqual([(f['fund_id'], round(f['periods'][0]['average_ter_pct'], 6), f['periods'][0]['rank']) for f in r['funds']], [(1, .4, 1), (11, .5, 2)])
        saved = await self.client.post('/api/peers/5/comparisons', json=body | {'expected_signature': r['signature']})
        self.assertEqual(saved.status_code, 201, saved.text)
        stored = (await self.get(f"/api/peers/5/comparisons/{saved.json()['id']}"))['result']
        for fund in stored['funds']: self.assertTrue(fund['periods'][0]['ter_coverage'].pop('segments'))     # kept when saved, left out of the live result
        self.assertEqual(stored, r)
        peer = (await self.client.post('/api/peers', json={'name': 'New', 'subcategory_id': 7})).json()['id']
        self.assertEqual((await self.client.post('/api/memberships', json={'peer_set_id': peer, 'fund_ids': [1, 11], 'valid_from': '2024-01-01'})).status_code, 201)
        self.assertEqual((await self.client.post('/api/memberships', json={'peer_set_id': peer, 'fund_ids': [1], 'valid_from': '2024-02-01'})).status_code, 409)
        self.assertEqual((await self.client.post('/api/memberships', json={'peer_set_id': peer, 'fund_ids': [77], 'valid_from': '2024-02-01'})).status_code, 404)
        with closing(workspace.connect(self.root)) as c:
            self.assertEqual([r[0] for r in c.execute('SELECT amfi_code FROM peer_set_memberships WHERE peer_set_id=? ORDER BY 1', (peer,))], [2, 12])
        self.assertEqual((await self.client.put('/api/representatives/2', json={})).status_code, 200)
        self.assertEqual((await self.client.put('/api/representatives/4', json={})).status_code, 400)
        with closing(workspace.connect(self.root)) as c: self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM growth_choice')], [(2, 1)])
        self.assertEqual([s['representative'] for s in (await self.get('/api/funds/1'))['series']], [1, 0])

    async def test_api_page_describes_every_call_and_stays_on_this_computer(self):
        spec = await self.get('/openapi.json')          # raises when a call has no description
        self.assertIn('/api/memberships/{membership_id}', spec['paths']); self.assertNotIn('/api/{resource}', spec['paths'])
        page = await self.client.get('/docs'); self.assertEqual(page.status_code, 200); self.assertNotIn('//', page.text.replace('<!doctype', ''))
        for name in ('swagger-ui-bundle.js', 'swagger-ui.css', 'start.js'): self.assertEqual((await self.client.get('/docs/files/' + name)).status_code, 200)
        for path in ('/docs', '/openapi.json', '/docs/files/start.js'): self.assertEqual((await self.client.get(path, headers={'x-shared-site': '1'})).status_code, 403)
        self.assertEqual(spec['paths']['/api/returns/calculate']['post']['requestBody']['content']['application/json']['example']['fund_ids'], [1, 11])
        self.assertFalse(any('example' in p for p in spec['paths']['/api/peers/{peer_id}']['delete']['parameters']))
        for path, calls in spec['paths'].items():       # the examples that only read run as they are
            if 'get' in calls and '{' not in path:
                params = {p['name']: p['example'] for p in calls['get'].get('parameters', ()) if 'example' in p}
                self.assertIn((await self.client.get(path, params=params)).status_code, (200, 400), path)

    async def test_upload_and_download_reach_the_new_database(self):
        text = HEAD + ''.join(f'{c};Alpha Short Term Fund;Direct Plan;Growth;;;200;{iso(125)}\n' for c in (2,))
        async def upload(*files):
            return (await self.client.post('/api/updates/upload', content=b''.join(files), headers={'content-type': 'application/octet-stream',
                'x-files': json.dumps([[f'file {i}', len(f)] for i, f in enumerate(files)])})).json()
        r = await upload(text.encode())
        self.assertEqual((r['errors'], r['summary']['nav']['added'], r['status']), ([], 1, 'finished'))
        b = await self.get('/api/bootstrap')           # one code of four has 5 May, so the data is complete only to 29 April
        self.assertEqual((b['latest_nav_date'], b['newest_nav_date']), ('2024-04-29', '2024-05-05'))
        self.assertEqual({d['kind'] for d in b['downloads']}, {'nav', 'ter', 'master'})
        self.assertTrue(all(d['page'].startswith('https://www.amfiindia.com/') and d['page'] != d['url'] for d in b['downloads']))
        self.assertEqual((await upload(text.encode()))['summary']['nav']['added'], 0)
        listing = (await self.client.get('/api/updates/files')).text.splitlines()
        self.assertEqual([line.split(' ', 1) for line in listing], [[d['kind'], d['url']] for d in b['downloads']])
        plain = await self.client.post('/api/updates/upload', content=text.encode(), headers={'accept': 'text/plain', 'content-type': 'application/octet-stream', 'x-files': json.dumps([['nav file 1', len(text)]])})
        self.assertEqual(plain.text, 'Done. New values: NAV 0.\n')
        self.assertIn('not an original AMFI', (await upload(text.encode(), b'not a report'))['error'])
        workbook(self.root / 'ter.xlsx', self.base.rows('Alpha Short Term Fund', CODE, range(121, 126)))
        listed = b'AMC,Code,Scheme Name,Type,Category,NAV Name,Min,Launch,Closure,ISIN\nAlpha,2,Alpha Short Term Fund,Open Ended,Debt,Alpha Short Term Fund,0,01-Jan-2024,,\n'
        r = await upload(text.replace('200', '202').replace(iso(125), iso(124)).encode(), (self.root / 'ter.xlsx').read_bytes(), listed)
        self.assertEqual((r['errors'], r['summary']['nav']['added'], r['summary']['ter']['added'], r['master'], r['start'], r['end']), ([], 1, 10, 1, '2024-05-01', '2024-05-05'))
        self.assertEqual((await upload(listed))['errors'], [])
        workbook(self.root / 'empty.xlsx', [])              # AMFI's TER file at the start of a month
        empty = (self.root / 'empty.xlsx').read_bytes()
        r = await upload(empty, text.encode())
        self.assertEqual((r['errors'], r['status']), ([], 'finished'))
        self.assertIn('No dated rows', (await upload(empty))['errors'][0])
        self.assertIn('No dated rows', (await upload(empty, empty))['errors'][0])
        future = text.replace(iso(125), '01-Jan-2099').encode()
        r = await upload(text.replace('200', '203').encode(), future)          # one bad file: nothing is loaded
        self.assertEqual((r['status'], r['summary']), ('partial', {}))
        with closing(workspace.connect(self.root)) as c: self.assertEqual(c.execute("SELECT value FROM amfi.nav WHERE amfi_code=2 AND day='2024-05-05'").fetchone()[0], 200 * 10**8)
        def fetch(url, path):
            if path.suffix == '.xlsx': raise RuntimeError('offline')
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == '.csv': raise RuntimeError('offline')
            path.write_text(text.replace('200', '201').replace(iso(125), iso(126)), encoding='utf8')
        from datetime import date
        with mock.patch('navdb.amfi_store.online', return_value=False), mock.patch('navdb.amfi_store.fetch') as unused:
            r = (await self.client.post('/api/updates/run/all', json={})).json()
        self.assertIn('another PC', r['errors'][0]); unused.assert_not_called()
        with mock.patch('navdb.amfi_store.online', return_value=True), mock.patch('navdb.amfi_store.fetch', fetch), mock.patch('navdb.amfi_store.time.sleep'), mock.patch('navdb.amfi_store.india_today', return_value=date(2024, 5, 8)), \
             mock.patch('navdb.manual_update.india_today', return_value=date(2024, 5, 8)):
            r = (await self.client.post('/api/updates/run/all', json={})).json()
        self.assertEqual((r['failed'], r['summary']['nav']['added'], r['status']), (['ter'], 1, 'partial'))
        self.assertEqual((await self.get('/api/updates'))['history'][0]['run_id'], r['run_id'])


for name in [n for n in dir(Store) if n.startswith('test')]: setattr(Workspace, name, None)      # inherited helpers only
del Store

if __name__ == '__main__': unittest.main()
