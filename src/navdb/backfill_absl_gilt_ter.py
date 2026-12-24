"""Reprocess archived AMFI TER reports for Aditya Birla's Gilt fund rename."""
import json
from collections import Counter
from .backfill_ter_universe import ABSL_GILT_CODE, ABSL_GILT_NAMES, import_month, matching_indexes
from .core import DEFAULT_ROOT, connect, now


def run(root=DEFAULT_ROOT):
    root=root.resolve()
    paths=sorted((root/'data/raw/universe_ter_history').glob('ter_??-????.xlsx'),key=lambda p:(p.stem[-4:],p.stem[4:6]))
    conn=connect(root); indexes=matching_indexes(conn); results={}; totals=Counter()
    try:
        for path in paths:
            month=path.stem.removeprefix('ter_')
            try:
                stats=import_month(conn,root,month,path,indexes,only_names=ABSL_GILT_NAMES)
                if stats.get('source_rows') and not any(stats.get(k) for k in ('unmapped_rows','invalid_rows','conflicts')):
                    conn.execute("""UPDATE data_issues SET status='resolved' WHERE kind='historical_ter_unmapped'
                        AND source_id=(SELECT id FROM source_documents WHERE path=?)
                        AND (detail LIKE 'Aditya Birla Sun Life Government Securities Fund:%'
                             OR detail LIKE 'Aditya Birla Sun Life Gilt Fund:%')""",(path.relative_to(root).as_posix(),))
                    conn.commit()
                results[month]={'status':'complete','import':stats}
                totals.update({k:v for k,v in stats.items() if isinstance(v,int)})
            except Exception as exc:
                conn.rollback();results[month]={'status':'failed','error':str(exc)}
            print(f'{month}: {results[month]}',flush=True)
        row=conn.execute("""SELECT count(*),min(e.observation_date),max(e.observation_date)
            FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
            JOIN identifiers i ON i.fund_id=p.fund_id AND i.kind='SEBI_SCHEME'
            WHERE i.value=? AND p.plan_type='DIRECT'""",(ABSL_GILT_CODE,)).fetchone()
        report={'finished_at':now(),'months':results,'totals':dict(totals),
                'database_coverage':{'records':row[0],'first_date':row[1],'last_date':row[2]}}
        path=root/'reports/absl_gilt_ter_rename_backfill.json';path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
        return report
    finally: conn.close()


if __name__=='__main__':
    report=run()
    print(json.dumps({'totals':report['totals'],'database_coverage':report['database_coverage']},indent=2))
