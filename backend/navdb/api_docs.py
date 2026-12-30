"""The API page at /docs: what each call does, with examples that can be run. Its files are kept here, so it works without internet."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .workspace import connect

FILES = Path(__file__).with_name('docs')
ABOUT = '''The backend of NAVigator: AMFI's NAV and TER data, peer sets and return calculations.

**To run a call:** open it, click **Try it out**, change the example if needed, and click **Execute**.

**Calls marked "changes data" act on the real data at once.** There is no login and no undo. Their examples leave the ids blank or 0 for you to fill in.

Dates are written `YYYY-MM-DD`. Find a fund's id with **Search funds** and a peer set's id with **List peer sets**. An error comes back as `{"error": "what went wrong"}`.

### Start it from Command Prompt

From the NAVigator folder: `python -m uvicorn backend.main:app --port 9000`

From the backend folder itself: `python -m uvicorn main:app --port 9000`

On this computer the page is at http://127.0.0.1:9000/docs. Add `--host 0.0.0.0` to the command to open this page from other computers too, at the address of this one, such as http://192.168.1.20:9000/docs. Anyone who can open it can change the data.'''
TAGS = {'Funds and NAV': 'Funds, their NAV history and how current each one is.',
        'Returns': 'Returns, expense ratios and rankings. Nothing is stored.',
        'Peer sets': 'Groups of funds that are compared, and which funds belong to them when.',
        'Saved comparisons': 'Snapshots of a comparison, kept exactly as calculated.',
        'Anchor dates': 'Named start dates for returns.',
        'Categories': "AMFI's categories, which are read-only, and your own.",
        'Data update': 'Bring NAV and TER up to date from AMFI.',
        'App': 'Used by the website itself.'}
DAY, START, OLD = '2026-12-24', '2026-09-24', '2025-12-24'
ANCHORS = [{'key': '1M', 'anchor_date': '2026-11-24'}, {'key': '1Y', 'anchor_date': OLD}]
COMPARE = {'end_date': DAY, 'anchors': ANCHORS, 'membership_as_of': DAY}


def q(name, about, example=None, required=False, type='string', **more):
    return {'name': name, 'in': 'query', 'required': required, 'description': about, 'schema': {'type': type} | more} | ({'example': example} if example is not None else {})


AS_OF = q('as_of', 'Show peer-set membership on this day. Today if left out.')
# (method, path): (tag, title, explanation, query parameters, example body)
CALLS = {
    ('get', '/api/funds'): ('Funds and NAV', 'Search funds', 'A page of funds with their latest NAV and TER.', [
        q('q', 'Words in the fund name or its AMFI code.', 'gilt'), q('amc_id', 'Only this fund house.', type='integer'), q('subcategory_id', 'Only this subcategory.', type='integer'),
        q('peer_id', 'Only funds in this peer set.', type='integer'), AS_OF, q('page', 'Page number, from 1.', type='integer', default=1), q('limit', 'Funds a page, up to 100.', type='integer', default=30)], None),
    ('get', '/api/funds/{fund_id}'): ('Funds and NAV', 'One fund', 'Its NAV series, expense ratios, categories and peer sets.', None, None),
    ('get', '/api/nav'): ('Funds and NAV', 'NAV history', 'Every NAV of one series. Take `series_id` from **One fund**.', None, None),
    ('get', '/api/nav/point-to-point'): ('Funds and NAV', 'NAV from point to point', 'The NAV on two dates and the return between them, with AMFI codes and ISINs. Each NAV is the latest in the seven days up to its date. The annualised return is compounded over more than one year, otherwise simple.', [
        q('fund_ids', 'Up to 200 fund ids, separated by commas.', 'FUNDS', True), q('start', 'The first date.', START, True), q('end', 'The last date.', DAY, True)], None),
    ('get', '/api/nav/history'): ('Funds and NAV', 'NAV history of several funds', 'Every published NAV in the dates, one row a day. The values are in the order of `funds`, and blank ones are null.', [
        q('fund_ids', 'Up to 200 fund ids, separated by commas.', 'FUNDS', True), q('start', 'First day.', START, True), q('end', 'Last day.', DAY, True)], None),
    ('get', '/api/freshness'): ('Funds and NAV', 'How current funds are', 'The last NAV and TER on or before a day.', [
        q('fund_ids', 'Up to 200 fund ids, separated by commas.', 'FUNDS', True), q('as_of', 'The day to look back from.', DAY, True)], None),
    ('get', '/api/issues'): ('Funds and NAV', 'Data quality issues', 'Thirty a page, newest first. `kind` limits them to one type.', None, None),
    ('get', '/api/returns/anchors'): ('Returns', 'Start dates for periods', 'Turns periods such as 1M or 1Y into start dates.', [
        q('end_date', 'Last day of the returns.', DAY, True), q('periods', 'Separated by commas: FYTD, QTD, 1D, 1W, 2W, 1M, 2M, 3M, 6M, 1Y, 3Y, 5Y or CUSTOM.', '1M,3M,1Y', True), q('custom', 'The start date for CUSTOM.')], None),
    ('post', '/api/returns/calculate'): ('Returns', 'Returns of chosen funds', 'Net return, average TER and estimated gross return from each start date. Annualised returns are compounded over more than one year, otherwise simple.', None, {'fund_ids': 'FUNDS', 'end_date': DAY, 'anchors': ANCHORS}),
    ('post', '/api/peers/{peer_id}/comparisons/calculate'): ('Returns', 'Compare a peer set', "Returns, ranks and quartile gaps. The `signature` in the answer is needed to save it.", None, COMPARE),
    ('get', '/api/peers/{peer_id}/returns-history'): ('Returns', 'Returns history from a fixed start', 'Returns and ranks for each day, always from the same start date.', [
        q('anchor_date', 'The fixed start date.', OLD, True), q('start_date', 'First day to show.', START, True), q('end_date', 'Last day to show.', DAY, True), q('membership_as_of', 'Use the members on this day.')], None),
    ('get', '/api/peers/{peer_id}/rolling-returns'): ('Returns', 'Rolling returns', 'Returns and ranks for each day, over a period that moves with it.', [
        q('period', 'Such as 1M, 1Y or 3Y, or CUSTOM with days.', '1M', True), q('start_date', 'First day to show.', START, True), q('end_date', 'Last day to show.', DAY, True),
        q('days', 'Length of a CUSTOM period.', type='integer'), q('membership_as_of', 'Use the members on this day.')], None),
    ('get', '/api/peers/{peer_id}/rolling-grid'): ('Returns', 'Rolling returns for several periods', 'The same returns and ranks for up to 12 periods in one answer, much faster. Only days with a NAV are given. Every list follows the order of `dates`, and the outer lists follow `funds`.', [
        q('periods', 'Separated by commas: 1W, 2W, 1M, 2M, 3M, 6M, 1Y, 3Y, 5Y or CUSTOM.', '1M,1Y,3Y', True), q('start_date', 'First day to show.', START, True), q('end_date', 'Last day to show, at most ten years later.', DAY, True),
        q('days', 'Length of a CUSTOM period.', type='integer'), q('membership_as_of', 'Use the members on this day.')], None),
    ('get', '/api/peers'): ('Peer sets', 'List peer sets', 'With the number of funds in each.', [AS_OF], None),
    ('get', '/api/peers/{peer_id}'): ('Peer sets', 'One peer set', 'Its funds, past and present.', [AS_OF], None),
    ('post', '/api/peers'): ('Peer sets', 'Create a peer set', '', None, {'name': 'My peer set', 'subcategory_id': 0, 'description': ''}),
    ('patch', '/api/peers/{peer_id}'): ('Peer sets', 'Edit a peer set', 'Send only what changes. `archived: false` restores it.', None, {'name': 'New name'}),
    ('delete', '/api/peers/{peer_id}'): ('Peer sets', 'Archive a peer set', 'It is hidden, not deleted.', None, {}),
    ('post', '/api/memberships'): ('Peer sets', 'Add funds to a peer set', 'Up to 200 funds from a day. Leave out `valid_to` if they stay.', None, {'peer_set_id': 0, 'fund_ids': [0], 'valid_from': '2026-01-01', 'reason': ''}),
    ('patch', '/api/memberships/{membership_id}'): ('Peer sets', "Change a membership's dates", 'Take the membership id from **One peer set**.', None, {'valid_from': '2026-01-01'}),
    ('delete', '/api/memberships/{membership_id}'): ('Peer sets', 'End a membership', 'The fund leaves on this day. Its earlier membership is kept.', None, {'on': DAY}),
    ('get', '/api/export'): ('Peer sets', 'Download as CSV', 'NAV or TER of a peer set.', [
        q('peer_id', 'The peer set.', 'PEER', True, 'integer'), q('dataset', 'nav_matrix has one column a fund.', 'nav_matrix', enum=['nav', 'nav_matrix', 'expenses']), q('start', 'First day.', '2026-12-01'), q('end', 'Last day.', DAY),
        q('membership', 'For nav_matrix: the members on one day, or everyone who was a member in the period.', enum=['fixed', 'historical']), q('as_of', 'For fixed membership: the day.')], None),
    ('get', '/api/peers/{peer_id}/comparisons'): ('Saved comparisons', 'List saved comparisons', 'The latest 100 of a peer set.', None, None),
    ('get', '/api/peers/{peer_id}/comparisons/{snapshot_id}'): ('Saved comparisons', 'One saved comparison', '', None, None),
    ('post', '/api/peers/{peer_id}/comparisons'): ('Saved comparisons', 'Save a comparison', 'Send the same request as **Compare a peer set**, with the `signature` it returned.', None, COMPARE | {'expected_signature': 'the 64-character signature'}),
    ('get', '/api/anchor-dates'): ('Anchor dates', 'List anchor dates', '', None, None),
    ('post', '/api/anchor-dates'): ('Anchor dates', 'Create an anchor date', '', None, {'name': 'Budget day', 'anchor_date': '2026-02-01', 'archived': False}),
    ('patch', '/api/anchor-dates/{anchor_id}'): ('Anchor dates', 'Edit an anchor date', 'Send all three values. `archived: true` hides it.', None, {'name': 'Budget day', 'anchor_date': '2026-02-01', 'archived': False}),
    ('get', '/api/taxonomy'): ('Categories', 'List categories and subcategories', '', None, None),
    ('post', '/api/categories'): ('Categories', 'Create a category', '', None, {'name': 'My category'}),
    ('patch', '/api/categories/{category_id}'): ('Categories', 'Edit your category', '', None, {'name': 'New name', 'archived': False}),
    ('delete', '/api/categories/{category_id}'): ('Categories', 'Archive your category', '', None, {}),
    ('post', '/api/subcategories'): ('Categories', 'Create a subcategory', 'Under one of your own categories.', None, {'category_id': 0, 'name': 'My subcategory'}),
    ('patch', '/api/subcategories/{subcategory_id}'): ('Categories', 'Edit your subcategory', '', None, {'name': 'New name'}),
    ('delete', '/api/subcategories/{subcategory_id}'): ('Categories', 'Archive your subcategory', '', None, {}),
    ('post', '/api/classifications'): ('Categories', 'Put a fund in your subcategory', '', None, {'fund_id': 0, 'subcategory_id': 0}),
    ('delete', '/api/classifications/{classification_id}'): ('Categories', 'Take a fund out of your subcategory', 'Take the id from **One fund**.', None, {}),
    ('put', '/api/representatives/{series_id}'): ('Funds and NAV', "Choose a fund's main Direct Growth series", 'Used when a fund has more than one.', None, {}),
    ('get', '/api/updates'): ('Data update', 'Update history', 'The last ten updates, and whether one is running.', None, None),
    ('get', '/api/updates/files'): ('Data update', 'AMFI files to download', 'The addresses that bring the data up to date, one a line.', None, None),
    ('post', '/api/updates/run/{kind}'): ('Data update', 'Update from AMFI', 'Needs internet on this computer and takes a minute or more.', None, None),
    ('post', '/api/updates/upload'): ('Data update', 'Upload an AMFI file', 'One original NAV, TER or scheme list file, up to 64 MB. Takes about a minute. The website can send several together.', None, None),
    ('get', '/api/bootstrap'): ('App', 'What the website loads first', 'Latest dates, counts, categories and download links.', None, None),
    ('get', '/api/security-token'): ('App', 'Token for changes', 'Your own programs send it as the `X-Navdb-Token` header on every call that is not a GET. It changes when the backend restarts. This page adds it for you.', None, None),
}
READS = ('/api/returns/calculate', '/api/peers/{peer_id}/comparisons/calculate')      # POST, but they change nothing
GENERIC = ('/api/{resource}', '/api/{resource}/{record_id}')                          # shown once for each resource instead


def real_ids(root):
    """A peer set, two of its funds and a NAV series, so that the examples that only read run as they are."""
    try:
        with closing(connect(root)) as conn:
            peer = conn.execute('''SELECT p.id FROM peer_sets p JOIN peer_set_memberships m ON m.peer_set_id=p.id
                WHERE p.archived=0 GROUP BY p.id HAVING count(*)>1 ORDER BY p.id''').fetchone()
            funds = [x[0] for x in conn.execute('SELECT DISTINCT fund_id FROM peer_set_memberships WHERE peer_set_id=? ORDER BY fund_id LIMIT 2', (peer[0],))] if peer \
                else [x[0] for x in conn.execute('SELECT id FROM funds LIMIT 2')]
            series = conn.execute("SELECT s.id FROM nav_series s JOIN plans p ON p.id=s.plan_id WHERE p.fund_id=? AND s.representative=1", funds[:1] or [0]).fetchone()
        return funds or [1, 2], peer[0] if peer else 1, series[0] if series else 1
    except (sqlite3.Error, ValueError, OSError): return [1, 2], 1, 1


def describe(app):
    funds, peer, series = real_ids(app.state.root)
    ids = {'fund_id': funds[0], 'peer_id': peer, 'series_id': series}
    spec = get_openapi(title='NAVigator API', version='1.0', description=ABOUT, routes=[r for r in app.routes if getattr(r, 'path', '') not in GENERIC],
                       tags=[{'name': k, 'description': v} for k, v in TAGS.items()])
    found = spec['paths']; spec['paths'] = {}
    for (method, path), (tag, title, about, query, body) in CALLS.items():
        call = found.get(path, {}).pop(method, None) or {'responses': {'201' if method == 'post' else '200': {'description': 'Done'}}, 'parameters': [
            {'name': part.strip('{}'), 'in': 'path', 'required': True, 'schema': {'type': 'integer'}} for part in path.split('/') if part.startswith('{')]}
        changes = method != 'get' and path not in READS
        call.update(tags=[tag], summary=title + (' (changes data)' if changes else ''), description=('**Changes data.** ' if changes else '') + about, operationId=f'{method} {path}')
        if query is not None: call['parameters'] = [p for p in call.get('parameters', ()) if p['in'] == 'path'] + [dict(p) for p in query]
        for p in call.get('parameters', ()):
            if p['name'] in ids and p.get('required') and not changes: p['example'] = ids[p['name']]
            if p.get('example') == 'FUNDS': p['example'] = ','.join(map(str, funds))
        call['responses'].pop('422', None)
        call['responses']['400'] = {'description': 'The request is not valid. `error` says why.'}
        if body is not None:
            content = call.setdefault('requestBody', {'required': True, 'content': {'application/json': {'schema': {'type': 'object'}}}})['content']
            content['application/json']['example'] = {k: funds if v == 'FUNDS' else v for k, v in body.items()}
        if path == '/api/updates/upload': call['requestBody'] = {'required': True, 'content': {'application/octet-stream': {'schema': {'type': 'string', 'format': 'binary'}}}}
        spec['paths'].setdefault(path, {})[method] = call
    left = [(m, p) for p, calls in found.items() for m in calls]
    if left: raise RuntimeError(f'Add these calls to api_docs.CALLS: {left}')
    return spec


def add_docs(app):
    def openapi():
        if not app.openapi_schema: app.openapi_schema = describe(app)
        return app.openapi_schema
    app.openapi = openapi
    app.get('/docs', include_in_schema=False)(lambda: FileResponse(FILES / 'index.html'))
    app.mount('/docs/files', StaticFiles(directory=FILES), name='docs')
