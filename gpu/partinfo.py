# Probes Logisim for the box and pin positions of every part kind the GPU builders use and writes parts.json.
#   python partinfo.py      (re-run after adding a kind to NEED)
# Pin roles are derived from the probe by position rules per part family, so nothing is guessed per width.
import json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
JAR = 'C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar'
PROBE_DIR = 'D:/thing/tmp/claude/8d3c956e4954076d/eff478cf-71ca-4319-a84c-b01959b4a67e/scratchpad/arb'   # has Probe.class
DUMP_DIR = os.environ.get('LOGISIM_DUMP_DIR', '.')            # has DumpNet.class
sys.path.insert(0, HERE)
from circlib import Circ, write

NEED = {}                                   # name -> (family, lib, logisim name, attrs)
def need(name, fam, lib, lname, **attrs): NEED[name] = (fam, lib, lname, attrs)
for n, nm in [('and2', 'AND Gate'), ('or2', 'OR Gate'), ('xor2', 'XOR Gate'), ('nor2', 'NOR Gate'), ('nand2', 'NAND Gate')]:
    need(n, 'gate', 1, nm, size=30)
for n, nm in [('and3', 'AND Gate'), ('or3', 'OR Gate'), ('nor3', 'NOR Gate')]: need(n, 'gate', 1, nm, size=30, inputs=3)
for n, nm in [('and4', 'AND Gate'), ('or4', 'OR Gate'), ('nor4', 'NOR Gate')]: need(n, 'gate', 1, nm, size=30, inputs=4)
need('not', 'not', 1, 'NOT Gate'); need('buf', 'not', 1, 'Buffer'); need('clock', 'clock', 0, 'Clock', appearance='NewPins')
for w in (1, 3, 4, 5, 6, 7, 8, 10, 12, 13, 16):
    need('mux2_%d' % w, 'mux', 2, 'Multiplexer', width=w, enable='false', select=1)
    need('add_%d' % w, 'add', 3, 'Adder', width=w)
    need('sub_%d' % w, 'add', 3, 'Subtractor', width=w)
    need('reg_%d' % w, 'reg', 5, 'Register', width=w, appearance='logisim_evolution')
    need('cmp_%d' % w, 'cmp', 3, 'Comparator', width=w, mode='unsigned')
    need('const_%d' % w, 'const', 0, 'Constant', width=w, value='0x0')
for w in (3, 4, 6, 7, 8, 12, 16): need('cnt_%d' % w, 'cnt', 5, 'Counter', width=w, max=hex((1 << w) - 1), appearance='logisim_evolution')
need('cnt_16f', 'cnt', 5, 'Counter', width=16, max='0xefff', appearance='logisim_evolution')    # 256 x 240 pixels
for w in (4, 8): need('mux4_%d' % w, 'mux', 2, 'Multiplexer', width=w, enable='false', select=2)
for w in (8, 12): need('mux8_%d' % w, 'mux', 2, 'Multiplexer', width=w, enable='false', select=3)
for i, o in [(8, 1), (8, 4), (8, 6), (8, 7), (8, 13), (6, 8), (7, 8), (4, 8), (16, 12), (16, 13), (13, 16), (1, 8), (3, 8), (4, 12), (8, 3), (8, 10)]:
    need('ext_%d_%d' % (i, o), 'ext', 0, 'Bit Extender', in_width=i, out_width=o, type='zero')
for n in (2, 3, 4, 5): need('dec%d' % n, 'dec', 2, 'Decoder', select=n, selloc='tr', disabled='0')
for a, d in [(13, 4), (13, 8), (10, 8), (4, 12), (16, 8), (16, 16)]:
    need('ram_%d_%d' % (a, d), 'ram', 5, 'DualRAM', addrWidth=a, dataWidth=d, asyncread='true', appearance='logisim_evolution')
    need('ramc_%d_%d' % (a, d), 'ram', 5, 'DualRAM', addrWidth=a, dataWidth=d, asyncread='true', clearpin='true', appearance='logisim_evolution')
need('ram', 'ram', 5, 'DualRAM', addrWidth=13, dataWidth=4, asyncread='true', clearpin='true', appearance='logisim_evolution')   # v1 name
need('dec4a', 'dec', 2, 'Decoder', select=4, selloc='tr', disabled='0')
need('video', 'video', 6, 'RGB Video', resolution='Custom', width=64, height=64, color='XTerm16 (4 bit)', cursor='No Cursor', scale=4)
need('video256', 'video', 6, 'RGB Video', resolution='Custom', width=256, height=240, color='444 RGB (12 bit)', cursor='No Cursor', scale=2)


def roles(fam, ends, at):
    """ends: list of (dx, dy, width) -> {pin name: (dx, dy, exit)}"""
    E = sorted(ends, key=lambda e: (e[0], e[1]))
    left = sorted([e for e in ends if e[0] < 0 or (e[0] == 0 and fam in ('reg', 'cnt', 'ram'))], key=lambda e: e[1])
    P = {}
    if fam in ('gate', 'not'):
        out = [e for e in ends if (e[0], e[1]) == (0, 0)][0]; P['out'] = (0, 0, 'e')
        ins = sorted([e for e in ends if e is not out], key=lambda e: e[1])
        for n, e in zip('abcd' if fam == 'gate' else ['in'], ins): P[n] = (e[0], e[1], 'w')
    elif fam == 'mux':
        out = [e for e in ends if (e[0], e[1]) == (0, 0)][0]; P['out'] = (0, 0, 'e')
        sel = max((e for e in ends if e[1] > 0 and e[0] < 0 and e[0] == -20), key=lambda e: e[1]); P['sel'] = (sel[0], sel[1], 's')
        ins = sorted([e for e in ends if e[0] == -ends_minx(ends) or (e[0] < -20 and e is not sel)], key=lambda e: e[1])
        ins = sorted([e for e in ends if e is not sel and e is not out], key=lambda e: e[1])
        for i, e in enumerate(ins): P['in%d' % i] = (e[0], e[1], 'w')
    elif fam == 'add':
        P = {'a': (-40, -10, 'w'), 'b': (-40, 10, 'w'), 'out': (0, 0, 'e'), 'cin': (-20, -20, 'n'), 'cout': (-20, 20, 's')}
    elif fam == 'reg':
        P = {'d': (0, 30, 'w'), 'en': (0, 50, 'w'), 'clk': (0, 70, 'w'), 'clr': (30, 90, 's'), 'q': (60, 30, 'e')}
    elif fam == 'cmp':
        P = {'a': (-40, -10, 'w'), 'b': (-40, 10, 'w'), 'gt': (0, -10, 'e'), 'eq': (0, 0, 'e'), 'lt': (0, 10, 'e')}
    elif fam in ('const', 'clock', 'ext'):
        P = {'out': (0, 0, 'e')}
        if fam == 'ext': P['in'] = (-40, 0, 'w')
    elif fam == 'cnt':
        right = sorted([e for e in ends if e[0] > 0], key=lambda e: e[1]); P['carry'] = (right[0][0], right[0][1], 'e'); P['q'] = (right[1][0], right[1][1], 'e')
        P.update({'clr': (0, 20, 'w'), 'load': (0, 30, 'w'), 'up': (0, 50, 'w'), 'en': (0, 70, 'w'), 'clk': (0, 80, 'w'), 'd': (0, 110, 'w')})   # up: 1 = count up, 0 = down;  en: 1 = count
    elif fam == 'ram':
        aw, dw = at['addrWidth'], at['dataWidth']
        ones = sorted([e for e in ends if e[2] == 1 and e[0] == 0], key=lambda e: e[1])
        for n, e in zip(['wea', 'oea', 'clka', 'web', 'oeb', 'clkb'], ones[:6]): P[n] = (e[0], e[1], 'w')
        wide = sorted([e for e in ends if e[0] == 0 and e[2] > 1], key=lambda e: e[1])          # addra, addrb, dina, dinb by height
        P['addra'], P['addrb'], P['dina'], P['dinb'] = [(e[0], e[1], 'w') for e in wide[:4]]
        dout = sorted([e for e in ends if e[0] > 40], key=lambda e: e[1])
        P['douta'] = (dout[0][0], dout[0][1], 'e'); P['doutb'] = (dout[1][0], dout[1][1], 'e')
        if len(ones) > 6 or at.get('clearpin'): P['clear'] = (40, 0, 'n')
    elif fam == 'video':
        P = {'rst': (0, 0, 's'), 'clk': (10, 0, 's'), 'we': (20, 0, 's'), 'x': (40, 0, 's'), 'y': (50, 0, 's'), 'data': (60, 0, 's')}
    elif fam == 'dec':
        n = at['select']
        P = {'sel': (0, 0, 'n'), 'en': (-10, 0, 'n')}; P.update({'o%d' % i: (20, 10 * i, 'e') for i in range(1 << n)})
    return P

def ends_minx(ends): return min(e[0] for e in ends)

if __name__ == '__main__':
    names = sorted(NEED)
    c = Circ('main')
    per = 12
    for i, nm in enumerate(names):
        fam, lib, ln, at = NEED[nm]
        c.comp(lib, 400 + 800 * (i % per), 600 + 1000 * (i // per), ln, **at)
    os.makedirs(os.path.join(HERE, 'exp'), exist_ok=True)
    f = os.path.join(HERE, 'exp', 'kinds.circ'); write(f, [c])
    out = subprocess.run(['java', '-cp', JAR + ';' + PROBE_DIR, 'Probe', f, 'x'], capture_output=True, text=True).stdout
    dn = subprocess.run(['java', '-cp', JAR + ';' + DUMP_DIR, 'DumpNet', f], capture_output=True, text=True).stdout
    got, boxes = {}, {}
    for line in out.splitlines():
        m = re.match(r'(.+?) @\((\d+),(\d+)\) :(.*)', line)
        if m and not line.startswith(' '):
            x, y = int(m[2]), int(m[3]); got[(x, y)] = [(int(a) - x, int(b) - y, int(w)) for a, b, w in re.findall(r'\((-?\d+),(-?\d+)\)[io]*w(\d+)', m[4])]
    for line in dn.splitlines():
        q = line.split('\t')
        if q[0] == 'CIRCUIT' and q[1] != 'main': break
        if q[0] == 'COMP':
            lm = re.match(r'\((\d+),(\d+)\)', q[2]); bm = re.match(r'\((-?\d+),(-?\d+)\): (\d+)x(\d+)', q[4])
            boxes[(int(lm[1]), int(lm[2]))] = [int(bm[1]) - int(lm[1]), int(bm[2]) - int(lm[2]), int(bm[3]), int(bm[4])]
    info = {}
    for i, nm in enumerate(names):
        fam, lib, ln, at = NEED[nm]
        k = (400 + 800 * (i % per), 600 + 1000 * (i // per))
        P = roles(fam, got[k], at)
        want = sorted((dx, dy) for dx, dy, _ in P.values()); have = sorted((e[0], e[1]) for e in got[k])
        if fam == 'dec': have = have if not at.get('enable') else have
        if want != have: print('MISMATCH', nm, '\n  roles', want[:40], '\n  logisim', have[:40])
        box = boxes[k]
        if fam == 'dec': box = [-20, 0, 40, 10 * (1 << at['select'])]
        if fam == 'mux': box[3] = P['sel'][1] - box[1]                      # the select pin sits on the slanted bottom edge
        wmap = {(e[0], e[1]): e[2] for e in got[k]}
        info[nm] = dict(lib=lib, name=ln, attrs=at, pins={a: list(b) + [wmap.get((b[0], b[1]))] for a, b in P.items()}, box=box)
    json.dump(info, open(os.path.join(HERE, 'parts.json'), 'w'), indent=0)
    print(len(names), 'kinds written to parts.json')
