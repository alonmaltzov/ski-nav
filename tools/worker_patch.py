"""The snow report is read from two independent copies: the Cloudflare Worker (worker/, every 30 minutes) and the
GitHub job's file on the `live` branch. The app takes whichever was read last, so one of them failing changes nothing.
Applied once to index.html (after snow_patch.py and closures_patch.py). Usage: python3 tools/worker_patch.py"""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(ROOT, 'index.html'); s = open(p, encoding='utf-8').read()
def rep(old, new, n=1):
    global s
    assert s.count(old) == n, (s.count(old), old[:80]); s = s.replace(old, new)

rep("/* ---------- the official snow report: depth, quality, avalanche risk (read from the resorts' live page by a scheduled job) ---------- */\n"
    "const COND_URL = CONFIG.liftFeed ? (CONFIG.condFeed || 'https://raw.githubusercontent.com/alonmaltzov/ski-nav/live/conditions.json') : null;\n",
    "/* ---------- the official snow report: depth, quality, avalanche risk (read from the resorts' live page every 30 minutes) ----------\n"
    "   Two independent copies of the same report: a Cloudflare Worker (worker/ in the repo) and the GitHub job's file. The one read last wins. */\n"
    "const COND_URLS = CONFIG.liftFeed ? (CONFIG.condFeed ? [CONFIG.condFeed] : ['https://ski-paz-snow.alonworkmaltzov.workers.dev/conditions.json',\n"
    "  'https://raw.githubusercontent.com/alonmaltzov/ski-nav/live/conditions.json']) : null;\n"
    "const COND_URL = COND_URLS && COND_URLS[0];\n")
rep("  try{ const d=await (await fetch(COND_URL+'?t='+Math.floor(Date.now()/3e5), {cache:'no-store'})).json();\n"
    "    if(d && d.t && Array.isArray(d.zones) && d.zones.length){ cond={got:Date.now(), t:d.t, zones:d.zones, hours:d.hours||{}}; store.cond=cond; persist(); } }\n"
    "  catch(e){ console.warn('snow report unavailable', e && e.message); }\n",
    "  const got = (await Promise.all(COND_URLS.map(async u=>{\n"
    "    try{ const d=await (await fetch(u+'?t='+Math.floor(Date.now()/3e5), {cache:'no-store', signal:(AbortSignal.timeout ? AbortSignal.timeout(15000) : undefined)})).json();\n"
    "      return d && d.t && Array.isArray(d.zones) && d.zones.length ? d : null; }\n"
    "    catch(e){ return null; } }))).filter(Boolean).sort((a,b)=>b.t-a.t);\n"
    "  if(got.length){ const d=got[0], h=got.find(x=>x.hours && Object.keys(x.hours).length);   /* opening hours: the newest copy that has them, else the ones already known */\n"
    "    cond={got:Date.now(), t:d.t, zones:d.zones, hours:(h && h.hours) || (cond && cond.hours) || {}}; store.cond=cond; persist(); }\n"
    "  else console.warn('snow report unavailable');\n")
open(p, 'w', encoding='utf-8').write(s); print('patched', p)
