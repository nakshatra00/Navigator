import json
import csv
import io
import sqlite3
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from navdb.core import connect, window
from navdb.web import APIError, bootstrap, export_data, funds, make_server, mutate, peer_detail


class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'frontend/dist').mkdir(parents=True)
        (self.root / 'frontend/dist/index.html').write_text('<!doctype html><title>Test workspace</title>')
        self.conn = connect(self.root)
        window(self.conn)
        self.conn.execute("INSERT INTO source_documents(id,path,url,sha256,retrieved_at,kind) VALUES(1,'data/raw/test.txt','https://example.invalid','hash','2026-11-16','test')")
        self.conn.execute("INSERT INTO amcs(id,name) VALUES(1,'Example AMC')")
        for i, name in [(1, 'Alpha Fund'), (2, 'Beta Fund')]:
            self.conn.execute('INSERT INTO funds(id,amc_id,identity_key,name,identity_basis,source_id) VALUES(?,1,?,?,?,1)', (i, name, name, 'test'))
            self.conn.execute("INSERT INTO plans(id,fund_id,plan_type) VALUES(?,?,'DIRECT')", (i, i))
            self.conn.execute("INSERT INTO nav_series(id,plan_id,amfi_code,source_name,option_name,option_type,scheme_type,classification_basis,source_id,source_row,representative) VALUES(?,?,?,?,'Growth','GROWTH','1','explicit_plan',1,1,1)", (i, i, str(100+i), name))
            for d, value in [('2026-10-16', '10.00'), ('2026-11-13', '11.00')]:
                self.conn.execute('INSERT INTO nav_observations VALUES(?,?,?,?,1,1)', (i, d, int(float(value)*100000000), value))
        self.conn.execute("INSERT INTO categories(id,name,origin) VALUES(1,'Equity','official')")
        self.conn.execute("INSERT INTO subcategories(id,category_id,name) VALUES(1,1,'Flexi Cap'),(2,1,'Large Cap')")
        self.conn.commit()
        self.server = None

    def tearDown(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
        self.conn.close()
        self.temp.cleanup()

    def change(self, method, path, data):
        with self.conn:
            return mutate(self.conn, method, path, data)

    def peer(self, name='My peers', sub=1):
        return self.change('POST', '/api/peers', {'name': name, 'subcategory_id': sub})['id']

    def test_bootstrap_reports_latest_updates_in_publication_chart(self):
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2026-11-16',1200000000,'12',1,1)")
        self.conn.execute("INSERT INTO settings(key,value) VALUES('latest_nav_date','2026-11-16')")
        self.conn.execute("""INSERT INTO expense_disclosures(plan_id,scope,observation_date,reference_basis,frequency,definition_version,total_ter_scaled,total_raw,source_id,source_row,raw_json,fingerprint)
            VALUES(1,'plan','2026-11-16','test','daily','test',0,'0',1,1,'{}','test-ter')""")
        data=bootstrap(self.conn)
        self.assertEqual(data['latest_nav_date'],'2026-11-16')
        self.assertEqual(data['latest_ter_date'],'2026-11-16')
        self.assertEqual(data['publication_range']['end'],'2026-11-16')
        self.assertEqual(data['publications'][-1],{'date':'2026-11-16','count':1})

    def start(self):
        self.server = make_server(self.root, 0)
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.01), daemon=True)
        self.thread.start()

    def request(self, method, path, body=None, headers=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        try:
            connection.request(method, path, json.dumps(body) if body is not None else None,
                               {'Content-Type': 'application/json', **(headers or {})})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_category_subcategory_crud_and_official_protection(self):
        category = self.change('POST', '/api/categories', {'name': 'Research'})
        sub = self.change('POST', '/api/subcategories', {'name': 'Core', 'category_id': category['id']})
        edited = self.change('PATCH', f'/api/subcategories/{sub["id"]}', {'name': 'Alternatives'})
        self.assertEqual(edited['name'], 'Alternatives')
        self.change('DELETE', f'/api/subcategories/{sub["id"]}', {})
        self.assertEqual(self.change('PATCH', f'/api/subcategories/{sub["id"]}', {'archived': False})['archived'], 0)
        self.change('DELETE', f'/api/categories/{category["id"]}', {})
        with self.assertRaises(APIError): self.change('POST', '/api/peers', {'name': 'Blocked', 'subcategory_id': sub['id']})
        self.change('PATCH', f'/api/categories/{category["id"]}', {'name': 'Updated research', 'archived': False})
        for resource in ['categories', 'subcategories']:
            with self.assertRaises(APIError): self.change('PATCH', f'/api/{resource}/1', {'name': 'Overwrite official'})
            with self.assertRaises(APIError): self.change('DELETE', f'/api/{resource}/1', {})

    def test_peer_crud_and_reversible_archive(self):
        peer = self.peer()
        updated = self.change('PATCH', f'/api/peers/{peer}', {'name': 'Updated', 'description': 'Curated', 'subcategory_id': 2})
        self.assertEqual(updated['subcategory_id'], 2)
        self.assertEqual(updated['description'], 'Curated')
        self.assertEqual(self.change('DELETE', f'/api/peers/{peer}', {})['archived'], 1)
        self.assertEqual(self.change('PATCH', f'/api/peers/{peer}', {'archived': False})['archived'], 0)
        self.assertGreater(self.conn.execute('SELECT COUNT(*) FROM audit_events').fetchone()[0], 0)

    def test_atomic_bulk_add_and_cross_subcategory_membership(self):
        a, b = self.peer('A', 1), self.peer('B', 2)
        self.change('POST', '/api/memberships', {'peer_set_id': a, 'fund_ids': [2], 'valid_from': '2026-10-16'})
        with self.assertRaises(sqlite3.IntegrityError):
            self.change('POST', '/api/memberships', {'peer_set_id': a, 'fund_ids': [1, 2], 'valid_from': '2026-10-16'})
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM peer_set_memberships WHERE fund_id=1').fetchone()[0], 0)
        self.change('POST', '/api/memberships', {'peer_set_id': b, 'fund_ids': [2], 'valid_from': '2026-10-16'})
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM peer_set_memberships WHERE fund_id=2').fetchone()[0], 2)

    def test_membership_dates_history_edit_and_end(self):
        peer = self.peer()
        membership = self.change('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [1], 'valid_from': '2026-10-16'})['ids'][0]
        self.change('PATCH', f'/api/memberships/{membership}', {'valid_to': '2026-11-10', 'reason': 'Review'})
        self.assertEqual(peer_detail(self.conn, peer, {'as_of': '2026-11-09'})['memberships'][0]['active'], 1)
        self.assertEqual(peer_detail(self.conn, peer, {'as_of': '2026-11-10'})['memberships'][0]['active'], 0)
        with self.assertRaises(APIError): self.change('DELETE', f'/api/memberships/{membership}', {'on': '2026-10-16'})
        self.change('DELETE', f'/api/memberships/{membership}', {'on': '2026-11-01'})
        self.assertEqual(self.conn.execute('SELECT valid_to FROM peer_set_memberships').fetchone()[0], '2026-11-01')

    def test_invalid_dates_and_names_are_rejected(self):
        for name in ['', '  ', 12, 'x'*201]:
            with self.assertRaises(APIError): self.change('POST', '/api/categories', {'name': name})
        peer = self.peer()
        for day in ['2026-02-30', '20261101', 'hello', None]:
            with self.assertRaises(APIError): self.change('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [1], 'valid_from': day})
        with self.assertRaises(APIError): self.change('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [1, 1], 'valid_from': '2026-10-16'})

    def test_fund_search_pagination_asof_and_empty_results(self):
        result = funds(self.conn, {'q': 'Alpha', 'as_of': '2026-10-31', 'limit': '1'})
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['items'][0]['latest_nav'], '10.00')
        self.assertEqual(funds(self.conn, {'q': "'; DROP TABLE funds; --"})['total'], 0)
        self.assertEqual(funds(self.conn, {'page': '2', 'limit': '1'})['items'][0]['name'], 'Beta Fund')
        self.assertEqual(funds(self.conn, {'q': 'No such fund'})['items'], [])
        self.assertEqual([f['name'] for f in funds(self.conn, {'q': 'fund alpha'})['items']], ['Alpha Fund'])
        self.assertEqual([f['name'] for f in funds(self.conn, {'q': 'example alpha'})['items']], ['Alpha Fund'])
        self.assertEqual([f['name'] for f in funds(self.conn, {'q': '101'})['items']], ['Alpha Fund'])
        self.assertEqual([f['name'] for f in funds(self.conn, {'q': 'alpha 101'})['items']], ['Alpha Fund'])
        self.assertEqual(funds(self.conn, {'q': '%'})['total'], 0)

    def test_custom_assignments_and_growth_representative(self):
        cat = self.change('POST', '/api/categories', {'name': 'Research'})['id']
        sub = self.change('POST', '/api/subcategories', {'name': 'Core', 'category_id': cat})['id']
        assignment = self.change('POST', '/api/classifications', {'fund_id': 1, 'subcategory_id': sub})['id']
        self.change('DELETE', f'/api/classifications/{assignment}', {})
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM fund_classifications').fetchone()[0], 0)
        with self.assertRaises(APIError): self.change('POST', '/api/classifications', {'fund_id': 1, 'subcategory_id': 1})
        self.change('PUT', '/api/representatives/1', {})
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM audit_events WHERE action='representative'").fetchone()[0], 1)

    def test_http_security_static_and_bootstrap(self):
        self.start()
        status, headers, body = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn('frame-ancestors', headers['Content-Security-Policy'])
        status, _, body = self.request('GET', '/api/bootstrap')
        token = json.loads(body)['csrf_token']
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(self.request('GET', '/api/security-token')[2])['csrf_token'], token)
        self.assertEqual(json.loads(self.request('POST', '/api/categories', {'name': 'No token'})[2])['code'], 'TOKEN_RENEWAL_REQUIRED')
        self.assertEqual(self.request('POST', '/api/categories', {'name': 'No token'})[0], 403)
        self.assertEqual(self.request('POST', '/api/categories', {'name': 'Cross origin'}, {'X-Navdb-Token': token, 'Origin': 'https://example.com'})[0], 403)
        self.assertEqual(self.request('GET', '/api/bootstrap', headers={'Host': 'evil.example'})[0], 403)
        self.assertEqual(self.request('GET', '/%2e%2e/data/nav.sqlite')[0], 404)
        self.assertEqual(self.request('POST', '/api/categories', {'name': 'Good'}, {'X-Navdb-Token': token})[0], 201)
        self.assertEqual(self.request('DELETE', '/api/funds/1', {}, {'X-Navdb-Token': token})[0], 404)

    def test_http_bulk_conflict_rolls_back_and_export_honors_dates(self):
        peer = self.peer()
        self.change('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [1], 'valid_from': '2026-11-01'})
        self.start()
        _, _, raw = self.request('GET', '/api/bootstrap')
        token = json.loads(raw)['csrf_token']
        status, _, _ = self.request('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [2, 1], 'valid_from': '2026-10-16'}, {'X-Navdb-Token': token})
        self.assertEqual(status, 409)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM peer_set_memberships').fetchone()[0], 1)
        status, headers, raw = self.request('GET', f'/api/export?peer_id={peer}&dataset=nav')
        self.assertEqual(status, 200)
        self.assertIn('attachment', headers['Content-Disposition'])
        self.assertIn(b'2026-11-13', raw)
        self.assertNotIn(b'2026-10-16', raw)

    def test_nav_download_defaults_and_filename(self):
        peer = self.peer('Debt / Gilt')
        self.conn.execute("INSERT INTO nav_observations VALUES(1,'2027-04-30',1200000000,'12',1,1)")
        self.assertEqual(bootstrap(self.conn)['nav_export_start'], '2027-02-28')
        for dataset in ('nav', 'nav_matrix'):
            _, name = export_data(self.conn, {'peer_id': str(peer), 'dataset': dataset})
            self.assertEqual(name, 'Debt _ Gilt_NAV_2027-02-28_to_2027-04-30.csv')

    def test_nav_matrix_dates_isins_and_membership_modes(self):
        peer = self.peer()
        self.change('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [1], 'valid_from': '2026-11-01'})
        self.change('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [2], 'valid_from': '2026-10-16', 'valid_to': '2026-11-01'})
        self.conn.execute("INSERT INTO identifiers(series_id,kind,value,role,source_id) VALUES(1,'ISIN','INFTEST00001','growth_or_payout',1)")
        def matrix(mode):
            data,_ = export_data(self.conn, {'peer_id':str(peer),'dataset':'nav_matrix','start':'2026-10-16','end':'2026-11-13','membership':mode,'as_of':'2026-11-13'})
            return list(csv.reader(io.StringIO(data.decode('utf-8-sig'))))
        self.assertEqual(matrix('fixed'), [['Date','Alpha Fund'],['ISIN','INFTEST00001'],['AMFI code','101'],['2026-10-16','10.00'],['2026-11-13','11.00']])
        self.assertEqual(matrix('historical'), [['Date','Alpha Fund','Beta Fund'],['ISIN','INFTEST00001',''],['AMFI code','101','102'],['2026-10-16','','10.00'],['2026-11-13','11.00','']])
        with self.assertRaises(APIError): export_data(self.conn, {'peer_id':str(peer),'dataset':'nav_matrix','start':'2026-11-14','end':'2026-11-13'})

    def test_api_does_not_modify_imported_observations(self):
        original = [tuple(r) for r in self.conn.execute('SELECT * FROM nav_observations ORDER BY 1,2')]
        peer = self.peer()
        self.change('POST', '/api/memberships', {'peer_set_id': peer, 'fund_ids': [1, 2], 'valid_from': '2026-10-16'})
        self.change('DELETE', f'/api/peers/{peer}', {})
        self.assertEqual(original, [tuple(r) for r in self.conn.execute('SELECT * FROM nav_observations ORDER BY 1,2')])


if __name__ == '__main__': unittest.main()

