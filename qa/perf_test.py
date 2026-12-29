"""Saving and catch-up checks: trails saved one day per key, old saves upgraded, an hour of pocket fixes
caught up with a handful of saves (not hundreds), the day survives a reload, saves throttled while live,
Clear tracking history removes the per-day trails.
Usage: python3 qa/perf_test.py  ->  qa-out/web-perf/log.txt"""
import asyncio, datetime, functools, http.server, json, math, os, re, sys, threading
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.environ.get('QA_OUT', os.path.join(ROOT, 'qa-out')), 'web-perf')
os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, 'log.txt'), 'w'); fails = []
KEY = 'skinav-week2'

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def result(check, ok, detail=''):
    log.write('[web] QA RESULT ' + json.dumps({'check': check, 'ok': bool(ok), 'detail': str(detail)}) + '\n'); log.flush()
    print(('PASS ' if ok else 'FAIL ') + check + (' - ' + str(detail) if detail else ''))
    if not ok: fails.append(check)

def track():
    """The Day 1 test track, one fix a second like the phones deliver."""
    gpx = open(os.path.join(ROOT, 'ios/SkiNav/Simulate/Avoriaz-Day1.gpx')).read()
    pts = []
    for m in re.finditer(r'<wpt lat="([\d.]+)" lon="([\d.]+)"><ele>([\d.]+)</ele><time>([^<]+)</time>', gpx):
        t = datetime.datetime.strptime(m.group(4), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
        pts.append((float(m.group(1)), float(m.group(2)), float(m.group(3)), t))
    def hav(a, b):
        k = math.pi / 180; s = math.sin((b[0] - a[0]) * k / 2) ** 2 + math.cos(a[0] * k) * math.cos(b[0] * k) * math.sin((b[1] - a[1]) * k / 2) ** 2
        return 2 * 6371000 * math.asin(min(1, math.sqrt(s)))
    out = []; j = 0; ts = pts[0][3]
    while ts <= pts[-1][3] and len(out) < 4000:
        while j + 1 < len(pts) - 1 and pts[j + 1][3] <= ts: j += 1
        a, b = pts[j], pts[min(j + 1, len(pts) - 1)]
        f = 0 if b[3] == a[3] else min(1, max(0, (ts - a[3]) / (b[3] - a[3])))
        out.append(dict(lat=round(a[0] + (b[0] - a[0]) * f, 6), lon=round(a[1] + (b[1] - a[1]) * f, 6), acc=6, alt=round(a[2] + (b[2] - a[2]) * f, 1),
                        speed=round(hav(a, b) / (b[3] - a[3]), 2) if b[3] > a[3] else 0, heading=None, t=ts * 1000))
        ts += 1
    return out

# the page believes it runs inside the app; every save is counted per key; two earlier days saved the old way (trail inside the main record)
INIT = """window.__QA_ACK=true; window.__sent=[]; window.webkit={messageHandlers:{skinav:{postMessage:m=>{window.__sent.push(m&&m.cmd)}}}};
try{ localStorage.setItem('skinav-onb','1'); }catch(e){}
(()=>{ const o=Storage.prototype.setItem; window.__w={}; Storage.prototype.setItem=function(k,v){ window.__w[k]=(window.__w[k]||0)+1; return o.call(this,k,v); }; })();
if(!localStorage.getItem('%s') && !sessionStorage.getItem('seeded')){ sessionStorage.setItem('seeded','1'); const days={};
  for(const d of [5,6]){ const tr=[]; for(let i=0;i<500;i++) tr.push([+(46.19+i*1e-5).toFixed(6), +(6.77+i*1e-5).toFixed(6), i%%7?0:1]); days['red:'+d]={cur:3,dist:1000*d,vert:100,max:10,elapsed:600,trail:tr}; }
  localStorage.setItem('%s', JSON.stringify({units:'met',di:0,days,vis:{},skied:[],variant:'red'})); }""" % (KEY, KEY)
READY = 'window.__ski && window.__ski.map && window.__ski.map.loaded() && window.__ski.steps && window.__ski.steps.length'
HIDE = "(v)=>{ Object.defineProperty(document,'visibilityState',{value:v,configurable:true}); document.dispatchEvent(new Event('visibilitychange')); }"

async def main():
    fixes = track()
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        ctx = await b.new_context(viewport=dict(width=393, height=852), device_scale_factor=2, is_mobile=True, has_touch=True)
        await ctx.add_init_script(INIT)
        pg = await ctx.new_page()
        pg.on('pageerror', lambda e: (log.write(f'[web] ERROR {e}\n'), fails.append(f'page error: {e}')))
        # served over http like the Android app and the website. Opened as a file://, Chrome hands the page an empty
        # localStorage after about one reload in four (seen with the app as it was before this test existed too;
        # never over http in 26 tries), which would fail the reload check for no fault of the app
        httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        await pg.goto('http://127.0.0.1:%d/index.html' % httpd.server_address[1])
        await pg.wait_for_function(READY, timeout=60000); await pg.wait_for_timeout(800)

        # ---------- an older save is upgraded ----------
        moved = await pg.evaluate("[5,6].map(d=>(JSON.parse(localStorage.getItem('%s:t:red:'+d)||'[]')).length)" % KEY)
        result('older saves: each day’s trail moved to its own key', moved == [500, 500], moved)
        await pg.evaluate("window.__ski.selectDay(4)"); await pg.wait_for_timeout(300)
        n5 = await pg.evaluate('window.__ski.st.trail.length')
        result('an earlier day still shows its trail', n5 == 500, n5)
        await pg.evaluate("window.__ski.selectDay(0)"); await pg.wait_for_timeout(300)
        main_trails = await pg.evaluate("Object.values(JSON.parse(localStorage.getItem('%s')).days).filter(d=>d.trail).length" % KEY)
        kept = await pg.evaluate("[5,6].map(d=>JSON.parse(localStorage.getItem('%s')).days['red:'+d].dist)" % KEY)
        result('the main record no longer carries trails, totals kept', main_trails == 0 and kept == [5000, 6000], '%s trails inside, metres %s' % (main_trails, kept))

        # ---------- an hour in a pocket, then unlock ----------
        await pg.evaluate("document.getElementById('goBtn').click()"); await pg.wait_for_timeout(500)
        result('tracking starts through the app bridge', await pg.evaluate("window.__sent.includes('start')"))
        await pg.evaluate('window.__w={}')
        ms = 0; worst = 0; hour = fixes[:3600]
        for i in range(0, len(hour), 500):
            t = await pg.evaluate("(a)=>{ const t=performance.now(); window.__native.fixes(a); return performance.now()-t; }", hour[i:i + 500])
            ms += t; worst = max(worst, t)
        w = await pg.evaluate('window.__w')
        mainw = w.get(KEY, 0); other = [k for k in w if k.startswith(KEY + ':t:') and k != KEY + ':t:red:1']
        st = await pg.evaluate('({n: window.__ski.st.trail.length, km: window.__ski.st.dist/1000})')
        result('catching up 3,600 fixes saves a handful of times, not hundreds', 1 <= mainw <= 40, '%d saves, %.0f ms in all, longest stall %.0f ms' % (mainw, ms, worst))
        result('catch-up never rewrites earlier days', not other, other)
        result('the caught-up day is complete', st['n'] > 1500 and 11 < st['km'] < 13.5, '%d trail points, %.1f km' % (st['n'], st['km']))

        # ---------- live: saves are spaced out, and hiding the app saves at once ----------
        await pg.evaluate('window.__w={}')
        for f in fixes[3600:3630]: await pg.evaluate('(a)=>window.__native.fixes(a)', [f])
        live = (await pg.evaluate('window.__w')).get(KEY, 0)
        result('30 live fixes: at most a few saves', live <= 4, live)
        before = await pg.evaluate('({n: window.__ski.st.trail.length, d: Math.round(window.__ski.st.dist)})')
        await pg.evaluate('window.__w={}'); await pg.evaluate(HIDE, 'hidden')
        hid = (await pg.evaluate('window.__w')).get(KEY, 0)
        result('locking or leaving the app saves right away', hid >= 1, hid)
        await pg.evaluate(HIDE, 'visible')

        # ---------- the day survives a reload ----------
        await pg.reload(); await pg.wait_for_function(READY, timeout=60000); await pg.wait_for_timeout(800)
        await pg.evaluate("window.__ski.di !== 0 && window.__ski.selectDay(0)"); await pg.wait_for_timeout(300)
        after = await pg.evaluate('({n: window.__ski.st.trail.length, d: Math.round(window.__ski.st.dist)})')
        diag = '' if after == before else ' | ' + json.dumps(await pg.evaluate("""(()=>{ const j=JSON.parse(localStorage.getItem('%s')||'{}'); return {di:window.__ski.di, storeDi:j.di, variant:j.variant,
            days:Object.fromEntries(Object.entries(j.days||{}).map(([k,d])=>[k,[Math.round(d.dist||0), d.cur, Array.isArray(d.trail)?d.trail.length:'-']])),
            trailKeys:Object.fromEntries(Object.keys(localStorage).filter(k=>k.includes(':t:')).map(k=>[k,(JSON.parse(localStorage.getItem(k))||[]).length])), writes:window.__w}; })()""" % KEY))
        result('after a reload the trail and km are back', after == before, '%s -> %s%s' % (before, after, diag))

        # ---------- Clear tracking history ----------
        await pg.click('#menuBtn'); await pg.wait_for_timeout(400)
        await pg.evaluate("document.getElementById('settingsBtn').click()"); await pg.wait_for_timeout(400)
        await pg.click('#clearHist'); await pg.wait_for_timeout(200)
        await pg.click('#clearHist'); await pg.wait_for_timeout(800)
        left = await pg.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('%s:t:'))" % KEY)
        result('Clear tracking history removes every saved trail', not left and await pg.evaluate('window.__ski.st.trail.length') == 0, left)
        await ctx.close(); await b.close(); httpd.shutdown()
    log.write('[web] QA DONE\n'); log.close()
    print('\n%d failed' % len(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
