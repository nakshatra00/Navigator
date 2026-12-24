"""Reconcile every accepted Banking/PSU backfill NAV with its archived AMFI row."""
import json
from collections import defaultdict
from pathlib import Path
from navdb.core import DEFAULT_ROOT, connect, now
from navdb.parsers import nav_rows, scaled


def verify(root=DEFAULT_ROOT):
    conn=connect(root)
    expected=defaultdict(dict)
    for r in conn.execute('''SELECT n.source_id,n.source_row,n.valuation_date,n.raw_value,n.nav_scaled,
        s.amfi_code,d.path FROM nav_observations n JOIN nav_series s ON s.id=n.series_id
        JOIN source_documents d ON d.id=n.source_id WHERE d.kind='nav_history_banking' '''):
        expected[(r['source_id'],r['path'])][r['source_row']]=dict(r)
    checked=0;errors=[]
    for (source,path),records in expected.items():
        for raw in nav_rows(root / path):
            if raw['row'] in records:
                row=records.pop(raw['row'])
                if (raw.get('code'),raw.get('date'),raw.get('nav'),scaled(raw.get('nav'))) != (row['amfi_code'],row['valuation_date'],row['raw_value'],row['nav_scaled']):
                    errors.append({'source_id':source,'row':raw['row']})
                checked+=1
        if records: errors.append({'source_id':source,'missing_rows':list(records)[:10]})
    snapshot=conn.execute('SELECT id,result_json FROM comparison_snapshots ORDER BY id LIMIT 1').fetchone()
    result={'verified_at':now(),'passed':not errors,'backfilled_nav_rows_reconciled':checked,
            'reports_with_accepted_rows':len(expected),'errors':errors,
            'saved_snapshot_id':snapshot['id'] if snapshot else None}
    (root/'reports/banking_verification.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    conn.close();print(json.dumps(result,indent=2),flush=True)
    return result['passed']


if __name__=='__main__': raise SystemExit(0 if verify() else 1)
