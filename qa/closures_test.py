"""Closures and the plan: resort time whatever the phone's clock says, a lift is only judged after its official
opening time, and while tracking the plan updates itself around what is closed in the next few steps.
Usage: python3 qa/closures_test.py"""
import asyncio, datetime, json, os, sys, time, zoneinfo
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = os.path.join(ROOT, 'qa', 'fixtures', 'intermaps.json')
OUT = os.path.join(os.environ.get('QA_OUT', os.path.join(ROOT, 'qa-out')), 'web-closures'); os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, 'log.txt'), 'w'); fails = []
def result(check, ok, detail=''):
    log.write('[web] QA RESULT ' + json.dumps({'check': check, 'ok': bool(ok), 'detail': str(detail)}) + '\n'); log.flush()
    print(('PASS ' if ok else 'FAIL ') + check + (' - ' + str(detail) if detail != '' else ''))
    if not ok: fails.append(check)
INIT = "localStorage.setItem('skinav-onb','1'); window.__QA_ACK=true; window.__sent=[]; window.webkit={messageHandlers:{skinav:{postMessage:m=>{window.__sent.push(m&&m.cmd)}}}};"
READY = 'window.__ski && window.__ski.map && window.__ski.map.loaded() && window.__ski.steps && window.__ski.liftStat'
ALL_OPEN = "(() => { const ls = window.__ski.liftStat; ls.t = Date.now(); ls.open = 170; ls.soon = 0; ls.total = 182; for (const k in ls.by) ls.by[k] = 'open'; for (const k in ls.sl) ls.sl[k] = 'open'; })()"
CARD = "(() => { window.__ski.renderLifts(); return {big: document.getElementById('liftsBig').textContent, note: document.getElementById('liftsNote').textContent, pill: document.getElementById('liftsPillTxt').textContent, rows: [...document.querySelectorAll('#liftRows > .lrow, #liftRows > details.lfold:not(.larea) > .lrow')].map(r => r.children[0].textContent + '=' + r.children[1].textContent)}; })()"
PLAN = """(() => { const S = window.__ski, hav = (a, b) => { const t = Math.PI/180, s = Math.sin((b[0]-a[0])*t/2)**2 + Math.cos(a[0]*t)*Math.cos(b[0]*t)*Math.sin((b[1]-a[1])*t/2)**2; return 2*6371000*Math.asin(Math.min(1, Math.sqrt(s))); };
  let gap = 0; for (let k = S.cur; k < S.steps.length - 1; k++) { const a = S.steps[k].coords, b = S.steps[k+1].coords; gap = Math.max(gap, hav(a[a.length-1], b[0])); }
  return {n: S.steps.length, cur: S.cur, names: S.steps.map(s => s.type + ':' + s.name), last: S.steps[S.steps.length-1].type, gap: Math.round(gap), closedAhead: S.steps.slice(S.cur).filter(s => S.stepClosed(s)).length}; })()"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'])
        hours = {}
        async def feed(route): await route.fulfill(path=FEED, content_type='application/json')
        async def weather(route): await route.fulfill(status=200, content_type='application/json', body=json.dumps({'current': {'time': '2027-01-17T11:00', 'temperature_2m': -4, 'apparent_temperature': -8, 'weather_code': 1, 'wind_speed_10m': 6}, 'daily': {'temperature_2m_max': [-1], 'temperature_2m_min': [-7], 'apparent_temperature_min': [-11], 'weather_code': [1], 'snowfall_sum': [0], 'wind_speed_10m_max': [12], 'wind_gusts_10m_max': [25], 'uv_index_max': [2]}}))
        async def report(route): await route.fulfill(status=200, content_type='text/plain', body=json.dumps(dict(t=int(time.time() * 1000), zones=[dict(zone='Sommet du domaine', alt_m=2200, snow_cm=167, snow_quality='Hard', avalanche=2)], hours=hours, hours_day='x')))

        # ---------- resort time, with the phone on New York time ----------
        ctx = await b.new_context(viewport={'width': 393, 'height': 852}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/New_York')
        await ctx.add_init_script(INIT)
        await ctx.route('**/winter.intermaps.com/**', feed); await ctx.route('**/api.open-meteo.com/**', weather); await ctx.route('**/raw.githubusercontent.com/**', report); await ctx.route('**/*.workers.dev/**', report)
        pg = await ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto('file://' + os.path.join(ROOT, 'index.html')); await pg.wait_for_function(READY, timeout=60000)
        got = await pg.evaluate("({resort: window.__ski.resortNow(), phone: new Date().getHours()*60 + new Date().getMinutes()})")
        par = datetime.datetime.now(zoneinfo.ZoneInfo('Europe/Paris')); want = par.hour * 60 + par.minute
        d = min((got['resort'] - want) % 1440, (want - got['resort']) % 1440)
        result('lift logic runs on Avoriaz time with the phone on New York time', d <= 1 and abs(((got['resort'] - got['phone']) % 1440) - 360) <= 1, 'app %d, Avoriaz %d, phone %d (minutes of the day)' % (got['resort'], want, got['phone']))

        # ---------- a lift is judged only after its official opening time ----------
        await pg.evaluate('window.__ski.selectDay(0)'); await pg.wait_for_timeout(300)
        lifts = await pg.evaluate("window.__ski.steps.map((s, k) => s.type === 'lift' ? {k, name: s.name, oids: window.__ski.stepOids(k)} : null).filter(x => x && x.oids.length)")
        A, B = lifts[0], next(x for x in lifts if x['name'] != lifts[0]['name'])
        for o in A['oids']: hours[o] = ['09:30', '17:00']          # A has published hours; B (like the Swiss side) has none
        await pg.evaluate("window.__ski.openBrief(); document.getElementById('bToday').click()"); await pg.wait_for_timeout(500)
        await pg.evaluate("document.getElementById('todayRefresh').click()"); await pg.wait_for_timeout(1500)
        await pg.evaluate(ALL_OPEN)
        opensA = await pg.evaluate('(k) => window.__ski.liftOpensAt ? window.__ski.liftOpensAt(null) : null', A['k'])
        await pg.evaluate("(o) => { const ls = window.__ski.liftStat; o.a.forEach(k => ls.by[k] = 'closed'); o.b.forEach(k => ls.by[k] = 'in_preparation'); }", {'a': A['oids'], 'b': B['oids']})
        async def at(mins):
            await pg.evaluate('(m) => { window.__QA_RESORT_MIN = m; }', mins); return await pg.evaluate(CARD)
        c = await at(9 * 60 + 20)
        rowA = next(r for r in c['rows'] if r.startswith(A['name'])); rowB = next(r for r in c['rows'] if r.startswith(B['name']))
        result('9:20: a lift that opens at 9:30 reads "Opens 9:30", whatever the feed says', rowA.endswith('=Opens 9:30'), rowA)
        result('9:20: a lift without published hours reads "Not open yet"', rowB.endswith('=Not open yet'), rowB)
        result('9:20: nothing counts as shut', c['big'] == '2 not open yet on today’s plan' and c['pill'] == '& lifts', [c['big'], c['pill']])
        st = await pg.evaluate('([a, b]) => [window.__ski.stepClosed(window.__ski.steps[a]), window.__ski.stepClosed(window.__ski.steps[b])]', [A['k'], B['k']])
        result('9:20: neither is closed for the plan', st == [False, False], st)
        c = await at(9 * 60 + 35)
        st = await pg.evaluate('([a, b]) => [window.__ski.stepClosed(window.__ski.steps[a]), window.__ski.stepClosed(window.__ski.steps[b])]', [A['k'], B['k']])
        result('9:35: still inside the 10 minutes after opening', st == [False, False], st)
        c = await at(9 * 60 + 41)
        rowA = next(r for r in c['rows'] if r.startswith(A['name'])); rowB = next(r for r in c['rows'] if r.startswith(B['name']))
        st = await pg.evaluate('([a, b]) => [window.__ski.stepClosed(window.__ski.steps[a]), window.__ski.stepClosed(window.__ski.steps[b])]', [A['k'], B['k']])
        result('9:41: both are judged now: one closed, one opening soon', st == [True, True] and rowA.endswith('=Closed') and rowB.endswith('=Opening soon') and c['big'] == '1 closed · 1 opening soon on today’s plan', [st, rowA, rowB, c['big']])
        await pg.evaluate("document.getElementById('todaySheet').hidden=true; const h=document.getElementById('briefSheet'); if(h) h.hidden=true;")

        # ---------- while tracking, the plan updates itself ----------
        await pg.evaluate(ALL_OPEN); await pg.evaluate('(m) => { window.__QA_RESORT_MIN = m; }', 11 * 60)
        before = await pg.evaluate(PLAN)
        r = await pg.evaluate('window.__ski.autoReplan()')
        result('not tracking: the plan is left alone', r is None, r)
        await pg.evaluate("document.getElementById('goBtn').click()"); await pg.wait_for_timeout(600)
        s0 = await pg.evaluate("window.__ski.steps[0].coords[0]")
        await pg.evaluate("(p) => window.__native.fixes([{lat:p[0], lon:p[1], acc:6, alt:1800, speed:0, heading:null, t:Date.now()}])", s0)
        r = await pg.evaluate('window.__ski.autoReplan()')
        result('everything open: no change', r is None and (await pg.evaluate(PLAN))['names'] == before['names'], r)
        far = next((x for x in lifts if x['k'] >= 12 and x['name'] not in (A['name'], B['name'])), None)
        if far:
            await pg.evaluate("(o) => o.forEach(k => window.__ski.liftStat.by[k] = 'closed')", far['oids'])
            r = await pg.evaluate('window.__ski.autoReplan()')
            result('a closure far ahead in the plan changes nothing yet', r is None and (await pg.evaluate(PLAN))['names'] == before['names'], [far['name'], far['k'], r])
            await pg.evaluate(ALL_OPEN)
        # stand at the step before the Prolays chair, with the chair two steps ahead
        near = next(x for x in lifts if x['name'].startswith('Prolays'))
        await pg.evaluate("(k) => { const S = window.__ski; S.applySteps(S.steps.filter(s => s.type !== 'end').map(s => ({...s})), k); const c = S.steps[k].coords[0]; S.st.last = {lat: c[0], lon: c[1], acc: 6, t: Date.now()}; }", near['k'] - 2)
        before = await pg.evaluate(PLAN)
        await pg.evaluate("(o) => o.forEach(k => window.__ski.liftStat.by[k] = 'closed')", near['oids'])
        await pg.evaluate('(m) => { window.__QA_RESORT_MIN = m; }', 8 * 60 + 30)
        r = await pg.evaluate('window.__ski.autoReplan()')
        result('before its opening time a closed lift does not change the plan', r is None, r)
        await pg.evaluate('(m) => { window.__QA_RESORT_MIN = m; }', 11 * 60); await pg.evaluate('window.__sent.length = 0')
        r = await pg.evaluate('window.__ski.autoReplan()')
        after = await pg.evaluate(PLAN)
        result('a closed lift in the next steps: the plan updates itself', bool(r) and near['name'] in (r or {}).get('names', []), r)
        nxt = await pg.evaluate("window.__ski.steps.slice(window.__ski.cur, window.__ski.cur + 4).map(s => [s.type + ':' + s.name, window.__ski.stepClosed(s)])")
        result('nothing closed is left in the next four steps', not any(x[1] for x in nxt), nxt)
        result('the new plan is one connected line to the finish', after['last'] == 'end' and after['gap'] <= 160, 'largest gap %d m' % after['gap'])
        result('only the part around the closure changed', 0 < (r or {}).get('dropped', 99) <= 8 and after['n'] >= before['n'] - 8, '%s steps dropped, %s added, %d steps (was %d)' % ((r or {}).get('dropped'), (r or {}).get('routed'), after['n'], before['n']))
        toast = await pg.evaluate("(document.getElementById('toast') || {}).textContent || ''")
        c = await pg.evaluate(CARD)
        result('it says what changed', 'Plan updated' in toast and near['name'] in toast and 'Plan updated 11:00' in c['note'], [toast, c['note']])
        sent = await pg.evaluate('window.__sent')
        result('the watch and lock screen get the new plan', 'plan' in sent and 'step' in sent, sent)
        r2 = await pg.evaluate('window.__ski.autoReplan()')
        result('asking again changes nothing more', r2 is None and (await pg.evaluate(PLAN))['names'] == after['names'], r2)
        await pg.screenshot(path=os.path.join(OUT, '01-plan-updated.png'))
        # the link lift to Châtel on the Châtel day has most of the day behind it: say so, leave the plan alone
        await pg.evaluate("window.__ski._mode('off'); window.__ski.selectDay(4); window.__ski.resetPlan(); window.__ski._mode('gps')"); await pg.wait_for_timeout(300); await pg.evaluate(ALL_OPEN)
        first = await pg.evaluate("(() => { const S = window.__ski; const k = S.steps.findIndex(s => s.type === 'lift' && /Chaux Fleurie/.test(s.name)); S.applySteps(S.steps.filter(s => s.type !== 'end').map(s => ({...s})), k - 1); const c = S.steps[k - 1].coords[0]; S.st.last = {lat: c[0], lon: c[1], acc: 6, t: Date.now()}; S.stepOids(k).forEach(o => S.liftStat.by[o] = 'in_preparation'); return {k, name: S.steps[k].name}; })()")
        whole = await pg.evaluate(PLAN); r3 = await pg.evaluate('window.__ski.autoReplan()'); kept = await pg.evaluate(PLAN)
        toast = await pg.evaluate("(document.getElementById('toast') || {}).textContent || ''")
        result('a late link lift with most of the day behind it: the plan is kept and you are told', r3 is None and kept['names'] == whole['names'] and first['name'] in toast and 'unchanged' in toast, [first, toast])
        result('no page errors', not errs, errs[:2])
        await ctx.close(); await b.close()
    log.write('[web] QA DONE\n'); log.close()
    print('\n%d failed' % len(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
