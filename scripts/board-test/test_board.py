"""Off-board check of board.py: a fake mod-ui answers /effect/* calls by replaying them as websocket
messages, so every lane edit runs the real code. Run: python3 scripts/board-test/test_board.py"""
import json, sys, types, re, urllib.parse
sys.modules['websocket'] = types.ModuleType('websocket')
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../userpatches/overlay/rootfs/usr/lib/pso'))
import board as B

PORTS = {
  'mono': (['in'], ['out']), 'st': (['in_l','in_r'], ['out_l','out_r']), 'm2s': (['in'], ['out_l','out_r']),
  B.SPLIT_URI: (['in_l','in_r'], ['a_l','a_r','b_l','b_r','c_l','c_r','d_l','d_r']),
  B.MIXER_URI: (['a_l','a_r','b_l','b_r','c_l','c_r','d_l','d_r'], ['out_l','out_r']),
  B.IN_URI: (['in'], ['out']), B.OUT_URI: (['in_l','in_r'], ['out_l','out_r']),
}
bd = B.Board(print)
bd.plugins = {}; bd.params = {}; bd.patches = {}; bd.conns = set(); bd.version = 0
bd.info_cache = {}
bd.send = lambda text: None
def fake_http(path, data=None, timeout=15):
    if path.startswith('/effect/get?uri='):
        uri = urllib.parse.unquote(path.split('=',1)[1])
        i, o = PORTS[uri]
        return {'uri': uri, 'name': uri.split('#')[-1], 'symbol': uri.split('#')[-1], 'ports': {'audio': {'input': [{'symbol': s} for s in i], 'output': [{'symbol': s} for s in o]}}}
    m = re.match(r'/effect/add(/graph/[^?]+)\?uri=([^&]+)&x=([-\d.]+)&y=([-\d.]+)', path)
    if m:
        bd._on_message(None, 'add %s %s %s %s 0 0 0 x' % (m.group(1), urllib.parse.unquote(m.group(2)), m.group(3), m.group(4))); return True
    if path.startswith('/effect/connect'):
        a, b = path[len('/effect/connect'):].split(','); bd._on_message(None, 'connect %s %s' % (a, b)); return True
    if path.startswith('/effect/disconnect'):
        a, b = path[len('/effect/disconnect'):].split(','); bd._on_message(None, 'disconnect %s %s' % (a, b)); return True
    if path.startswith('/effect/remove'):
        bd._on_message(None, 'remove ' + path[len('/effect/remove'):]); return True
    raise Exception(path)
B.http_json = fake_http
bd._settle = lambda: None
B.time.sleep = lambda s: None
def add(name, uri):
    fake_http('/effect/add/graph/%s?uri=%s&x=0&y=0' % (name, urllib.parse.quote(uri, safe=''))); return '/graph/'+name
def show(t):
    snap = bd.snapshot()
    print('--', t)
    for b in snap['blocks']:
        extra = ' lanes=%s' % [(l['lane'], l['row'], l['empty']) for l in b.get('lanes', [])] if 'lanes' in b else ''
        print('  %-14s col %d row %d next %s%s' % (b['id'].split('/')[-1], b['col'], b['row'], [n.split('/')[-1] for n in b['next']], extra))
    print('  ins', [(i['label'], i['row']) for i in snap['ins'] if i['next']], 'outs', [(o['label'], o['row'], [p.split('/')[-1] for p in o['prev']]) for o in snap['outs'] if o['prev']])
def conns(): return sorted((a.split('/')[-1] if 'capture' not in a else a.split('/')[-1], b.split('/')[-1]) for a,b in bd.conns)


fails = []
def expect(cond, what):
    if not cond:
        fails.append(what); print('  FAIL', what)
def has(a, b): return (a, b) in bd.conns

amp = add('amp', 'mono'); rev = add('rev', 'st')
fake_http('/effect/connect/graph/capture_1,/graph/amp/in'); fake_http('/effect/connect/graph/amp/out,/graph/rev/in_l'); fake_http('/effect/connect/graph/amp/out,/graph/rev/in_r')
fake_http('/effect/connect/graph/rev/out_l,/graph/playback_1'); fake_http('/effect/connect/graph/rev/out_r,/graph/playback_2')
bd.hw_in.update(['/graph/capture_1', '/graph/capture_2']); bd.hw_out.update(['/graph/playback_%d' % i for i in range(1, 5)])
show('start')
bd.set_io('/graph/capture_1', {'gain': 6}); bd.set_io('/graph/playback_2', {'level': -3, 'pan': 20, 'mute': False})
show('In 1 trim and Out 1/2 level')
expect(('/graph/capture_1', '/graph/pso_in_1/in') in bd.raw and ('/graph/pso_in_1/out', '/graph/amp/in') in bd.raw, 'In 1 block sits between the jack and the amp')
expect(('/graph/rev/out_r', '/graph/pso_out_1/in_r') in bd.raw and ('/graph/pso_out_1/out_l', '/graph/playback_1') in bd.raw, 'Out 1/2 block sits before the jacks')
expect(has('/graph/capture_1', '/graph/amp/in') and has('/graph/rev/out_l', '/graph/playback_1'), 'the app still sees In 1 -> amp, reverb -> Out 1')
snap = bd.snapshot()
expect(snap['ins'][0]['gain'] == 6 and [o['level'] for o in snap['outs']][:2] == [-3, -3] and snap['outs'][0]['pan'] == 20, 'snapshot carries trim, level and balance')
expect(all('pso_' not in b['id'] for b in snap['blocks']), 'In/Out blocks stay out of the chain')
# Hum and noise removal on In 1: ignored until the running In block has it (an update: next audio start)
v = bd.set_io('/graph/capture_1', {'hum': 1, 'noise': 2, 'noise_thresh': -200})
expect(v['hum'] == 0 and v['noise'] == 0 and v['clean'] is False, 'old In block: hum and noise settings are not sent')
bd.clean_ok = True
v = bd.set_io('/graph/capture_1', {'hum': 1, 'noise': 2, 'noise_thresh': -200, 'noise_depth': 12})
bd._on_message(None, 'output_set /graph/pso_in_1 hum_found 50.000000')
bd._on_message(None, 'output_set /graph/pso_in_1 noise_floor -71.234')
v = bd.snapshot()['ins'][0]
expect(v['hum'] == 1 and v['noise'] == 2 and v['noise_thresh'] == -96 and v['noise_depth'] == 12 and v['gain'] == 6
       and v['hum_found'] == 50 and v['noise_floor'] == -71.2 and v['clean'], 'hum and noise settings kept in range, what Auto found reported')
# The pickup built into In 1: ignored until the running In block has it, then on, its target kept in range
v = bd.set_io('/graph/capture_1', {'pickup': True, 'pu_target': 8})
expect(v['pickup_ok'] is False and 'pickup' not in v, 'old In block: pickup settings are not sent')
bd.pickup_ok = True
v = bd.set_io('/graph/capture_1', {'pickup': True, 'pu_target': 99, 'pu_position': 2})
bd._on_message(None, 'output_set /graph/pso_in_1 pu_found_hz 2990.4')
bd._on_message(None, 'output_set /graph/pso_in_1 pu_sure 0.91')
v = bd.snapshot()['ins'][0]
expect(v['pickup'] is True and v['pu_target'] == 19 and v['pu_position'] == 2 and v['pu_found_hz'] == 2990 and v['pu_sure'] == 0.91
       and v['hum'] == 1, 'pickup on the input: on, target kept in range, what Auto found reported, hum untouched')
sp = bd.split(rev); show('split around reverb')
mx = bd.mixer_of(sp)
expect(mx is not None, 'split has a mixer')
d = bd.add_after('st', sp, lane=1); show('stereo delay on lane B')
expect(d in bd.lane_targets(sp, 1), 'delay sits on lane B')
d2 = bd.add_after('mono', d); show('mono block after delay on lane B')
bd.add_lane(sp); show('third lane (empty)')
expect(mx in bd.lane_targets(sp, 2), 'empty lane C goes straight to the mixer')
bd.move(sp, -1); show('split moved left: amp joins lane A')
expect('/graph/amp' in bd.lane_targets(sp, 0), 'amp is now the first block of lane A')
bd.to_lane('/graph/amp', sp, 2); show('amp moved to lane C')
expect('/graph/amp' in bd.lane_targets(sp, 2), 'amp on lane C')
bd.unsplit(sp); show('unsplit: lane A stays')
expect(sp not in bd.plugins and mx not in bd.plugins, 'split and mixer gone')
v = bd.new_lane('mono', ['/graph/capture_2'], ['/graph/playback_3', '/graph/playback_4']); show('second instrument lane In 2 -> Out 3/4')
expect(has('/graph/capture_2', v + '/in') and has(v + '/out', '/graph/playback_3'), 'new lane wired In 2 -> Out 3/4')
bd.set_output(v, ['/graph/playback_1', '/graph/playback_2']); show('lane 2 to Out 1/2')
expect(has(v + '/out', '/graph/playback_1') and not has(v + '/out', '/graph/playback_3'), 'lane 2 moved to Out 1/2')

bd.empty_lane(['/graph/capture_2'], ['/graph/playback_3', '/graph/playback_4']); show('empty lane In 2 -> Out 3/4')
snap = bd.snapshot()
expect([i['direct'] for i in snap['ins'] if i['id'] == '/graph/capture_2'] == [['/graph/playback_3', '/graph/playback_4']], 'empty lane shows as direct outputs')
w = bd.new_lane('mono', ['/graph/capture_2'], ['/graph/playback_3', '/graph/playback_4']); show('first effect on the empty lane')
expect(not has('/graph/capture_2', '/graph/playback_3'), 'no dry path left once the lane has an effect')
bd.empty_lane(['/graph/capture_1'], ['/graph/playback_4']); bd.empty_lane(['/graph/capture_1'], ['/graph/playback_4'], remove=True)
expect(not has('/graph/capture_1', '/graph/playback_4'), 'empty lane removed')
bd.set_output(rev, ['/graph/playback_1']); show('reverb lane to Out 1 only')
expect(has(rev + '/out_l', '/graph/playback_1') and has(rev + '/out_r', '/graph/playback_1') and not has(rev + '/out_r', '/graph/playback_2'), 'Out 1 only: both sides summed into Out 1')
bd.set_output(rev, ['/graph/playback_1', '/graph/playback_2']); show('reverb lane back to Out 1/2')
expect(has(rev + '/out_l', '/graph/playback_1') and has(rev + '/out_r', '/graph/playback_2') and not has(rev + '/out_r', '/graph/playback_1'), 'back to Out 1/2: stereo again')
expect(all(rev in o['prev'] for o in bd.snapshot()['outs'] if o['id'] in ('/graph/playback_1', '/graph/playback_2')), 'Out 1 and Out 2 show the reverb lane again')
bd.remove('/graph/rev'); show('remove reverb')
expect(all(b == '/graph/pso_in_1/in' for a, b in bd.raw if a == '/graph/capture_1'), 'after every edit In 1 only feeds its In block')
expect(all(a.startswith('/graph/pso_out_1/') for a, b in bd.raw if b in ('/graph/playback_1', '/graph/playback_2')), 'after every edit Out 1/2 is only fed by its Out block')
expect(not any(b.startswith('/graph/pso_') for _, b in bd.conns) and not any(a.startswith('/graph/pso_') for a, _ in bd.conns), 'the app never sees the In/Out blocks')

# Removing a lane in the middle: the next lanes move up a letter, mixer settings with them.
bd._on_message(None, 'remove :all')
x1 = add('x1', 'st')
for a, b in [('/graph/capture_1', x1 + '/in_l'), ('/graph/capture_1', x1 + '/in_r'), (x1 + '/out_l', '/graph/playback_1'), (x1 + '/out_r', '/graph/playback_2')]:
    fake_http('/effect/connect%s,%s' % (a, b))
sp2 = bd.split(x1); mx2 = bd.mixer_of(sp2)
bd.add_lane(sp2)                                   # lane C, empty for now
cb = bd.add_after('st', sp2, lane=2)               # a block on lane C
bd.set_param(mx2, 'c_level', -6.0)
show('lanes A, B (empty), C with a block')
bd.remove_lane(sp2, 1); show('lane B removed')
expect(cb in bd.lane_targets(sp2, 1) and not bd.lane_targets(sp2, 2), 'lane C became lane B')
expect(bd.params[mx2].get('b_level') == -6.0 and bd.params[mx2].get('c_level') == 0.0, 'its mixer level moved with it')

# Drag and drop over two places: one jump, same chain as two steps.
bd._on_message(None, 'remove :all')
c1 = add('c1', 'mono'); c2 = add('c2', 'st'); c3 = add('c3', 'mono'); c4 = add('c4', 'st')
for a, b in [('/graph/capture_1', c1 + '/in'), (c1 + '/out', c2 + '/in_l'), (c1 + '/out', c2 + '/in_r'), (c2 + '/out_l', c3 + '/in'),
             (c2 + '/out_r', c3 + '/in'), (c3 + '/out', c4 + '/in_l'), (c3 + '/out', c4 + '/in_r'),
             (c4 + '/out_l', '/graph/playback_1'), (c4 + '/out_r', '/graph/playback_2')]:
    fake_http('/effect/connect%s,%s' % (a, b))
calls = []
real = B.http_json
B.http_json = lambda path, *a, **k: (calls.append(path), real(path, *a, **k))[1]
expect(bd.move_by(c1, 2) == 2, 'moved two places'); show('c1 dragged two places right')
B.http_json = real
expect(has('/graph/capture_1', c2 + '/in_l') and has(c3 + '/out', c1 + '/in') and has(c1 + '/out', c4 + '/in_r'), 'c1 now sits between c3 and c4')
expect(len(calls) <= 12, 'one jump, not step by step (%d calls)' % len(calls))
expect(bd.move_by(c1, -3) == 2, 'left until the input'); show('c1 dragged back to the start')
expect(has('/graph/capture_1', c1 + '/in') and has(c1 + '/out', c2 + '/in_r'), 'c1 first again')

# A factory board with the effect on the left and the dry signal on the right (AmpBud), and a stereo
# fuzz fed on its left input only: after a load both sides carry the effect.
def one_sided():
    bd._on_message(None, 'remove :all')
    ng = add('ng', 'mono'); pl = add('plate', 'm2s'); sg = add('sg', 'st'); fz = add('fz', 'st')
    for a, b in [('/graph/capture_1', ng + '/in'), (ng + '/out', pl + '/in'), (ng + '/out', sg + '/in_r'), (pl + '/out_l', sg + '/in_l'),
                 (sg + '/out_l', '/graph/playback_1'), (sg + '/out_r', '/graph/playback_2'),
                 ('/graph/capture_2', fz + '/in_l'), (fz + '/out_l', '/graph/playback_3')]:
        fake_http('/effect/connect%s,%s' % (a, b))
    return ng, pl, sg, fz
ng, pl, sg, fz = one_sided()
show('one-sided factory board')
saved = []
bd.on_stereo_fixed = lambda gen: saved.append(gen)
bd._after_load(bd.load_gen); show('after the stereo fix')
expect(has(pl + '/out_r', sg + '/in_r') and not has(ng + '/out', sg + '/in_r'), 'reverb right output replaces the dry right side')
expect(has('/graph/capture_2', fz + '/in_r') and has(fz + '/out_r', '/graph/playback_4'), 'half-fed stereo effect gets both inputs and both outputs')
expect(saved == [bd.load_gen], 'the fixed board is saved once')
expect(bd.fix_stereo() == 0, 'a second pass changes nothing')

# The next preset starts loading while the fix waits: nothing of the old board is wired into it, nothing saved.
one_sided(); saved.clear(); calls = []
B.http_json = lambda path, *a, **k: (calls.append(path), real(path, *a, **k))[1]
gen = bd.load_gen
B.time.sleep = lambda s: bd._on_message(None, 'loading_start')
bd._after_load(gen)
B.time.sleep = lambda s: None
expect(not calls and not saved, 'a load during the wait cancels the stereo fix (%d calls)' % len(calls))
bd.loading = False

# ... or starts halfway through the fix: it stops at once and does not save.
one_sided(); saved.clear(); calls = []
def hit(path, *a, **k):
    calls.append(path)
    if len(calls) == 1:
        bd._on_message(None, 'loading_start')
    return True
B.http_json = hit
bd._after_load(bd.load_gen)
B.http_json = real
expect(len(calls) == 1 and not saved, 'a load during the fix stops it and nothing is saved (%d calls)' % len(calls))
bd.loading = False

# Add before a block, then replace a block: the new one takes the old one's place channel by channel.
bd.loading = False
bd._on_message(None, 'remove :all')
m1 = add('m1', 'mono'); s1 = add('s1', 'st')
for a, b in [('/graph/capture_1', m1 + '/in'), (m1 + '/out', s1 + '/in_l'), (m1 + '/out', s1 + '/in_r'),
             (s1 + '/out_l', '/graph/playback_1'), (s1 + '/out_r', '/graph/playback_2')]:
    fake_http('/effect/connect%s,%s' % (a, b))
bd._add_instance = lambda uri, near=None, dy=0.0, dx=None, role=None, ignore=None: add((role or 'n_' + uri) + '_%d' % len(bd.plugins), uri)
pre = bd.add_before('st', s1); show('stereo block added before s1')
expect(has(m1 + '/out', pre + '/in_l') and has(m1 + '/out', pre + '/in_r') and has(pre + '/out_l', s1 + '/in_l')
       and has(pre + '/out_r', s1 + '/in_r') and not has(m1 + '/out', s1 + '/in_l'), 'add before: takes what fed s1, feeds s1 both sides')
first = bd.add_before('mono', m1); show('mono block added before the first block')
expect(has('/graph/capture_1', first + '/in') and has(first + '/out', m1 + '/in') and not has('/graph/capture_1', m1 + '/in'),
       'add before the first block: In 1 feeds the new one')
rep = bd.replace(pre, 'm2s'); show('stereo block replaced by mono-in stereo-out')
expect(pre not in bd.plugins and has(m1 + '/out', rep + '/in') and has(rep + '/out_l', s1 + '/in_l') and has(rep + '/out_r', s1 + '/in_r'),
       'replace: same feeds and destinations, both sides kept')
rep2 = bd.replace(s1, 'mono'); show('last stereo block replaced by a mono one')
expect(has(rep2 + '/out', '/graph/playback_1') and has(rep2 + '/out', '/graph/playback_2') and has(rep + '/out_l', rep2 + '/in')
       and has(rep + '/out_r', rep2 + '/in'), 'replace stereo with mono: sums in, plays to both outputs')
# A NAM block added for a TONE3000 full rig carries its role: the app shows "NAM amp+cab" and knows it.
rig = bd.add_before('mono', rep2, role='NAM_amp_cab'); show('NAM amp+cab added before the last block')
blk = next(b for b in bd.snapshot()['blocks'] if b['id'] == rig)
expect(blk['name'] == 'NAM amp+cab' and blk.get('role') == 'amp-cab' and has(rig + '/out', rep2 + '/in'),
       'a block added for a role is named and marked for it')
expect(B.role_of('/graph/NAM_amp_3') == ('amp', 'NAM amp') and B.role_of('/graph/nam') == (None, None)
       and B.role_of('/graph/NAM_amp_cab') == ('amp-cab', 'NAM amp+cab'), 'roles read from instance names')
try:
    B.Board.new_instance(bd, 'mono', 'rm_rf'); expect(False, 'unknown role refused')
except ValueError:
    expect(True, 'unknown role refused')
del bd._add_instance

# The effect list as mod-ui sends it: no ports, an I/O type (1 mono, 2 stereo, 0 anything else, 3 instrument,
# 4 MIDI). Mono in and stereo out is type 0, so it is looked up; a generator (no audio in) and MIDI tools stay out.
PORTS.update({'gen': ([], ['out'])})
listed = [{'uri': 'mono', 'name': 'Amp', 'category': ['Simulator'], 'iotype': 1},
          {'uri': 'st', 'name': 'Chorus', 'category': ['Modulator'], 'iotype': 2},
          {'uri': 'm2s', 'name': 'Plate', 'category': ['Reverb'], 'iotype': 0},
          {'uri': 'gen', 'name': 'Drone', 'category': ['Generator'], 'iotype': 0},
          {'uri': 'synth', 'name': 'Synth', 'category': ['Instrument'], 'iotype': 3},
          {'uri': 'arp', 'name': 'Arp', 'category': ['MIDI'], 'iotype': 4},
          {'uri': B.SPLIT_URI, 'name': 'Split', 'iotype': 2}]
real = B.http_json
B.http_json = lambda path, *a, **k: listed if path == '/effect/list' else real(path, *a, **k)
bd.plugin_list = None; bd.plugin_cache = None
names = sorted(p['name'] for p in bd.list_plugins())
B.http_json = real
expect(names == ['Amp', 'Chorus', 'Plate'], "effect list in mod-ui's own format: mono, stereo, mono-to-stereo (%s)" % names)
# mod-ui busy at boot: a lookup that fails keeps the effect listed and the list isn't kept on disk.
import tempfile
bd.plugin_list = None; bd.info_cache = {}; bd.plugin_cache = os.path.join(tempfile.mkdtemp(), 'plugins.json')
B.http_json = lambda path, *a, **k: listed if path == '/effect/list' else (_ for _ in ()).throw(TimeoutError('busy'))
names = sorted(p['name'] for p in bd.list_plugins())
B.http_json = real
expect('Plate' in names and not os.path.exists(bd.plugin_cache), 'a failed lookup keeps the effect and the list is not saved (%s)' % names)
expect('m2s' not in bd.info_cache, 'a failed lookup is not remembered')
expect(bd.plugin_list is None, 'a list with guesses is built again next time')
B.http_json = lambda path, *a, **k: listed if path == '/effect/list' else (_ for _ in ()).throw(TimeoutError('busy'))
bd.list_plugins(); bd.list_plugins()
B.http_json = real
expect(bd.plugin_list is not None and os.path.exists(bd.plugin_cache), 'after three tries the list is kept')
bd.plugin_list = None; bd._list_tries = 0; os.remove(bd.plugin_cache)
B.http_json = lambda path, *a, **k: listed if path == '/effect/list' else real(path, *a, **k)
names = sorted(p['name'] for p in bd.list_plugins())
B.http_json = real
expect(names == ['Amp', 'Chorus', 'Plate'] and bd.plugin_list is not None, 'mod-ui answering again: the real list, kept (%s)' % names)

# The picks: the best effects of each kind, marked so the app shows them first; the rest stay listed.
picks = json.load(open(B.PICKS_FILE))['picks']
uris = [p['uri'] for p in picks]
expect(len(uris) == len(set(uris)) and all(p.get('why') and p.get('name') for p in picks), 'picks: no doubles, each has a name and a reason')
cats = {p['category'] for p in picks}
expect(cats >= {'nam', 'amp', 'cab', 'drive', 'dynamics', 'eq', 'modulation', 'delay', 'reverb', 'pitch', 'utility'},
       'picks cover every kind of effect (%s)' % sorted(cats))
expect(B.PICKS == set(uris), 'picks.json is read at start')
for need in ('http://github.com/mikeoliphant/neural-amp-modeler-lv2', 'http://aidadsp.cc/plugins/aidadsp-bundle/rt-neural-generic',
             'http://moddevices.com/plugins/mod-devel/cabsim-IR-loader', 'https://github.com/brummer10/CollisionDrive',
             'http://moddevices.com/plugins/caps/Eq10', 'urn:distrho:a-reverb'):
    expect(need in B.PICKS, 'picks keep what TONE3000 and the Orange presets use: ' + need)
saved = B.PICKS
B.PICKS = {'st'}
marks = {p['uri']: p['best'] for p in bd.list_plugins()}
expect(marks == {'mono': False, 'st': True, 'm2s': False}, 'every effect is listed, the picks marked best (%s)' % marks)
B.PICKS = set()
expect(all(p['best'] for p in bd.list_plugins()), 'no picks file: every effect counts as best, nothing is hidden')
B.PICKS = saved
expect(B.load_picks('/nonexistent/picks.json') == set(), 'a missing picks file is no error')

# Audio restart (Restart audio, a buffer change, the interface plugged in or out): mod-ui comes back on the
# last saved preset; the unsaved edits made before are put back, on that preset only.
def load_saved():
    bd._on_message(None, 'loading_start 0 0')
    a1 = add('drive', 'mono'); add('verb', 'st')
    for a, b in [('/graph/capture_1', a1 + '/in'), (a1 + '/out', '/graph/verb/in_l'), (a1 + '/out', '/graph/verb/in_r'),
                 ('/graph/verb/out_l', '/graph/playback_1'), ('/graph/verb/out_r', '/graph/playback_2')]:
        fake_http('/effect/connect%s,%s' % (a, b))
    bd._on_message(None, 'param_set /graph/drive gain 0.500000')
    bd._on_message(None, 'param_set /graph/verb :bypass 0.000000')
    bd._on_message(None, 'output_set /graph/drive meter -20.000000')
    bd._on_message(None, 'loading_end 0')
real_http = B.http_json
B.http_json = lambda path, *a, **k: '/pb/Crunch.pedalboard' if path == '/pedalboard/current' else real_http(path, *a, **k)
bd._on_message(None, 'remove :all'); load_saved(); bd.bundle = '/pb/Crunch.pedalboard'
saved_raw = set(bd.raw)
# Unsaved edits: a delay after the reverb, the drive turned up, the reverb off, a file picked, the drive's meter moving.
dl = add('delay', 'mono')
fake_http('/effect/disconnect/graph/verb/out_l,/graph/playback_1'); fake_http('/effect/connect/graph/verb/out_l,/graph/delay/in')
fake_http('/effect/connect/graph/delay/out,/graph/playback_1')
bd.set_param('/graph/drive', 'gain', 0.9); bd.set_param('/graph/verb', ':bypass', 1.0)
bd.set_file('/graph/drive', 'urn:model', '/x.nam')
bd._on_message(None, 'output_set /graph/drive meter -3.000000')
before = (dict(bd.plugins), set(bd.raw))
sent = []
bd.send = lambda text: sent.append(text)
bd._on_open(None)
expect(bd.stash is not None and not bd.plugins, 'mod-ui back after a restart: what played is kept, the mirror starts empty')
load_saved()
expect(set(bd.raw) == saved_raw and '/graph/delay' not in bd.plugins, 'mod-ui reloaded the saved preset (edits gone)')
n = bd.restore(bd.stash)
expect(set(bd.plugins) == set(before[0]) and set(bd.raw) == before[1], 'the delay and its cables are back (%s)' % n)
expect(bd.params['/graph/drive']['gain'] == 0.9 and bd.plugins['/graph/verb']['bypassed'] and bd.patches['/graph/drive']['urn:model'] == '/x.nam',
       'knobs, on/off and files are back')
expect(not any('meter' in t for t in sent), 'meters (outputs) are never set back')
sent.clear()
expect(bd.restore(bd.capture() | {'at': B.time.time()}) == 0 and not sent, 'nothing changed: nothing sent')
stash = bd.capture(); stash['bundle'] = '/pb/Other.pedalboard'
bd._on_message(None, 'remove :all'); load_saved()
expect(bd.restore(stash) == 0 and '/graph/delay' not in bd.plugins, 'another preset came back: its edits are not put on it')
stash['bundle'] = '/pb/Crunch.pedalboard'; stash['at'] -= 3600
expect(bd.restore(stash) == 0, 'a restart long ago is not put back')
B.http_json = real_http
bd.send = lambda text: None

print('-- effect groups')
for name, uri, tags, want in [
    ('Acceleration2', 'https://hannesbraun.net/ns/lv2/airwindows/acceleration2', ['Simulator'], 'utility'),
    ('Gain', 'http://moddevices.com/plugins/mod-devel/Gain', ['Utility'], 'utility'),
    ('IR Convolver', 'http://gareus.org/oss/lv2/convoLV2#Mono', ['Simulator'], 'cab'),
    ('C* Noisegate', 'http://moddevices.com/plugins/caps/Noisegate', ['Dynamics'], 'dynamics'),
    ('Echo', 'https://example.org/rkr#Echo', ['Reverb'], 'delay'),
    ('Neural Record', 'https://example.org/neuralrecord', ['Utility'], 'utility'),
    ('Neural Amp Modeler', 'http://github.com/mikeoliphant/neural-amp-modeler-lv2', ['Simulator'], 'nam'),
    ('GxTubeScreamer', 'http://guitarix.sourceforge.net/plugins/gx_ts9_#ts9sim', ['Distortion'], 'drive'),
    ('Dragonfly Hall Reverb', 'urn:dragonfly:hall', ['Reverb'], 'reverb'),
    ('Wah', 'http://example.org/wah', ['Filter'], 'eq'),
]:
    got = B.category_of({'uri': uri, 'name': name, 'category': tags})
    expect(got == want, '%s goes in %s (got %s)' % (name, want, got))
PORTS['irl'] = (['in'], ['out']); ir = add('irl', 'irl')
bd.info_cache[bd.plugins[ir]['uri']] = bd.info(bd.plugins[ir]['uri']) | {
    'parameters': [{'uri': 'urn:ir', 'type': 'http://lv2plug.in/ns/ext/atom#Path', 'fileTypes': ['cabsim']}]}
blk = [b for b in bd.snapshot()['blocks'] if b['id'] == ir]
expect(blk and blk[0].get('files') == ['cabsim'], 'a block says what file it loads (an IR here): %s' % blk)
expect(not any(b.get('files') for b in bd.snapshot()['blocks'] if b['id'] != ir), 'blocks with no file say nothing')

print("-- a jack's own level, master input and output")
bd.levels_ok = False
expect('own' not in bd.set_io('/graph/playback_1', {'own': -6}) or bd.io_values('/graph/playback_1')['own'] == 0.0,
       'an Out from before the update takes no own level (next audio start)')
bd.levels_ok = True
v2 = bd.set_io('/graph/playback_2', {'own': -6})
expect(v2['own'] == -6.0 and bd.io_values('/graph/playback_1')['own'] == 0.0 and
       bd.params['/graph/pso_out_1'].get('level_r') == -6.0, 'Out 2 alone: its own level, Out 1 untouched')
expect(bd.io_values('/graph/playback_1')['level'] == bd.io_values('/graph/playback_2')['level'], 'the pair level is still shared')
used_out = {b for a, b in bd.conns if b.startswith('/graph/playback_')}
used_in = {a for a, b in bd.conns if a.startswith('/graph/capture_')}
m = bd.set_master(-3, -10)
expect(m == {'in': -3.0, 'out': -10.0}, 'master set: %s' % m)
expect(all(bd.params.get(bd.in_inst(j), {}).get('master') == -3.0 for j in used_in), 'every input in use gets the master input')
expect(all(bd.params.get(bd.out_inst(j)[0], {}).get('master') == -10.0 for j in used_out), 'every output in use gets the master output')
expect(bd.set_master(out=99)['out'] == 12.0, 'the master output stops at +12 dB')
expect(bd.apply_master() == 0, 'set again: nothing sent')
expect(bd.snapshot()['master'] == {'in': -3.0, 'out': 12.0}, 'the board shows the master levels')
bd.set_master(0, 0)

print('-- tuner mute')
o1 = bd.out_inst(sorted(used_out)[0])[0]
bd.set_param(o1, 'mute', 0)
others = [bd.out_inst(j)[0] for j in used_out if bd.out_inst(j)[0] != o1]
if others:
    bd.set_param(others[0], 'mute', 1)            # one output the player muted on purpose
n = bd.set_tuner_mute(True)
expect(all(bd.params.get(bd.out_inst(j)[0], {}).get('mute') == 1.0 for j in used_out), 'tuning: every output in use is muted')
bd.set_tuner_mute(False)
expect(bd.params[o1].get('mute') == 0.0, 'tuner closed: the sound comes back')
expect(not others or bd.params[others[0]].get('mute') == 1.0, "... and an output the player had muted stays muted")
expect(not bd.tuner_mute and bd.mute_before == {}, 'nothing left over')

print('-- plugins that break on the pedal: not offered, refused')
CABSIM, V1960, CALF = 'http://VeJaPlugins.com/plugins/Release/cabsim', 'http://VeJaPlugins.com/plugins/Release/veja-1960-cab', 'http://calf.sourceforge.net/plugins/MonoCompressor'
def refused(fn):
    try:
        fn(); return None
    except RuntimeError as e:
        return str(e)
for u in (CABSIM, V1960, CALF):
    expect(refused(lambda: bd.add_after(u, 'input')) == B.BROKEN[u], 'refused: %s' % u.split('/')[-1])
expect(refused(lambda: bd.replace('/graph/drive', CABSIM)) == B.BROKEN[CABSIM], 'no swapping to a broken one either')
bd._list_plugins = lambda: [{'uri': V1960, 'name': '1960'}, {'uri': CABSIM, 'name': 'Cabinet'}, {'uri': CALF, 'name': 'Calf'}, {'uri': 'mono', 'name': 'Fine'}]
expect([p['uri'] for p in bd.list_plugins()] == ['mono'], 'not in the effect list')

print('-- settings with a few values')
def kind(props=(), lo=0, hi=1, pts=()):
    return B.control_kind({'properties': list(props), 'ranges': {'minimum': lo, 'maximum': hi},
                           'scalePoints': [{'label': l, 'value': v} for l, v in pts]})
expect(kind(['toggled']) == (True, []), 'toggled: a switch')
expect(kind(['integer'], 0, 1) == (True, []), 'a whole number 0 or 1: a switch')
expect(kind(['integer'], 1, 2) == (False, [{'label': '1', 'value': 1}, {'label': '2', 'value': 2}]), 'mode 1 or 2: a choice')
expect([o['label'] for o in kind([], 0, 2, [('Soft', 0), ('Hard', 2), ('Mid', 1)])[1]] == ['Soft', 'Mid', 'Hard'],
       'labelled points naming every value: a choice, in order, even without enumeration')
expect(kind(['enumeration'], 0, 3, [('A', 0), ('B', 3)])[1] == [{'label': 'A', 'value': 0}, {'label': 'B', 'value': 3}], 'enumeration: its list')
expect(kind([], 0, 10, [('0', 0), ('10', 10)]) == (False, []), 'a knob with two marks stays a knob')
expect(kind([], 0, 1) == (False, []), 'a 0 to 1 knob stays a knob')
expect(kind(['integer'], 0, 24) == (False, []), 'a whole number with many values stays a knob')
expect([o['label'] for o in kind(['integer'], 0, 2, [('Off', 0)])[1]] == ['Off', '1', '2'], 'a label where there is one, the number elsewhere')

print('ALL GOOD' if not fails else '%d FAILURES: %s' % (len(fails), fails))
sys.exit(1 if fails else 0)
