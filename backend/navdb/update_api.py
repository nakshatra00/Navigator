"""Bounded file uploads and shared update activity for office clients."""
import json
from urllib.parse import unquote
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from starlette.concurrency import run_in_threadpool

from .workspace import connect
from .manual_update import Busy, detect, update

FILE_LIMIT, TOTAL_LIMIT = 64 * 1024**2, 256 * 1024**2


def update_router(root):
    router = APIRouter(prefix='/api/updates')

    def run(kind, payload=None):
        try:
            with closing(connect(root)) as conn:
                if payload is None or getattr(conn, 'amfi', False): return update(conn, root, kind=kind, upload=payload)
                if len(payload) != 1: raise ValueError('Upload one file at a time.')
                return update(conn, root, kind=detect(*payload[0]), upload=payload[0][1])      # the earlier nav.sqlite
        except Busy as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get('')
    def activity():
        lock = root / 'data/manual_update.lock'
        try:
            active = lock.read_text().split()[-1]
        except (FileNotFoundError, IndexError):
            active = None
        history = []
        paths = (root / 'reports/manual_updates').glob('*.json')
        for path in sorted(paths, key=lambda p: p.stat().st_mtime_ns, reverse=True)[:10]:
            try:
                item = json.loads(path.read_text(encoding='utf8'))
            except (OSError, ValueError):
                continue
            if item.get('status') == 'running' and item.get('run_id') != active:
                item['status'] = 'interrupted'
            history.append(item)
        return {'active': active, 'history': history}

    @router.get('/files', response_class=PlainTextResponse)
    def files():
        """The AMFI files to download, a kind and an address on each line, for the update button (a cmd file)."""
        from .web import bootstrap
        with closing(connect(root)) as conn: return ''.join(f"{d['kind']} {d['url']}\n" for d in bootstrap(conn).get('downloads', ()))

    @router.post('/run/{kind}')
    def refresh(kind: Literal['all','nav','ter']):
        return run(kind)

    @router.post('/upload')
    async def upload(request: Request):
        """The files one after another in the body; the X-Files header lists [name, size] for each."""
        try:
            files = [(str(name)[:200], int(size)) for name, size in json.loads(unquote(request.headers.get('x-files', '')))]
        except (ValueError, TypeError):
            raise ValueError('The list of files is missing.') from None
        if not 1 <= len(files) <= 20: raise ValueError('Choose between 1 and 20 files.')
        for name, size in files:
            if size <= 0: raise ValueError(f'{name} is empty.')
            if size > FILE_LIMIT: raise ValueError(f'{name} is over 64 MB.')
        total, data = sum(size for _, size in files), bytearray()
        if total > TOTAL_LIMIT: raise ValueError('Choose files up to 256 MB in all.')
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > total: break
        if len(data) != total: raise ValueError('The upload was incomplete. Try again.')
        uploads, at = [], 0
        for name, size in files: uploads.append((name, bytes(data[at:at + size]))); at += size
        del data
        for name, content in uploads: detect(name, content)
        result = await run_in_threadpool(run, 'all', uploads)
        if request.headers.get('accept') != 'text/plain': return result
        if result['errors']: return PlainTextResponse('Not updated: ' + ' '.join(result['errors']) + '\n')
        added = [f"{kind.upper()} {result['summary'][kind]['added']}" for kind in ('nav', 'ter') if kind in result.get('summary', {})]
        return PlainTextResponse('Done. New values: ' + ', '.join(added) + '.\n')

    return router
