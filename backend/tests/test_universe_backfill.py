import gzip
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from navdb.backfill_universe import run, windows
from navdb.core import connect,window
from navdb.ingest import ingest_nav


class UniverseBackfillTests(unittest.TestCase):
    def test_windows_cover_range_once_per_type(self):
        items=list(windows('2025-12-01','2026-06-30'))
        for kind in (1,2,3):
            ranges=[(date.fromisoformat(a),date.fromisoformat(b)) for k,a,b in items if k==kind]
            self.assertEqual(ranges[0][1],date(2026,6,30))
            self.assertEqual(ranges[-1][0],date(2025,12,1))
            self.assertTrue(all((b-a).days<=89 for a,b in ranges))
            self.assertTrue(all((ranges[i][0]-ranges[i+1][1]).days==1 for i in range(len(ranges)-1)))

    def test_gz_import_is_direct_only_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);raw=root/'data/raw';raw.mkdir(parents=True)
            rows=['Scheme Code;NAV Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date',
                  'Open Ended Schemes ( Equity Scheme - Flexi Cap Fund )','Example Mutual Fund',
                  '100;Example Direct Growth;Direct Plan;Growth;INF100;;10;15-Oct-2026',
                  '100;Example Direct Growth;Direct Plan;Growth;INF100;;11;14-Oct-2026',
                  '101;Example Regular Growth;Regular Plan;Growth;INF101;;11;15-Oct-2026']
            path=raw/'history.gz'
            with gzip.open(path,'wt',encoding='utf8') as f:f.write('\n'.join(rows))
            conn=connect(root);window(conn)
            source=[(1,path,'https://example.invalid/history','nav_history_universe')]
            first=ingest_nav(conn,root,'2026-10-14','2026-10-15',source)
            second=ingest_nav(conn,root,'2026-10-14','2026-10-15',source)
            self.assertEqual(first['inserted'],2)
            self.assertEqual(second['unchanged'],2)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0],2)
            alias=conn.execute('SELECT first_seen,last_seen FROM series_aliases').fetchone()
            self.assertEqual(tuple(alias),('2026-10-14','2026-10-15'))
            conn.close()

    def test_checkpoint_resumes_without_duplicate_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def fake_download(url,path):
                path.parent.mkdir(parents=True,exist_ok=True)
                with gzip.open(path,'wt',encoding='utf8') as stream:
                    stream.write('Scheme Code;NAV Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date\nOpen Ended Schemes ( Equity Scheme - Flexi Cap Fund )\nExample Mutual Fund\n100;Example Direct Growth;Direct Plan;Growth;INF100;;10;15-Oct-2026\n')
            with patch('navdb.backfill_universe.download',side_effect=fake_download):
                partial=run(root,'2026-10-14','2026-10-15',max_windows=1)
                self.assertEqual(len(partial['completed']),1)
                finished=run(root,'2026-10-14','2026-10-15')
                self.assertEqual(finished['status'],'complete')
                self.assertEqual(len(finished['completed']),3)
                again=run(root,'2026-10-14','2026-10-15')
                self.assertEqual(again['totals']['inserted'],1)
            conn=connect(root)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0],1)
            conn.close()
