import unittest
import json
import tempfile
from collections import defaultdict
from pathlib import Path

from navdb.backfill_ter_universe import import_month, matching_indexes, match_record,official_code,SBI_BANKING_CODE,SBI_BANKING_NAMES,ABSL_GILT_CODE,ABSL_GILT_NAMES,AMFI_AUG_2026_RENAMES,DSP_LOW_CODE,DSP_LOW_NAMES
from navdb.core import connect
from navdb.parsers import normalize
from test_navdb import write_xlsx


class UniverseTerTests(unittest.TestCase):
    def setUp(self):
        self.code='QNTM/O/O/EIN/26/09/0033'
        self.mid=(1,10);self.fof=(2,20)
        self.names=defaultdict(set,{normalize('quant Nifty Midcap 150 Index Fund'):{self.mid},normalize('quant Silver ETF FOF'):{self.fof}})
        self.codes=defaultdict(set,{self.code:{self.mid}})
        self.fund_codes=defaultdict(set,{1:{self.code}})
        self.aliases=defaultdict(set)
        self.indexes=(self.names,self.codes,self.fund_codes,self.aliases)

    def test_shared_code_is_never_mapped_to_another_scheme(self):
        rec={'Scheme Name':'quant Silver ETF FOF','NSDL Scheme Code':self.code}
        names={normalize(rec['Scheme Name']):{self.code}}
        code_names={self.code:{normalize(rec['Scheme Name']),normalize('quant Nifty Midcap 150 Index Fund')}}
        self.assertIsNone(match_record(rec,names,code_names,self.indexes)[0])
        self.assertIsNone(match_record(rec,names,{self.code:{normalize(rec['Scheme Name'])}},self.indexes)[0])

    def test_unique_name_and_matching_code_are_accepted(self):
        rec={'Scheme Name':'quant Nifty Midcap 150 Index Fund','NSDL Scheme Code':self.code}
        name=normalize(rec['Scheme Name'])
        self.assertEqual(match_record(rec,{name:{self.code}},{self.code:{name}},self.indexes)[0],self.mid)
        self.assertEqual(match_record({'Scheme Name':rec['Scheme Name'],'NSDL Scheme Code':''},{},{},self.indexes)[0],self.mid)
        self.assertEqual(official_code('not allotted'),'')

    def test_unverified_alias_and_ambiguous_name_are_excluded(self):
        self.names[normalize('Other Fund')].update({self.mid,self.fof})
        self.assertIsNone(match_record({'Scheme Name':'Other Fund','NSDL Scheme Code':''},{},{},self.indexes)[0])
        self.assertIsNone(match_record({'Scheme Name':'Renamed Fund','NSDL Scheme Code':self.code},{},{self.code:{normalize('Renamed Fund')}},self.indexes)[0])

    def test_sbi_verified_rename_allows_shared_code_but_not_other_names(self):
        old=normalize('SBI BANKING & PSU FUND');new=normalize('SBI BANKING & PSU DEBT FUND')
        names=defaultdict(set,{new:{self.mid}});codes=defaultdict(set,{SBI_BANKING_CODE:{self.mid}})
        aliases=defaultdict(set,{old:{self.mid},new:{self.mid}})
        indexes=(names,codes,defaultdict(set,{1:{SBI_BANKING_CODE}}),aliases)
        for name in (old,new):
            rec={'Scheme Name':name,'NSDL Scheme Code':SBI_BANKING_CODE}
            self.assertEqual(match_record(rec,{},{SBI_BANKING_CODE:SBI_BANKING_NAMES},indexes)[0],self.mid)
            self.assertIsNone(match_record(rec,{},{SBI_BANKING_CODE:SBI_BANKING_NAMES|{'unrelated fund'}},indexes)[0])
        self.assertEqual(match_record({'Scheme Name':old,'NSDL Scheme Code':''},{},{},indexes)[0],self.mid)
        indexes[1][SBI_BANKING_CODE].add(self.fof)
        self.assertIsNone(match_record({'Scheme Name':old,'NSDL Scheme Code':SBI_BANKING_CODE},{},{SBI_BANKING_CODE:SBI_BANKING_NAMES},indexes)[0])

    def test_absl_gilt_verified_names_shared_code_and_unrelated_name(self):
        old=normalize('Aditya Birla Sun Life Government Securities Fund');new=normalize('Aditya Birla Sun Life Gilt Fund')
        names=defaultdict(set,{new:{self.mid}});codes=defaultdict(set,{ABSL_GILT_CODE:{self.mid}})
        aliases=defaultdict(set,{old:{self.mid},new:{self.mid}})
        indexes=(names,codes,defaultdict(set,{1:{ABSL_GILT_CODE}}),aliases)
        for name in (old,new):
            rec={'Scheme Name':name,'NSDL Scheme Code':ABSL_GILT_CODE}
            self.assertEqual(match_record(rec,{},{ABSL_GILT_CODE:ABSL_GILT_NAMES},indexes)[0],self.mid)
            self.assertIsNone(match_record(rec,{},{ABSL_GILT_CODE:ABSL_GILT_NAMES|{'unrelated fund'}},indexes)[0])
        self.assertEqual(match_record({'Scheme Name':old,'NSDL Scheme Code':''},{},{},indexes)[0],self.mid)

    def test_amfi_transition_requires_unique_code_and_verified_names(self):
        code='ABSL/O/D/MLD/95/10/0003'
        old,new=map(normalize,AMFI_AUG_2026_RENAMES[code])
        names=defaultdict(set,{new:{self.mid}});codes=defaultdict(set,{code:{self.mid}})
        indexes=(names,codes,defaultdict(set,{1:{code}}),defaultdict(set,{old:{self.mid},new:{self.mid}}))
        rec={'Scheme Name':old,'NSDL Scheme Code':code}
        self.assertEqual(match_record(rec,{}, {code:{old,new}},indexes)[0],self.mid)
        self.assertIsNone(match_record(rec,{}, {code:{old,new,normalize('Other Fund')}},indexes)[0])
        codes[code].add(self.fof)
        self.assertIsNone(match_record(rec,{}, {code:{old,new}},indexes)[0])

    def test_dsp_official_rename_accepts_known_names_but_not_unknown(self):
        old=normalize('DSP Low Duration Fund');new=normalize('DSP Ultra Short to Short Term Fund')
        indexes=(defaultdict(set,{new:{self.mid}}),defaultdict(set,{DSP_LOW_CODE:{self.mid}}),defaultdict(set,{1:{DSP_LOW_CODE}}),defaultdict(set,{old:{self.mid},new:{self.mid}}))
        self.assertEqual(match_record({'Scheme Name':old,'NSDL Scheme Code':DSP_LOW_CODE},{},{DSP_LOW_CODE:DSP_LOW_NAMES},indexes)[0],self.mid)
        self.assertIsNone(match_record({'Scheme Name':'Unrelated','NSDL Scheme Code':DSP_LOW_CODE},{},{DSP_LOW_CODE:DSP_LOW_NAMES|{'unrelated'}},indexes)[0])

    def test_import_preserves_published_zero_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'data/raw/universe_ter_history/ter_10-2026.xlsx';path.parent.mkdir(parents=True)
            write_xlsx(path,[['NSDL Scheme Code','Scheme Name','Scheme Type','Scheme Category','TER Date',
                              'Direct Plan - Base TER (%)','Direct Plan - Total TER (%)'],
                             ['', 'Example Fund','Open Ended','Equity','46311','0','0']])
            conn=connect(root)
            conn.execute("INSERT INTO source_documents(id,path,url,sha256,retrieved_at,kind) VALUES(1,'data/raw/seed','https://example.invalid','hash','2026-11-16','test')")
            conn.execute("INSERT INTO amcs(id,name) VALUES(1,'Example AMC')")
            conn.execute("INSERT INTO funds(id,amc_id,identity_key,name,identity_basis,source_id) VALUES(1,1,'example','Example Fund','test',1)")
            conn.execute("INSERT INTO plans(id,fund_id,plan_type) VALUES(1,1,'DIRECT')")
            first=import_month(conn,root,'10-2026',path,matching_indexes(conn))
            again=import_month(conn,root,'10-2026',path,matching_indexes(conn))
            self.assertEqual(first['inserted'],1)
            self.assertEqual(again['duplicates'],1)
            self.assertEqual(conn.execute('SELECT total_ter_scaled FROM expense_disclosures').fetchone()[0],0)
            self.assertEqual(conn.execute('SELECT count(*) FROM expense_components').fetchone()[0],2)
            conn.close()

    def test_verified_sbi_names_import_with_evidence_and_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'data/raw/universe_ter_history/ter_03-2026.xlsx';path.parent.mkdir(parents=True)
            write_xlsx(path,[['NSDL Scheme Code','Scheme Name','TER Date','Direct Plan - Total TER (%)'],
                [SBI_BANKING_CODE,'SBI BANKING & PSU FUND','46111','0.38'],
                [SBI_BANKING_CODE,'SBI BANKING & PSU DEBT FUND','46112','0.39']])
            conn=connect(root)
            conn.execute("INSERT INTO source_documents(id,path,url,sha256,retrieved_at,kind) VALUES(1,'data/raw/seed','https://example.invalid','hash','2026-11-16','test')")
            conn.execute("INSERT INTO amcs(id,name) VALUES(1,'SBI Mutual Fund')")
            conn.execute("INSERT INTO funds(id,amc_id,identity_key,name,identity_basis,source_id) VALUES(1,1,'sbi','SBI BANKING & PSU DEBT FUND','test',1)")
            conn.execute("INSERT INTO plans(id,fund_id,plan_type) VALUES(1,1,'DIRECT')")
            conn.execute("INSERT INTO identifiers(fund_id,kind,value,source_id) VALUES(1,'SEBI_SCHEME',?,1)",(SBI_BANKING_CODE,))
            first=import_month(conn,root,'03-2026',path,matching_indexes(conn),only_names=SBI_BANKING_NAMES)
            again=import_month(conn,root,'03-2026',path,matching_indexes(conn),only_names=SBI_BANKING_NAMES)
            self.assertEqual(first['inserted'],2);self.assertEqual(again['duplicates'],2)
            raw=json.loads(conn.execute("SELECT raw_json FROM expense_disclosures WHERE observation_date='2026-03-30'").fetchone()[0])
            self.assertIn('sbimf.com',raw['_alias_evidence'])
            conn.close()

    def test_unrecognized_workbook_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'data/raw/invalid.xlsx';path.parent.mkdir(parents=True)
            write_xlsx(path,[['Unexpected','format']])
            conn=connect(root)
            with self.assertRaisesRegex(ValueError,'header'):import_month(conn,root,'10-2026',path,matching_indexes(conn))
            conn.close()


if __name__=='__main__':unittest.main()
