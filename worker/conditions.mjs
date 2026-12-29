// Official snow report reader, shared by the Cloudflare Worker (worker/index.mjs) and its test (qa/worker_test.mjs).
// Same reading rules and same output as tools/conditions.py: the Portes du Soleil live page gives, per zone, the
// weather morning/afternoon, snow depth, snow quality and avalanche risk; the resort pages give each lift's
// official opening and closing time. Missing values stay null / '' (never guessed).

export const URL_LIVE = 'https://en.portesdusoleil.com/live/';
export const HOURS_PAGES = ['avoriaz-1800-ski-lifts', 'chatel-ski-lifts', 'morzine-ski-lifts', 'ski-lifts-la-chapelle-dabondance'];
export const HOURS_URL = p => `https://en.portesdusoleil.com/in-winter/openings-slopes-and-lifts/${p}/`;
export const LIFT_FEED = 'https://winter.intermaps.com/portes_du_soleil/data?lang=en';

const NAMED = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: '\u00a0', eacute: 'é', egrave: 'è', ecirc: 'ê', euml: 'ë', agrave: 'à', acirc: 'â',
  ccedil: 'ç', ocirc: 'ô', ouml: 'ö', ucirc: 'û', ugrave: 'ù', uuml: 'ü', icirc: 'î', iuml: 'ï', Eacute: 'É', Egrave: 'È', deg: '°', rsquo: '\u2019', lsquo: '\u2018', ndash: '\u2013', mdash: '\u2014' };
export function unescape(s) {
  return String(s == null ? '' : s).replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, k) => {
    if (k[0] === '#') { const n = /^#x/i.test(k) ? parseInt(k.slice(2), 16) : parseInt(k.slice(1), 10); return n > 0 && n < 0x110000 ? String.fromCodePoint(n) : m; }
    return Object.prototype.hasOwnProperty.call(NAMED, k) ? NAMED[k] : m;
  });
}
export const clean = t => unescape(String(t || '').replace(/<[^>]+>/g, ' ')).replace(/\s+/g, ' ').trim();
export const num = t => { const m = /-?\d+/.exec(t || ''); return m ? parseInt(m[0], 10) : null; };
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** One entry per zone on the live page. */
export function parse(page) {
  const alt = {};
  for (const m of page.matchAll(/data-zone="[^"]*"><span>([^<]+?)\s*<span class="altitude">\s*-\s*(\d+)\s*m/g)) alt[clean(m[1])] = parseInt(m[2], 10);
  const marks = [...page.matchAll(/data-snowflake-live-weather="([^"]+)"/g)].map(m => [m.index, unescape(m[1])]);
  return marks.map(([p, name], i) => {
    const b = page.slice(p, Math.min(i + 1 < marks.length ? marks[i + 1][0] : p + 6000, p + 6000));
    const val = key => { const m = new RegExp(`data-snowflake-live="${esc(key)}"[^>]*>([\\s\\S]*?)</span>`).exec(b); return m ? clean(m[1]) : ''; };
    const sky = key => { const m = new RegExp(`class="([^"]*)"\\s+data-snowflake-live="${esc(key)}"`).exec(b); const c = m && /climacon-([a-z-]+)/.exec(m[1]); return c ? c[1] : ''; };
    return { zone: name, alt_m: alt[name] ?? null, temp_am: num(val('zone-temp-am')), temp_pm: num(val('zone-temp-pm')), sky_am: sky('zone-sky-am'), sky_pm: sky('zone-sky-pm'),
      snow_cm: num(val('zone-snow-accumulation')), snow_quality: val('zone-snow-quality'), avalanche: num(val('zone-snow-avalanche-num')) };
  });
}

/** Why this read should not be published (empty list = fine). */
export function problems(zones) {
  const out = [];
  if (zones.length < 3) out.push(`only ${zones.length} zones found`);
  if (!zones.some(z => z.zone === 'Sommet du domaine')) out.push('Avoriaz summit zone missing');
  for (const z of zones) {
    if (z.snow_cm == null || !(z.snow_cm >= 0 && z.snow_cm <= 900)) out.push(`${z.zone}: snow depth ${z.snow_cm}`);
    if (z.avalanche != null && !(z.avalanche >= 1 && z.avalanche <= 5)) out.push(`${z.zone}: avalanche risk ${z.avalanche}`);
  }
  if (zones.length && zones.every(z => z.avalanche == null)) out.push('no avalanche risk on the page');
  return out;
}

// ---- official opening hours per lift (the resort pages list them; the Swiss side and Les Gets do not) ----
const TYPE = /^(tk|tks|td\s?\d*|tsd\s?\d*|ts\s?\d*|tlc|tph|tc|tcd\s?\d*|tsf\s?\d*|tb|tsc|fun|tpv|ta|tapis)\b\s*/;
export function norm(x) {
  const s = unescape(x).toLowerCase().normalize('NFD').replace(/\p{Mn}/gu, '');
  return s.replace(/([a-z])(\d)/g, '$1 $2').replace(/[^a-z0-9]+/g, ' ').trim();
}
export const bare = x => norm(x).replace(TYPE, '').trim();

/** [[lift name, 'HH:MM' opens, 'HH:MM' closes]] for every item on a resort page that shows a timetable. */
export function pageHours(page) {
  const out = [];
  for (const it of page.matchAll(/<li class="item"[^>]*>([\s\S]*?)<\/li>/g)) {
    const t = /<span class="title">([\s\S]*?)<\/span>/.exec(it[1]), h = /<div class="horaires">([\s\S]*?)<\/div>/.exec(it[1]);
    const times = (h ? h[1] : '').match(/\b\d{1,2}:\d{2}\b/g) || [];
    if (t && times.length >= 2 && times[0] < times[1]) out.push([clean(t[1]), times[0].padStart(5, '0'), times[1].padStart(5, '0')]);
  }
  return out;
}

/** The live feed's lifts as [[oid, title]]. The feed is 400 KB, mostly map data for runs, so only its "lifts" list
 *  is parsed: found by walking the text to the list's closing bracket. Anything unexpected falls back to a full parse. */
export function feedLifts(text) {
  const pick = list => (list || []).map(x => [String((x.popup || {}).oid), (x.popup || {}).title || '']);
  const start = text.indexOf('"lifts":[');
  if (start >= 0) {
    const from = start + 8; let depth = 0, str = false;
    for (let i = from; i < text.length; i++) {
      const ch = text.charCodeAt(i);
      if (str) { if (ch === 92) i++; else if (ch === 34) str = false; continue; }
      if (ch === 34) str = true;
      else if (ch === 91 || ch === 123) depth++;
      else if (ch === 93 || ch === 125) { if (--depth === 0) { try { return pick(JSON.parse(text.slice(from, i + 1))); } catch (e) { break; } } }
    }
  }
  return pick(JSON.parse(text).lifts);
}

/** Official names -> the live feed's lift ids (same names, different capitals). Only exact or unambiguous matches. */
export function matchHours(rows, lifts) {
  const full = new Map(), short = new Map();
  const add = (m, k, v) => { if (!m.has(k)) m.set(k, []); m.get(k).push(v); };
  const strip = n => n.replace(TYPE, '').trim();                      // bare() of an already normalized name
  for (const [oid, title] of lifts) { const n = norm(title); add(full, n, String(oid)); add(short, strip(n), String(oid)); }
  const hours = {};
  for (const [name, a, b] of rows) {
    const n = norm(name), f = full.get(n), s = short.get(strip(n));
    for (const k of (f && f.length ? f : (s && s.length === 1 ? s : []))) hours[k] = [a, b];
  }
  return hours;
}

export const parisDay = ms => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Paris', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(ms));
export const parisHour = ms => parseInt(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', hour: '2-digit', hourCycle: 'h23' }).format(new Date(ms)), 10);
