"""Takes pong's RAM at a few moments of a game (from the emulator) and has the Logisim PPU circuit (gpu/PPU.circ bench) draw it:
ring + tiles + map + sprite table are loaded into the bench RAM, RING and TAIL are written over the CPU-side pins, and the
screen the circuit produces is compared pixel for pixel with the emulator's picture."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppu_emu import *
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); GPU = os.path.join(HERE, '..', 'gpu')
JAR = 'C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar'
VAR = {n: 0x2C00 + i for i, n in enumerate(['tail', 'bx', 'by', 'dx', 'dy', 'pl', 'pr', 'sl', 'sr'])}
sg = lambda b: b - 256 if b > 127 else b

def snapshot(loops, auto=True):
    """run until the PPU has taken `loops` game-loop doorbells (stop right after the doorbell write: RAM and PPU state agree)"""
    m = PpuMachine(load_hex(os.path.join(HERE, 'pong.hex'))); n = 0; last = m.ppu.head
    while n < loops:
        if auto and m.cycles % 60 == 0 and not m.keys:
            by, pl = sg(m.var(VAR['by'])), sg(m.var(VAR['pl']))
            if by + 2 < pl + 3: m.type('w')
            elif by + 2 > pl + 5: m.type('s')
        m.step()
        if m.ppu.head != last:
            if last != 0 or m.ppu.head > 9: n += 1
            last = m.ppu.head
    return m

fails = 0
for loops in (4, 70, 140):
    m = snapshot(loops)
    exp = render_np(m.ppu)
    ram = {a: m.ram[a] & 255 for a in list(range(0x1000, 0x1A20))}
    open(os.path.join(HERE, 'out', 'c_ram.txt'), 'w').write('\n'.join('%04X=%X' % (a, v) for a, v in ram.items()))
    ev = ['2:ADDR=FA01', '2:DIN=08', '2:WE=1', '3:WE=0', '8:ADDR=FA00', '8:DIN=09', '8:WE=1', '9:WE=0']
    open(os.path.join(HERE, 'out', 'c_ev.txt'), 'w').write('\n'.join(ev))
    r = subprocess.run(['java', '-cp', JAR + ';' + GPU, 'GpuRun', os.path.join(GPU, 'PPU.circ'), '33500', os.path.join(HERE, 'out', 'c_last.png'),
                        'evfile:' + os.path.join(HERE, 'out', 'c_ev.txt'), 'ramfile:' + os.path.join(HERE, 'out', 'c_ram.txt'), 'grid'], capture_output=True, text=True, timeout=1800)
    assert 'video 256x240' in r.stdout, r.stdout[-300:] + r.stderr[-500:]
    rows = [[int(v, 16) for v in l.split()[1:]] for l in r.stdout.splitlines() if l.startswith('row ')]
    got = np.array([[[(p >> 16) & 255, (p >> 8) & 255, p & 255] for p in row] for row in rows], dtype=np.uint8)
    diff = int((got != exp).any(axis=2).sum())
    s = {n: sg(m.var(a)) for n, a in VAR.items()}
    print(('PASS' if diff == 0 else 'FAIL'), 'game moment %3d: ball (%d,%d) paddles %d/%d score %d-%d: circuit picture vs emulator picture, %d pixels differ' % (loops, s['bx'], s['by'], s['pl'], s['pr'], s['sl'], s['sr'], diff))
    fails += diff != 0
    if loops == 70:
        import shutil; shutil.copy(os.path.join(HERE, 'out', 'c_last.png'), os.path.join(HERE, 'out', 'pong_on_circuit.png'))
print('ALL PASS' if not fails else '%d FAILED' % fails)
