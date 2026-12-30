"""Classify every AMFI code, group codes into schemes, and join TER to schemes.

Order of trust for a TER identity (scheme code + published name):
  exact     the published name belongs to one scheme active at the time, or the same
            official scheme code was already joined that way
  inferred  a rename AMFI's files do not state: the old name stops as the new one
            starts. Kept only when NAVs confirm it (see spread())
            or, for funds with a single plan, name, date, category and rate all carry over
  unlinked  everything else; the TER is stored, with the reason, and never guessed
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from difflib import SequenceMatcher

from .core import now
from .parsers import normalize

OPTION = (r'(?:growth|cumulative|idcw|dividend|bonus|income distribution|payout|reinvest\w*|daily|weekly|fortnightly|'
          r'monthly|quarterly|half[ -]?yearly|annual|yearly|div)\b(?!\s+interval)')
VARIANT = re.compile(r'institutional|\binst\b|\bretail\b|super|\bplan [b-z]\b|discontinued|defunct|\beco\b|provident fund|\bpf\b|fixed period', re.I)
UNCLAIMED = re.compile(r'unclaimed', re.I)
SIDE = re.compile(r'segregated portfolio|\(segregated|\bSG ?\d\b', re.I)      # a side pocket, not the fund itself
COUNT = re.compile(r'\([^()]*(?:\bno\.? of|number of|scheme has)[^()]*\)?', re.I)
NOTE = re.compile(r'\((?=[^()]*(?:segregated|erstwhile|formerly|earlier|eralier|previously|known as|under winding|existing number|scheme has))[^()]*(?:\([^()]*\)[^()]*)*\)?', re.I)
# Fund-house renames. Used only to propose a match, which NAVs must then confirm.
BRANDS = [('IDFC', 'Bandhan'), ('Reliance', 'Nippon India'), ('DHFL Pramerica', 'PGIM India'), ('IIFL', '360 ONE'),
          ('Essel', 'Navi'), ('BOI AXA', 'Bank of India'), ('Indiabulls', 'Groww'), ('Yes', 'WhiteOak Capital'), ('Mahindra', 'Mahindra Manulife'),
          ('Principal', 'Sundaram'), ('BNP Paribas', 'Baroda BNP Paribas'), ('Baroda', 'Baroda BNP Paribas'), ('L&T', 'HSBC'),
          ('IDBI', 'LIC MF'), ('Invesco India', 'Invesco India'), ('S&P BSE', 'BSE')]


def parent(label):
    """Scheme name without its plan and option suffix."""
    x = re.sub(r'\s+', ' ', label).strip()
    x = re.sub(r'[\s\-–(_]+\b(?:direct|regular)\b(?!\s+savings|\s+income|\s+growth fund).*$', '', x, flags=re.I) or x
    x = re.sub(r'\s*[-–(]+\s*(?:' + OPTION + r').*$', '', x, flags=re.I) or x
    y = re.sub(r'\s+(?:growth|idcw|dividend|bonus)(?:\s+(?:plan|option|payout|reinvestment|sub[- ]option))*\s*$', '', x, flags=re.I)
    if len(y) > 8 and re.search(r'fund|scheme|series|plan', y, re.I): x = y
    return x.strip(' -–(')


def trunk(name):
    """Scheme name also without an old plan variant, so that its codes stay with the scheme."""
    x = parent(name)
    y = re.sub(r'[\s\-–(]+(?:retail|(?:super )?institutional|wholesale|super plus|super plan|discipline advantage|unclaimed)\b.*$', '', x, flags=re.I)
    return y if y != x and re.search(r'fund|scheme|plan|fof', y, re.I) else x


def core(name):
    return normalize(NOTE.sub(' ', name)) or normalize(name)


def loose(name):
    """Name without tenure, maturity date or tags, which AMFI prints in one file and not the other."""
    x = re.sub(r'\((?:\d+(?:\s*days?)?|fmp|fof|[a-z0-9]*etf)\)?|\b\d+\s*days?\b|\b\d\d?/\d\d?/\d{2,4}\b', ' ', trunk(NOTE.sub(' ', name)), flags=re.I)
    return normalize(re.sub(r'exchange traded fund', 'etf', x, flags=re.I))


def plan_word(name, plan, option):
    """DIRECT, REGULAR or ''. AMFI's plan column is wrong for a few codes; a Direct option or name wins over it."""
    text = plan or ''
    for t in (option, name):
        if re.search(r'\bdirect\b', t, re.I) and not re.search(r'\bregular\b', t, re.I): return 'DIRECT'
    for t in (text, option, name):
        t = re.sub(r'regular (?:savings|income|growth fund)', '', t, flags=re.I)
        d, r = bool(re.search(r'\bdirect\b', t, re.I)), bool(re.search(r'\bregular\b(?! *(?:idcw|dividend))', t, re.I))
        if d != r: return 'DIRECT' if d else 'REGULAR'
    return ''


def option_word(name, option):
    # AMFI's option column says Growth for some codes whose name, and NAV, are plainly IDCW or Bonus.
    tail = re.sub(r'unclaimed (?:idcw|dividend)|dividend yield', '', re.split(r'\bfund\b|\bscheme\b', name, flags=re.I)[-1], flags=re.I)
    if not re.search(r'growth|cumulative|appreciation', tail, re.I):
        if re.search(r'idcw|dividend|income distribution', tail, re.I): return 'IDCW'
        if re.search(r'\bbonus\b', tail, re.I): return 'BONUS'
    for t in (option, name):
        if re.search(r'idcw|dividend|income distribution|\bdiv\b|payout|reinvest', t, re.I): return 'IDCW'
        if re.search(r'\bbonus\b', t, re.I): return 'BONUS'
        if t is option and re.search(r'growth|cumulative|appreciation', t, re.I): return 'GROWTH'
    tail = re.split(r'\bfund\b|\bscheme\b', name, flags=re.I)[-1]
    return 'GROWTH' if re.search(r'growth|cumulative|appreciation|\(g\)', tail, re.I) else 'OTHER'


def frequency(text):
    m = re.search(r'daily|weekly|fortnightly|monthly|quarterly|half[ -]?yearly|annual|yearly', text, re.I)
    return {'yearly': 'annual', 'half yearly': 'half-yearly', 'halfyearly': 'half-yearly'}.get(m[0].lower(), m[0].lower()) if m else ''


def structure(category):
    c = category.lower()
    return 'INTERVAL' if 'interval' in c else 'CLOSED' if c.startswith('close') else 'OPEN'


def inside(category):
    return category[category.find('(') + 1:category.rfind(')')].strip() if '(' in category else category


def build_schemes(conn):
    span = {r[0]: (r[1], r[2], r[3]) for r in conn.execute('SELECT amfi_code,min(day),max(day),count(*) FROM nav GROUP BY amfi_code')}
    latest = max(v[1] for v in span.values())
    live = (date.fromisoformat(latest) - timedelta(days=30)).isoformat()
    labels = defaultdict(list)
    for r in conn.execute('SELECT * FROM series_label ORDER BY amfi_code,last_seen,first_seen,(plan<>""),name'): labels[r['amfi_code']].append(r)
    master = {r['amfi_code']: r for r in conn.execute('SELECT * FROM master')}
    fund_house = defaultdict(Counter)     # master company name -> name used in the NAV files
    for code, m in master.items():
        if code in labels: fund_house[m['amc']][labels[code][-1]['amc']] += 1
    groups, info = defaultdict(list), {}
    for code in set(labels) | set(master):
        ls, m = labels.get(code, []), master.get(code)
        last = ls[-1] if ls else None
        name = m['scheme_name'] if m else parent(last['name'])
        amc = last['amc'] if last else (fund_house[m['amc']].most_common(1)[0][0] if fund_house[m['amc']] else m['amc'])
        words = [plan_word(l['name'], l['plan'], l['option']) for l in ls] + ([plan_word(m['nav_name'], '', '')] if m else [])
        votes = Counter(w for w in words if w)
        options = [option_word(l['name'], l['option']) for l in reversed(ls)] + ([option_word(m['nav_name'], '')] if m else [])
        option = next((o for o in options if o != 'OTHER'), 'OTHER')
        if option == 'GROWTH' and ls and m:     # recent files drop the option from the name; the master list keeps it
            option = option_word(m['nav_name'], last['option'])
            if option == 'OTHER': option = 'GROWTH'
        text = ' '.join([l['name'] + ' ' + l['option'] for l in ls] + ([m['nav_name']] if m else []))
        info[code] = dict(name=name, amc=amc, votes=votes, option=option, text=text, last=last, master=m, labels=ls)
        groups[amc, core(trunk(name)) if 'segregated portfolio' not in name.lower() or NOTE.search(name) else normalize(name)].append(code)
    # One transaction with the rest of relink(), so readers never see a half-built or empty list of schemes.
    for table in ('ter_link', 'series', 'scheme_name', 'scheme'): conn.execute('DELETE FROM ' + table)
    amc_ids = {}
    for amc in sorted({k[0] for k in groups}):
        conn.execute('INSERT OR IGNORE INTO amc(name) VALUES(?)', (amc,))
        amc_ids[amc] = conn.execute('SELECT id FROM amc WHERE name=?', (amc,)).fetchone()[0]
    for (amc, key), codes in groups.items():
        codes.sort(); sid = codes[0]
        spans = [span[c] for c in codes if c in span]
        first, end = (min(s[0] for s in spans), max(s[1] for s in spans)) if spans else (None, None)
        newest = max(codes, key=lambda c: (span.get(c, ('', ''))[1], bool(info[c]['master']), -len(info[c]['name']), -c))
        i = info[newest]; m = i['master']
        category = i['last']['category'] if i['last'] else m['structure'] + ' (' + m['category'] + ')'
        launch = min((info[c]['master']['launch_date'] for c in codes if info[c]['master'] and info[c]['master']['launch_date']), default=None)
        conn.execute('INSERT INTO scheme VALUES(?,?,?,?,?,?,?,?,?,?)', (sid, amc_ids[amc], i['name'], structure(category), inside(category),
            launch, first, end, int(bool(end and end >= live)), int(any(info[c]['master'] for c in codes))))
        names = {}
        for c in codes:
            x = info[c]
            for origin, value in [('master', x['master'] and x['master']['scheme_name']), ('master', x['master'] and parent(x['master']['nav_name'])),
                                  *(('nav', parent(l['name'])) for l in x['labels'])]:
                if value:
                    names.setdefault(normalize(value), (value, origin)); names.setdefault(core(value), (value, origin)); names.setdefault(loose(value), (value, origin))
        conn.executemany('INSERT OR IGNORE INTO scheme_name VALUES(?,?,?,?)', ((sid, n, v, o) for n, (v, o) in names.items() if n))
        has_direct = any(info[c]['votes'].get('DIRECT') and not info[c]['votes'].get('REGULAR') for c in codes)
        for c in codes:
            x, v = info[c], info[c]['votes']; s = span.get(c, (None, None, 0)); l = x['last']
            if v and len(v) == 1: plan, basis = next(iter(v)), 'published'
            elif len(v) == 2: plan, basis = v.most_common(1)[0][0], 'published labels disagree; most frequent used'
            elif has_direct: plan, basis = 'REGULAR', 'no label; the scheme has a separate Direct plan'
            else: plan, basis = 'SINGLE', 'no Direct or Regular plan published'
            if plan != 'DIRECT' and VARIANT.search(re.sub(r'^.*?fund', '', x['text'], count=1, flags=re.I)): plan, basis = 'OTHER', 'older plan variant (such as institutional or retail)'
            if UNCLAIMED.search(x['text']): plan, basis = 'OTHER', 'holds unclaimed redemptions or dividends'
            isin = next((y['isin'] for y in reversed(x['labels']) if y['isin']), '') or (re.match(r'IN[A-Z0-9]{10}', x['master']['isin']) or [''])[0] if x['master'] else next((y['isin'] for y in reversed(x['labels']) if y['isin']), '')
            conn.execute('INSERT INTO series VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)', (c, sid, (x['master'] and x['master']['nav_name']) or l['name'], plan, basis,
                x['option'], next((y['option'] for y in reversed(x['labels']) if y['option']), ''), frequency(x['text'].split('Fund')[-1]) if x['option'] == 'IDCW' else '',
                int(bool(SIDE.search(COUNT.sub('', x['text'])))), isin,
                next((y['isin_reinvestment'] for y in reversed(x['labels']) if y['isin_reinvestment']), ''), *s))
    return dict(series=len(info), schemes=len(groups))


def branded(name):
    for old, new in BRANDS:
        if re.match(re.escape(old) + r'\b', name, re.I): yield re.sub('^' + re.escape(old), new, name, flags=re.I)
        elif old == 'S&P BSE' and old in name: yield name.replace(old, new)


STOP = {'fund', 'scheme', 'plan', 'the', 'of', 'and', 'india', 'option', 'mf', 'mutual', 'exchange', 'traded', 'formerly', 'known', 'as'}


def alike(a, b):
    """0 to 1: how close two scheme names are, ignoring word order and filler words."""
    def words(x):
        x = re.sub(r'(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])', ' ', NOTE.sub(' ', x).lower().replace('exchange traded', 'etf'))
        return {w for w in re.findall(r'[a-z0-9]+', x) if w not in STOP}
    a, b = words(a), words(b)
    if not a or not b: return 0.0
    return max(len(a & b) / len(a | b), SequenceMatcher(None, ' '.join(sorted(a)), ' '.join(sorted(b))).ratio())


def best(scored, margin):
    """The one clear winner of [(score, item)], or None."""
    scored = sorted(scored, key=lambda x: -x[0])
    return scored[0][1] if scored and (len(scored) == 1 or scored[0][0] - scored[1][0] >= margin) else None


def house(name):
    return re.match(r'[a-z0-9&]*', name.strip().lower())[0]


def numbers(name):
    """Series, plan and roman numbers in a closed fund's name, without its tenure."""
    x = re.sub(r'\(\s*\d+\s*(?:days?)?[^)]*\)|\b\d+\s*days?\b', ' ', name.lower())
    return set(re.findall(r'\b(\d+|[ivxl]+|[a-z])d?\b', x))


def houses(name):
    """Fund-house words a scheme may carry: its own and those its house later took."""
    found, names = {house(name)}, [name]
    for _ in range(2):
        names = [b for x in names for b in branded(x)]; found |= {house(x) for x in names}
    return found


class Links:
    def __init__(self, conn):
        self.conn = conn
        self.nodes = {r['id']: dict(r) for r in conn.execute('SELECT * FROM ter_scheme WHERE days>0')}
        self.schemes = {r['id']: dict(r) for r in conn.execute('SELECT * FROM scheme')}
        self.names = defaultdict(set)
        for r in conn.execute('SELECT scheme_id,norm FROM scheme_name'): self.names[r['norm']].add(r['scheme_id'])
        self.own = {sid: {normalize(s['name']), core(s['name']), core(trunk(s['name']))} for sid, s in self.schemes.items()}
        self.both = {r[0] for r in conn.execute("SELECT scheme_id FROM series WHERE option='GROWTH' AND plan IN('DIRECT','REGULAR') GROUP BY 1 HAVING count(DISTINCT plan)=2")}
        self.link, self.cache, self.home, self.held = {}, {}, defaultdict(set), set()
        for r in conn.execute('SELECT scheme_id,name FROM scheme_name'): self.home[r[0]].add(house(r[1]))
        # Days each identity covers, one bit a day, so that overlaps are cheap to count.
        self.bits, start = dict.fromkeys(self.nodes, 0), date(2018, 1, 1).toordinal()
        at = {r[0]: date.fromisoformat(r[0]).toordinal() - start for r in conn.execute('SELECT DISTINCT day FROM ter WHERE ter_scheme_id IN(SELECT id FROM ter_scheme)')}
        rows, current, mask = conn.execute('SELECT ter_scheme_id,day FROM ter ORDER BY ter_scheme_id'), None, None
        for nid, d in rows:
            if nid != current:
                if current is not None: self.bits[current] = int.from_bytes(mask, 'little')
                current, mask = nid, bytearray(max(at.values()) // 8 + 1)
            mask[at[d] >> 3] |= 1 << (at[d] & 7)
        if current is not None: self.bits[current] = int.from_bytes(mask, 'little')
        self.used = defaultdict(int)

    def active(self, sid, node, slack=60):
        s = self.schemes[sid]
        if not s['last_nav']: return False
        pad = timedelta(days=slack)
        return (date.fromisoformat(s['first_nav']) - pad).isoformat() <= node['last_day'] and node['first_day'] <= (date.fromisoformat(s['last_nav']) + pad).isoformat()

    def clash(self, sid, nid):
        """True when other identities already give this scheme a TER on more than a few of the same days."""
        return (self.used[sid] & self.bits[nid]).bit_count() > 5

    def by_name(self, nid, forms):
        node, why = self.nodes[nid], 'name not found in NAV files'
        for form in forms:
            found = self.names.get(form, set())
            if not found: continue
            fits = {s for s in found if self.active(s, node)}
            if len(fits) > 1:                  # an old alias must not compete with a scheme's own name
                fits = {s for s in fits if form in self.own[s]} or fits
            if len(fits) > 1: fits = fits & self.both or fits
            if len(fits) > 1: fits = {s for s in fits if (self.confirmed(nid, s) or [0])[0]} if len(fits & self.both) > 1 else fits
            if len(fits) == 1: return next(iter(fits)), ''
            why = 'name fits several schemes active then' if len(fits) > 1 or any(self.active(s, node) for s in found) else 'name fits only schemes not active then'
        return None, why

    def set(self, nid, sid, status, method, evidence=''):
        self.link[nid] = (sid, status, method, evidence); self.used[sid] |= self.bits[nid]

    def contradicted(self, nid, sid):
        s = self.spread(nid, sid)
        return bool(s) and s[1] >= 60 and abs(s[0]) > max(.15, .3 * abs(s[2]))

    def exact(self):
        self.why = {}
        for nid, n in self.nodes.items():
            sid, self.why[nid] = self.by_name(nid, dict.fromkeys((n['norm'], core(n['name']), normalize(parent(n['name'])))))
            if sid: self.set(nid, sid, 'exact', 'name')
        for nid, n in self.nodes.items():      # looser forms only after every full name has its place
            if nid in self.link: continue
            sid, why = self.by_name(nid, (loose(n['name']),))
            if sid and not self.clash(sid, nid) and not self.contradicted(nid, sid): self.set(nid, sid, 'exact', 'name without tenure or dates')
        self.borrowed()
        self.carry()

    def borrowed(self):
        """A fund may take a name another live fund already uses. Its scheme code then still points to the fund it was.

        The name stands when the code's own fund has a TER from elsewhere on those days: AMFI put a wrong code on the row.
        Otherwise the code wins if the name's fund has its own TER then, or if NAVs confirm only one of the two.
        If neither settles it, the TER is held unlinked rather than given to a fund that may be wrong.
        """
        codes, members = defaultdict(list), defaultdict(list)
        for nid, (sid, *_ ) in self.link.items():
            members[sid].append(nid)
            if self.nodes[nid]['code']: codes[self.nodes[nid]['code']].append(nid)
        def covered(sid, nid): return any(self.bits[o] & self.bits[nid] for o in members[sid] if o != nid)
        found = []
        for nids in codes.values():
            if len({self.link[i][0] for i in nids}) < 2: continue
            for nid in nids:
                n, votes = self.nodes[nid], Counter()
                for o in nids:
                    if self.nodes[o]['first_day'] < n['first_day']: votes[self.link[o][0]] += self.nodes[o]['days']
                if not votes: continue
                named, (was, days) = self.link[nid][0], votes.most_common(1)[0]
                if was == named or days < .7 * votes.total() or not self.active(was, n, 0) or covered(was, nid): continue
                fits = {s for s in (was, named) if (self.confirmed(nid, s) or [0])[0]}
                found.append((nid, was, named, was if covered(named, nid) or fits == {was} else named if fits == {named} else None))
        for nid, was, named, sid in found:
            note = f'scheme code was {self.schemes[was]["name"]}, name is {self.schemes[named]["name"]}'
            if sid == named: continue
            del self.link[nid]
            if sid: self.set(nid, sid, 'exact', 'scheme code, name taken from another fund', note)
            else: self.held.add(nid); self.why[nid] = 'held for review: ' + note
            self.used[named] = 0
            for o in members[named]:
                if o in self.link and self.link[o][0] == named: self.used[named] |= self.bits[o]

    def carry(self):
        """Extend links along AMFI's scheme codes, then along a name whose later rows carry a code."""
        for _ in range(5):
            before = len(self.link)
            for key, method in (('code', 'scheme code'), ('norm', 'name, then scheme code')):
                votes = defaultdict(Counter)
                for nid, (sid, status, *_ ) in self.link.items():
                    n = self.nodes[nid]
                    if n[key] and status == 'exact' and (key == 'code' or n['code']): votes[n[key]][sid] += n['days']
                for nid, n in self.nodes.items():
                    if nid in self.link or nid in self.held or not votes.get(n[key]): continue
                    sid, days = votes[n[key]].most_common(1)[0]
                    # AMFI has published codes against the wrong scheme for weeks at a time, so a code needs
                    # a clear majority, free days, and NAVs that do not contradict it.
                    if days < .7 * votes[n[key]].total() or not self.active(sid, n) or self.clash(sid, nid): continue
                    if self.contradicted(nid, sid): self.why[nid] = method + ' contradicted by NAVs'; continue
                    self.set(nid, sid, 'exact', method, n['code'])
            if len(self.link) == before: break

    def spread(self, nid, sid):
        """Compare the Direct-minus-Regular return in NAVs with the Regular-minus-Direct TER.

        Returns (difference in percentage points a year, days compared, TER gap), or None without both plans.
        """
        if (nid, sid) not in self.cache: self.cache[nid, sid] = self._spread(nid, sid)
        return self.cache[nid, sid]

    def _spread(self, nid, sid):
        n = self.nodes[nid]
        def codes(plan): return [x[0] for x in self.conn.execute('''SELECT amfi_code FROM series WHERE scheme_id=? AND plan=? AND option='GROWTH' AND segregated=0
            AND first_nav<=? AND last_nav>=? ORDER BY nav_count DESC LIMIT 3''', (sid, plan, n['last_day'], n['first_day']))]
        def navs(code): return dict(self.conn.execute('SELECT day,value FROM nav WHERE amfi_code=? AND day BETWEEN ? AND ? AND value>0', (code, n['first_day'], n['last_day'])).fetchall())
        regular = [(c, navs(c)) for c in codes('REGULAR')]
        found = []
        for dc in codes('DIRECT'):
            d = navs(dc)
            for rc, r in regular:
                days = sorted(d.keys() & r.keys())
                if len(days) < 15: continue
                length = (date.fromisoformat(days[-1]) - date.fromisoformat(days[0])).days
                if length < 20: continue
                rate = self.conn.execute('''SELECT avg(a.total-b.total)/1e8 FROM ter a JOIN ter b ON b.ter_scheme_id=a.ter_scheme_id AND b.day=a.day AND b.plan='DIRECT'
                    WHERE a.ter_scheme_id=? AND a.plan='REGULAR' AND a.total>0 AND b.total>0 AND a.day BETWEEN ? AND ?''', (nid, days[0], days[-1])).fetchone()[0]
                if rate is None: continue
                actual = (math.log(d[days[-1]] / d[days[0]]) - math.log(r[days[-1]] / r[days[0]])) * 36500 / length
                found.append((actual - rate, length, rate, dc, rc))
        return min(found, key=lambda f: abs(f[0])) if found else None

    def confirmed(self, nid, sid):
        s = self.spread(nid, sid)
        if not s: return None
        gap, length, rate = s[:3]
        return abs(gap) <= max(.05, .1 * abs(rate)) and rate >= .05, f'NAV gap between plans {gap + rate:.2f}, TER gap {rate:.2f} over {length} days'

    def edge(self, nid, last):
        """An identity's first or last positive rate."""
        r = self.conn.execute(f"SELECT total FROM ter WHERE ter_scheme_id=? AND plan='REGULAR' AND total>0 ORDER BY day {'DESC' if last else 'ASC'} LIMIT 1", (nid,)).fetchone()
        return r and r[0] / 1e8

    def inferred(self):
        def group(c): return normalize(re.sub(r'schemes?|oriented|income/', '', c, flags=re.I))[-14:]
        self.begins, family = defaultdict(list), defaultdict(set)
        for nid, (sid, *_ ) in self.link.items():
            n = self.nodes[nid]; self.begins[n['first_day']].append((sid, nid)); family[house(n['name']), group(n['category'])].add(sid)
        for _ in range(8):                     # chains of renames resolve from the newest back
            added, plain = 0, []
            for nid, n in sorted(self.nodes.items(), key=lambda x: x[1]['last_day'], reverse=True):
                if nid in self.link or nid in self.held: continue
                options, other = {}, {}
                for name in branded(n['name']):
                    sid, _why = self.by_name(nid, dict.fromkeys((normalize(name), core(name), loose(name))))
                    if sid and not self.clash(sid, nid): options[sid] = 'fund house renamed'
                end = date.fromisoformat(n['last_day'])
                since = (end - timedelta(days=min(n['days'], 45))).isoformat()
                mine = houses(n['name'])
                def free(sid):
                    s = self.schemes[sid]
                    if (s['structure'] != 'OPEN' or not n['structure'].lower().startswith('open')) and numbers(n['name']) != numbers(s['name']): return False
                    return mine & self.home[sid] and s['first_nav'] and s['first_nav'] <= since and s['last_nav'] >= n['first_day'] and not self.clash(sid, nid)
                for gap in range(1, 15):
                    for sid, new in self.begins.get((end + timedelta(days=gap)).isoformat(), ()):
                        if not free(sid) or group(self.nodes[new]['category']) != group(n['category']) and sid not in options: continue
                        other[sid] = new
                        options.setdefault(sid, f'old name ends {n["last_day"]}, "{self.nodes[new]["name"]}" starts {self.nodes[new]["first_day"]}')
                passed = [(sid, why, c[1]) for sid, why in options.items() if (c := self.confirmed(nid, sid)) and c[0]]
                passed = [p for p in passed if p[1] == 'fund house renamed'] or passed
                if len(options) > 3:           # many funds change name on one day; the gap alone could match by chance
                    passed = [p for p in passed if p[1] == 'fund house renamed' or alike(n['name'], self.schemes[p[0]]['name']) >= .5
                              or p[0] in other and alike(n['name'], self.nodes[other[p[0]]]['name']) >= .5]
                if len(passed) > 1:
                    clear = best([(alike(n['name'], self.schemes[p[0]]['name']), p) for p in passed], .1)
                    passed = [clear] if clear else passed
                if not passed and n['days'] >= 180:   # AMFI's lists sometimes drop a fund for a while between names
                    near = [(alike(n['name'], self.schemes[sid]['name']), sid) for sid in family[house(n['name']), group(n['category'])] if sid not in options and free(sid)]
                    near = [(a, sid) for a, sid in near if a >= .6 and (self.confirmed(nid, sid) or [0])[0]]
                    if sid := best(near, .1): passed = [(sid, 'same fund house and category, close name', self.confirmed(nid, sid)[1])]
                if len(passed) == 1:
                    sid, why, proof = passed[0]
                    self.set(nid, sid, 'inferred', 'rename confirmed by NAVs', f'{why}; {proof}'); added += 1
                    self.begins[n['first_day']].append((sid, nid)); family[house(n['name']), group(n['category'])].add(sid)
                elif options:
                    self.why[nid] = f'{len(options)} possible renames, {len(passed)} confirmed by NAVs'
                    # Funds with one plan offer no NAV proof: name, category, date and rate must all carry over.
                    for sid, why in options.items():
                        if self.spread(nid, sid) is None:
                            a, b = self.edge(nid, True), self.edge(other[sid], False) if sid in other else None
                            if a and b and abs(a - b) <= max(.05, .25 * a): plain.append((max(alike(n['name'], self.schemes[sid]['name']), alike(n['name'], self.nodes[other[sid]]['name'])), nid, sid, f'{why}; rate {a:.2f} then {b:.2f}'))
            for score, nid, sid, why in sorted(plain, reverse=True):
                if nid in self.link or score < .55 or self.clash(sid, nid): continue
                rivals = [x[0] for x in plain if (x[1] == nid) != (x[2] == sid)]
                if any(x > score - .1 for x in rivals): continue
                self.set(nid, sid, 'inferred', 'rename matched on name, category, date and rate', f'{why}; name match {score:.2f}'); added += 1
                self.begins[self.nodes[nid]['first_day']].append((sid, nid))
            if not added: break

    def absorb(self):
        """Join leftover codes to their fund.

        AMFI's master list drops ended codes, which then keep an old scheme name of their own. When TER rows under
        that old name belong to a fund with full Direct and Regular plans, the leftover is that same fund.
        """
        owner = defaultdict(set)
        for nid, (sid, *_ ) in self.link.items():
            if sid in self.both:
                for form in (self.nodes[nid]['norm'], core(self.nodes[nid]['name'])): owner[form].add(sid)
        moved = {}
        for sid, s in self.schemes.items():
            if sid in self.both or s['in_master'] or not s['first_nav']: continue
            to = {o for form in self.own[sid] for o in owner.get(form, ())}
            if len(to) != 1: continue
            o = next(iter(to)); t = self.schemes[o]
            if t['amc_id'] == s['amc_id'] and t['first_nav'] <= s['first_nav'] and s['last_nav'] <= t['last_nav']: moved[sid] = o
        for old, new in moved.items():
            c = self.conn
            c.execute('UPDATE series SET scheme_id=? WHERE scheme_id=?', (new, old))
            c.execute('INSERT OR IGNORE INTO scheme_name SELECT ?,norm,name,origin FROM scheme_name WHERE scheme_id=?', (new, old))
            for table, key in (('scheme_name', 'scheme_id'), ('scheme', 'id')): c.execute(f'DELETE FROM {table} WHERE {key}=?', (old,))
        for nid, (sid, status, method, evidence) in list(self.link.items()):
            if sid in moved: self.set(nid, moved[sid], status, method, evidence)
        return len(moved)

    def save(self):
        c = self.conn
        for table in ('ter_link', 'ter_check', 'ter_skip'): c.execute('DELETE FROM ' + table)
        c.executemany('INSERT INTO ter_link VALUES(?,?,?,?,?)',
            ((nid, *self.link[nid]) if nid in self.link else (nid, None, 'unlinked', self.why.get(nid, ''), '') for nid in self.nodes))
        votes = defaultdict(Counter)
        for nid, (sid, *_ ) in self.link.items():
            if s := self.spread(nid, sid):
                gap, days, rate = s[:3]; votes[sid].update({s[3]: days, s[4]: days})
                c.execute('INSERT INTO ter_check VALUES(?,?,?,?,?)', (nid, gap + rate, rate, days, 'agrees' if abs(gap) <= max(.05, .1 * abs(rate)) else 'differs'))
        # One main Growth code per scheme and plan: the one whose NAVs fit the TER, else the one named after the plan, else the longest.
        pick, live = {}, (date.fromisoformat(max(s['last_nav'] or '' for s in self.schemes.values())) - timedelta(days=30)).isoformat()
        for x in c.execute("SELECT * FROM series WHERE option='GROWTH' AND plan!='OTHER' AND segregated=0"):
            rank = ((x['last_nav'] or '') >= live, votes[x['scheme_id']][x['amfi_code']], x['last_nav'] or '', x['plan_basis'] == 'published', x['nav_count'], -x['amfi_code'])
            key = x['scheme_id'], x['plan']
            if key not in pick or rank > pick[key][0]: pick[key] = (rank, x['amfi_code'])
        c.executemany('UPDATE series SET main=1 WHERE amfi_code=?', ((v[1],) for v in pick.values()))
        groups = defaultdict(list)             # only schemes whose identities share days need a choice
        for nid, (sid, *_ ) in self.link.items(): groups[sid].append(nid)
        for sid, nids in groups.items():
            seen, shared = 0, 0
            for nid in nids: shared |= seen & self.bits[nid]; seen |= self.bits[nid]
            if not shared: continue
            rows = defaultdict(list)
            for nid in nids:
                if not self.bits[nid] & shared: continue
                rank = (self.link[nid][1] == 'exact', self.link[nid][2] == 'name', bool(self.nodes[nid]['code']), self.nodes[nid]['days'], -nid)
                for plan, day, total in c.execute('SELECT plan,day,total FROM ter WHERE ter_scheme_id=?', (nid,)): rows[plan, day].append(((bool(total), *rank), nid, total))
            c.executemany('INSERT INTO ter_skip VALUES(?,?,?,?,?)', ((x[1], plan, day, top[1], int(x[2] == top[2] or not x[2]))
                for (plan, day), r in rows.items() if len(r) > 1 for top in [max(r)] for x in r if x is not top))
        c.execute("INSERT OR REPLACE INTO build_info VALUES('linked_at',?)", (now(),)); c.commit()


def relink(conn):
    result = build_schemes(conn)
    links = Links(conn); links.exact(); links.inferred(); links.carry(); result['joined_leftovers'] = links.absorb(); links.save()
    result['ter'] = {r[0]: (r[1], r[2]) for r in conn.execute('SELECT l.status,count(*),sum(t.days) FROM ter_link l JOIN ter_scheme t ON t.id=l.ter_scheme_id GROUP BY 1')}
    result['checked'] = dict(conn.execute('SELECT verdict,count(*) FROM ter_check GROUP BY 1').fetchall())
    return result
