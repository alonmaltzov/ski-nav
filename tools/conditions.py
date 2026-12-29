"""Official snow report for the app: reads the Portes du Soleil live page (the resorts' own numbers) and writes
conditions.json: per zone, weather morning/afternoon, snow depth, snow quality and avalanche risk, plus each
lift's official opening and closing time (from the resort pages, once a day).
The scheduled workflow (.github/workflows/conditions.yml) publishes the file on the `live` branch, where the app reads it.
If the page can't be read or doesn't look right, nothing is written, so the app keeps the last good report
(and labels it out of date after a few hours).
Usage: python3 tools/conditions.py [out.json]   |   python3 tools/conditions.py --parse page.html"""
import datetime, html, json, re, sys, time, unicodedata, urllib.request, zoneinfo

URL = 'https://en.portesdusoleil.com/live/'
UA = 'Mozilla/5.0 (compatible; Ski-Paz private trip app; +https://github.com/alonmaltzov/ski-nav)'

def clean(t): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t or ''))).strip()
def num(t):
    m = re.search(r'-?\d+', t or ''); return int(m.group()) if m else None

def parse(page):
    """One entry per zone on the page. Missing values stay None / '' (never guessed)."""
    alt = {clean(m.group(1)): int(m.group(2)) for m in re.finditer(r'data-zone="[^"]*"><span>([^<]+?)\s*<span class="altitude">\s*-\s*(\d+)\s*m', page)}
    marks = [(m.start(), html.unescape(m.group(1))) for m in re.finditer(r'data-snowflake-live-weather="([^"]+)"', page)]
    zones = []
    for i, (p, name) in enumerate(marks):
        b = page[p:min(marks[i + 1][0] if i + 1 < len(marks) else p + 6000, p + 6000)]
        def val(key):
            m = re.search(r'data-snowflake-live="%s"[^>]*>(.*?)</span>' % re.escape(key), b, re.S); return clean(m.group(1)) if m else ''
        def sky(key):
            m = re.search(r'class="([^"]*)"\s+data-snowflake-live="%s"' % re.escape(key), b)
            c = re.search(r'climacon-([a-z-]+)', m.group(1)) if m else None; return c.group(1) if c else ''
        zones.append(dict(zone=name, alt_m=alt.get(name), temp_am=num(val('zone-temp-am')), temp_pm=num(val('zone-temp-pm')), sky_am=sky('zone-sky-am'), sky_pm=sky('zone-sky-pm'),
                          snow_cm=num(val('zone-snow-accumulation')), snow_quality=val('zone-snow-quality'), avalanche=num(val('zone-snow-avalanche-num'))))
    return zones

def problems(zones):
    """Why this read should not be published (empty list = fine)."""
    out = []
    names = [z['zone'] for z in zones]
    if len(zones) < 3: out.append('only %d zones found' % len(zones))
    if 'Sommet du domaine' not in names: out.append('Avoriaz summit zone missing')
    for z in zones:
        if z['snow_cm'] is None or not 0 <= z['snow_cm'] <= 900: out.append('%s: snow depth %r' % (z['zone'], z['snow_cm']))
        if z['avalanche'] is not None and not 1 <= z['avalanche'] <= 5: out.append('%s: avalanche risk %r' % (z['zone'], z['avalanche']))
    if zones and all(z['avalanche'] is None for z in zones): out.append('no avalanche risk on the page')
    return out

# ---- official opening hours per lift (the resort pages list them; the Swiss side and Les Gets do not) ----
HOURS_PAGES = ['avoriaz-1800-ski-lifts', 'chatel-ski-lifts', 'morzine-ski-lifts', 'ski-lifts-la-chapelle-dabondance']
HOURS_URL = 'https://en.portesdusoleil.com/in-winter/openings-slopes-and-lifts/%s/'   # the site moved these pages on Dec 29 (the old address redirects)
LIFT_FEED = 'https://winter.intermaps.com/portes_du_soleil/data?lang=en'
LIVE_JSON = 'https://raw.githubusercontent.com/alonmaltzov/ski-nav/live/conditions.json'
TYPE = r'^(tk|tks|td\s?\d*|tsd\s?\d*|ts\s?\d*|tlc|tph|tc|tcd\s?\d*|tsf\s?\d*|tb|tsc|fun|tpv|ta|tapis)\b\s*'
def norm(x):
    x = ''.join(c for c in unicodedata.normalize('NFD', html.unescape(x).lower()) if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]+', ' ', re.sub(r'([a-z])(\d)', r'\1 \2', x)).strip()
def bare(x): return re.sub(TYPE, '', norm(x)).strip()

def page_hours(page):
    """[(lift name, 'HH:MM' opens, 'HH:MM' closes)] for every item on a resort page that shows a timetable."""
    out = []
    for it in re.findall(r'<li class="item"[^>]*>(.*?)</li>', page, re.S):
        t = re.search(r'<span class="title">(.*?)</span>', it, re.S); h = re.search(r'<div class="horaires">(.*?)</div>', it, re.S)
        times = re.findall(r'\b(\d{1,2}:\d{2})\b', h.group(1) if h else '')
        if t and len(times) >= 2 and times[0] < times[1]: out.append((clean(t.group(1)), times[0].zfill(5), times[1].zfill(5)))
    return out

def match_hours(rows, feed_lifts):
    """Official names -> the live feed's lift ids (same names, different capitals). Only exact or unambiguous matches."""
    full, short = {}, {}
    for x in feed_lifts:
        p = x.get('popup') or {}; oid = str(p.get('oid')); full.setdefault(norm(p.get('title', '')), []).append(oid); short.setdefault(bare(p.get('title', '')), []).append(oid)
    hours = {}
    for name, a, b in rows:
        o = full.get(norm(name)) or (short.get(bare(name)) if len(short.get(bare(name), [])) == 1 else None)
        for k in o or []: hours[k] = [a, b]
    return hours

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')

def lift_hours(today):
    """Timetables change rarely: read the resort pages once a day, otherwise carry yesterday's read forward."""
    prev = {}
    try: prev = json.loads(get(LIVE_JSON + '?t=%d' % time.time()))
    except Exception as e: print('no earlier report to reuse:', e)
    if prev.get('hours') and prev.get('hours_day') == today: return prev['hours'], today
    try:
        rows = []
        for pg in HOURS_PAGES: rows += page_hours(get(HOURS_URL % pg)); time.sleep(1)
        hours = match_hours(rows, json.loads(get(LIFT_FEED)).get('lifts') or [])
        if len(hours) < 40: raise ValueError('only %d lifts with hours' % len(hours))
        print('lift hours read for', len(hours), 'lifts'); return hours, today
    except Exception as e:
        print('lift hours not read today, keeping the last ones:', e); return prev.get('hours') or {}, prev.get('hours_day') or ''

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--parse':
        print(json.dumps(parse(open(sys.argv[2], encoding='utf-8', errors='replace').read()), ensure_ascii=False, indent=1)); sys.exit(0)
    out = sys.argv[1] if len(sys.argv) > 1 else 'conditions.json'
    page = get(URL)
    zones = parse(page); bad = problems(zones)
    if bad: print('not publishing:', '; '.join(bad)); sys.exit(1)
    today = datetime.datetime.now(zoneinfo.ZoneInfo('Europe/Paris')).strftime('%Y-%m-%d')
    hours, hours_day = lift_hours(today)
    json.dump(dict(t=int(time.time() * 1000), source=URL, zones=zones, hours=hours, hours_day=hours_day), open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('wrote', out, '·', ', '.join('%s %s cm, risk %s' % (z['zone'], z['snow_cm'], z['avalanche']) for z in zones))
