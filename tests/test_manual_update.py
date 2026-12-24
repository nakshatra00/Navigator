import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from navdb.core import connect,window
from navdb.manual_update import update
from navdb.reporting import validate
from test_navdb import write_xlsx


class ManualUpdateTests(unittest.TestCase):
    def test_fresh_source_snapshots_are_idempotent_and_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);conn=connect(root);window(conn)
            original=['Scheme Code;NAV Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date',
                      'Open Ended Schemes ( Equity Scheme - Flexi Cap Fund )','Example Mutual Fund',
                      '100;Example Fund Direct Growth;Direct Plan;Growth;INF100;;10;16-Nov-2026']
            current=['Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date',
                     'Open Ended Schemes ( Equity Scheme - Flexi Cap Fund )','Example Mutual Fund',
                     '100;INF100;;Example Fund;Direct Plan;Growth;10;16-Nov-2026']
            def fake_fetch(url,path):
                path.parent.mkdir(parents=True,exist_ok=True)
                if path.name=='nav_current.txt':path.write_text('\n'.join(current),encoding='utf8')
                elif path.name=='nav_history_1.txt':path.write_text('\n'.join(original),encoding='utf8')
                elif path.name.startswith('nav_history_'):path.write_text(original[0],encoding='utf8')
                else:
                    serial=str((date(2026,11,16)-date(1899,12,30)).days)
                    write_xlsx(path,[['NSDL Scheme Code','Scheme Name','Scheme Type','Scheme Category','TER Date','Direct Plan - Base TER (%)','Direct Plan - Total TER (%)'],['','Example Fund','Open Ended','Equity',serial,'0','0']])
            with patch('navdb.manual_update.fetch',side_effect=fake_fetch),patch('navdb.manual_update.india_today',return_value=date(2026,11,17)):
                a=update(conn,root,start='2026-11-16',end='2026-11-17')
                b=update(conn,root,start='2026-11-16',end='2026-11-17')
            self.assertEqual(a['status'],'finished');self.assertEqual(b['status'],'finished')
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0],1)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM expense_disclosures').fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT value FROM settings WHERE key='latest_nav_date'").fetchone()[0],'2026-11-16')
            self.assertNotEqual(a['run_id'],b['run_id'])
            self.assertTrue(validate(conn,root)['passed'])
            conn.close()

    def test_future_and_too_wide_ranges_are_rejected_before_downloading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);conn=connect(root);window(conn)
            with patch('navdb.manual_update.india_today',return_value=date(2026,11,17)):
                with self.assertRaisesRegex(ValueError,'future'):update(conn,root,end='2026-11-18')
                with self.assertRaisesRegex(ValueError,'90'):update(conn,root,start='2026-01-01',end='2026-11-17')
            conn.close()

    def test_download_failures_return_partial_and_release_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);conn=connect(root);window(conn)
            with patch('navdb.manual_update.fetch',side_effect=OSError('offline')),patch('navdb.manual_update.india_today',return_value=date(2026,11,17)):
                result=update(conn,root,start='2026-11-16',end='2026-11-17')
            self.assertEqual(result['status'],'partial')
            self.assertTrue(result['errors'])
            self.assertFalse((root/'data/manual_update.lock').exists())
            self.assertTrue((root/result['report']).exists())
            conn.close()
