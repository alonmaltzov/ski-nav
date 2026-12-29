"""The official snow report reader (tools/conditions.py) against a saved copy of the live page (Dec 28):
every zone found with its numbers, and a broken page is refused instead of published. Usage: python3 qa/conditions_test.py"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import conditions as C
OUT = os.path.join(os.environ.get('QA_OUT', os.path.join(ROOT, 'qa-out')), 'conditions'); os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, 'log.txt'), 'w'); fails = []
def result(check, ok, detail=''):
    log.write('[web] QA RESULT ' + json.dumps({'check': check, 'ok': bool(ok), 'detail': str(detail)}) + '\n'); log.flush()
    print(('PASS ' if ok else 'FAIL ') + check + (' - ' + str(detail) if detail != '' else ''))
    if not ok: fails.append(check)
page = open(os.path.join(ROOT, 'qa', 'fixtures', 'pds-live.html'), encoding='utf-8').read()
z = {x['zone']: x for x in C.parse(page)}
result('all five zones are read', sorted(z) == ['Champéry', 'Chatel - sommet', 'Chatel - station', 'Planachaux', 'Sommet du domaine'], sorted(z))
a = z.get('Sommet du domaine', {})
result('Avoriaz summit: depth, quality, risk, altitude', (a.get('snow_cm'), a.get('snow_quality'), a.get('avalanche'), a.get('alt_m')) == (167, 'Hard', 2, 2200), a)
result('Avoriaz summit: morning and afternoon weather', (a.get('temp_am'), a.get('temp_pm'), a.get('sky_am'), a.get('sky_pm')) == (-1, -1, 'cloud', 'sun'), a)
p = z.get('Planachaux', {})
result('Swiss side (Planachaux)', (p.get('snow_cm'), p.get('snow_quality'), p.get('avalanche'), p.get('alt_m')) == (122, 'Fresh', 2, 2050), p)
c = z.get('Chatel - sommet', {})
result('Châtel summit', (c.get('snow_cm'), c.get('snow_quality'), c.get('avalanche')) == (130, 'Wet', 2), c)
result('this read would be published', C.problems(list(z.values())) == [], C.problems(list(z.values())))
result('an empty page is refused', C.problems(C.parse('<html></html>')) != [], C.problems(C.parse('<html></html>')))
broken = page.replace('data-snowflake-live="zone-snow-accumulation">167 cm', 'data-snowflake-live="zone-snow-accumulation">')
result('a page with a missing depth is refused', any('snow depth' in x for x in C.problems(C.parse(broken))), C.problems(C.parse(broken)))
# official lift hours: the resort page's timetable rows, matched to the live feed's lift ids by name
rows = C.page_hours('<ul><li class="item" data-color=""><span class="title">Td6 prolays</span><div class="horaires"><span>09:30</span> - <span>17:00</span></div><span class="status prepare">Coming soon</span></li>'
                    '<li class="item"><span class="title">Tk arare1</span><div class="horaires"><span>09:00</span> - <span>16:00</span></div></li>'
                    '<li class="item" data-color="blue"><span class="title">Blanchots</span><div class="horaires"></div><span class="status prepare">Coming soon</span></li></ul>')
result('lift timetables are read, runs without hours are skipped', rows == [('Td6 prolays', '09:30', '17:00'), ('Tk arare1', '09:00', '16:00')], rows)
feed = json.load(open(os.path.join(ROOT, 'qa', 'fixtures', 'intermaps-preopen.json')))['lifts']
h = C.match_hours(rows, feed)
ids = {x['popup']['title']: x['popup']['oid'] for x in feed}
result('hours land on the right lifts in the live feed', h.get(ids['TD6 PROLAYS']) == ['09:30', '17:00'] and h.get(ids['TK ARARE 1']) == ['09:00', '16:00'] and len(h) == 2, h)
log.write('[web] QA DONE\n'); log.close()
print('\n%d failed' % len(fails)); sys.exit(1 if fails else 0)
