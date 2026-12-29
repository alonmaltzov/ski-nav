// Ski-Paz snow report Worker. Every 30 minutes it reads the official Portes du Soleil live page and keeps the
// latest good report in KV; the app reads it at /conditions.json. It replaces nothing in the app's data: lifts,
// runs and weather still come straight from their own feeds.
//  - If the page can't be read or doesn't look right, nothing is stored and the last good report stays
//    (the app labels it out of date after a few hours).
//  - Lift opening hours change rarely: they are read once a day from 5:00 Avoriaz time, one resort page per run
//    (the free plan allows 10 ms of CPU per run), then matched to the live lift feed.
import { URL_LIVE, HOURS_PAGES, HOURS_URL, LIFT_FEED, parse, problems, pageHours, feedLifts, matchHours, parisDay, parisHour } from './conditions.mjs';

const UA = 'Mozilla/5.0 (compatible; Ski-Paz private trip app; +https://github.com/alonmaltzov/ski-nav)';
const log = (msg, extra) => console.log(JSON.stringify({ msg, ...extra }));

async function get(url) {
  const r = await fetch(url, { headers: { 'User-Agent': UA }, signal: AbortSignal.timeout(25000) });
  if (!r.ok) throw new Error(`${url} answered ${r.status}`);
  return r.text();
}

/** One step of the daily lift-hours read. Returns [hours, hours_day] to publish now. */
async function hoursStep(env, prev, now) {
  const today = parisDay(now), keep = [prev.hours || {}, prev.hours_day || ''];
  if (prev.hours_day === today || parisHour(now) < 5) return keep;
  let work = await env.SNOW.get('hours_work', 'json');
  if (!work || work.day !== today) work = { day: today, i: 0, rows: [], tries: 0 };
  if (work.tries >= 8) return keep;                                   // gave up for today, yesterday's hours stay
  let done = null;
  try {
    if (work.i < HOURS_PAGES.length) { work.rows.push(...pageHours(await get(HOURS_URL(HOURS_PAGES[work.i])))); work.i++; }
    else {
      const hours = matchHours(work.rows, feedLifts(await get(LIFT_FEED))), n = Object.keys(hours).length;
      if (n < 40) throw new Error(`only ${n} lifts with hours`);
      done = hours; log('lift hours read', { lifts: n });
    }
  } catch (e) { work.tries++; log('lift hours step failed', { step: work.i, tries: work.tries, error: String(e && e.message || e) }); }
  await env.SNOW.put('hours_work', JSON.stringify(work), { expirationTtl: 2 * 86400 });
  return done ? [done, today] : keep;
}

async function refresh(env) {
  const now = Date.now();
  const zones = parse(await get(URL_LIVE)), bad = problems(zones);
  if (bad.length) { log('not publishing', { problems: bad }); return { ok: false, problems: bad }; }
  const prev = (await env.SNOW.get('report', 'json')) || {};
  const [hours, hours_day] = await hoursStep(env, prev, now);
  await env.SNOW.put('report', JSON.stringify({ t: now, source: URL_LIVE, zones, hours, hours_day }));
  log('published', { zones: zones.length, hours: Object.keys(hours).length, hours_day });
  return { ok: true };
}

let bootTried = 0;   // per-isolate throttle for the empty-store read below, not request state
const HEAD = { 'content-type': 'application/json; charset=utf-8', 'access-control-allow-origin': '*', 'cache-control': 'public, max-age=120' };

export default {
  async scheduled(controller, env, ctx) {
    try { await refresh(env); } catch (e) { log('read failed', { error: String(e && e.message || e) }); }
  },
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: { ...HEAD, 'access-control-allow-methods': 'GET, HEAD' } });
    if (request.method !== 'GET' && request.method !== 'HEAD') return new Response('{"error":"read only"}', { status: 405, headers: HEAD });
    if (path !== '/' && path !== '/conditions.json') return new Response('{"error":"not found"}', { status: 404, headers: HEAD });
    let body = await env.SNOW.get('report');
    if (!body && Date.now() - bootTried > 60000) {                    // empty store (first start): read once now instead of waiting for the schedule
      bootTried = Date.now();
      try { if ((await refresh(env)).ok) body = await env.SNOW.get('report'); } catch (e) { log('first read failed', { error: String(e && e.message || e) }); }
    }
    if (!body) return new Response('{"error":"no report yet"}', { status: 503, headers: { ...HEAD, 'cache-control': 'no-store' } });
    return new Response(request.method === 'HEAD' ? null : body, { headers: HEAD });
  },
};
