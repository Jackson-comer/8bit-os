"""Tests GPU.circ headless: writes pixels/registers over the CPU-side pins, lets the scan run, and compares the whole
64x64 screen against a Python model of the chip (VRAM x 2 frames, show/draw, scroll, clear), plus the read-back registers."""
import os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
JAR = 'C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar'
CIRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'GPU.circ')
FRAME = 2048                                   # CPU cycles per full screen scan
fails = 0

def run(events, cycles, watch=(), grid=True):
    args = ['java', '-cp', JAR + ';' + HERE, 'GpuRun', CIRC, str(cycles), os.path.join(HERE, 'out', 'last.png')]
    args += ['at:%d:%s' % e for e in events] + ['watch:%d,%d' % w for w in watch] + (['grid'] if grid else [])
    r = subprocess.run(args, capture_output=True, text=True, timeout=600)
    assert 'video 64x64' in r.stdout, r.stdout[-500:] + r.stderr[-500:]
    rows = [[int(v, 16) for v in l.split()[1:]] for l in r.stdout.splitlines() if l.startswith('row ')]
    nets = [l for l in r.stdout.splitlines() if l.startswith('net ')]
    return rows, nets

class Bus:
    """builds a timeline of CPU writes: one write per 2 cycles (WE high for exactly one clock edge)"""
    def __init__(self): self.ev, self.t = [], 2
    def write(self, addr, data):
        self.ev += [(self.t, 'ADDR=%04X' % addr), (self.t, 'DIN=%02X' % data), (self.t, 'WE=1'), (self.t + 1, 'WE=0')]; self.t += 3
    def pixel(self, x, y, col): self.write(0xE000 + y * 64 + x, col)
    def reg(self, n, v): self.write(0xFA00 + n, v)
    def wait(self, n): self.t += n

def report(ok, msg):
    global fails
    print(('PASS ' if ok else 'FAIL ') + msg); fails += not ok

# ---- palette: pixel (i, 0) = colour i
b = Bus()
for i in range(16): b.pixel(i, 0, i)
rows, _ = run(b.ev, b.t + 2 * FRAME + 100)
pal = {i: rows[0][i] for i in range(16)}
inv = {v: k for k, v in pal.items()}
report(len(inv) == 16 and all(rows[y][x] == pal[0] for y in range(64) for x in range(64) if not (y == 0 and x < 16)),
       'palette: 16 distinct colours, everything else black (colour 0 = %06X)' % pal[0])

class Model:
    def __init__(self): self.v = [[[0] * 64 for _ in range(64)] for _ in range(2)]; self.show = self.draw = self.scx = self.scy = 0
    def px(self, x, y, c): self.v[self.draw][y][x] = c & 15
    def screen(self): return [[self.v[self.show][(y + self.scy) % 64][(x + self.scx) % 64] for x in range(64)] for y in range(64)]
    def clear(self): self.v = [[[0] * 64 for _ in range(64)] for _ in range(2)]

def compare(m, rows, what):
    exp = m.screen(); bad = [(x, y, exp[y][x], inv.get(rows[y][x])) for y in range(64) for x in range(64) if pal[exp[y][x]] != rows[y][x]]
    report(not bad, what + ('' if not bad else '  first diffs (x,y,want,got): %r (%d total)' % (bad[:4], len(bad))))

rng = random.Random(5)
# ---- random pixels, frame 0
m, b = Model(), Bus()
for _ in range(150):
    x, y, c = rng.randrange(64), rng.randrange(64), rng.randrange(1, 16); m.px(x, y, c); b.pixel(x, y, c)
rows, _ = run(b.ev, b.t + 2 * FRAME + 100)
compare(m, rows, '150 random pixels in frame 0 land at the right x, y with the right colour')

# ---- double buffering: draw frame 1 while showing frame 0, then flip
for show_first in (0,):
    b = Bus(); m = Model()
    for _ in range(80):
        x, y, c = rng.randrange(64), rng.randrange(64), rng.randrange(1, 16); m.px(x, y, c); b.pixel(x, y, c)
    b.reg(2, 1); m.draw = 1                                    # draw into frame 1, still showing frame 0
    for _ in range(80):
        x, y, c = rng.randrange(64), rng.randrange(64), rng.randrange(1, 16); m.px(x, y, c); b.pixel(x, y, c)
    n1 = b.t
    rows1, _ = run(list(b.ev), n1 + 2 * FRAME + 100)
    m0 = Model(); m0.v = [[row[:] for row in f] for f in m.v]; m0.show = 0
    compare(m0, rows1, 'drawing into frame 1 while showing frame 0: the screen shows only frame 0')
    b.reg(1, 1); m.show = 1                                    # flip
    rows2, _ = run(b.ev, b.t + 2 * FRAME + 100)
    compare(m, rows2, 'FA01 = 1 flips to frame 1 (a whole new picture appears)')

# ---- scroll
b = Bus(); m = Model()
for _ in range(100):
    x, y, c = rng.randrange(64), rng.randrange(64), rng.randrange(1, 16); m.px(x, y, c); b.pixel(x, y, c)
b.reg(3, 11); b.reg(4, 37); m.scx, m.scy = 11, 37
rows, _ = run(b.ev, b.t + 2 * FRAME + 100)
compare(m, rows, 'scroll x = 11, y = 37 (wraps around both edges)')

# ---- clear
b = Bus(); m = Model()
for _ in range(60):
    x, y, c = rng.randrange(64), rng.randrange(64), rng.randrange(1, 16); b.pixel(x, y, c)
b.reg(2, 1); m.draw = 1
for _ in range(60):
    x, y, c = rng.randrange(64), rng.randrange(64), rng.randrange(1, 16); b.pixel(x, y, c)
b.reg(7, 0); b.wait(4)
b.pixel(3, 4, 5); m.px(3, 4, 5)                                # draw frame is still 1
b.reg(1, 1); m.show = 1
rows, _ = run(b.ev, b.t + 2 * FRAME + 100)
compare(m, rows, 'FA07 clears both frames at once, then one pixel drawn into frame 1 is the only thing shown')

# ---- read-back
for addr, label in [(0x1234, 'other address passes RAMBYTE'), (0xFA09, 'FA09 passes RAMBYTE')]:
    ev = [(0, 'ADDR=%04X' % addr), (0, 'WE=0'), (0, 'DIN=00'), (0, 'RAMBYTE=77')]
    _, nets = run(ev, 50, watch=[(900, 500)], grid=False)
    report(nets[0].endswith('= 77'), label + ': ' + nets[0])
for cyc in (500, 2100, 4200, 6300):
    ev = [(0, 'ADDR=FA00'), (0, 'WE=0'), (0, 'DIN=00'), (0, 'RAMBYTE=77')]
    _, nets = run(ev, cyc, watch=[(900, 500)], grid=False)
    got = int(nets[0].split('= ')[1], 16)
    report(got == cyc // FRAME, 'FA00 frame counter after %d cycles = %d (want %d)' % (cyc, got, cyc // FRAME))
ys = []
for cyc in (100, 777, 1500, 2000):
    ev = [(0, 'ADDR=FA06'), (0, 'WE=0'), (0, 'DIN=00'), (0, 'RAMBYTE=77')]
    _, nets = run(ev, cyc, watch=[(900, 500)], grid=False)
    got = int(nets[0].split('= ')[1], 16); want = (2 * cyc // 64) % 64
    report(abs(got - want) <= 1, 'FA06 beam line after %d cycles = %d (want about %d)' % (cyc, got, want))
print('ALL PASS' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
