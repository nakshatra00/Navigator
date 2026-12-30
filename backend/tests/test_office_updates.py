import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import httpx

from navdb.api import create_app
from navdb.core import connect, window
from navdb.manual_update import update_lock
from navdb.reporting import validate
from test_navdb import write_xlsx

NAV = b"""Scheme Code;Scheme Name;Plan;Option;Net Asset Value;Date
Open Ended Schemes ( Equity Scheme - Flexi Cap Fund )
Example Mutual Fund
100;Example Fund;Direct Plan;Growth;10;16-Nov-2026
"""


class OfficeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = connect(self.root)
        self.addCleanup(self.db.close)
        window(self.db)
        today = patch('navdb.manual_update.india_today', return_value=date(2026,11,17))
        today.start()
        self.addCleanup(today.stop)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(self.root)),
                                        base_url='http://127.0.0.1:9000')
        self.addAsyncCleanup(self.client.aclose)
        token = (await self.client.get('/api/security-token')).json()['csrf_token']
        self.client.headers['x-navdb-token'] = token
        workbook = self.root / 'sample.xlsx'
        serial = str((date(2026,11,16)-date(1899,12,30)).days)
        write_xlsx(workbook, [['NSDL Scheme Code','Scheme Name','TER Date','Direct Plan - Total TER (%)'],
                              ['', 'Example Fund', serial, '0.75']])
        self.ter = workbook.read_bytes()

    async def upload(self, source, data):
        response = await self.client.post('/api/updates/upload', content=data,
                                          headers={'content-type':'application/octet-stream', 'x-files':json.dumps([[source, len(data)]])})
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_upload_repeat_and_validate(self):
        # Simulate an office database transferred before the lookup index existed.
        self.db.execute('DROP INDEX IF EXISTS issue_kind_entity_idx')
        for kind, data in [('nav', NAV), ('ter', self.ter)]:
            first = await self.upload(kind, data)
            self.assertEqual(first['summary'][kind]['added'], 1)
            repeat = await self.upload(kind, data)
            self.assertEqual(repeat['summary'][kind]['added'], 0)
        self.assertTrue(validate(self.db, self.root)['passed'])
        plan = self.db.execute("EXPLAIN QUERY PLAN UPDATE data_issues SET status='resolved' "
                               "WHERE kind='fund_identity_missing' AND entity=?", ('100',)).fetchall()
        self.assertTrue(any('issue_kind_entity_idx' in row[3] for row in plan))
        self.assertEqual((await self.client.get('/api/updates')).json()['history'][0]['status'], 'finished')

    async def test_hsbc_missing_labels_require_code_and_isin(self):
        data = b"""Scheme Code;ISIN Div Payout/ISIN Growth;Scheme Name;Plan;Option;Net Asset Value;Date
Open Ended Schemes ( Income/Debt Oriented Schemes - Short Term Fund )
HSBC Mutual Fund
151067;INF917K01IQ4;HSBC Short Term Fund;;;30.1779;16-Nov-2026
151065;INF917K01CL8;HSBC Short Term Fund;;;28.3255;16-Nov-2026
"""
        self.assertEqual((await self.upload('nav', data))['summary']['nav']['added'], 1)
        result = (await self.client.get('/api/funds', params={'q':'HSBC Short Duration'})).json()
        self.assertEqual(result['items'][0]['latest_nav'], '30.1779')
        bad = data.replace(b'INF917K01IQ4', b'INF917K01CL8')
        self.assertEqual((await self.upload('nav', bad))['failed'], ['nav'])

    async def test_invalid_uploads_and_lock(self):
        self.assertEqual((await self.upload('nav', NAV.replace(b'2026', b'2099')))['failed'], ['nav'])
        for files, data in ([['x', 3]], b'abc'), ([['x', 0]], b''), ([['x', 9]], b'abc'), ([['x', 65 * 1024**2]], b'abc'), ([], b''):
            response = await self.client.post('/api/updates/upload', content=data, headers={'content-type':'application/octet-stream', 'x-files':json.dumps(files)})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM source_documents').fetchone()[0], 0)
        with update_lock(self.root, 'busy'):
            response = await self.client.post('/api/updates/run/all', json={})
            self.assertEqual(response.status_code, 409)
            self.assertEqual((await self.client.get('/api/updates')).json()['active'], 'busy')

    async def test_partial_failures_and_retry(self):
        def fake(url, path):
            if path.name.startswith(failing):
                raise OSError('offline')
            path.write_bytes(self.ter if path.suffix == '.xlsx' else NAV)

        with patch('navdb.manual_update.fetch', side_effect=fake):
            failing = 'ter'
            first = (await self.client.post('/api/updates/run/all', json={})).json()
            self.assertEqual(first['failed'], ['ter'])
            self.assertEqual(first['nav']['inserted'], 1)
            failing = 'nav'
            second = (await self.client.post('/api/updates/run/all', json={})).json()
            self.assertEqual(second['failed'], ['nav'])
            self.assertEqual(second['summary']['ter']['added'], 1)
            retry = (await self.client.post('/api/updates/run/ter', json={})).json()
            self.assertEqual(retry['failed'], [])
            self.assertEqual(list(retry['summary']), ['ter'])
            self.assertEqual(retry['summary']['ter']['added'], 0)
