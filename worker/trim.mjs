// The free plan allows 10 ms of CPU per run, and the first night's runs used up to 8.7 ms on a 360 KB page.
// What is read sits in a small part of each page, so the readers are given only that part. The cut is found
// with plain text search; if the landmarks are missing the whole page is used, so nothing is ever lost.
export function part(text, first, last, before, after) {
  const a = text.indexOf(first), b = text.lastIndexOf(last);
  return a < 0 || b < a ? text : text.slice(Math.max(0, a - before), b + after);
}
/** The zone tabs and zone blocks of the live page (about 35 KB of 360). */
export const zonesPart = page => part(page, 'data-zone="', 'data-snowflake-live-weather="', 200, 6200);
/** The lift and run list of a resort page. */
export const itemsPart = page => part(page, '<li class="item"', '<li class="item"', 0, 20000);
