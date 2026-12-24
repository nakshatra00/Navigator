"""Rebuild HSBC Short Term Direct Growth from original, dated AMFI rows."""
from contextlib import closing
from pathlib import Path
import shutil

from .core import audit, connect, DEFAULT_ROOT
from .ingest import ingest_nav, add_identifier
from .manual_update import update_lock
from .backfill_ter_universe import matching_indexes, import_month
from .parsers import normalize, nav_rows
from .web import mutate


def repair(db, root):
    current = root / 'data/raw/manual_updates/20261220T110433Z-5b7cb24f/nav_current.txt'
    meta = next(nav_rows(current, only_code='151067'))
    if not meta.get('verified_pair'):
        raise ValueError('HSBC current report did not confirm Direct Growth.')
    sources = [(1,root / path,url,kind) for path,url,kind in db.execute("""
        SELECT path,url,kind FROM source_documents
        WHERE kind IN ('nav_history_universe','nav_history','nav_update')
        AND json_extract(parameters_json,'$.type')=1
        AND json_extract(parameters_json,'$.end')>='2022-11-28'
        AND json_extract(parameters_json,'$.start')<='2026-12-20'
        ORDER BY id""")]
    stats = ingest_nav(db,root,'2022-11-28','2026-12-20',sources,current_path=current,
                       commit=False,only_code='151067')
    print(stats,flush=True)
    row = db.execute("""SELECT f.id,s.id FROM funds f JOIN plans p ON p.fund_id=f.id
        JOIN nav_series s ON s.plan_id=p.id JOIN nav_observations n ON n.series_id=s.id
        WHERE s.amfi_code='151067' AND s.representative=1 AND s.option_type='GROWTH'
        AND f.name='HSBC Short Term Fund' AND n.valuation_date=? AND n.raw_value=?""",
        (meta['date'],meta['nav'])).fetchone()
    if not row or stats.get('conflicts'):
        raise ValueError('Cannot reconcile HSBC observations.')
    fund,series = row
    db.execute("""UPDATE data_issues SET status='resolved' WHERE entity='151067' AND kind='plan_ambiguous'
        AND source_id IN (SELECT source_id FROM series_aliases WHERE series_id=?)""",(series,))
    for month in ('10-2026','11-2026','12-2026'):
        original = db.execute("""SELECT path FROM source_documents WHERE kind IN ('expense','expense_update')
            AND (path LIKE ? OR path LIKE ?) ORDER BY retrieved_at DESC LIMIT 1""",
            ('%/ter_'+month+'.xlsx','%/ter_'+month.replace('-','_')+'.xlsx')).fetchone()
        path = root / 'data/raw/hsbc_short' / ('ter_'+month+'.xlsx')
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            shutil.copy2(root / original[0],path)
        result = import_month(db,root,month,path,matching_indexes(db),start='2026-10-16',end='2026-12-20',
                              source_kind='expense_update',only_names={normalize(meta['name'])},commit=False)
        print(month,result,flush=True)
    disclosure = db.execute("""SELECT e.source_id FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
        WHERE p.fund_id=? AND json_extract(e.raw_json,'$."NSDL Scheme Code"')='LTMF/O/D/SDF/11/07/0021'
        AND e.observation_date='2026-12-20'""",(fund,)).fetchone()
    if not disclosure:
        raise ValueError('Cannot confirm the latest HSBC expense disclosure.')
    add_identifier(db,kind='SEBI_SCHEME',fund_id=fund,value='LTMF/O/D/SDF/11/07/0021',source_id=disclosure[0])
    if db.execute("SELECT 1 FROM peer_sets WHERE id=8 AND name='Short Duration' AND archived=0").fetchone():
        if not db.execute('SELECT 1 FROM peer_set_memberships WHERE peer_set_id=8 AND fund_id=?',(fund,)).fetchone():
            mutate(db,'POST','/api/memberships',dict(peer_set_id=8,fund_ids=[fund],valid_from='2026-10-16',
                reason='HSBC Short Term Fund Direct Growth, AMFI 151067'))
    audit(db,'hsbc_short_direct_growth',dict(series_id=series,isin=meta['isin'],code=meta['code'],stats=stats))


if __name__ == '__main__':
    with update_lock(DEFAULT_ROOT,'hsbc-short'), closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        repair(db,DEFAULT_ROOT)
