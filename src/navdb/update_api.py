"""Bounded file uploads and shared update activity for office clients."""
import json
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from .workspace import connect
from .manual_update import Busy, update


def update_router(root):
    router = APIRouter(prefix='/api/updates')

    def run(kind, payload=None):
        try:
            with closing(connect(root)) as conn:
                return update(conn, root, kind=kind, upload=payload)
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

    @router.post('/run/{kind}')
    def refresh(kind: Literal['all','nav','ter']):
        return run(kind)

    @router.post('/upload/{kind}')
    async def upload(kind: Literal['nav','ter'], request: Request):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 32 * 1024**2:
                raise ValueError('Choose a file up to 32 MB.')
            data.extend(chunk)
        if not data:
            raise ValueError('The file is empty.')
        return await run_in_threadpool(run, kind, data)

    return router
