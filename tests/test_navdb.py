import csv
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from navdb.cli import execute, parser
from navdb.core import category, connect, subcategory, window
from navdb.ingest import ingest_nav, ingest_ter, usable_scheme_identifier
from navdb.parsers import expense_rows, nav_rows, plan_kind, scaled
from navdb.reporting import validate


def write_xlsx(path, rows):
    xml = ['<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for i, row in enumerate(rows, 1):
        xml.append(f'<row r="{i}">')
        for j, value in enumerate(row):
            col = chr(65 + j)
            xml.append(f'<c r="{col}{i}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
        xml.append('</row>')
    xml.append('</sheetData></worksheet>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('xl/worksheets/sheet1.xml', ''.join(xml))


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.raw = self.root / 'data/raw'
        self.raw.mkdir(parents=True)
        self.conn = connect(self.root)
        window(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def seed_nav(self, current=True):
        rows = ['Scheme Code;NAV Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date',
                'Open Ended Schemes ( Equity Scheme - Flexi Cap Fund )', 'Example Mutual Fund',
                '100;Example Fund - Direct Plan - Growth;Direct Plan;Growth;INF100;;10.12345678;16-Oct-2026',
                '100;Example Fund - Direct Plan - Growth;Direct Plan;Growth;INF100;;10.2;19-Oct-2026',
                '100;Example Fund - Direct Plan - Growth;Direct Plan;Growth;INF100;;10.3;16-Nov-2026',
                '101;Example Fund - Direct Plan - IDCW;Direct Plan;IDCW;INF101;INF102;9.5;16-Oct-2026',
                '102;Example Fund - Regular Plan - Growth;Regular Plan;Growth;INF103;;10;16-Oct-2026',
                '103;Other Fund - Direct Plan - Growth;Regular Plan;Growth;INF104;;11;16-Oct-2026']
        (self.raw / 'nav_history_1.txt').write_text('\n'.join(rows), encoding='utf-8')
        if current:
            (self.raw / 'nav_current.txt').write_text('\n'.join([
                'Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date',
                'Open Ended Schemes(Equity Scheme - Flexi Cap Fund)', 'Example Mutual Fund',
                '100;INF100;;Example Fund;Direct Plan;Growth;10.3;16-Nov-2026',
                '101;INF101;INF102;Example Fund;Direct Plan;IDCW;9.5;16-Nov-2026']), encoding='utf-8')
        return ingest_nav(self.conn, self.root, '2026-10-16', '2026-11-15')

    def seed_expenses(self, duplicate_code=False):
        head = ['NSDL Scheme Code', 'Scheme Name', 'Scheme Type', 'Scheme Category', 'TER Date',
                'Direct Plan - Base Expense Ratio (BER) (%)', 'Direct Plan - Total TER (%)']
        rows = [head, ['CODE/A', 'Example Fund', 'Open Ended', 'Equity', '46311', '0', ''],
                ['CODE/A', 'Example Fund', 'Open Ended', 'Equity', '46312', '0.5', '0.65']]
        if duplicate_code:
            rows.append(['CODE/B', 'Example Fund', 'Open Ended', 'Equity', '46311', '0.3', '0.4'])
        write_xlsx(self.raw / 'ter_10_2026.xlsx', rows)
        return ingest_ter(self.conn, self.root, '2026-10-16', '2026-11-15')

    def test_exact_decimal_missing_zero_and_range(self):
        self.assertEqual(scaled('10.12345678'), 1012345678)
        self.assertEqual(scaled('0'), 0)
        self.assertIsNone(scaled(''))
        for value in ['1.123456789', '-1', 'NaN', 'Infinity', '99999999999999999999']:
            with self.assertRaises(ValueError): scaled(value)

    def test_anchor_schema_migrates_existing_database(self):
        self.seed_nav()
        before=self.conn.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0]
        self.conn.execute('DROP TABLE anchor_dates')
        self.conn.execute('PRAGMA user_version=4')
        self.conn.commit();self.conn.close()
        self.conn=connect(self.root)
        self.assertEqual(self.conn.execute('PRAGMA user_version').fetchone()[0],5)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0],before)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM anchor_dates').fetchone()[0],0)

    def test_plan_conflicts_not_guessed(self):
        self.assertEqual(plan_kind('', 'Alpha Direct Growth'), 'DIRECT')
        self.assertEqual(plan_kind('Regular Plan', 'Alpha Direct Growth'), 'AMBIGUOUS')
        self.assertEqual(plan_kind('Regular Plan', 'Alpha Fund', 'IDCW - Direct'), 'AMBIGUOUS')
        self.assertEqual(plan_kind('', 'Alpha ETF'), 'AMBIGUOUS')

    def test_placeholder_scheme_codes_are_not_identifiers(self):
        for value in ['', 'NSDL Code not allocated', 'ULIS Scheme code not Alloted', 'Example Fund']:
            self.assertFalse(usable_scheme_identifier(value, 'Example Fund'))
        self.assertTrue(usable_scheme_identifier('IDF268', 'Example Fund'))
        self.assertTrue(usable_scheme_identifier('CARN/O/D/LIF/26/09/0001', 'Example Fund'))

    def test_nav_dates_options_and_identifiers(self):
        first = self.seed_nav()
        self.assertEqual(first['inserted'], 3)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM funds').fetchone()[0], 1)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM nav_series').fetchone()[0], 2)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM series_aliases').fetchone()[0], 2)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM identifiers WHERE kind='ISIN'").fetchone()[0], 3)
        self.assertEqual(self.conn.execute('SELECT MAX(valuation_date) FROM nav_observations').fetchone()[0], '2026-10-19')
        self.assertTrue(validate(self.conn, self.root)['passed'])

    def test_rerun_idempotent(self):
        self.seed_nav()
        before = self.conn.total_changes
        result = ingest_nav(self.conn, self.root, '2026-10-16', '2026-11-15')
        self.assertEqual(result['unchanged'], 3)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0], 3)

    def test_no_merge_when_parent_identity_not_explicit(self):
        self.seed_nav(current=False)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM funds').fetchone()[0], 2)

    def test_legacy_six_columns(self):
        path = self.raw / 'old.txt'
        path.write_text('Scheme Code;Scheme Name;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date\nOpen Ended Schemes ( Equity - Multi Cap )\nExample Mutual Fund\n100;Example Direct Growth;INF100;;10.5;16-Oct-2026', encoding='utf-8')
        record = next(nav_rows(path))
        self.assertEqual(record['nav'], '10.5')
        self.assertEqual(record['isin'], 'INF100')

    def test_expenses_scope_null_zero_and_rerun(self):
        self.seed_nav()
        first = self.seed_expenses()
        self.assertEqual(first['inserted'], 2)
        row = self.conn.execute('SELECT * FROM expense_disclosures ORDER BY observation_date').fetchone()
        self.assertEqual(row['scope'], 'plan')
        self.assertIsNone(row['series_id'])
        self.assertIsNone(row['effective_date'])
        self.assertIsNone(row['total_ter_scaled'])
        self.assertEqual(self.conn.execute('SELECT value_scaled FROM expense_components WHERE disclosure_id=?', (row['id'],)).fetchone()[0], 0)
        self.assertEqual(ingest_ter(self.conn, self.root, '2026-10-16', '2026-11-15')['unchanged'], 2)

    def test_homonymous_ter_codes_not_merged(self):
        self.seed_nav()
        result = self.seed_expenses(duplicate_code=True)
        self.assertEqual(result['unmatched_rows'], 3)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM expense_disclosures').fetchone()[0], 0)

    def test_multiple_cross_category_peer_memberships_and_overlap(self):
        self.seed_nav()
        fund = self.conn.execute('SELECT id FROM funds').fetchone()[0]
        c = category(self.conn, 'Research')
        subs = [subcategory(self.conn, c, x) for x in ['Large Cap alternatives', 'Core equity']]
        peers = [self.conn.execute('INSERT INTO peer_sets(subcategory_id,name) VALUES(?,?)', (s, f'Peer {s}')).lastrowid for s in subs]
        for peer in peers:
            self.conn.execute('INSERT INTO peer_set_memberships(peer_set_id,fund_id,valid_from) VALUES(?,?,?)', (peer, fund, '2026-10-16'))
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM v_peer_set_members').fetchone()[0], 2)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute('INSERT INTO peer_set_memberships(peer_set_id,fund_id,valid_from) VALUES(?,?,?)', (peers[0], fund, '2026-10-20'))
        self.conn.execute('UPDATE peer_set_memberships SET valid_to=? WHERE peer_set_id=?', ('2026-10-20', peers[0]))
        self.conn.execute('INSERT INTO peer_set_memberships(peer_set_id,fund_id,valid_from) VALUES(?,?,?)', (peers[0], fund, '2026-10-20'))
        self.conn.execute('UPDATE funds SET launch_date=? WHERE id=?', ('2026-10-01', fund))
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute('INSERT INTO peer_set_memberships(peer_set_id,fund_id,valid_from,valid_to) VALUES(?,?,?,?)', (peers[0], fund, '2026-09-01', '2026-09-20'))

    def test_conflicting_nav_preserved(self):
        self.seed_nav()
        path = self.raw / 'nav_history_2.txt'
        path.write_text((self.raw / 'nav_history_1.txt').read_text().replace('10.12345678', '11.12345678'), encoding='utf-8')
        result = ingest_nav(self.conn, self.root, '2026-10-16', '2026-11-15')
        self.assertEqual(result['conflicts'], 1)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM nav_conflicts').fetchone()[0], 1)

    def test_multiple_growth_requires_choice(self):
        self.seed_nav()
        p = self.conn.execute('SELECT id FROM plans').fetchone()[0]
        source = self.conn.execute('SELECT id FROM source_documents LIMIT 1').fetchone()[0]
        self.conn.execute('UPDATE nav_series SET representative=0')
        self.conn.execute("INSERT INTO nav_series(plan_id,amfi_code,source_name,option_name,option_type,scheme_type,classification_basis,source_id,source_row) VALUES(?, '999','Other growth','Growth','GROWTH','1','explicit',?,1)", (p, source))
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM v_peer_growth_nav').fetchone()[0], 0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute('UPDATE nav_series SET representative=1 WHERE option_type=\'GROWTH\'')

    def test_backup_restore_counts(self):
        self.seed_nav()
        self.seed_expenses()
        target = self.root / 'copy.sqlite'
        execute(self.conn, self.root, parser().parse_args(['backup', str(target)]))
        copy = sqlite3.connect(target)
        try:
            self.assertEqual(copy.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(copy.execute('SELECT COUNT(*) FROM nav_observations').fetchone()[0], 3)
            self.assertEqual(copy.execute('SELECT COUNT(*) FROM expense_disclosures').fetchone()[0], 2)
        finally:
            copy.close()

    def test_metadata_classification_not_backdated(self):
        self.seed_nav()
        row = self.conn.execute('SELECT * FROM fund_classifications').fetchone()
        self.assertIsNone(row['effective_from'])
        self.assertIsNone(row['effective_to'])

    def test_source_hash_changes_detected(self):
        self.seed_nav()
        with (self.raw / 'nav_history_1.txt').open('a') as stream: stream.write('\n')
        self.assertFalse(validate(self.conn, self.root)['passed'])

    def test_published_zero_nav_preserved(self):
        self.seed_nav()
        # A separate snapshot avoids editing an archived report.
        (self.raw / 'nav_history_2.txt').write_text((self.raw / 'nav_history_1.txt').read_text().replace('100;', '110;').replace('10.12345678', '0.0000'), encoding='utf-8')
        result = ingest_nav(self.conn, self.root, '2026-10-16', '2026-11-15')
        self.assertEqual(result['published_zero_rows'], 1)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM nav_observations WHERE nav_scaled=0').fetchone()[0], 1)

    def test_amc_context_survives_category_boundary(self):
        path = self.raw / 'boundary.txt'
        path.write_text('Scheme Code;Scheme Name;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date\nOpen Ended Schemes ( Equity )\nExample Mutual Fund\n100;Example Direct Growth;INF100;;10;16-Oct-2026\nClose Ended Schemes ( Income )\n101;Income Direct Growth;INF101;;10;16-Oct-2026', encoding='utf-8')
        self.assertEqual([r['amc'] for r in nav_rows(path)], ['Example Mutual Fund', 'Example Mutual Fund'])

    def test_new_growth_variant_clears_automatic_choice_and_preserves_manual_choice(self):
        self.seed_nav()
        p = self.conn.execute('SELECT id FROM plans').fetchone()[0]
        source = self.conn.execute('SELECT id FROM source_documents LIMIT 1').fetchone()[0]
        new = self.conn.execute("INSERT INTO nav_series(plan_id,amfi_code,source_name,option_name,option_type,scheme_type,classification_basis,source_id,source_row) VALUES(?, '999','Other growth','Growth','GROWTH','1','explicit',?,1)", (p, source)).lastrowid
        ingest_nav(self.conn, self.root, '2026-10-16', '2026-11-15')
        self.assertEqual(self.conn.execute('SELECT SUM(representative) FROM nav_series').fetchone()[0], 0)
        execute(self.conn, self.root, parser().parse_args(['representative', str(new)]))
        ingest_nav(self.conn, self.root, '2026-10-16', '2026-11-15')
        self.assertEqual(self.conn.execute('SELECT representative FROM nav_series WHERE id=?', (new,)).fetchone()[0], 1)

    def test_custom_classifications_on_different_dates_persist(self):
        self.seed_nav()
        fund = self.conn.execute('SELECT id FROM funds').fetchone()[0]
        c = category(self.conn, 'Research')
        for name, day in [('Core', '2026-10-16'), ('Alternatives', '2026-11-01')]:
            sub = subcategory(self.conn, c, name)
            self.conn.execute('INSERT INTO fund_classifications(fund_id,subcategory_id,observed_date) VALUES(?,?,?)', (fund, sub, day))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM v_fund_classifications WHERE origin='custom'").fetchone()[0], 2)


if __name__ == '__main__':
    unittest.main()
