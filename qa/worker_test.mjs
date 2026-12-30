// The snow report Worker's reader (worker/conditions.mjs) against the same saved pages as qa/conditions_test.py:
// same zones and numbers, broken pages refused, lift hours matched to the right lifts. Usage: node qa/worker_test.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as C from '../worker/conditions.mjs';
import { zonesPart, itemsPart, part } from '../worker/trim.mjs';
const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const OUT = path.join(process.env.QA_OUT || path.join(ROOT, 'qa-out'), 'worker'); fs.mkdirSync(OUT, { recursive: true });
const lines = [], fails = [];
const result = (check, ok, detail = '') => { lines.push('[web] QA RESULT ' + JSON.stringify({ check, ok: !!ok, detail: typeof detail === 'string' ? detail : JSON.stringify(detail) }));
  console.log((ok ? 'PASS ' : 'FAIL ') + check + (detail !== '' ? ' - ' + (typeof detail === 'string' ? detail : JSON.stringify(detail)) : '')); if (!ok) fails.push(check); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const page = fs.readFileSync(path.join(ROOT, 'qa/fixtures/pds-live.html'), 'utf8');
const zones = C.parse(page), z = Object.fromEntries(zones.map(x => [x.zone, x]));
result('all five zones are read', same(Object.keys(z).sort(), ['Champéry', 'Chatel - sommet', 'Chatel - station', 'Planachaux', 'Sommet du domaine']), Object.keys(z).sort());
const a = z['Sommet du domaine'] || {};
result('Avoriaz summit: depth, quality, risk, altitude', same([a.snow_cm, a.snow_quality, a.avalanche, a.alt_m], [167, 'Hard', 2, 2200]), a);
result('Avoriaz summit: morning and afternoon weather', same([a.temp_am, a.temp_pm, a.sky_am, a.sky_pm], [-1, -1, 'cloud', 'sun']), a);
const p = z['Planachaux'] || {};
result('Swiss side (Planachaux)', same([p.snow_cm, p.snow_quality, p.avalanche, p.alt_m], [122, 'Fresh', 2, 2050]), p);
const c = z['Chatel - sommet'] || {};
result('Châtel summit', same([c.snow_cm, c.snow_quality, c.avalanche], [130, 'Wet', 2]), c);
result('this read would be published', C.problems(zones).length === 0, C.problems(zones));
result('an empty page is refused', C.problems(C.parse('<html></html>')).length > 0, C.problems(C.parse('<html></html>')));
const broken = page.replace('data-snowflake-live="zone-snow-accumulation">167 cm', 'data-snowflake-live="zone-snow-accumulation">');
result('a page with a missing depth is refused', C.problems(C.parse(broken)).some(x => x.includes('snow depth')), C.problems(C.parse(broken)));

// the Worker parses only the part of the page that holds the zones: same result, a fraction of the text
const big = '<html><head>' + 'x'.repeat(200000) + '</head><body>' + page + 'y'.repeat(80000) + '</body></html>';
result('the cut-down live page reads the same zones', same(C.parse(zonesPart(big)), zones) && zonesPart(big).length < big.length / 5, `${zonesPart(big).length} of ${big.length} characters`);
result('a page without the landmarks is used whole', part('abc', 'q', 'q', 0, 10) === 'abc' && zonesPart('<html></html>') === '<html></html>');
const rows = C.pageHours('<ul><li class="item" data-color=""><span class="title">Td6 prolays</span><div class="horaires"><span>09:30</span> - <span>17:00</span></div><span class="status prepare">Coming soon</span></li>'
  + '<li class="item"><span class="title">Tk arare1</span><div class="horaires"><span>09:00</span> - <span>16:00</span></div></li>'
  + '<li class="item" data-color="blue"><span class="title">Blanchots</span><div class="horaires"></div><span class="status prepare">Coming soon</span></li></ul>');
const list = '<ul><li class="item"><span class="title">Tk arare1</span><div class="horaires"><span>09:00</span> - <span>16:00</span></div></li><li class="item"><span class="title">Td6 prolays</span><div class="horaires"><span>09:30</span> - <span>17:00</span></div></li></ul>';
const bigList = 'x'.repeat(150000) + list + 'y'.repeat(150000);
result('the cut-down resort page reads the same timetables', same(C.pageHours(itemsPart(bigList)), C.pageHours(bigList)) && C.pageHours(itemsPart(bigList)).length === 2 && itemsPart(bigList).length < 30000, itemsPart(bigList).length);
result('lift timetables are read, runs without hours are skipped', same(rows, [['Td6 prolays', '09:30', '17:00'], ['Tk arare1', '09:00', '16:00']]), rows);
for (const f of ['intermaps-preopen.json', 'intermaps.json']) {
  const text = fs.readFileSync(path.join(ROOT, 'qa/fixtures', f), 'utf8');
  const want = (JSON.parse(text).lifts || []).map(x => [String(x.popup.oid), x.popup.title]), got = C.feedLifts(text);
  result(`lifts read from the raw feed text match the parsed feed (${f})`, want.length > 0 && same(got, want), `${got.length} of ${want.length}`);
  const cut = text.indexOf('"slopes":[');   // the Worker stops downloading the feed here
  result(`the same lifts are read from the start of the feed alone (${f})`, cut > 0 && same(C.feedLifts(text.slice(0, cut + 10)), want), `first ${cut + 10} of ${text.length} characters`);
}
const feed = C.feedLifts(fs.readFileSync(path.join(ROOT, 'qa/fixtures/intermaps-preopen.json'), 'utf8'));
const ids = Object.fromEntries(feed.map(([oid, title]) => [title, oid])), h = C.matchHours(rows, feed);
result('hours land on the right lifts in the live feed', same(h[ids['TD6 PROLAYS']], ['09:30', '17:00']) && same(h[ids['TK ARARE 1']], ['09:00', '16:00']) && Object.keys(h).length === 2, h);
result('the day and hour are read on Avoriaz time', C.parisDay(Date.UTC(2027, 0, 17, 23, 30)) === '2027-01-18' && C.parisHour(Date.UTC(2027, 0, 17, 23, 30)) === 0 && C.parisHour(Date.UTC(2027, 0, 18, 4, 7)) === 5,
  [C.parisDay(Date.UTC(2027, 0, 17, 23, 30)), C.parisHour(Date.UTC(2027, 0, 17, 23, 30)), C.parisHour(Date.UTC(2027, 0, 18, 4, 7))]);
lines.push('[web] QA DONE'); fs.writeFileSync(path.join(OUT, 'log.txt'), lines.join('\n') + '\n');
console.log(`\n${fails.length} failed`); process.exit(fails.length ? 1 : 0);
