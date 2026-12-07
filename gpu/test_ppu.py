"""Tests PPU.circ headless against ppu_model.py: commands are put in a RAM ring, the doorbell is rung over the CPU-side pins,
the chip DMAs the commands/tiles/map/sprites out of the test bench's RAM, and the whole 256x240 screen is compared with the model."""
import os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppu_model import PPU, cmd, TILES, MAP, FILL, PAL, SPRITES, SCROLL

HERE = os.path.dirname(os.path.abspath(__file__))
JAR = 'C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar'
CIRC = os.path.join(HERE, 'PPU.circ')
NSPR = int(os.environ.get('NSPR', '8'))
FRAME = 30720                                  # CPU/CK cycles (2 ticks each) for one full scan: 61440 pixels at 1 per tick
OUTP = (900, 450)                              # the GPU box's OUT port in the bench
fails = 0


def report(ok, msg):
    global fails
    print(('PASS ' if ok else 'FAIL ') + msg); fails += not ok


class Scene:
    def __init__(self, ring=0x40):
        self.ram, self.static, self.ev, self.t, self.slot, self.ring, self.model, self.busy = {}, {}, [], 2, 0, ring, PPU(NSPR), 0
        self.w(0xFA01, ring)

    def w(self, addr, data):                   # one CPU-side register write (WE high for one clock edge)
        self.ev += ['%d:ADDR=%04X' % (self.t, addr), '%d:DIN=%02X' % (self.t, data), '%d:WE=1' % self.t, '%d:WE=0' % (self.t + 1)]
        self.t += 3

    def put(self, addr, data):                 # data that is in RAM from the start (tiles, maps, sprite tables)
        for i, b in enumerate(data): self.ram[addr + i] = b; self.static[addr + i] = b

    def command(self, *c):
        c = cmd(*c); a = (self.ring << 9) | (self.slot << 3)
        for i, b in enumerate(c): self.ram[a + i] = b       # the model's view of RAM
        self.ev += ['%d:mem:%04X=%X' % (self.t, a + i, b) for i, b in enumerate(c)]     # the CPU writes the command into the ring now
        self.slot = (self.slot + 1) & 63
        n = (c[5] << 8) | c[6] if c[0] in (TILES, MAP, FILL, SPRITES) else 0
        self.busy += 12 + n

    def ring_bell(self):                       # tell the chip how far the CPU has written, let the model catch up, wait for it
        self.w(0xFA00, self.slot)
        self.model.run(self.ram, self.ring, self.slot)
        self.t += self.busy + 40; self.busy = 0

    def run(self, extra=FRAME + 200, watch=(), grid=True):
        args = ['java', '-cp', JAR + ';' + HERE, 'GpuRun', CIRC, str(self.t + extra), os.path.join(HERE, 'out', 'ppu_last.png')]
        evf, ramf = os.path.join(HERE, 'out', 'ppu_ev.txt'), os.path.join(HERE, 'out', 'ppu_ram.txt')
        open(evf, 'w').write('\n'.join(self.ev)); open(ramf, 'w').write('\n'.join('%04X=%X' % (a, v) for a, v in self.ram.items()))
        args += ['evfile:' + evf, 'ramfile:' + ramf] + (['grid'] if grid else []) + ['watch:%d,%d' % p for p in watch]
        r = subprocess.run(args, capture_output=True, text=True, timeout=1800)
        assert 'video 256x240' in r.stdout, r.stdout[-300:] + r.stderr[-800:]
        if not grid: return None, [l for l in r.stdout.splitlines() if l.startswith('net ')]
        rows = [l.split()[1:] for l in r.stdout.splitlines() if l.startswith('row ')]
        return rows, [l for l in r.stdout.splitlines() if l.startswith('net ')]


def compare(scene, what):
    rows, _ = scene.run()
    exp = scene.model.render()
    bad = [(x, y, exp[y][x], rows[y][x]) for y in range(240) for x in range(256) if exp[y][x] != rows[y][x]]
    report(not bad, what + ('' if not bad else '  first diffs (x,y,want,got): %r (%d total)' % (bad[:4], len(bad))))
    return not bad


def random_scene(rng, ntiles=24, ring=0x40):
    s = Scene(ring)
    pal = [rng.randrange(4096) for _ in range(16)]
    for i, v in enumerate(pal): s.command(PAL, i, (v >> 8) & 15, (v >> 4) & 15, v & 15)
    tiles = [rng.randrange(256) for _ in range(ntiles * 32)]
    s.put(0x9000, tiles); s.command(TILES, 0x90, 0x00, 0x00, 0x00, (ntiles * 32) >> 8, (ntiles * 32) & 255)
    mp = [rng.randrange(ntiles) for _ in range(960)]
    s.put(0xA000, mp); s.command(MAP, 0xA0, 0x00, 0x00, 0x00, 0x03, 0xC0)
    s.command(SCROLL, rng.randrange(256), rng.randrange(256))
    spr = []
    for i in range(NSPR): spr += [rng.randrange(256) if rng.random() < .3 else rng.randrange(8, 232), rng.randrange(1, ntiles), 0, rng.randrange(256) if rng.random() < .3 else rng.randrange(8, 248)]
    s.put(0xB000, spr); s.command(SPRITES, 0xB0, 0x00, 0x00, 0x00, 0x00, NSPR * 4)
    s.ring_bell()
    return s


if __name__ == '__main__':
    rng = random.Random(7)
    # 1. one big random scene
    compare(random_scene(rng), 'random scene: palette + %d tiles + 32x30 map + scroll + %d sprites over DMA' % (24, NSPR))
    # 2. changes in a second batch: scroll, a map region FILL, a new sprite table, a palette entry
    s = random_scene(rng)
    s.command(SCROLL, 3, 250); s.command(FILL, 5, 0, 0x01, 0x40, 0x00, 0x90); s.command(PAL, 3, 15, 0, 7)
    s.put(0xB100, [rng.randrange(256) for _ in range(NSPR * 4)]); s.command(SPRITES, 0xB1, 0x00, 0x00, 0x00, 0x00, NSPR * 4)
    s.ring_bell()
    compare(s, 'second batch: scroll, FILL part of the map, new sprite table, palette entry')
    # 3. ring wrap-around: 100 scroll commands in two doorbell rings (the picture shows where the scroll ended up)
    s = Scene()
    s.command(PAL, 1, 15, 15, 15); s.command(PAL, 2, 15, 0, 0); s.command(PAL, 3, 0, 0, 15)
    s.put(0x9000, [rng.randrange(256) for _ in range(64)]); s.command(TILES, 0x90, 0x00, 0x00, 0x20, 0x00, 0x40)
    s.put(0xA000, [rng.randrange(3) for _ in range(960)]); s.command(MAP, 0xA0, 0x00, 0x00, 0x00, 0x03, 0xC0)
    s.ring_bell()
    for i in range(50): s.command(SCROLL, i, 2 * i)
    s.ring_bell()
    for i in range(50): s.command(SCROLL, 100 + i, 200 - i)
    s.ring_bell()
    compare(s, 'ring wrap: 100 more commands through the 64-entry ring, picture ends scrolled to (%d,%d), HEAD %d' % (s.model.scx, s.model.scy, s.model.head))
    # 4. odd commands: a different ring base, a zero-length copy, unknown ops, a second TILES that overwrites
    s = Scene(ring=0x20)
    s.command(PAL, 1, 15, 15, 15); s.command(PAL, 2, 0, 15, 0)
    s.put(0x9000, [0x12] * 32); s.command(TILES, 0x90, 0x00, 0x00, 0x20, 0x00, 0x20)
    s.command(TILES, 0x90, 0x00, 0x00, 0x00, 0x00, 0x00)
    s.command(0), s.command(7, 1, 2, 3), s.command(MAP, 0x90, 0x00, 0x00, 0x00, 0x00, 0x00)
    s.command(FILL, 1, 0, 0, 0, 0, 0x40)
    s.command(SCROLL, 8, 8)
    s.ring_bell()
    compare(s, 'ring at 0x4000, zero-length copies, ops 0 and 7 ignored, FILL of 64 entries')
    # 5. CPU-side reads: HEAD / RING / BUSY / frame counter / beam line / pass-through
    def peek(build, addr, delay, rambyte=0):
        s = build(); t = s.t + delay
        s.ev += ['0:RAMBYTE=%02X' % rambyte, '%d:ADDR=%04X' % (t, addr), '%d:WE=0' % t]; s.t = t
        _, nets = s.run(extra=6, watch=[OUTP], grid=False)
        return int(nets[0].split('= ')[1].split()[0], 16)

    def small():
        s = Scene(); s.command(PAL, 1, 1, 2, 3); s.command(PAL, 2, 1, 2, 3); s.command(SCROLL, 1, 2); s.ring_bell(); s.t -= 40 + s.slot * 0; return s

    def long_copy():
        s = Scene(); s.put(0x9000, [1] * 4000); s.command(TILES, 0x90, 0x00, 0x00, 0x00, 0x0F, 0xA0)
        s.w(0xFA00, s.slot); return s
    report(peek(small, 0xFA00, 200) == 3, 'read FA00 = HEAD (3 commands done)')
    report(peek(small, 0xFA01, 200) == 0x40, 'read FA01 = RING base')
    report(peek(small, 0xFA02, 200) == 0, 'read FA02 = BUSY = 0 when idle')
    report(peek(long_copy, 0xFA02, 500) == 1, 'read FA02 = BUSY = 1 while a 4000-byte copy runs')
    report(peek(long_copy, 0xFA02, 6000) == 0, 'read FA02 = BUSY = 0 once it is done')
    report(peek(small, 0xFA03, 20000) == 0 and peek(small, 0xFA03, 70000) == 2, 'read FA03 = frame counter (0 after 20K cycles, 2 after 70K)')
    got = peek(small, 0xFA04, 10000); want = (2 * (10000 + 40) // 256) % 240
    report(abs(got - want) <= 2, 'read FA04 = beam line = %d (want about %d)' % (got, want))
    report(peek(small, 0x1234, 50, rambyte=0x77) == 0x77, 'any other address passes RAMBYTE through')
    print('ALL PASS' if not fails else '%d FAILED' % fails)
    sys.exit(1 if fails else 0)
