// Ski-Paz snow report Worker. Every 30 minutes it reads the official Portes du Soleil live page and keeps the
// latest good report in KV; the app reads it at /conditions.json. It replaces nothing in the app's data: lifts,
// runs and weather still come straight from their own feeds.
//  - If the page can't be read or doesn't look right, nothing is stored and the last good report stays
//    (the app labels it out of date after a few hours).
//  - Lift opening hours change rarely: they are read once a day from 5:00 Avoriaz time, then matched to the live
//    lift feed.
//  - The free plan allows 10 ms of CPU per run, so every run does one small job: the snow report at :07 and :37,
//    one lift-hours step at :17, :27, :47 and :57 until the day's hours are in. Pages are cut down to the part
//    that is read (trim.mjs) before any parsing.
import { URL_LIVE, HOURS_PAGES, HOURS_URL, LIFT_FEED, parse, problems, pageHours, feedLifts, matchHours, parisDay, parisHour } from './conditions.mjs';
import { zonesPart, itemsPart } from './trim.mjs';

const UA = 'Mozilla/5.0 (compatible; Ski-Paz private trip app; +https://github.com/alonmaltzov/ski-nav)';
const log = (msg, extra) => console.log(JSON.stringify({ msg, ...extra }));

async function open(url) {
  const r = await fetch(url, { headers: { 'User-Agent': UA }, signal: AbortSignal.timeout(25000) });
  if (!r.ok) throw new Error(`${url} answered ${r.status}`);
  return r;
}
const get = async url => (await open(url)).text();
/** The start of a large response, up to and including `marker` (the whole body if the marker never comes). */
async function getUntil(url, marker) {
  const reader = (await open(url)).body.getReader(), dec = new TextDecoder();
  let text = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    const from = Math.max(0, text.length - marker.length);
    text += dec.decode(value, { stream: true });
    if (text.indexOf(marker, from) >= 0) { await reader.cancel(); break; }
  }
  return text;
}

/** The snow report: zones from the live page, with the lift hours already known. */
async function readReport(env) {
  const now = Date.now();
  const zones = parse(zonesPart(await get(URL_LIVE))), bad = problems(zones);
  if (bad.length) { log('not publishing', { problems: bad }); return false; }
  const prev = (await env.SNOW.get('report', 'json')) || {};
  await env.SNOW.put('report', JSON.stringify({ t: now, source: URL_LIVE, zones, hours: prev.hours || {}, hours_day: prev.hours_day || '' }));
  log('published', { zones: zones.length, hours: Object.keys(prev.hours || {}).length, hours_day: prev.hours_day || '' });
  return true;
}

/** One step of the daily lift-hours read: one resort page, then the lift feed's lift list, then the match. */
async function hoursStep(env) {
  const now = Date.now(), today = parisDay(now);
  const prev = await env.SNOW.get('report', 'json');
  if (!prev || prev.hours_day === today || parisHour(now) < 5) return;
  let work = await env.SNOW.get('hours_work', 'json');
  if (!work || work.day !== today) work = { day: today, i: 0, rows: [], tries: 0 };
  if (work.tries >= 8) return;                                        // gave up for today, yesterday's hours stay
  let done = null;
  try {
    if (work.i < HOURS_PAGES.length) { work.rows.push(...pageHours(itemsPart(await get(HOURS_URL(HOURS_PAGES[work.i]))))); work.i++; }
    else if (!work.lifts) work.lifts = feedLifts(await getUntil(LIFT_FEED, '"slopes":['));
    else {
      const hours = matchHours(work.rows, work.lifts), n = Object.keys(hours).length;
      if (n < 40) throw new Error(`only ${n} lifts with hours`);
      done = hours;
    }
  } catch (e) { work.tries++; log('lift hours step failed', { step: work.i, tries: work.tries, error: String(e && e.message || e) }); }
  await env.SNOW.put('hours_work', JSON.stringify(work), { expirationTtl: 2 * 86400 });
  if (done) {
    const cur = (await env.SNOW.get('report', 'json')) || prev;        // keep whatever snow report is newest
    await env.SNOW.put('report', JSON.stringify({ ...cur, hours: done, hours_day: today }));
    log('lift hours read', { lifts: Object.keys(done).length, day: today });
  } else log('lift hours step', { pages_read: work.i, rows: work.rows.length, feed_lifts: (work.lifts || []).length });
}

let bootTried = 0;   // per-isolate throttle for the empty-store read below, not request state
const HEAD = { 'content-type': 'application/json; charset=utf-8', 'access-control-allow-origin': '*', 'cache-control': 'public, max-age=120' };

export default {
  async scheduled(controller, env, ctx) {
    const minute = new Date(controller.scheduledTime).getUTCMinutes();
    try { if (minute % 30 === 7) await readReport(env); else await hoursStep(env); }
    catch (e) { log('read failed', { minute, error: String(e && e.message || e) }); }
  },
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: { ...HEAD, 'access-control-allow-methods': 'GET, HEAD' } });
    if (request.method !== 'GET' && request.method !== 'HEAD') return new Response('{"error":"read only"}', { status: 405, headers: HEAD });
    if (path !== '/' && path !== '/conditions.json') return new Response('{"error":"not found"}', { status: 404, headers: HEAD });
    let body = await env.SNOW.get('report');
    if (!body && Date.now() - bootTried > 60000) {                    // empty store (first start): read once now instead of waiting for the schedule
      bootTried = Date.now();
      try { if (await readReport(env)) body = await env.SNOW.get('report'); } catch (e) { log('first read failed', { error: String(e && e.message || e) }); }
    }
    if (!body) return new Response('{"error":"no report yet"}', { status: 503, headers: { ...HEAD, 'cache-control': 'no-store' } });
    return new Response(request.method === 'HEAD' ? null : body, { headers: HEAD });
  },
};
