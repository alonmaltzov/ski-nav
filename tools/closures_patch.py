"""Closures drive the plan, on resort time, after official opening hours (index.html).
- Resort time: lift checks and plan clocks use Avoriaz time (Europe/Paris), whatever the phone's clock says.
- A lift is only judged after its official opening time plus 10 minutes (hours come with the snow report feed;
  lifts without published hours, mostly the Swiss side, use 9:30). Before that it reads "Opens 9:30", never closed.
- While tracking, the plan updates itself when something in the next four steps is closed: the closed steps are
  dropped and the gap is re-routed over open lifts and runs. A short note says what changed.
Usage: python3 tools/closures_patch.py   (after tools/snow_patch.py)"""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(ROOT, 'index.html'); s = open(p, encoding='utf-8').read()
def rep(old, new, n=1):
    global s
    assert s.count(old) == n, (s.count(old), old[:90]); s = s.replace(old, new)

# ---- resort time ----
rep("const hm = s => { const [h,m]=s.split(':').map(Number); return h*60+m; };",
    "const hm = s => { const [h,m]=s.split(':').map(Number); return h*60+m; };\n"
    "/* minutes since midnight at the resort (Avoriaz and the Swiss side share Europe/Paris time), whatever the phone's clock says */\n"
    "const RESORT_TZ = CONFIG.tz || (CONFIG.liftFeed ? 'Europe/Paris' : '');\n"
    "let resortFmt=null, resortMemo=[0,0];\n"
    "function resortNow(){\n"
    "  if(typeof window.__QA_RESORT_MIN==='number') return window.__QA_RESORT_MIN;\n"
    "  const t=Date.now(); if(t-resortMemo[0] < 10000) return resortMemo[1];   /* asked for every edge while routing: work it out every 10 s */\n"
    "  const n=new Date(t); let m=n.getHours()*60+n.getMinutes();\n"
    "  if(RESORT_TZ){ try{ resortFmt = resortFmt || new Intl.DateTimeFormat('en-GB',{timeZone:RESORT_TZ, hour:'2-digit', minute:'2-digit', hourCycle:'h23'});\n"
    "    const q=resortFmt.formatToParts(n); m=(+q.find(x=>x.type==='hour').value)*60 + (+q.find(x=>x.type==='minute').value); }catch(e){} }\n"
    "  resortMemo=[t,m]; return m;\n"
    "}")

# ---- judged only after the official opening time ----
rep("let cond = store.cond || null;\n", "")
rep("let liftStat = store.lifts || null;   // {t, last, by:{oid:status}, open, total}",
    "let liftStat = store.lifts || null;   // {t, last, by:{oid:status}, open, total}\n"
    "let cond = store.cond || null;        // the official report: {t, zones, hours:{oid:[opens, closes]}}\n"
    "/* a lift is judged from its official opening time plus 10 minutes; without published hours (the Swiss side), from 9:40 */\n"
    "const OPEN_DEFAULT = 9*60+30, OPEN_GRACE = 10;\n"
    "function liftOpensAt(bi){ const H=cond && cond.hours; if(!H || bi==null || !LIFTMAP[bi]) return null; let m=null;\n"
    "  for(const o of LIFTMAP[bi]){ const h=H[o]; if(h && h[0]){ const v=hm(h[0]); if(m==null || v<m) m=v; } } return m; }\n"
    "function judgedNow(bi){ const o=liftOpensAt(bi); return resortNow() >= (o!=null ? o : OPEN_DEFAULT) + OPEN_GRACE; }\n"
    "/* what to show: 'wait' = its opening time hasn't come yet, so whatever the feed says is not a closure */\n"
    "function shownSt(st, bi){ return st && st!=='open' && !judgedNow(bi) ? 'wait' : st; }")
rep("function liftClosed(bi){ return resortRunning() && liftStatusOf(bi) && liftStatusOf(bi)!=='open'; }",
    "function liftClosed(bi){ return resortRunning() && judgedNow(bi) && liftStatusOf(bi) && liftStatusOf(bi)!=='open'; }")
rep("function runClosed(s){ return resortRunning() && s.type==='run' &&", "function runClosed(s){ return resortRunning() && judgedNow(null) && s.type==='run' &&")
rep("if(!b || b[0]!=='R' || !b[2] || !liftStat || !resortRunning()) return false;", "if(!b || b[0]!=='R' || !b[2] || !liftStat || !resortRunning() || !judgedNow(null)) return false;")
rep("if(d && d.t && Array.isArray(d.zones) && d.zones.length){ cond={got:Date.now(), t:d.t, zones:d.zones};",
    "if(d && d.t && Array.isArray(d.zones) && d.zones.length){ cond={got:Date.now(), t:d.t, zones:d.zones, hours:d.hours||{}};")

# ---- the lift card: opening times, and only judged closures count ----
rep("  const pl = planLifts(), closed = pl.filter(x=>liftStatusOf(x.bi) && liftStatusOf(x.bi)!=='open').concat(planSlopes().filter(x=>x.st && x.st!=='open'));",
    "  const pl = planLifts(), bad = v => v && v!=='open' && v!=='wait';\n"
    "  const closed = off ? [] : pl.map(x=>({st:shownSt(liftStatusOf(x.bi), x.bi)})).concat(planSlopes().map(x=>({st:shownSt(x.st, null)}))).filter(x=>bad(x.st));")
rep("const nC=closed.filter(x=>(x.st||liftStatusOf(x.bi))==='closed').length,", "const nC=closed.filter(x=>x.st==='closed').length,")
rep("  const lab=v=>!v ? 'no data' : v==='open' ? 'Open' : v==='soon' ? 'Opening soon' : 'Closed', cls=v=>v==='open'?'open':v==='soon'?'soon':v?'closed':'';\n"
    "  const items = pl.map(x=>({name:x.s.name, st:liftStatusOf(x.bi), kind:'lift'})).concat(planSlopes().map(x=>({name:x.name, st:x.st, kind:'run', color:x.color})));\n"
    "  const shut=items.filter(x=>x.st && x.st!=='open'), open=items.filter(x=>x.st==='open'), unknown=items.filter(x=>!x.st);",
    "  const lab=(v,x)=>!v ? 'no data' : v==='open' ? 'Open' : v==='wait' ? (x && x.opens!=null ? 'Opens '+fmtHM(x.opens) : 'Not open yet') : v==='soon' ? 'Opening soon' : 'Closed', cls=v=>v==='open'?'open':(v==='soon'||v==='wait')?'soon':v?'closed':'';\n"
    "  /* before the resort runs: what the resort publishes for the day. Running: each item judged after its own opening time */\n"
    "  const raw = pl.map(x=>({name:x.s.name, st:liftStatusOf(x.bi), kind:'lift', bi:x.bi, opens:liftOpensAt(x.bi)})).concat(planSlopes().map(x=>({name:x.name, st:x.st, kind:'run', color:x.color, bi:null})));\n"
    "  const items = off ? raw : raw.map(x=>({...x, st:shownSt(x.st, x.bi)}));\n"
    "  const shut=items.filter(x=>bad(x.st)), open=items.filter(x=>x.st==='open'), waiting=items.filter(x=>x.st==='wait'), unknown=items.filter(x=>!x.st);")
rep("shut.length ? [nClosed ? nClosed+' closed' : '', nSoon ? nSoon+' opening soon' : ''].filter(Boolean).join(' · ')+' on today’s plan' : 'All of today’s plan is open';",
    "shut.length ? [nClosed ? nClosed+' closed' : '', nSoon ? nSoon+' opening soon' : ''].filter(Boolean).join(' · ')+' on today’s plan' : waiting.length ? waiting.length+' not open yet on today’s plan' : 'All of today’s plan is open';")
rep("    : shut.length ? 'Plan from here goes around what isn’t open.' : open.length+' lifts and runs, all good.';",
    "    : shut.length ? 'Plan from here goes around what isn’t open.' : waiting.length ? 'Each lift is judged after its official opening time.' : open.length+' lifts and runs, all good.';\n"
    "  { const au=(store.days[dayKey(DAY.day)]||{}).auto; if(au && au.txt && !off) $('liftsNote').textContent = au.txt+' '+$('liftsNote').textContent; }")
rep("const b=document.createElement('span'); b.textContent=lab(x.st); b.className=cls(x.st); r.append(a,b); return r; };",
    "const b=document.createElement('span'); b.textContent=lab(x.st, x); b.className=cls(x.st); r.append(a,b); return r; };")
rep("  const rest = preopen ? items.filter(x=>x.st!=='closed') : off ? items : open.concat(unknown);",
    "  const rest = preopen ? items.filter(x=>x.st!=='closed') : off ? items : open.concat(waiting, unknown);")
rep(": open.length+' open'+(unknown.length?' · '+unknown.length+' no data':''), rest.map(row), false));",
    ": open.length+' open'+(waiting.length?' · '+waiting.length+' not open yet':'')+(unknown.length?' · '+unknown.length+' no data':''), rest.map(row), false));")

# the guide's line and the closed clip: judged closures only
rep("else { shut=planLifts().map(x=>({s:x.s, st:liftStatusOf(x.bi)})).filter(x=>x.st && x.st!=='open').concat(planSlopes().filter(x=>x.st && x.st!=='open').map(x=>({s:{name:x.name}, st:x.st})));",
    "else { const all=planLifts().map(x=>({s:x.s, st:shownSt(liftStatusOf(x.bi), x.bi)})).concat(planSlopes().map(x=>({s:{name:x.name}, st:shownSt(x.st, null)})));\n"
    "    shut=all.filter(x=>x.st && x.st!=='open' && x.st!=='wait'); const later=all.filter(x=>x.st==='wait').length;")
rep("                       : 'Everything on today’s plan is open. Go.'; }",
    "                       : later ? 'Nothing on today’s plan is shut. '+later+' open later this morning.' : 'Everything on today’s plan is open. Go.'; }")
rep("    const d=todayStr(), shut=planLifts().filter(x=>{ const v=liftStatusOf(x.bi); return v && v!=='open'; }).map(x=>String(x.bi)).concat(planSlopes().filter(x=>x.st && x.st!=='open').map(x=>'r:'+slNorm(x.name)));",
    "    const d=todayStr(), shut=planLifts().filter(x=>{ const v=shownSt(liftStatusOf(x.bi), x.bi); return v && v!=='open' && v!=='wait'; }).map(x=>String(x.bi)).concat(planSlopes().filter(x=>{ const v=shownSt(x.st, null); return v && v!=='open' && v!=='wait'; }).map(x=>'r:'+slNorm(x.name)));")

# ---- clocks on resort time ----
rep("if(document.visibilityState!=='visible') return; const h=new Date().getHours(); if(h>=8 && h<18) fetchLifts(false);",
    "if(document.visibilityState!=='visible') return; const h=Math.floor(resortNow()/60); if(h>=8 && h<18) fetchLifts(false);")
rep("  const now = new Date(), t0 = now.getHours()*60+now.getMinutes();\n  let t=t0; const rest = steps.slice(best.k).map(s=>({...s}));",
    "  const t0 = resortNow();\n  let t=t0; const rest = steps.slice(best.k).map(s=>({...s}));")

# ---- the plan updates itself ----
rep("function applySteps(list, at){",
    "/* While tracking: when something in the next four steps is closed (judged after its opening time), drop it and\n"
    "   re-route the gap over open lifts and runs. Steps further ahead are left alone: they get their own check when\n"
    "   they come up, so a lift that opens late is still in the plan by the time you reach it. */\n"
    "function stepClosed(s){ return (s.type==='lift' && liftClosed(stepLiftBi(s))) || (s.type==='run' && runClosed(s)); }\n"
    "let autoSig='', autoBusy=false;\n"
    "function autoReplan(){\n"
    "  if(autoBusy || mode!=='gps' || !steps || cur>=steps.length-1) return null;\n"
    "  try{\n"
    "    if(!resortRunning()) return null;\n"
    "    const H=4, ahead=steps.slice(cur, cur+H).filter(s=>s.type!=='end' && stepClosed(s));\n"
    "    if(!ahead.length){ autoSig=''; return null; }\n"
    "    const sig=cur+'@'+ahead.map(s=>s.type+':'+s.name).join('|'); if(sig===autoSig) return null; autoSig=sig;\n"
    "    autoBusy=true;\n"
    "    if(!RG) RG=buildGraph();\n"
    "    const startsNear = (pt, r) => near(pt, r||150, v=>BG[RG.vLine[v]][0]==='R' || RG.vIdx[v]===0);\n"
    "    const dur = s => s.type==='lift' ? 4+s.len/270 : s.len/(CONFIG.flat?84:300);\n"
    "    const startOf = s => [s.coords[0][0], s.coords[0][1]], endOf = s => { const c=s.coords; return [c[c.length-1][0], c[c.length-1][1]]; };\n"
    "    const isShut = (s,k) => s.type!=='end' && stepClosed(s);\n"
    "    /* from pos, the best later step to rejoin the plan at (never a closed one): shortest way there, a little extra for every step skipped */\n"
    "    const bridge = (pos, k, r) => { const src=startsNear(pos, r).map(([v,d])=>[v, 10+d/RG.walkV]); if(!src.length) return null; const D=dijkstra(src); let best=null;\n"
    "      const cand = j => { const s=steps[j]; if(isShut(s,j)) return; for(const [v] of near(startOf(s), s.type==='end'?80:40, v=> s.type==='lift' ? (BG[RG.vLine[v]][0]==='L' && RG.vIdx[v]===0) : RG.usable(v))){ const q=D.dist[v]; if(!isFinite(q)) continue; const score=q+240*(j-k); if(!best || score<best.score) best={j,v,q,score,D}; } };\n"
    "      for(let j=k; j<Math.min(steps.length, k+30); j++) cand(j); if(steps.length-1 >= k+30) cand(steps.length-1);\n"
    "      return best; };\n"
    "    let pos=myPos(); if(!pos || !startsNear(pos).length) pos=startOf(steps[cur]);\n"
    "    const kept=[], dropped=[]; let gap=false, k=cur, ok=true, guard=0;\n"
    "    while(k<steps.length && guard++<2000){ const s=steps[k];\n"
    "      if(k<cur+H && isShut(s,k)){ dropped.push(s); gap=true; k++; continue; }\n"
    "      if(!gap || hav(pos, startOf(s)) <= 60){ gap=false; kept.push({s, routed:[], from:pos}); pos=endOf(s); k++; continue; }\n"
    "      const b=bridge(pos, k) || bridge(pos, k, 400);   /* nothing from right here: a short walk to the next run or lift (a village, a plateau) */\n"
    "      if(b){ for(let j=k; j<b.j; j++) dropped.push(steps[j]); kept.push({s:steps[b.j], routed:pathSteps(b.D, b.v, pos), from:pos}); pos=endOf(steps[b.j]); k=b.j+1; gap=false; continue; }\n"
    "      /* a dead end: the step before only leads to what's closed. Take it out too and try from where it started */\n"
    "      if(kept.length){ const last=kept.pop(); dropped.push(last.s); pos=last.from; continue; }\n"
    "      ok=false; break;\n"
    "    }\n"
    "    const out=[]; let tcur=resortNow(), shift=0, routedN=0;\n"
    "    for(const e of kept){ const s=e.s;\n"
    "      if(e.routed.length){ e.routed.forEach(r=>{ r.at=fmtHM(Math.round(tcur)%1440); tcur+=dur(r); out.push(r); }); routedN+=e.routed.length; if(s.at) shift=Math.round(tcur)-hm(s.at); }\n"
    "      const n={...s}; if(s.at && s.type!=='end'){ const a=hm(s.at)+shift; n.at=fmtHM(((a%1440)+1440)%1440); tcur=a+dur(s); } else if(s.type!=='end') tcur+=dur(s);\n"
    "      out.push(n); }\n"
    "    const names=[...new Set(ahead.map(s=>s.name))];\n"
    "    if(!ok || out.filter(s=>s.type!=='end').length===0){ toast((names[0]||'Part of the plan')+' is not open and there’s no way around it on today’s plan. Free ski, or head to '+DAY.end.name+'.'); return null; }\n"
    "    /* a link lift can carry most of the day behind it, and it may only be late: say so and leave the plan alone */\n"
    "    if(dropped.length > Math.max(8, 0.4*(steps.length-1-cur))){ toast((names[0]||'A lift')+' is not open and most of today’s plan is behind it. The plan is unchanged: check again in a bit, or pick another day.'); return null; }\n"
    "    const dk=dayKey(DAY.day); store.days[dk]=store.days[dk]||{}; const hh=fmtHM(resortNow());\n"
    "    const what=(names.length>2 ? names.slice(0,2).join(', ')+' and '+(names.length-2)+' more' : names.join(' and '))+(names.length>1 ? ' are' : ' is')+' not open';\n"
    "    store.days[dk].auto={at:hh, txt:'Plan updated '+hh+': '+what+'.', names};\n"
    "    applySteps(steps.slice(0,cur).concat(out), cur);\n"
    "    toast('Plan updated: '+what+'. Next: '+stepLabel(steps[cur]).replace(/^(Ski|Take) /,'')+'.');\n"
    "    return {dropped:dropped.length, routed:routedN, names};\n"
    "  }catch(e){ console.warn('plan update failed', e && e.message); return null; }\n"
    "  finally{ autoBusy=false; }\n"
    "}\n"
    "function applySteps(list, at){")

# triggers: after every lift check, as you move through the plan, and when tracking starts
rep("    store.lifts = liftStat; persist(); renderLifts(); renderStep(); sfxLiftCheck();",
    "    store.lifts = liftStat; persist(); renderLifts(); renderStep(); sfxLiftCheck(); autoReplan();")
rep("  if(st.fixes % 5 === 0){ persistSoon(); renderStep(); }\n}", "  if(st.fixes % 5 === 0){ persistSoon(); renderStep(); autoReplan(); }\n}")
rep("    if(many){ persist(); renderStep(); if(follow) centerOn([l.lat,l.lon]); }", "    if(many){ persist(); renderStep(); autoReplan(); if(follow) centerOn([l.lat,l.lon]); }")
rep("function resetPlan(){ const k=dayKey(DAY.day); if(store.days[k]) delete store.days[k].steps;", "function resetPlan(){ const k=dayKey(DAY.day); if(store.days[k]){ delete store.days[k].steps; delete store.days[k].auto; } autoSig='';")
rep("window.__ski = { map, st,", "window.__ski = { resortNow, autoReplan, liftOpensAt, stepClosed, judgedNow, stepOids:k=>LIFTMAP[stepLiftBi(steps[k])]||[], map, st,")
open(p, 'w', encoding='utf-8').write(s)
print('patched', p)
