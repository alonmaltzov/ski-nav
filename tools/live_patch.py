"""Live lift, slope and weather data: fresher, and worded as the resort publishes it (index.html).
- lift and slope status is re-read every 15 minutes while the app is open (was 60), weather every 30 (was 60),
  and both as soon as the app comes back on screen (it used to wait for the next 5-minute timer)
- before the lifts open, the card says so and counts what is set to open today; it no longer says
  "Season starts in December" in the middle of the season
- "closed" and "opening soon" are counted separately (the resort's feed tells them apart)
- a check older than an hour is labelled out of date
Usage: python3 tools/live_patch.py"""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(ROOT, 'index.html'); s = open(p, encoding='utf-8').read()
def rep(old, new, n=1):
    global s
    assert s.count(old) == n, (s.count(old), old[:80]); s = s.replace(old, new)

# ---- how often ----
rep("  if(!force && liftStat && Date.now()-liftStat.t < 60*60e3) return;\n  try{\n    const r = await fetch(LIFT_FEED",
    "  if(!force && liftStat && Date.now()-liftStat.t < 15*60e3) return;\n  try{\n    const r = await fetch(LIFT_FEED")
rep("  if(!force && wx && Date.now()-wx.t < 60*60e3) return;", "  if(!force && wx && Date.now()-wx.t < 30*60e3) return;")
rep("/* 9am onwards, every 30 minutes while the app is open */\n",
    "/* while the app is open: lifts and slopes every 15 minutes (8:00 to 18:00), weather every 30; and right away\n"
    "   when the app comes back on screen, so a phone out of a pocket never shows an old check for long */\n"
    "document.addEventListener('visibilitychange', ()=>{ if(document.visibilityState==='visible'){ fetchWx(false); fetchLifts(false); } });\n")

# ---- what the feed says: open, opening soon (in preparation), closed ----
rep("    const by={}; let open=0;\n    for(const l of d.lifts||[]){ const p=l.popup||{}; by[String(p.oid)] = p.status || l.status; if((p.status||l.status)==='open') open++; }",
    "    const by={}; let open=0, soon=0;\n    for(const l of d.lifts||[]){ const p=l.popup||{}, v=p.status||l.status; by[String(p.oid)] = v; if(v==='open') open++; else if(v==='in_preparation') soon++; }")
rep("liftStat = {t:Date.now(), last:d.lastUpdate||'', by, open, total:(d.lifts||[]).length,",
    "liftStat = {t:Date.now(), last:d.lastUpdate||'', by, open, soon, total:(d.lifts||[]).length,")
rep("$('liftsNote').textContent='Needs a connection. Checks every 30 minutes.';",
    "$('liftsNote').textContent='Needs a connection. Checks every 15 minutes while the app is open.';")

# the home button and the guide's line: closed and opening soon are different things
rep("  else if(closed.length){ dot.classList.add('part'); $('liftsPillTxt').textContent=closed.length+' shut'; $('wxLiftTxt').textContent=' · '+closed.length+' shut'; }",
    "  else if(closed.length){ dot.classList.add('part'); const nC=closed.filter(x=>(x.st||liftStatusOf(x.bi))==='closed').length, t = nC ? nC+' shut' : closed.length+' opening';\n"
    "    $('liftsPillTxt').textContent=t; $('wxLiftTxt').textContent=' · '+t; }")
rep("  const shut=items.filter(x=>x.st && x.st!=='open'), open=items.filter(x=>x.st==='open'), unknown=items.filter(x=>!x.st);",
    "  const shut=items.filter(x=>x.st && x.st!=='open'), open=items.filter(x=>x.st==='open'), unknown=items.filter(x=>!x.st);\n"
    "  const nClosed=shut.filter(x=>x.st==='closed').length, nSoon=shut.length-nClosed;\n"
    "  /* before the lifts open (early morning, evening): most of the area is marked as opening, nothing is running yet */\n"
    "  const soonAll = liftStat.soon!=null ? liftStat.soon : Object.values(liftStat.by||{}).filter(v=>v==='in_preparation').length, preopen = off && soonAll/Math.max(1,liftStat.total) >= 0.2;\n"
    "  if(preopen) $('wxLiftTxt').textContent=' · not open';")
rep("  $('liftsBig').textContent = off ? 'Nothing open yet' : shut.length ? shut.length+' shut on today’s plan' : 'All of today’s plan is open';",
    "  $('liftsBig').textContent = preopen ? 'Lifts not open yet' : off ? 'The lifts are closed' : shut.length ? [nClosed ? nClosed+' closed' : '', nSoon ? nSoon+' opening soon' : ''].filter(Boolean).join(' · ')+' on today’s plan' : 'All of today’s plan is open';")
rep("  const when = new Date(liftStat.t); $('liftsUpdated').textContent='checked '+when.getHours()+':'+String(when.getMinutes()).padStart(2,'0');",
    "  const when = new Date(liftStat.t); $('liftsUpdated').textContent='checked '+when.getHours()+':'+String(when.getMinutes()).padStart(2,'0')+(Date.now()-liftStat.t > 60*60e3 ? ' · out of date' : '');")
rep("  $('liftsNote').textContent = off ? 'Season starts in December.' : shut.length ? 'Plan from here goes around it.' : open.length+' lifts and runs, all good.';",
    "  $('liftsNote').textContent = preopen ? nSoon+' on today’s plan set to open'+(nClosed ? ' · '+nClosed+' closed today' : '')+'.' : off ? 'Nothing is set to open right now.'\n"
    "    : shut.length ? 'Plan from here goes around what isn’t open.' : open.length+' lifts and runs, all good.';")
rep("  if(!off) shut.forEach(x=>box.appendChild(row(x)));\n  const rest = off ? items : open.concat(unknown);",
    "  if(!off) shut.forEach(x=>box.appendChild(row(x)));\n"
    "  else if(preopen) shut.filter(x=>x.st==='closed').forEach(x=>box.appendChild(row(x)));   /* what won't open today, up front */\n"
    "  const rest = preopen ? items.filter(x=>x.st!=='closed') : off ? items : open.concat(unknown);")
rep("  if(rest.length) box.appendChild(fold(off ? 'All '+items.length+' lifts and runs on today’s plan' :",
    "  if(rest.length) box.appendChild(fold(preopen ? rest.length+' set to open or no data' : off ? 'All '+items.length+' lifts and runs on today’s plan' :")

rep("  else if(!resortRunning()) line='Nothing’s open yet. See you in December.';",
    "  else if(!resortRunning()){ const n=liftStat.soon!=null ? liftStat.soon : 0; line = n/Math.max(1,liftStat.total) >= 0.2 ? 'The lifts aren’t open yet. '+n+' are set to open.' : 'The lifts are closed right now.'; }")
rep("    line = shut.length ? (shut.length===1 ? shut[0].s.name+' is shut. Plan from here fixes it.' : shut.length+' things on the plan are shut: '+shut.slice(0,3).map(x=>x.s.name).join(', ')+'. Plan from here fixes it.')",
    "    const shutC=shut.filter(x=>x.st==='closed');\n"
    "    line = shutC.length ? (shutC.length===1 ? shutC[0].s.name+' is shut. Plan from here fixes it.' : shutC.length+' things on the plan are shut: '+shutC.slice(0,3).map(x=>x.s.name).join(', ')+'. Plan from here fixes it.')\n"
    "         : shut.length ? (shut.length===1 ? shut[0].s.name+' isn’t open yet.' : shut.length+' things on the plan aren’t open yet: '+shut.slice(0,3).map(x=>x.s.name).join(', ')+'.')+' Check again in a bit, or Plan from here goes around.'")
rep("else { shut=planLifts().filter(x=>{ const v=liftStatusOf(x.bi); return v && v!=='open'; }).map(x=>({s:x.s})).concat(planSlopes().filter(x=>x.st && x.st!=='open').map(x=>({s:{name:x.name}})));",
    "else { shut=planLifts().map(x=>({s:x.s, st:liftStatusOf(x.bi)})).filter(x=>x.st && x.st!=='open').concat(planSlopes().filter(x=>x.st && x.st!=='open').map(x=>({s:{name:x.name}, st:x.st})));")
open(p, 'w', encoding='utf-8').write(s)
print('patched', p)
