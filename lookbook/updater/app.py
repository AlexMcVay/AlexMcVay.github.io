#!/usr/bin/env python3
"""Runway look picker: serves the site and finds new collections by itself.
Standard library only.  python3 app.py            serve + check twice a day
                        python3 app.py --once     one check, then exit (code 2 if a source failed)
                        python3 app.py --build lookbook.html     write the site as one file
Settings (environment): PORT=8765  HOST=0.0.0.0  EVERY_HOURS=12"""
import gzip, html, json, os, re, sys, tempfile, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, 'index.json'); PAGE = os.path.join(HERE, 'page.html')
EVERY = max(1.0, float(os.environ.get('EVERY_HOURS', 12)))
FHCM, CNMI, OSF, FSN = 'https://www.fhcm.paris', 'https://www.cameramoda.it', 'https://ouispeakfashion.com', 'https://www.fashionsnap.com'
RETRY_DAYS, REFRESH_DAYS = 21, 21
now = lambda: datetime.now(timezone.utc)
stamp = lambda: now().isoformat(timespec='seconds')
age = lambda s: (now() - datetime.fromisoformat(s)).total_seconds() / 86400
clean = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', s))).strip()
log = lambda *a: print(stamp(), *a, flush=True)

class Gone(Exception): pass
def get(url):
    """Page text. Raises Gone on 404/410, any other failure after three tries."""
    for i in range(3):
        try:
            r = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (runway-look-picker; personal use)'})
            with urllib.request.urlopen(r, timeout=45) as f: t = f.read().decode('utf-8', 'replace')
            time.sleep(.3); return t
        except urllib.error.HTTPError as e:
            if e.code in (404, 410): time.sleep(.2); raise Gone(url)
            err = e
        except Exception as e: err = e
        time.sleep(3 * (i + 1))
    raise err
def pmap(fn, xs):
    """Run politely in parallel; returns (results, number of failures)."""
    bad = []
    def g(x):
        try: return fn(x)
        except Gone: return None
        except Exception as e: bad.append(x); log('  could not read', x, repr(e)[:120]); return None
    with ThreadPoolExecutor(3) as e: return [r for r in e.map(g, xs) if r], len(bad)

# ---------- brands ----------
ALIAS = json.load(open(os.path.join(HERE, 'aliases.json'), encoding='utf-8'))
def bkey(s):
    s = unicodedata.normalize('NFKD', s.lower().replace('ø', 'o').replace('™', '').replace('&', ' '))
    s = re.sub(r'[^a-z0-9]', '', ''.join(c for c in s if not unicodedata.combining(c)))
    return ALIAS['same'].get(s, s)
def nice(b):
    if b.upper() != b: return b.replace("'", '’')
    b = re.sub(r"[^\W\d_]+(?:['’][^\W\d_]+)?", lambda m: m[0].capitalize(), b) if len(b) > 4 else b
    for w in ('De', 'Van', 'Der', 'By', 'Des', 'For'): b = b.replace(f' {w} ', f' {w.lower()} ')
    return b.replace("'", '’')

# ---------- seasons ----------
def season(kind, y, couture=False):
    """Name, or None when it is older than the picker's starting season."""
    y = int(y); y += 2000 if y < 100 else 0
    if y < (2026 if couture and kind == 'FW' else 2027) or y > now().year + 3: return None
    n = {'SS': f'Spring/Summer {y}', 'FW': f'Fall/Winter {y}–{(y + 1) % 100:02d}', 'PF': f'Pre-Fall {y}', 'PRE': f'Resort & Pre-Spring {y}', 'MA': f'Métiers d’Art {y}'}[kind]
    return 'Haute Couture ' + n if couture else n
def season_text(t):
    t = t.lower().replace('-', ' ').replace('/', ' '); hc = 'couture' in t
    for k, p in (('MA', r'm[eé]tiers d.?art (?:fall )?(20\d\d)'), ('PF', r'pre ?fall (20\d\d)'), ('PRE', r'(?:resort|cruise|pre spring(?: summer)?|spring summer (?=20\d\d pre)) ?(20\d\d)'), ('FW', r'(?:fall|autumn) ?(?:winter)? (20\d\d)'), ('SS', r'spring ?(?:summer)? (20\d\d)|ss(\d\d)\b')):
        m = re.search(p, t)
        if m:
            if k == 'SS' and re.search(r'pre collection', t): k = 'PRE'
            return season(k, m[1] or m[m.lastindex], hc and k in ('SS', 'FW'))
def rank(s):
    y = int(re.search(r'20\d\d', s)[0])
    return y + (.07 if 'Couture Spring' in s else .5 if 'Couture Fall' in s else -.25 if s.startswith('Spring') else .15 if s.startswith('Fall') else -.05 if s.startswith('Pre-Fall') else -.07 if s.startswith('M') else -.55)

# ---------- index ----------
class Index:
    def __init__(s):
        s.lock = threading.Lock(); d = json.load(open(INDEX, encoding='utf-8'))
        s.c, s.seen, s.meta = d['collections'], d['seen'], d['meta']; s.rekey()
    def rekey(s): s.by = {(bkey(c['b']), c['s'], c['l']): c for c in s.c}; s.urls = {c['u']: c for c in s.c}
    def has(s, b, se, ln): return (bkey(b), se, ln) in s.by
    def add(s, b, city, se, ln, kind, url, src, credit, date, imgs, least=4):
        imgs = list(dict.fromkeys(imgs))
        if not se or len(imgs) < least: return False
        with s.lock:
            k = (bkey(b), se, ln)
            if k in s.by: return False
            nm = next((c['b'] for c in s.c if bkey(c['b']) == k[0]), None) or nice(b)
            c = dict(b=nm, c=city, s=se, l=ln, t=kind, u=url, o=src, k=credit, d=date, i=imgs, a=stamp())
            s.c.append(c); s.by[k] = c; s.urls[url] = c; s.new.append(f"{nm} – {se} {ln} ({city}, {len(imgs)})"); return True
    def grow(s, url, imgs):
        """A gallery can gain photos after it first appears. Photos are only ever added."""
        with s.lock:
            c = s.urls[url]; f = lambda u: urllib.parse.urlsplit(u).path; have = {f(u) for u in c['i']}
            c['i'] += [u for u in dict.fromkeys(imgs) if f(u) not in have]
    def skip(s, url): return url in s.seen and age(s.seen[url]) > RETRY_DAYS
    def look(s, url):
        with s.lock: s.seen.setdefault(url, stamp())
    def recent(s, src): return [c['u'] for c in s.c if c['o'] == src and age(c['a']) < REFRESH_DAYS]
    def save(s):
        j = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))
        with s.lock: t = '{"meta":%s,\n"seen":%s,\n"collections":[\n%s\n]}\n' % (j(s.meta), json.dumps(s.seen, indent=0, sort_keys=True), ',\n'.join(map(j, s.c)))   # a line each, for readable diffs
        fd, tmp = tempfile.mkstemp(dir=HERE, suffix='.tmp')
        with os.fdopen(fd, 'w', encoding='utf-8') as f: f.write(t)
        os.replace(tmp, INDEX)

# ---------- Paris: FHCM ----------
def paris(X):
    pages, bad = pmap(lambda p: get(FHCM + p), ['/en/paris-fashion-week/maisons', '/en/haute-couture-week/maisons', '/en/maisons?status=1', '/en/maisons', '/en/paris-fashion-week/calendar', '/en/haute-couture-week/calendar'])
    houses = sorted({h for t in pages for h in re.findall(r'/(?:en/house|fr/maison)/([a-z0-9-]+)', t)})
    if len(houses) < 60: raise RuntimeError(f'only {len(houses)} Paris houses listed')
    def slugs(h):
        try: t = get(f'{FHCM}/en/house/{h}')
        except Gone: t = ''
        if '/collection/' not in t: t += get(f'{FHCM}/fr/maison/{h}')
        return set(re.findall(r'/(?:en|fr)/collection/([a-z0-9-]+)', t))
    r, b2 = pmap(slugs, houses); found = set().union(*r)
    if len(found) < 100: raise RuntimeError(f'only {len(found)} Paris collections listed')
    def want(s):
        m = re.search(r'(spring-?summer|fall-?winter|autumn-?winter)-(20\d\d)', s)
        return m and season('SS' if m[1][0] == 's' else 'FW', m[2], 'couture' in s)
    fresh = set(X.recent('FHCM'))
    def one(s):
        u = f'{FHCM}/en/collection/{s}'
        if u in X.urls and u not in fresh: return
        t = get(u); h = re.search(r'page-title">(.*?)</h1>', t, re.S); g = t.find('field-gallery')
        if not h or g < 0: return
        im = [FHCM + html.unescape(x) for x in re.findall(r'src="(/sites/default/files/styles/lkt/[^"]+)"', t[g:])]
        if u in X.urls: return X.grow(u, im)
        n = re.search(r'house-title">(.*?)</div>', t, re.S); cr = re.search(r'field-credits">(.*?)</div>', t, re.S); d = re.search(r'\d{1,2} [A-Z][a-z]+ 20\d\d', clean(t[g:])); ti = clean(h[1])
        se = season_text(ti); ln = 'Haute couture' if 'Couture' in ti else ti.split()[0]
        X.add(clean(n[1]) if n else s, 'Paris', se, ln, 'Runway / lookbook', u, 'FHCM', (clean(cr[1]) if cr else '').lstrip('@').replace('Lauchm', 'Launchm') or 'FHCM / the house', d[0] if d else '', im)
    return bad + b2 + pmap(one, sorted(s for s in found if want(s)))[1]

# ---------- Milan: Camera Moda ----------
KIND = {'SFILATA': 'Runway', 'PRESENTAZIONE': 'Presentation', 'EVENTO': 'Event', 'APPUNTAMENTO': 'By appointment'}
def milan(X):
    ids = {int(m[1]) for u in X.urls if (m := re.search(r'cameramoda.*?/collection/(\d+)/', u))}; top = max(ids); fresh = set(X.recent('Camera Moda')); hit = []
    def one(a):
        i, k = a; u = f'{CNMI}/en/milano-moda-{k}/designer/gallery/collection/{i}/'
        if u in X.urls and u not in fresh: return
        t = get(u); im = [(p if p.startswith('http') else CNMI + p, html.unescape(x)) for p, x in re.findall(r'href="((?:https://www.cameramoda.it)?/rimg/[^"]+)"[^>]*>\s*<img[^>]*?alt="([^"]*)"', t) if 'otoservizio' in x]
        if not im: return
        hit.append(i)
        if u in X.urls: return X.grow(u, [p for p, _ in im])
        m = re.search(r'/(SS|FW) ?(?:20)?(\d\d)', im[0][1]); n = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S); e = re.search(r'<h2[^>]*>(.*?)</h2>', t, re.S)
        kd = next((v for q, v in KIND.items() if f'/{q}/' in im[0][1]), 'Presentation')
        if m and n: X.add(clean(n[1]), 'Milan', season(m[1], m[2]), 'Womenswear' if k == 'donna' else 'Menswear', kd, u, 'Camera Moda', 'Camera Nazionale della Moda Italiana', clean(e[1]).split(' - ')[-1].title() if e else '', [p for p, _ in im])
    get(CNMI + '/en/')                                   # raises if the site is down
    bad = pmap(one, [(int(m[1]), 'donna' if '-donna' in u else 'uomo') for u in fresh if (m := re.search(r'/collection/(\d+)/', u))])[1]
    lo = top - 40
    while True:                                          # gallery numbers only go up
        hi = max([top] + hit) + 80
        if lo > hi: break
        bad += pmap(one, [(i, k) for i in range(lo, hi + 1) if i not in ids for k in ('donna', 'uomo')])[1]; lo = hi + 1
    return bad

# ---------- New York and gaps: Oui Speak Fashion, Fashionsnap ----------
def city_of(X, b, sched=()):
    q = bkey(b)
    if q in ALIAS['city']: return ALIAS['city'][q]
    c = [x for x in X.c if bkey(x['b']) == q]
    if c: return max(c, key=lambda x: (x['s'].startswith(('Spring', 'Fall')), rank(x['s'])))['c']
    return next((c for c, names in sched if q in names), None)
def duplicate(X, b, se, ln):
    """These two sites often leave out 'menswear'; don't list one show twice."""
    return X.has(b, se, ln) or (ln == 'Womenswear' and X.has(b, se, 'Menswear') and not any(bkey(c['b']) == bkey(b) and c['l'] == 'Womenswear' for c in X.c))
CUT = r'\s+(?:Resort|Cruise|Pre-Spring|Pre-Fall|Spring|Summer|SS\d\d|Haute|Fall|Autumn|FW\d\d|M[ée]tiers|Women|Men|Collection|Stages|Unveils|Presents|Reveals|Reinterprets|Introduces|Makes|Explores|Takes|Expands)\b'
def osf(X):
    maps = re.findall(r'<loc>(.*?post-sitemap.*?)</loc>', get(OSF + '/sitemap_index.xml')); r, bad = pmap(get, maps)
    U = sorted({u for t in r for u in re.findall(r'<loc>(https://ouispeakfashion\.com/[^<]*?)</loc>', t) if 'wp-content' not in u})
    if len(U) < 1000: raise RuntimeError(f'only {len(U)} articles listed')
    slug = lambda u: u.rstrip('/').split('/')[-1]; sched = []
    for u in U:                                          # who shows where, for brands not seen before
        m = re.match(r'(new-york|milan|paris)-.*(?:fashion|couture)-week-.*20(\d\d)', slug(u))
        if m and int(m[2]) >= 27:
            try: t = get(u)
            except Exception: bad += 1; continue
            names = {bkey(clean(x)) for x in re.findall(r'<(?:li|td|strong|h3|h4|p)[^>]*>(.*?)</(?:li|td|strong|h3|h4|p)>', t, re.S) if len(x) < 400}
            names |= {bkey(p) for x in re.findall(r'<(?:li|p|td)[^>]*>(.*?)</(?:li|p|td)>', t, re.S) for p in re.split(r'\s*(?:,|–|—|\||<br ?/?>|\d{1,2}:\d\d(?: ?[AaPp]\.?[Mm]\.?)?)\s*', x) if len(p) < 90}
            sched.append(({'new-york': 'New York', 'milan': 'Milan', 'paris': 'Paris'}[m[1]], names - {''}))
    fresh = set(X.recent('Oui Speak Fashion'))
    def one(u):
        sl = slug(u); se = season_text(sl)
        if (not se and u not in fresh) or re.search(r'bridal|campaign|schedule|showroom|pop-up|results|fashion-week|to-present|to-show', sl): return
        if u in X.urls:
            if u not in fresh: return
        elif X.skip(u): return
        t = get(u); im = []
        for m in re.finditer(r'<img[^>]*data-orig-file="([^"]+)"[^>]*data-image-title="([^"]*)"', t):
            if re.search(r'look|\d', html.unescape(m[2]), re.I) and 'featured' not in m[1]: im.append(html.unescape(m[1]))
        if u in X.urls: return X.grow(u, im)
        X.look(u); h = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S)
        if not h or len(set(im)) < 8: return
        ti = clean(h[1]); m = re.match('(.+?)' + CUT, ti); b = re.sub(r'[’\']s$', '', m[1]) if m else ''
        a = re.split(r'-(?:haute-couture|spring|fall|autumn|resort|cruise|pre|summer|metiers|womens|mens)-', sl)[0]
        if not city_of(X, b, sched) and city_of(X, a.replace('-', ' '), sched): b = a.replace('-', ' ').title()
        c = city_of(X, b, sched)
        if not c: return log('  no New York/Milan/Paris link for', b or sl)
        if 'pre-collection' in ti.lower(): se = 'Resort & Pre-Spring ' + re.search(r'20\d\d', se)[0]
        ln = 'Haute couture' if 'Couture' in se else 'Menswear' if re.search(r'(?<!wo)mens', sl) and 'womens' not in sl else 'Womenswear'
        if not duplicate(X, b, se, ln): X.add(b, c, se, ln, 'Runway / lookbook', u, 'Oui Speak Fashion', 'The house, via Oui Speak Fashion', '', im)
    return bad + pmap(one, U)[1]
CITY = {'ニューヨーク': 'New York', 'パリ': 'Paris', 'ミラノ': 'Milan'}
OTHER = 'ロンドン|東京|ベルリン|コペンハーゲン|ソウル|上海|フィレンツェ|リオデジャネイロ|オーストラリア|ストックホルム|マドリード'
def fsn(X):
    subs = [html.unescape(x) for x in re.findall('<loc>(.*?)</loc>', get(FSN + '/pro-sitemaps-4057265.php?sn=sitemap.xml'))]; r, bad = pmap(get, subs)
    U = sorted({u for t in r for u in re.findall(r'<loc>(https://www\.fashionsnap\.com/collection/[^<?]*20\d\d[^<?]*)</loc>', t)})
    if len(U) < 300: raise RuntimeError(f'only {len(U)} collections listed')
    fresh = set(X.recent('Fashionsnap'))
    def se_of(u):
        m = re.search(r'/(20\d\d)(ss|aw)(-pre|-couture)?/$', u)
        if m: return season('PRE' if m[3] == '-pre' and m[2] == 'ss' else 'PF' if m[3] == '-pre' else m[2].upper().replace('AW', 'FW'), m[1], m[3] == '-couture')
        m = re.search(r'/(20\d\d)-pre-fall', u); return m and season('PF', m[1])
    def one(u):
        se = se_of(u)
        if not se or (u in X.urls and u not in fresh) or (u not in X.urls and X.skip(u)): return
        t = get(u); im = list(dict.fromkeys(re.findall(r'data-path="(/collection/images/[^"]+)"', t))); h = re.search('<title>(.*?)</title>', t, re.S)
        if not h: return
        ti = clean(h[1]); n = re.search(r'画像(\d+)枚', ti)
        if n and len(im) == int(n[1]) + 1: im = im[1:]
        im = ['https://fashionsnap-assets.com/asset/format=auto,width=1200' + i for i in im]
        if u in X.urls: return X.grow(u, im)
        X.look(u); p = ti.split(' | ')
        if any(re.fullmatch(OTHER, z) for z in p) or 'Co-ed' in ti: return
        b = re.split(r'\s*(?:-(?:Men|Women)|\d{4}(?:-\d{4})?\s*(?:年|Pre|Party|Resort|Cruise|Spring|Summer|SS|Fall|Autumn|AW|Holiday)|\s\d+(?:st|nd|rd|th)\s)', p[0])[0].strip()
        c = next((CITY[z] for z in p if z in CITY), None) or city_of(X, b)
        if not c: return
        ln = 'Haute couture' if 'Couture' in se else 'Menswear' if re.search(r'/mens/|-mens/|/man/', u) or '-Men' in p[0] else 'Womenswear'
        cr = re.search(r'Image by[:：]?\s*(?:<[^>]*>)*\s*([^<]{2,80})', t)
        if not duplicate(X, b, se, ln): X.add(b, c, se, ln, 'Runway / lookbook', u, 'Fashionsnap', clean(cr[1]).lstrip('©') if cr else 'Fashionsnap', '', im)
    return bad + pmap(one, U)[1]

# ---------- checking ----------
BUSY = threading.Lock()
def check(X):
    if not BUSY.acquire(blocking=False): return
    try:
        X.new = []; st = {}; log('checking for new collections')
        for name, fn in (('FHCM', paris), ('Camera Moda', milan), ('Oui Speak Fashion', osf), ('Fashionsnap', fsn)):   # official sources first
            t0 = time.time()
            try: bad = fn(X); st[name] = f'{bad} pages could not be read' if bad > 5 else 'ok'
            except Exception as e: st[name] = f'failed: {e!r}'[:160]
            log(f'  {name}: {st[name]} ({time.time() - t0:.0f}s, {len(X.new)} new so far)'); X.save()
        X.meta.update(checked=stamp(), sources=st); X.save(); log(f'done, {len(X.new)} new'); [log('  +', n) for n in X.new]
    finally: BUSY.release()
def loop(X):
    while True:
        try:
            last = X.meta.get('tried'); wait = EVERY * 3600 - age(last) * 86400 if last else 0
            if wait > 0: time.sleep(min(wait, 900)); continue     # short naps, so a computer that slept catches up
            X.meta['tried'] = stamp(); check(X)
        except Exception as e: log('check failed', repr(e)); time.sleep(900)

# ---------- site ----------
def render(X):
    out = []
    with X.lock:
        for c in X.c:
            im = c['i']; p = os.path.commonprefix(im); z = os.path.commonprefix([i[len(p):][::-1] for i in im])[::-1]
            out.append({**{k: c[k] for k in 'bcsltuokda'}, 'r': rank(c['s']), 'p': p, 'z': z, 'i': [i[len(p):len(i) - len(z)] for i in im]})
        d = json.dumps(dict(meta={**X.meta, 'busy': BUSY.locked()}, c=out), ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    return open(PAGE, encoding='utf-8').read().replace('/*DATA*/', d).encode()
def serve(X):
    class H(BaseHTTPRequestHandler):
        def do_GET(s):
            if s.path.split('?')[0] == '/': b, t = render(X), 'text/html; charset=utf-8'
            elif s.path == '/status': b, t = json.dumps({**X.meta, 'busy': BUSY.locked(), 'collections': len(X.c), 'photos': sum(len(c['i']) for c in X.c)}).encode(), 'application/json'
            else: return s.send_error(404)
            gz = 'gzip' in s.headers.get('Accept-Encoding', ''); b = gzip.compress(b, 5) if gz else b
            s.send_response(200); s.send_header('Content-Type', t); s.send_header('Cache-Control', 'no-cache'); s.send_header('Content-Length', str(len(b)))
            if gz: s.send_header('Content-Encoding', 'gzip')
            s.end_headers(); s.wfile.write(b)
        def log_message(s, *a): pass
    a = (os.environ.get('HOST', '0.0.0.0'), int(os.environ.get('PORT', 8765))); log('site on http://localhost:%d' % a[1]); ThreadingHTTPServer(a, H).serve_forever()

if __name__ == '__main__':
    X = Index()
    if '--build' in sys.argv: open(sys.argv[sys.argv.index('--build') + 1], 'wb').write(render(X))
    elif '--once' in sys.argv:
        check(X)
        if any(v.startswith('failed') for v in X.meta['sources'].values()): sys.exit(2)
    else: threading.Thread(target=loop, args=(X,), daemon=True).start(); serve(X)
