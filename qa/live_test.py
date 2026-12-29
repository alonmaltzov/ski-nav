"""Live data wording and freshness: before the lifts open the card says so (real night-time feed, Dec 28),
closed and opening-soon are counted apart, an old check is labelled, and the app re-reads the feed when it
comes back on screen. Usage: python3 qa/live_test.py"""
import asyncio, json, os, sys
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = os.path.join(ROOT, 'qa', 'fixtures', 'intermaps-preopen.json')
OUT = os.path.join(os.environ.get('QA_OUT', os.path.join(ROOT, 'qa-out')), 'web-live'); os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, 'log.txt'), 'w'); fails = []
def result(check, ok, detail=''):
    log.write('[web] QA RESULT ' + json.dumps({'check': check, 'ok': bool(ok), 'detail': str(detail)}) + '\n'); log.flush()
    print(('PASS ' if ok else 'FAIL ') + check + (' - ' + str(detail) if detail != '' else ''))
    if not ok: fails.append(check)
CARD = "({big:document.getElementById('liftsBig').textContent, note:document.getElementById('liftsNote').textContent, upd:document.getElementById('liftsUpdated').textContent, pill:document.getElementById('liftsPillTxt').textContent, top:[...document.querySelectorAll('#liftRows > .lrow')].map(r=>r.children[1].textContent)})"
SHOW = "(v)=>{ Object.defineProperty(document,'visibilityState',{value:v,configurable:true}); document.dispatchEvent(new Event('visibilitychange')); }"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'])
        ctx = await b.new_context(viewport={'width': 393, 'height': 852}, device_scale_factor=2, is_mobile=True, has_touch=True)
        await ctx.add_init_script("localStorage.setItem('skinav-onb','1'); window.__QA_ACK=true; window.__QA_RESORT_MIN=660;")
        hits = [0]; wx = [0]
        async def feed(route): hits[0] += 1; await route.fulfill(path=FEED, content_type='application/json')
        async def weather(route): wx[0] += 1; await route.fulfill(status=200, content_type='application/json', body=json.dumps({'current': {'time': '2027-01-17T08:30', 'temperature_2m': -4.2, 'apparent_temperature': -8, 'weather_code': 1, 'wind_speed_10m': 6}, 'daily': {'temperature_2m_max': [-1], 'temperature_2m_min': [-7], 'apparent_temperature_min': [-11], 'weather_code': [1], 'snowfall_sum': [0], 'wind_speed_10m_max': [12], 'wind_gusts_10m_max': [25], 'uv_index_max': [2]}}))
        # the official snow report as the feed publishes it (numbers read on Dec 28)
        snow = dict(t=0, age_h=0, risk=2, on=True)
        wk = dict(on=True, age_h=None, cm=None, hours=None)     # the Worker's copy: same report unless a check sets it apart
        gh = dict(hours=None)
        async def report(route):
            import time
            w = 'workers.dev' in route.request.url
            if not snow['on'] or (w and not wk['on']): await route.fulfill(status=404, body='Not Found'); return
            age = wk['age_h'] if w and wk['age_h'] is not None else snow['age_h']; top = wk['cm'] if w and wk['cm'] else 167; hours = (wk if w else gh)['hours']
            z = lambda n, alt, cm, q, r: dict(zone=n, alt_m=alt, temp_am=-1, temp_pm=-1, sky_am='cloud', sky_pm='sun', snow_cm=cm, snow_quality=q, avalanche=r)
            await route.fulfill(status=200, content_type='text/plain', body=json.dumps(dict(t=int((time.time() - age * 3600) * 1000), source='https://en.portesdusoleil.com/live/', hours=hours or {},
                zones=[z('Sommet du domaine', 2200, top, 'Hard', snow['risk']), z('Planachaux', 2050, 122, 'Fresh', 2), z('Champéry', 1050, 37, 'Fresh', 2), z('Chatel - station', 1100, 5, 'Wet', 2), z('Chatel - sommet', 2200, 130, 'Wet', 2)])))
        await ctx.route('**/raw.githubusercontent.com/**', report); await ctx.route('**/*.workers.dev/**', report)
        await ctx.route('**/winter.intermaps.com/**', feed); await ctx.route('**/api.open-meteo.com/**', weather)
        pg = await ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto('file://' + os.path.join(ROOT, 'index.html'))
        await pg.wait_for_function('window.__ski && window.__ski.steps && window.__ski.liftStat', timeout=60000)
        await pg.evaluate('window.__ski.selectDay(0)'); await pg.wait_for_timeout(300)

        # ---------- before the lifts open (the real feed at night: most lifts "in preparation") ----------
        await pg.evaluate('window.__ski.renderLifts()')
        c = await pg.evaluate(CARD)
        result('before opening: the card says the lifts are not open yet', c['big'] == 'Lifts not open yet', c['big'])
        result('before opening: it counts what is set to open today', 'set to open' in c['note'] and 'December' not in c['note'], c['note'])
        result('before opening: only what stays closed today is listed up front', all(t == 'Closed' for t in c['top']), c['top'])
        line = await pg.evaluate('window.__ski.liftCheck()')
        result('the guide says the same', 'aren’t open yet' in line and 'December' not in line, line)
        await pg.evaluate("document.getElementById('todaySheet').hidden=true")
        w = await pg.evaluate("({t:document.getElementById('wxTemp').textContent, r:document.getElementById('wxRange').textContent})")
        result('weather shows what the forecast returned', w['t'] == '-4°' and 'High -1°' in w['r'] and 'low -7°' in w['r'] and 'feels like -8°' in w['r'], w)
        home = await pg.evaluate("document.getElementById('wxLiftTxt').textContent")
        result('the home button does not call it shut', home.strip() == '· not open', home)
        await pg.screenshot(path=os.path.join(OUT, '01-before-opening.png'))
        await pg.evaluate("window.__ski.openBrief(); document.getElementById('bToday').click()"); await pg.wait_for_timeout(800)
        await pg.evaluate("document.getElementById('liftCard').scrollIntoView({block:'start'})"); await pg.wait_for_timeout(500)
        await pg.screenshot(path=os.path.join(OUT, '02-lift-card-before-opening.png'))
        await pg.evaluate("document.getElementById('todaySheet').hidden=true; const b=document.getElementById('briefSheet'); if(b) b.hidden=true;")

        # ---------- resort running: one plan lift closed, one opening soon ----------
        names = await pg.evaluate("""(() => { const S = window.__ski, ls = S.liftStat; ls.t = Date.now(); ls.open = 170; ls.soon = 1; ls.total = 182;
            for (const k in ls.by) ls.by[k] = 'open'; for (const k in ls.sl) ls.sl[k] = 'open';
            const o = S.planLiftOids().filter(x => x.length); o[0].forEach(k => ls.by[k] = 'closed'); o[1].forEach(k => ls.by[k] = 'in_preparation');
            S.renderLifts(); return o.length; })()""")
        c = await pg.evaluate(CARD)
        result('running: closed and opening soon are counted apart', c['big'] == '1 closed · 1 opening soon on today’s plan', c['big'])
        result('the home button counts what is shut', c['pill'] == '1 shut', c['pill'])
        result('both are listed up front with their own label', sorted(c['top']) == ['Closed', 'Opening soon'], c['top'])
        await pg.evaluate("""(() => { const S = window.__ski, ls = S.liftStat; for (const k in ls.by) if (ls.by[k] === 'closed') ls.by[k] = 'open'; S.renderLifts(); })()""")
        c = await pg.evaluate(CARD)
        result('only opening soon: not called shut', c['big'] == '1 opening soon on today’s plan' and c['pill'] == '1 opening', [c['big'], c['pill']])

        # ---------- freshness ----------
        await pg.evaluate("window.__ski.liftStat.t = Date.now() - 70*60e3; window.__ski.renderLifts()")
        c = await pg.evaluate(CARD)
        result('a check older than an hour is labelled out of date', 'out of date' in c['upd'], c['upd'])
        h0, w0 = hits[0], wx[0]
        await pg.evaluate(SHOW, 'hidden'); await pg.evaluate(SHOW, 'visible'); await pg.wait_for_timeout(1500)
        c = await pg.evaluate(CARD)
        result('back on screen with an old check: lifts are re-read right away', hits[0] == h0 + 1 and 'out of date' not in c['upd'], '%d -> %d reads, %s' % (h0, hits[0], c['upd']))
        h1 = hits[0]
        await pg.evaluate(SHOW, 'hidden'); await pg.evaluate(SHOW, 'visible'); await pg.wait_for_timeout(800)
        result('a fresh check is not repeated', hits[0] == h1, '%d -> %d' % (h1, hits[0]))
        await pg.evaluate("window.__ski.liftStat.t = Date.now() - 16*60e3"); await pg.evaluate(SHOW, 'hidden'); await pg.evaluate(SHOW, 'visible'); await pg.wait_for_timeout(1200)
        result('16 minutes old counts as old', hits[0] == h1 + 1, '%d -> %d' % (h1, hits[0]))
        # ---------- the official snow report ----------
        SNOW = "({hidden:document.getElementById('snowCard').hidden, depth:document.getElementById('snowDepth').textContent.replace(/\u00a0/g,' '), qual:document.getElementById('snowQual').textContent, where:document.getElementById('snowWhere').textContent.replace(/\u00a0/g,' '), av:document.getElementById('avTxt').textContent, dot:document.getElementById('avDot').className, note:document.getElementById('avNote').hidden ? '' : document.getElementById('avNote').textContent, upd:document.getElementById('snowUpdated').textContent})"
        await pg.evaluate("window.__ski.liftStat.t = Date.now(); window.__ski.renderLifts()")
        await pg.evaluate("window.__ski.openBrief(); document.getElementById('bToday').click()"); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('snow report: depth, quality and place for an Avoriaz day', (c['hidden'], c['depth'], c['qual'], c['where']) == (False, '167 cm', 'Hard snow', 'Avoriaz summit · 2,200 m'), c)
        result('snow report: avalanche risk with its level name', c['av'] == 'Avalanche risk 2/5 · Moderate' and 'av2' in c['dot'] and c['note'] == '', [c['av'], c['dot'], c['note']])
        result('snow report: says when it was read', c['upd'].startswith('read ') and 'out of date' not in c['upd'], c['upd'])
        await pg.evaluate("document.getElementById('wxCard').scrollIntoView({block:'start'})"); await pg.wait_for_timeout(500)
        await pg.screenshot(path=os.path.join(OUT, '03-snow-report.png'))
        await pg.evaluate('window.__ski.selectDay(2)'); await pg.wait_for_timeout(300)
        await pg.evaluate("document.getElementById('todayRefresh').click()"); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('snow report: a Swiss day shows the Swiss zone', (c['depth'], c['qual'], c['where']) == ('122 cm', 'Fresh snow', 'Les Crosets, Planachaux · 2,050 m'), c)
        await pg.evaluate('window.__ski.selectDay(0)'); await pg.wait_for_timeout(300)
        snow['risk'] = 3; await pg.evaluate("document.getElementById('todayRefresh').click()"); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('snow report: risk 3 and up adds the warning', c['av'] == 'Avalanche risk 3/5 · Considerable' and 'av3' in c['dot'] and 'marked runs' in c['note'], [c['av'], c['note']])
        await pg.screenshot(path=os.path.join(OUT, '04-snow-report-risk3.png'))
        snow['risk'] = 2; snow['age_h'] = 4; await pg.evaluate("document.getElementById('todayRefresh').click()"); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('snow report: a report the feed has not refreshed for hours is labelled', 'out of date' in c['upd'], c['upd'])
        # ---------- two copies of the report (Cloudflare Worker and GitHub job): the one read last wins ----------
        REFRESH = "document.getElementById('todayRefresh').click()"
        wk.update(age_h=0, cm=170); gh['hours'] = {'58662': ['09:00', '16:45']}; await pg.evaluate(REFRESH); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('two copies: the fresher one is shown', c['depth'] == '170 cm' and 'out of date' not in c['upd'], [c['depth'], c['upd']])
        h = await pg.evaluate("JSON.parse(localStorage.getItem('skinav-week2')).cond.hours")
        result('two copies: opening hours come from the copy that has them', h == {'58662': ['09:00', '16:45']}, h)
        wk.update(on=False); snow['age_h'] = 0; await pg.evaluate(REFRESH); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('two copies: with the Worker down the GitHub copy is shown', c['depth'] == '167 cm' and 'out of date' not in c['upd'], [c['depth'], c['upd']])
        wk.update(on=True, age_h=0, cm=171)
        async def gh_off(route): await route.fulfill(status=404, body='Not Found')
        await ctx.route('**/raw.githubusercontent.com/**', gh_off); await pg.evaluate(REFRESH); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('two copies: with the GitHub copy down the Worker is shown', c['depth'] == '171 cm' and 'out of date' not in c['upd'], [c['depth'], c['upd']])
        wk.update(on=False); await pg.evaluate(REFRESH); await pg.wait_for_timeout(1200)
        c = await pg.evaluate(SNOW)
        result('two copies: with both down the last report stays on the card', c['hidden'] is False and c['depth'] == '171 cm', [c['hidden'], c['depth']])
        await pg.evaluate("document.getElementById('todaySheet').hidden=true")
        result('no page errors', not errs, errs[:2])
        await ctx.close(); await b.close()
    log.write('[web] QA DONE\n'); log.close()
    print('\n%d failed' % len(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
