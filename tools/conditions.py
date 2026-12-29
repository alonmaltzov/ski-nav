"""Official snow report for the app: reads the Portes du Soleil live page (the resorts' own numbers) and writes
conditions.json: per zone, weather morning/afternoon, snow depth, snow quality and avalanche risk.
The scheduled workflow (.github/workflows/conditions.yml) publishes the file on the `live` branch, where the app reads it.
If the page can't be read or doesn't look right, nothing is written, so the app keeps the last good report
(and labels it out of date after a few hours).
Usage: python3 tools/conditions.py [out.json]   |   python3 tools/conditions.py --parse page.html"""
import html, json, re, sys, time, urllib.request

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

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--parse':
        print(json.dumps(parse(open(sys.argv[2], encoding='utf-8', errors='replace').read()), ensure_ascii=False, indent=1)); sys.exit(0)
    out = sys.argv[1] if len(sys.argv) > 1 else 'conditions.json'
    page = urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
    zones = parse(page); bad = problems(zones)
    if bad: print('not publishing:', '; '.join(bad)); sys.exit(1)
    json.dump(dict(t=int(time.time() * 1000), source=URL, zones=zones), open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('wrote', out, '·', ', '.join('%s %s cm, risk %s' % (z['zone'], z['snow_cm'], z['avalanche']) for z in zones))
