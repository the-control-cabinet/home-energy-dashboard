# gasfix.py - correct Octopus gas kWh + cost statistics recorded with calorific value 76.6 instead of 40.1 (x 40.1/76.6).
# Default = PREVIEW (read-only). With --write (after a full HA backup): for each statistic,
#   1) rewrites every affected hourly row (state and running total) via recorder/import_statistics,
#   2) steps every later running total down by the same amount via recorder/adjust_sum_statistics
#      (moves long-term AND 5-minute rows, so the next hourly compile continues from the corrected total).
# Affected rows are found per family from the data: hour's kWh / m3 > 16 (76.6-based ~21.8, right ~11.4); the wrong
# hours must form one window (right before it, e.g. Jun-Aug, and after it, from ~29 Nov) - anything mixed is skipped.
# m3, rates, wheel-of-fortune and the Aug cost-tracker test rows are left alone. Meter numbers masked in output.
import os, sys, re, json, socket, base64, struct, sqlite3, datetime as dt
F = 40.1 / 76.6
WRITE = '--write' in sys.argv
db = sqlite3.connect('file:/config/home-assistant_v2.db?mode=ro', uri=True)
mask = lambda s: re.sub(r'gas_[a-z0-9]+_[0-9]+', 'gas_<meter>', s)
ts = lambda t: dt.datetime.fromtimestamp(t).strftime('%d %b %Y %H:%M')
iso = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()
META = {sid: (mid, src, unit) for mid, sid, src, unit in db.execute(
    "select id, statistic_id, source, unit_of_measurement from statistics_meta where statistic_id like '%octopus%gas%' and has_sum=1")}
def rows(sid):
    return db.execute("select start_ts, state, sum from statistics where metadata_id=? order by start_ts", (META[sid][0],)).fetchall()
def incs(r):
    out = {}; prev = None
    for t, s, sm in r:
        if sm is None: continue
        out[int(t)] = sm - prev if prev is not None else 0.0
        prev = sm
    return out
def find(pat):
    c = [s for s in META if re.fullmatch(pat, s)]
    return c[0] if len(c) == 1 else None
G = r'gas_[a-z0-9]+_[0-9]+'
FAM = [  # (family name, m3 statistic, [kWh/cost statistics to correct])
    ('external previous-day', find(r'octopus_energy:%s_previous_accumulative_consumption' % G),
     [find(r'octopus_energy:%s_previous_accumulative_consumption_kwh' % G), find(r'octopus_energy:%s_previous_accumulative_cost' % G)]),
    ('sensor previous-day', find(r'sensor\.octopus_energy_%s_previous_accumulative_consumption_m3' % G),
     [find(r'sensor\.octopus_energy_%s_previous_accumulative_consumption_kwh' % G), find(r'sensor\.octopus_energy_%s_previous_accumulative_cost' % G)]),
    ('sensor current-day', find(r'sensor\.octopus_energy_%s_current_accumulative_consumption_m3' % G),
     [find(r'sensor\.octopus_energy_%s_current_accumulative_consumption_kwh' % G), find(r'sensor\.octopus_energy_%s_current_accumulative_cost' % G),
      find(r'sensor\.octopus_energy_%s_current_total_consumption_kwh' % G), find(r'sensor\.octopus_energy_%s_current_consumption' % G)]),
]
PLAN = []
for name, m3sid, targets in FAM:
    print('\n== %s family (m3: %s)' % (name, mask(m3sid) if m3sid else 'NOT FOUND'))
    if not m3sid or None in targets: print('   statistic(s) missing - family skipped'); continue
    m3 = incs(rows(m3sid)); k = incs(rows(targets[0]))
    hi = sorted(t for t in k if m3.get(t, 0) > 0.01 and k[t] / m3[t] > 16)
    lo = sorted(t for t in k if m3.get(t, 0) > 0.01 and k[t] / m3[t] <= 16)
    if not hi: print('   no 76.6-based hours - nothing to do'); continue
    A0, B = hi[0], hi[-1]; bad = [t for t in lo if A0 < t < B]
    before = [t for t in lo if t < A0]; after = [t for t in lo if t > B]
    print('   76.6-based window: %s .. %s (%d wrong hours) | right hours before it: %d (%s .. %s) | after it: %d (first %s) | right hours INSIDE the window: %d'
          % (ts(A0), ts(B), len(hi), len(before), ts(before[0]) if before else '-', ts(before[-1]) if before else '-', len(after), ts(after[0]) if after else '-', len(bad)))
    if bad:
        print('   MIXED - right hours inside the wrong window; family skipped (send me this output):')
        for t in bad[:10]: print('     right at %s  kWh %.3f / m3 %.3f' % (ts(t), k[t], m3[t]))
        continue
    # integration re-calculations after the fix: a NEGATIVE kWh step with no gas used (the day's value re-worked with
    # the right calorific value, e.g. 29 Nov 258.35 -> 135.25). Scaling the wrong row already corrects that day,
    # so these steps are set to zero, otherwise the day would be corrected twice.
    nxt = min([t for t in k if t > B and m3.get(t, 0) > 0.01] or [max(k) + 1])
    RC = [t for t in sorted(k) if B < t < nxt and k[t] < -1e-6 and m3.get(t, 0) <= 0.01]
    E = RC[-1] if RC else B
    for t in RC: print('   re-calculation step after the window: %s  kWh %.3f (m3 %.3f) -> set to 0' % (ts(t), k[t], m3.get(t, 0)))
    allt = sorted(set(k) | set(m3))
    for lab, X in (('start', A0), ('end', B)):
        print('   rows around the window %s (kWh inc / m3 inc):' % lab); i = allt.index(X)
        for t in allt[max(0, i - 3): i + 4]:
            print('     %s  %8.3f / %7.3f  %s' % (ts(t), k.get(t, 0), m3.get(t, 0), '<- first wrong' if t == A0 else ('<- last wrong' if t == B else '')))
    # the whole hour before the first wrong one stays as it is; the chain is rebuilt from there
    for sid in targets:
        r = rows(sid); new = []; run = None; prev_sm = None; old_at_B = None
        for t, s_, sm in r:
            if sm is None: continue
            if t < A0:
                run = sm; prev_sm = sm; continue
            if t > E: break
            if t <= B:
                run = (sm * F) if run is None else run + (sm - prev_sm) * F
                st = s_ * F if s_ is not None else None
            else:
                run = run + (0.0 if int(t) in RC else (sm - prev_sm)); st = s_
            prev_sm = sm; old_at_B = sm
            new.append({'start': iso(t), 'state': st, 'sum': run})
        later = [t for t, s_, sm in r if t > E]
        delta = (old_at_B - run) if new else 0.0
        mid, src, unit = META[sid]
        print('   %-80s %-4s rows %4d -> x%.4f | total at window end %.2f -> %.2f | step-down %.2f on %d later rows (first %s)'
              % (mask(sid), unit, len(new), F, old_at_B or 0, run or 0, delta, len(later), ts(later[0]) if later else '-'))
        PLAN.append((sid, src, unit, new, delta, later[0] if later else None))
if not WRITE:
    print('\nPREVIEW ONLY - nothing changed. To apply: take a full HA backup, then run with --write between :12 and :52 past the hour.')
    sys.exit()
mm = dt.datetime.now().minute
if mm < 12 or mm > 52: sys.exit('Run between :12 and :52 past the hour (keeps clear of the hourly statistics compile). Nothing changed.')
if input('\nFull Home Assistant backup taken? Type YES to apply: ').strip() != 'YES': sys.exit('Not confirmed - nothing changed.')
TOKEN = os.environ.get('SUPERVISOR_TOKEN')
if not TOKEN: sys.exit('SUPERVISOR_TOKEN not set in this shell - nothing changed')
def recvn(s, n):
    b = b''
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c: raise EOFError('connection closed')
        b += c
    return b
def send(s, obj):
    d = json.dumps(obj).encode(); h = bytearray([0x81]); n = len(d)
    if n < 126: h.append(0x80 | n)
    elif n < 65536: h.append(0x80 | 126); h += struct.pack('>H', n)
    else: h.append(0x80 | 127); h += struct.pack('>Q', n)
    m = os.urandom(4); h += m
    s.sendall(bytes(h) + bytes(b ^ m[i % 4] for i, b in enumerate(d)))
def recv(s):
    msg = b''
    while True:
        h = recvn(s, 2); op = h[0] & 0x0f; n = h[1] & 0x7f
        if n == 126: n = struct.unpack('>H', recvn(s, 2))[0]
        elif n == 127: n = struct.unpack('>Q', recvn(s, 8))[0]
        if h[1] & 0x80: recvn(s, 4)
        p = recvn(s, n)
        if op in (9, 10): continue
        msg += p
        if h[0] & 0x80: return json.loads(msg)
s = socket.create_connection(('supervisor', 80), timeout=30)
key = base64.b64encode(os.urandom(16)).decode()
s.sendall(('GET /core/websocket HTTP/1.1\r\nHost: supervisor\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
           'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nAuthorization: Bearer %s\r\n\r\n' % (key, TOKEN)).encode())
r = b''
while b'\r\n\r\n' not in r: r += recvn(s, 1)
if b' 101 ' not in r.split(b'\r\n')[0]: sys.exit('websocket refused: %s' % r.split(b'\r\n')[0])
recv(s); send(s, {'type': 'auth', 'access_token': TOKEN})
a = recv(s)
if a.get('type') != 'auth_ok': sys.exit('auth failed: %s' % a)
mid = [0]
def call(**kw):
    mid[0] += 1; kw['id'] = mid[0]; send(s, kw)
    while True:
        m = recv(s)
        if m.get('id') == mid[0]: return m
s = socket.create_connection(('supervisor', 80), timeout=120)
key = base64.b64encode(os.urandom(16)).decode()
s.sendall(('GET /core/websocket HTTP/1.1\r\nHost: supervisor\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
           'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nAuthorization: Bearer %s\r\n\r\n' % (key, TOKEN)).encode())
r = b''
while b'\r\n\r\n' not in r: r += recvn(s, 1)
if b' 101 ' not in r.split(b'\r\n')[0]: sys.exit('websocket refused: %s' % r.split(b'\r\n')[0])
recv(s); send(s, {'type': 'auth', 'access_token': TOKEN})
a = recv(s)
if a.get('type') != 'auth_ok': sys.exit('auth failed: %s' % a)
for sid, src, unit, new, delta, first_after in PLAN:
    meta = {'has_mean': False, 'has_sum': True, 'name': None, 'source': src, 'statistic_id': sid, 'unit_of_measurement': unit}
    ok = True
    for i in range(0, len(new), 500):
        m = call(type='recorder/import_statistics', metadata=meta, stats=new[i:i + 500])
        if not m.get('success'): print('IMPORT FAILED %s: %s' % (mask(sid), m.get('error'))); ok = False; break
    if not ok:
        print('  stopped at this statistic; its earlier chunks may be written - send me this output before anything else'); break
    print('rows rewritten: %s (%d)' % (mask(sid), len(new)))
    if first_after and abs(delta) > 1e-9:
        m = call(type='recorder/adjust_sum_statistics', statistic_id=sid, start_time=iso(first_after), adjustment=-delta, adjustment_unit_of_measurement=unit)
        print('  later totals stepped down %.2f %s: %s' % (delta, unit, 'OK' if m.get('success') else 'FAILED %s' % m.get('error')))
        if not m.get('success'): break
try:
    s.sendall(bytes([0x88, 0x80]) + os.urandom(4)); s.close()
except OSError:
    pass
print('done - the database queue may take a minute; then rerun without --write: every family should say "no 76.6-based hours".')
