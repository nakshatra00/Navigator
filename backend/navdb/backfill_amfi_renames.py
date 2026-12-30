"""Reprocess saved AMFI TER workbooks for verified August 2026 name changes."""
import json
from collections import Counter

from .backfill_ter_universe import AMFI_AUG_2026_RENAMES, AMFI_EARLIER_RENAMES, DSP_LOW_CODE, DSP_LOW_NAMES, DSP_LOW_EVIDENCE, import_month, matching_indexes
from .core import DEFAULT_ROOT, connect, now
from .parsers import normalize


def run(root=DEFAULT_ROOT):
    root=root.resolve()
    paths=sorted((root/'data/raw/universe_ter_history').glob('ter_??-????.xlsx'),
                 key=lambda p:(p.stem[-4:],p.stem[4:6]),reverse=True)
    names={normalize(name) for values in AMFI_AUG_2026_RENAMES.values() for name in values}
    names.update(normalize(name) for name,_ in AMFI_EARLIER_RENAMES.values())
    names.update(DSP_LOW_NAMES)
    conn=connect(root); indexes=matching_indexes(conn); results={}; totals=Counter()
    try:
        for path in paths:
            month=path.stem.removeprefix('ter_')
            try:
                stats=import_month(conn,root,month,path,indexes,start='2018-01-01',end='9999-12-31',only_names=names)
                results[month]={'status':'complete','import':stats}
                totals.update({k:v for k,v in stats.items() if isinstance(v,int)})
            except Exception as exc:
                conn.rollback();results[month]={'status':'failed','error':str(exc)}
            print(f'{month}: {results[month]}',flush=True)
        coverage=[]
        for code in [*AMFI_AUG_2026_RENAMES,DSP_LOW_CODE]:
            rows=conn.execute('''SELECT f.name,count(e.id),min(e.observation_date),max(e.observation_date)
                FROM identifiers i JOIN funds f ON f.id=i.fund_id
                JOIN plans p ON p.fund_id=f.id AND p.plan_type='DIRECT'
                LEFT JOIN expense_disclosures e ON e.plan_id=p.id AND e.total_ter_scaled IS NOT NULL
                WHERE i.kind='SEBI_SCHEME' AND i.value=? GROUP BY f.id''',(code,)).fetchall()
            coverage.append({'scheme_code':code,'funds':[{'name':r[0],'records':r[1],'first_date':r[2],'last_date':r[3]} for r in rows]})
        report_path=root/'reports/amfi_rename_ter_backfill.json'
        previous=json.loads(report_path.read_text(encoding='utf8')) if report_path.exists() else {}
        report={'finished_at':now(),'evidence':['data/raw/universe_ter_history/ter_08-2026.xlsx','data/raw/universe_ter_history/ter_11-2025.xlsx','data/raw/universe_ter_history/ter_06-2025.xlsx',DSP_LOW_EVIDENCE],
                'previous_run_totals':previous.get('totals'),
                'months':results,'totals':dict(totals),'database_coverage':coverage}
        report_path.parent.mkdir(parents=True,exist_ok=True)
        report_path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
        return report
    finally:
        conn.close()


if __name__=='__main__':
    report=run()
    print(json.dumps({'totals':report['totals'],'failed_months':[m for m,v in report['months'].items() if v['status']!='complete']},indent=2))
