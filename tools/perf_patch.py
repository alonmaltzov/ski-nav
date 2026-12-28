"""Faster saving and catch-up (index.html and nyc.html).
Before: every save rewrote the whole week (all days' trails and coverage), every 5 GPS fixes. Unlocking
after an hour in a pocket replayed 3,600 fixes with 736 full saves: 5 s frozen on day 1, 24 s by day 6.
Now: each day's trail has its own key, written only when it changed, so a save never rewrites earlier days.
While tracking, saves happen at most every 10 s, plus when the app is hidden or tracking stops.
Catching up after the phone was locked: no saving or redrawing per fix, one save and one redraw at the end.
Usage: python3 tools/perf_patch.py index.html nyc.html"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def patch(path):
    s = open(path, encoding='utf-8').read()
    def rep(old, new, n=1):
        nonlocal s
        assert s.count(old) == n, (path, s.count(old), old[:80]); s = s.replace(old, new)

    # load: older saves kept every trail inside the main record; move each to its own key once
    rep("try{ const j=JSON.parse(localStorage.getItem(KEY)||'null'); if(j) store={...store,...j}; }catch(e){}\n",
        "try{ const j=JSON.parse(localStorage.getItem(KEY)||'null'); if(j) store={...store,...j}; }catch(e){}\n"
        "/* trails are saved one day per key (KEY:t:<day>), written only when they changed, so a save never rewrites earlier days */\n"
        "const TKEY = k => KEY+':t:'+k, trailSig = {};\n"
        "let trailSplit = true, persistT = 0, catching = false;\n"
        "const sigOf = tr => tr && tr.length ? tr.length+':'+tr[tr.length-1].join(',') : '0';\n"
        "function trailSave(k, tr){ const g=sigOf(tr); if(trailSig[k]===g) return; if(tr && tr.length) localStorage.setItem(TKEY(k), JSON.stringify(tr)); else localStorage.removeItem(TKEY(k)); trailSig[k]=g; }\n"
        "function trailsClear(){ try{ for(let i=localStorage.length-1;i>=0;i--){ const k=localStorage.key(i); if(k && k.startsWith(KEY+':t:')) localStorage.removeItem(k); } }catch(e){} for(const k in trailSig) delete trailSig[k]; }\n"
        "try{ for(const [k,d] of Object.entries(store.days||{})){ if(!d) continue;\n"
        "    if(Array.isArray(d.trail)) trailSave(k, d.trail);\n"
        "    else { let t=null; try{ t=JSON.parse(localStorage.getItem(TKEY(k))||'null'); }catch(e){} if(Array.isArray(t)){ d.trail=t; trailSig[k]=sigOf(t); } } }\n"
        "}catch(e){ trailSplit=false; }   /* no room to move them: keep saving the old way */\n")

    rep("store.vis=visToStore(); store.skied=[...skiedWays]; localStorage.setItem(KEY, JSON.stringify(store)); }catch(e){} }",
        "store.vis=visToStore(); store.skied=[...skiedWays]; persistT=Date.now();\n"
        "  if(!trailSplit){ localStorage.setItem(KEY, JSON.stringify(store)); return; }\n"
        "  try{ trailSave(dayKey(WEEK[di].day), st.trail); }catch(e){}\n"
        "  const days={}; for(const [k,d] of Object.entries(store.days)){ const {trail, ...rest}=d||{}; days[k]=rest; }\n"
        "  localStorage.setItem(KEY, JSON.stringify({...store, days})); }catch(e){} }\n"
        "/* while tracking: at most every 10 s, and always when the app is hidden (locked, switched away) */\n"
        "function persistSoon(){ if(Date.now()-persistT >= 10000) persist(); }\n"
        "document.addEventListener('visibilitychange',()=>{ if(document.visibilityState==='hidden') persist(); });\n"
        "addEventListener('pagehide',()=>persist());")

    # clearing history removes the per-day trails too
    rep("cur=0; store.days={};", "cur=0; store.days={}; trailsClear();")

    # per fix: no saving or redrawing while catching up
    rep("  renderStats();\n  if(st.fixes % 5 === 0){ persist(); renderStep(); }\n}",
        "  if(catching) return;\n  renderStats();\n  if(st.fixes % 5 === 0){ persistSoon(); renderStep(); }\n}")
    rep("    for(const c of arr){ const f=follow; if(many) follow=false; onFix(c); follow=f; }\n",
        "    catching = many;\n"
        "    try{ for(const c of arr){ const f=follow; if(many) follow=false; onFix(c); follow=f; } } finally { catching=false; }\n")
    rep("    if(many){ renderStep(); if(follow) centerOn([l.lat,l.lon]); }\n",
        "    if(many){ persist(); renderStep(); if(follow) centerOn([l.lat,l.lon]); }\n")
    open(path, 'w', encoding='utf-8').write(s)
    print('patched', path)

for f in sys.argv[1:] or ['index.html', 'nyc.html']:
    patch(os.path.join(ROOT, f) if not os.path.isabs(f) else f)
