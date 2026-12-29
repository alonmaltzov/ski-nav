"""Today card: the official snow report (index.html). Snow depth, snow quality and avalanche risk for the area
of today's plan, from conditions.json (published by the Snow report workflow from the resorts' live page).
Shown as read; a report the feed hasn't refreshed for 3 hours is labelled out of date; no report, no card.
Usage: python3 tools/snow_patch.py"""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(ROOT, 'index.html'); s = open(p, encoding='utf-8').read()
def rep(old, new, n=1):
    global s
    assert s.count(old) == n, (s.count(old), old[:80]); s = s.replace(old, new)

rep(".wxrow{display:flex;flex-wrap:wrap;gap:6px 14px;color:var(--muted);font-size:.95rem}",
    ".wxrow{display:flex;flex-wrap:wrap;gap:6px 14px;color:var(--muted);font-size:.95rem}\n"
    ".snowtop b{font-size:2.1rem;white-space:nowrap}\n"
    ".avrow{display:flex;align-items:center;gap:8px;font-weight:700;font-size:1.02rem}\n"
    ".avdot{width:13px;height:13px;border-radius:50%;background:#9ca3af;flex:none;box-shadow:0 0 0 1px rgba(0,0,0,.18) inset}\n"
    ".avdot.av1{background:#7bc043}.avdot.av2{background:#f7d038}.avdot.av3{background:#f58220}.avdot.av4{background:#e0262d}.avdot.av5{background:#7a0c10}")
rep('      <div class="wxrow" id="wxRow"></div>\n    </div>\n',
    '      <div class="wxrow" id="wxRow"></div>\n    </div>\n'
    '    <div class="tcard" id="snowCard" hidden>\n'
    '      <div class="lhead"><span class="eyebrow">Snow · official report</span><small id="snowUpdated"></small></div>\n'
    '      <div class="wxtop snowtop"><b id="snowDepth">--</b><div><span id="snowQual"></span><small id="snowWhere"></small></div></div>\n'
    '      <div class="avrow" id="avRow"><i class="avdot" id="avDot"></i><span id="avTxt"></span></div>\n'
    '      <p class="note" id="avNote" style="margin:0" hidden></p>\n'
    '    </div>\n')

rep("const tUnit = c => units==='imp' ?",
    "/* ---------- the official snow report: depth, quality, avalanche risk (read from the resorts' live page by a scheduled job) ---------- */\n"
    "const COND_URL = CONFIG.liftFeed ? (CONFIG.condFeed || 'https://raw.githubusercontent.com/alonmaltzov/ski-nav/live/conditions.json') : null;\n"
    "const COND_ZONE = {avoriaz:'Sommet du domaine', avo_north:'Sommet du domaine', avo_south:'Sommet du domaine', morzine:'Sommet du domaine', all:'Sommet du domaine',\n"
    "  crosets:'Planachaux', champoussin:'Planachaux', swiss_south:'Planachaux', swiss_north:'Planachaux', chatel:'Chatel - sommet', torgon:'Chatel - sommet'};\n"
    "const COND_NAME = {'Sommet du domaine':'Avoriaz summit', 'Planachaux':'Les Crosets, Planachaux', 'Chatel - sommet':'Châtel summit'};\n"
    "const AV_WORD = ['', 'Low', 'Moderate', 'Considerable', 'High', 'Very high'];   /* the European avalanche danger scale */\n"
    "let cond = store.cond || null;\n"
    "async function fetchCond(force){\n"
    "  if(!COND_URL) return;\n"
    "  if(!force && cond && Date.now()-cond.got < 30*60e3) return;\n"
    "  try{ const d=await (await fetch(COND_URL+'?t='+Math.floor(Date.now()/3e5), {cache:'no-store'})).json();\n"
    "    if(d && d.t && Array.isArray(d.zones) && d.zones.length){ cond={got:Date.now(), t:d.t, zones:d.zones}; store.cond=cond; persist(); } }\n"
    "  catch(e){ console.warn('snow report unavailable', e && e.message); }\n"
    "  renderCond();\n"
    "}\n"
    "/* the zone for the area of today's plan; Avoriaz summit when the resorts publish none closer */\n"
    "function condZone(){ if(!cond || !cond.zones) return null; const want=COND_ZONE[DAY && DAY.sector] || 'Sommet du domaine';\n"
    "  return cond.zones.find(z=>z.zone===want) || cond.zones.find(z=>z.zone==='Sommet du domaine') || null; }\n"
    "function renderCond(){\n"
    "  const card=$('snowCard'); if(!card) return; const z=condZone();\n"
    "  if(!COND_URL || !z || z.snow_cm==null){ card.hidden=true; return; }\n"
    "  card.hidden=false;\n"
    "  $('snowDepth').textContent = units==='imp' ? Math.round(z.snow_cm/2.54)+'\u00a0in' : z.snow_cm+'\u00a0cm';\n"
    "  $('snowQual').textContent = z.snow_quality ? z.snow_quality+' snow' : 'Snow depth';\n"
    "  $('snowWhere').textContent = (COND_NAME[z.zone]||z.zone)+(z.alt_m ? ' · '+(units==='imp' ? Math.round(z.alt_m*3.281).toLocaleString('en-US')+'\u00a0ft' : z.alt_m.toLocaleString('en-US')+'\u00a0m') : '');\n"
    "  const a = z.avalanche>=1 && z.avalanche<=5 ? z.avalanche : 0;\n"
    "  $('avRow').hidden = !a; if(a){ $('avDot').className='avdot av'+a; $('avTxt').textContent='Avalanche risk '+a+'/5 · '+AV_WORD[a]; }\n"
    "  $('avNote').hidden = a < 3; if(a >= 3) $('avNote').textContent='Stay on open, marked runs today.';\n"
    "  const when=new Date(cond.t), sameDay = when.toDateString()===new Date().toDateString();\n"
    "  $('snowUpdated').textContent = 'read '+(sameDay ? '' : 'yesterday ')+when.getHours()+':'+String(when.getMinutes()).padStart(2,'0')+(Date.now()-cond.t > 3*3600e3 ? ' · out of date' : '');\n"
    "}\n"
    "const tUnit = c => units==='imp' ?")

# keep it in step with the weather: same moments, same Refresh button
rep("  const ul=$('wearList'); ul.textContent=''; wearFor(wx).forEach(t=>{ const li=document.createElement('li'); li.textContent=t; ul.appendChild(li); });\n}",
    "  const ul=$('wearList'); ul.textContent=''; wearFor(wx).forEach(t=>{ const li=document.createElement('li'); li.textContent=t; ul.appendChild(li); });\n  renderCond();\n}")
rep("function openToday(){ renderWx(); renderLifts(); $('todaySheet').hidden=false; fetchWx(false); fetchLifts(false); }",
    "function openToday(){ renderWx(); renderLifts(); renderCond(); $('todaySheet').hidden=false; fetchWx(false); fetchLifts(false); fetchCond(false); }")
rep("$('todayRefresh').onclick=()=>{ fetchWx(true); fetchLifts(true); };", "$('todayRefresh').onclick=()=>{ fetchWx(true); fetchLifts(true); fetchCond(true); };")
rep("if(document.visibilityState==='visible'){ fetchWx(false); fetchLifts(false); } });", "if(document.visibilityState==='visible'){ fetchWx(false); fetchLifts(false); fetchCond(false); } });")
rep("if(h>=8 && h<18) fetchLifts(false); fetchWx(false); }, 5*60e3);", "if(h>=8 && h<18) fetchLifts(false); fetchWx(false); fetchCond(false); }, 5*60e3);")
rep("renderWx(); renderLifts(); fetchWx(false); fetchLifts(false);", "renderWx(); renderLifts(); renderCond(); fetchWx(false); fetchLifts(false); fetchCond(false);")
open(p, 'w', encoding='utf-8').write(s)
print('patched', p)
