"""Real CPU circuit (Logisim, 8BITCPU_HIII_sys.circ) + emulated PPU, loosely coupled:
   1. PongCosim.java runs pong on the circuit and logs every PPU doorbell with the RAM the chip would DMA from
   2. this script feeds those doorbells to the PPU emulator and renders the frames at the PPU's own pace (1 MHz vs the 4 kHz CPU)
   3. it also checks that the circuit CPU and the emulated CPU play pong identically (same doorbell cycles, same RAM bytes)
python cosim_pong.py [cycles]"""
import os, subprocess, sys
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PONG = ROOT + '/pong'
sys.path.insert(0, PONG)
from ppu_emu import *
import numpy as np, imageio
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
JAR = 'C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar'
CIRC = ROOT + '/8BITCPU_HIII_sys.circ'
cycles = int(sys.argv[1]) if len(sys.argv) > 1 else 24000
log = os.path.join(HERE, 'out', 'cosim_log.txt')
r = subprocess.run(['java', '-cp', JAR + ';' + PONG, 'PongCosim', CIRC, PONG + '/pong.hex', str(cycles), log, 'auto'], capture_output=True, text=True, timeout=3600)
print('circuit:', r.stdout.strip().splitlines()[-1])
keys, bells = [], []
for line in open(log):
    p = line.split()
    if p[0] == 'K': keys.append((int(p[1]), chr(int(p[2]))))
    elif p[0] == 'D': bells.append((int(p[1]), int(p[2]), int(p[3]), bytes.fromhex(p[4])))

# ---- 1. the emulated CPU, fed the same keys at the same cycles, must ring the doorbell with the same RAM contents
m = PpuMachine(load_hex(PONG + '/pong.hex'))
kq = dict(keys)
real_wr = m.wr
snap = []
def wr(s, v):
    was = m.ram[0xFA00]
    real_wr(s, v)
    if s == 15 and m.addr() == 0xFA00 and m.ram[0xFA00] != was:
        snap.append((m.cycles, bytes(m.ram[a] & 255 for a in range(0x1000, 0x1A20))))
m.wr = wr
for c in range(cycles):
    if c in kq: m.type(kq[c])
    m.step()
n = min(len(bells), len(snap))
offs = {bells[i][0] - (snap[i][0] + 1) for i in range(n)}
same_ram = sum(bells[i][3] == snap[i][1] for i in range(n))
print('doorbells: circuit CPU %d, emulated CPU %d' % (len(bells), len(snap)))
print('cycle offset circuit - emulator at each doorbell: %s   RAM identical at %d of %d doorbells' % (sorted(offs), same_ram, n))

# ---- 2. the emulated PPU driven by the circuit's doorbells, frames at the PPU pace
ppu, frames, bi, t = PPU(8), [], 0, FRAME_CYCLES
while t <= cycles:
    while bi < len(bells) and bells[bi][0] <= t:
        c, ring, tail, data = bells[bi]
        class V:
            def get(self, a, d=0, data=data): return data[a - 0x1000] if 0x1000 <= a < 0x1A20 else 0
        ppu.run(V(), ring, tail & 63); bi += 1
    frames.append(render_np(ppu)); t += FRAME_CYCLES
print("frames the emulated PPU drew from the circuit CPU's doorbells:", len(frames))
imageio.mimsave(os.path.join(HERE, 'out', 'cosim.gif'), [np.kron(f, np.ones((2, 2, 1), dtype=np.uint8)) for f in frames], duration=1 / 16)
pick = np.linspace(0, len(frames) - 1, 12).astype(int)
Image.fromarray(np.vstack([np.hstack([frames[pick[r * 4 + c]] for c in range(4)]) for r in range(3)])).save(os.path.join(HERE, 'out', 'cosim_sheet.png'))
chk = list(range(0, min(len(frames), len(m.frames)), 5))
same = sum(int((frames[i] == m.frames[i]).all()) for i in chk)
print('frames identical to the pure-emulator frames (every 5th checked): %d of %d' % (same, len(chk)))
