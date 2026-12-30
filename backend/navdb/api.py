"""The backend's API. It serves data only; the website is a separate program that calls it."""
from __future__ import annotations

import ipaddress
import json
import secrets
import socket
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from .core import DEFAULT_ROOT, audit, now
from .returns import calculate, compare, parse_day, period_anchors, peer_timeseries, rolling_grid, save_snapshot
from .nav_download import nav_history, point_to_point
from .web import APIError, attachment, bootstrap, export_data, fund_detail, funds, integer, mutate, peer_detail, peers, rows, taxonomy

from .workspace import connect, snapshot_result


class Anchor(BaseModel):
    key: str = Field(min_length=1,max_length=80)
    anchor_date: str


class ReturnRequest(BaseModel):
    fund_ids: list[int] = Field(min_length=1,max_length=200)
    end_date: str
    anchors: list[Anchor] = Field(min_length=1,max_length=20)


class ComparisonRequest(BaseModel):
    end_date: str
    anchors: list[Anchor] = Field(min_length=1,max_length=20)
    membership_as_of: str | None = None


class SaveComparisonRequest(ComparisonRequest):
    expected_signature: str = Field(min_length=64,max_length=64)


class SavedAnchor(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    anchor_date: str
    archived: bool = False


def office_client(request):
    try: return ipaddress.ip_address(request.client.host).is_private
    except (AttributeError,ValueError): return True      # not a network connection, as in the tests


def create_app(root: Path = DEFAULT_ROOT, port: int = 9000):
    app=FastAPI(docs_url=None,redoc_url=None)
    app.state.root=Path(root); app.state.token=secrets.token_urlsafe(32)

    @app.middleware('http')
    async def secure(request: Request, call_next):
        # The address the visitor reached this computer at, or its name. Any other name could be a website posing as this one.
        reached,at=request.scope.get('server') or ('127.0.0.1',port)
        allowed={f'{name}:{at}' for name in ('127.0.0.1','localhost',socket.gethostname().lower(),reached)}
        if request.headers.get('host','').lower() not in allowed or not office_client(request):
            return JSONResponse({'error':"Open this with the computer's network address or name, for example http://192.168.1.20:9000/docs."},status_code=403)
        if request.method not in ('GET','HEAD','OPTIONS'):
            origin=request.headers.get('origin')
            origins={f'http://{h}' for h in allowed}
            if origin and origin not in origins:
                return JSONResponse({'error':'Cross-origin writes are not allowed.'},status_code=403)
            if not secrets.compare_digest(request.headers.get('x-navdb-token',''),app.state.token):
                return JSONResponse({'error':'The local connection needs to be refreshed.','code':'TOKEN_RENEWAL_REQUIRED'},status_code=403)
            upload = request.url.path=='/api/updates/upload'
            expected = 'application/octet-stream' if upload else 'application/json'
            if request.headers.get('content-type','').split(';')[0]!=expected:
                return JSONResponse({'error':f'Expected {expected}.'},status_code=415)
            try: length=int(request.headers.get('content-length','0'))
            except ValueError: return JSONResponse({'error':'Invalid body length.'},status_code=400)
            if length>(256*1024**2 if upload else 1_000_000) or length<0:
                return JSONResponse({'error':'Request body is too large.'},status_code=413)
        response=await call_next(request)
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
           'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"})
        return response

    @app.exception_handler(APIError)
    async def api_error(request,exc): return JSONResponse({'error':str(exc)},status_code=exc.status)

    @app.exception_handler(ValueError)
    async def value_error(request,exc): return JSONResponse({'error':str(exc)},status_code=400)

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity_error(request,exc):
        message=str(exc)
        if 'UNIQUE' in message: message='This name or assignment already exists in the selected location.'
        elif 'CHECK' in message: message='The end date must be after the start date.'
        elif 'overlapping membership' in message: message='A selected fund already has a membership overlapping these dates. No changes were saved.'
        return JSONResponse({'error':message},status_code=409)

    def connection(): return connect(app.state.root)

    from .update_api import update_router
    app.include_router(update_router(app.state.root))

    @app.get('/api/security-token')
    def security_token(): return {'csrf_token':app.state.token}

    @app.get('/api/bootstrap')
    def get_bootstrap():
        conn=connection()
        try: return bootstrap(conn)|{'csrf_token':app.state.token}
        finally: conn.close()

    @app.get('/api/funds')
    def get_funds(request:Request):
        conn=connection()
        try: return funds(conn,dict(request.query_params))
        finally: conn.close()

    @app.get('/api/funds/{fund_id}')
    def get_fund(fund_id:int):
        conn=connection()
        try: return fund_detail(conn,fund_id)
        finally: conn.close()

    @app.get('/api/freshness')
    def get_freshness(fund_ids:str,as_of:str):
        as_of=parse_day(as_of).isoformat()
        try: ids=[int(item) for item in fund_ids.split(',')]
        except ValueError: raise ValueError('Fund IDs must be integers.') from None
        if not 1<=len(ids)<=200 or len(set(ids))!=len(ids) or any(i<1 for i in ids): raise ValueError('Select between 1 and 200 distinct funds.')
        conn=connection()
        try:
            result=[]
            for fund_id in ids:
                nav=conn.execute("""SELECT n.valuation_date,n.raw_value FROM nav_observations n JOIN nav_series s ON s.id=n.series_id
                    JOIN plans p ON p.id=s.plan_id WHERE p.fund_id=? AND p.plan_type='DIRECT' AND s.option_type='GROWTH'
                    AND s.representative=1 AND n.valuation_date<=? ORDER BY n.valuation_date DESC LIMIT 1""",(fund_id,as_of)).fetchone()
                ter=conn.execute("""SELECT e.observation_date,e.total_raw FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
                    WHERE p.fund_id=? AND p.plan_type='DIRECT' AND e.scope='plan' AND e.total_ter_scaled IS NOT NULL
                    AND e.observation_date<=? ORDER BY e.observation_date DESC,e.id DESC LIMIT 1""",(fund_id,as_of)).fetchone()
                conflict=bool(ter and conn.execute("""SELECT COUNT(DISTINCT e.total_ter_scaled) FROM expense_disclosures e JOIN plans p ON p.id=e.plan_id
                    WHERE p.fund_id=? AND p.plan_type='DIRECT' AND e.scope='plan' AND e.observation_date=? AND e.total_ter_scaled IS NOT NULL""",(fund_id,ter['observation_date'])).fetchone()[0]>1)
                result.append({'fund_id':fund_id,'nav_date':nav['valuation_date'] if nav else None,'nav_value':nav['raw_value'] if nav else None,
                    'ter_date':ter['observation_date'] if ter else None,'ter_value':ter['total_raw'] if ter and not conflict else None,'ter_conflict':conflict})
            return {'as_of':as_of,'funds':result}
        finally: conn.close()

    @app.get('/api/taxonomy')
    def get_taxonomy():
        conn=connection()
        try: return taxonomy(conn)
        finally: conn.close()

    @app.get('/api/peers')
    def get_peers(request:Request):
        conn=connection()
        try: return peers(conn,dict(request.query_params))
        finally: conn.close()

    @app.get('/api/peers/{peer_id}')
    def get_peer(peer_id:int,request:Request):
        conn=connection()
        try: return peer_detail(conn,peer_id,dict(request.query_params))
        finally: conn.close()

    @app.get('/api/nav')
    def get_nav(series_id:int):
        conn=connection()
        try:
            if not conn.execute('SELECT 1 FROM nav_series WHERE id=?',(series_id,)).fetchone(): raise APIError('Series not found.',404)
            return rows(conn,'SELECT valuation_date date,raw_value value,source_id,source_row FROM nav_observations WHERE series_id=? ORDER BY valuation_date',(series_id,))
        finally: conn.close()

    @app.get('/api/nav/point-to-point')
    def get_point_to_point(fund_ids:str,start:str,end:str):
        conn=connection()
        try: return point_to_point(conn,fund_ids,start,end)
        finally: conn.close()

    @app.get('/api/nav/history')
    def get_nav_history(fund_ids:str,start:str,end:str):
        conn=connection()
        try: return nav_history(conn,fund_ids,start,end)
        finally: conn.close()

    @app.get('/api/issues')
    def get_issues(page:int=1,kind:str=''):
        page=integer(page,'Page'); conn=connection()
        try:
            where="status='open'"; params=[]
            if kind: where+=' AND kind=?';params.append(kind)
            total=conn.execute(f'SELECT COUNT(*) FROM data_issues WHERE {where}',params).fetchone()[0]
            return {'items':rows(conn,f'SELECT id,kind,entity,detail,source_id,source_row FROM data_issues WHERE {where} ORDER BY id DESC LIMIT 30 OFFSET ?', [*params,(page-1)*30]),'total':total,'page':page}
        finally: conn.close()

    @app.get('/api/export')
    def get_export(request:Request):
        conn=connection()
        try:
            payload,filename=export_data(conn,dict(request.query_params))
            return Response(payload,media_type='text/csv',headers={'Content-Disposition':attachment(filename)})
        finally: conn.close()

    @app.get('/api/returns/anchors')
    def get_anchors(end_date:str,periods:str,custom:str|None=None):
        return period_anchors(end_date,periods.split(','),custom)

    @app.get('/api/anchor-dates')
    def list_anchor_dates(include_archived:bool=False):
        conn=connection()
        try: return rows(conn,'SELECT * FROM anchor_dates'+('' if include_archived else ' WHERE archived=0')+' ORDER BY anchor_date DESC,name')
        finally: conn.close()

    @app.post('/api/anchor-dates',status_code=201)
    def create_anchor(body:SavedAnchor):
        name=body.name.strip()
        if not name: raise ValueError('Anchor name is required.')
        day=parse_day(body.anchor_date).isoformat();conn=connection()
        try:
            with conn:
                stamp=now()
                record_id=conn.execute('INSERT INTO anchor_dates(name,anchor_date,archived,created_at,updated_at) VALUES(?,?,?,?,?)',(name,day,int(body.archived),stamp,stamp)).lastrowid
                audit(conn,'anchor_date_create',{'id':record_id,'name':name,'anchor_date':day})
                return dict(conn.execute('SELECT * FROM anchor_dates WHERE id=?',(record_id,)).fetchone())
        finally: conn.close()

    @app.patch('/api/anchor-dates/{anchor_id}')
    def edit_anchor(anchor_id:int,body:SavedAnchor):
        name=body.name.strip()
        if not name: raise ValueError('Anchor name is required.')
        day=parse_day(body.anchor_date).isoformat();conn=connection()
        try:
            with conn:
                if not conn.execute('UPDATE anchor_dates SET name=?,anchor_date=?,archived=?,updated_at=? WHERE id=?',(name,day,int(body.archived),now(),anchor_id)).rowcount:
                    raise APIError('Anchor date not found.',404)
                audit(conn,'anchor_date_edit',{'id':anchor_id,'name':name,'anchor_date':day,'archived':body.archived})
                return dict(conn.execute('SELECT * FROM anchor_dates WHERE id=?',(anchor_id,)).fetchone())
        finally: conn.close()

    @app.post('/api/returns/calculate')
    def calculate_returns(body:ReturnRequest):
        conn=connection()
        try: return calculate(conn,body.fund_ids,body.end_date,[a.model_dump() for a in body.anchors])
        finally: conn.close()

    @app.post('/api/peers/{peer_id}/comparisons/calculate')
    def calculate_peer(peer_id:int,body:ComparisonRequest):
        conn=connection()
        try: result=compare(conn,peer_id,body.end_date,[a.model_dump() for a in body.anchors],membership_as_of=body.membership_as_of)
        finally: conn.close()
        # The page shows no daily TER, which is nearly all of the size. The signature covers it and saved comparisons keep it.
        for fund in result['funds']:
            for period in fund['periods']:
                if period['ter_coverage']: del period['ter_coverage']['segments']
        return result

    @app.get('/api/peers/{peer_id}/returns-history')
    def returns_history(peer_id:int,anchor_date:str,start_date:str,end_date:str,membership_as_of:str|None=None):
        conn=connection()
        try:
            conn.execute('BEGIN')
            return peer_timeseries(conn,peer_id,anchor_date,start_date,end_date,membership_as_of)
        finally: conn.close()

    @app.get('/api/peers/{peer_id}/rolling-returns')
    def rolling_returns(peer_id:int,period:str,start_date:str,end_date:str,days:int|None=None,membership_as_of:str|None=None):
        conn=connection()
        try:
            conn.execute('BEGIN')
            return peer_timeseries(conn,peer_id,None,start_date,end_date,membership_as_of,period,days)
        finally: conn.close()

    @app.get('/api/peers/{peer_id}/rolling-grid')
    def rolling_several(peer_id:int,periods:str,start_date:str,end_date:str,days:int|None=None,membership_as_of:str|None=None):
        conn=connection()
        try:
            conn.execute('BEGIN')
            data=rolling_grid(conn,peer_id,start_date,end_date,[p.strip() for p in periods.split(',') if p.strip()],days,membership_as_of)
        finally: conn.close()
        # Large lists of plain numbers, so FastAPI's own conversion is skipped.
        return Response(json.dumps(data,allow_nan=False,separators=(',',':')),media_type='application/json')

    @app.post('/api/peers/{peer_id}/comparisons',status_code=201)
    def save_peer(peer_id:int,body:SaveComparisonRequest):
        conn=connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            with conn: return save_snapshot(conn,peer_id,body.end_date,[a.model_dump() for a in body.anchors],body.expected_signature,body.membership_as_of)
        finally: conn.close()

    @app.get('/api/peers/{peer_id}/comparisons')
    def list_peer(peer_id:int):
        conn=connection()
        try: return rows(conn,'SELECT id,peer_set_id,created_at,end_date,calculation_version FROM comparison_snapshots WHERE peer_set_id=? ORDER BY id DESC LIMIT 100',(peer_id,))
        finally: conn.close()

    @app.get('/api/peers/{peer_id}/comparisons/{snapshot_id}')
    def get_snapshot(peer_id:int,snapshot_id:int):
        conn=connection()
        try:
            row=conn.execute('SELECT * FROM comparison_snapshots WHERE id=? AND peer_set_id=?',(snapshot_id,peer_id)).fetchone()
            if not row: raise APIError('Saved comparison not found.',404)
            return {'id':row['id'],'created_at':row['created_at'],'result':snapshot_result(conn,row)}
        finally: conn.close()

    @app.api_route('/api/{resource}',methods=['POST'])
    @app.api_route('/api/{resource}/{record_id}',methods=['PATCH','DELETE','PUT'])
    def edit_resource(resource:str,request:Request,body:dict[str,Any],record_id:int|None=None):
        path=f'/api/{resource}'+(f'/{record_id}' if record_id is not None else '')
        conn=connection()
        try:
            with conn: result=mutate(conn,request.method,path,body)
            return JSONResponse(result,status_code=201 if request.method=='POST' else 200)
        finally: conn.close()

    from .api_docs import add_docs
    add_docs(app)

    @app.get('/',include_in_schema=False)
    def home(): return RedirectResponse('/docs')

    return app
