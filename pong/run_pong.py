"""python run_pong.py [seconds] [keyscript]  - runs pong.hex on the emulated CPU + PPU, saves out/pong.gif and out/pong_sheet.png
keyscript: 'w@12.5,s@14,...' = key and emulated time in seconds (CPU 4 kHz)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppu_emu import *
import numpy as np, imageio
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 8
auto = 'auto' in sys.argv
keys = {}
if len(sys.argv) > 2 and sys.argv[2] != 'auto':
    for k in sys.argv[2].split(','):
        ch, t = k.split('@'); keys.setdefault(int(float(t) * CPU_HZ), []).append(ch)
m = PpuMachine(load_hex(os.path.join(HERE, 'pong.hex')))
VAR = {n: 0x2C00 + i for i, n in enumerate(['tail', 'bx', 'by', 'dx', 'dy', 'pl', 'pr', 'sl', 'sr'])}
sg = lambda b: b - 256 if b > 127 else b
loops, last_pc_loop = 0, None
for cyc in range(int(secs * CPU_HZ)):
    if cyc in keys: m.type(''.join(keys[cyc]))
    if auto and cyc % 60 == 0 and not m.keys:                  # a player who follows the ball
        by, pl = sg(m.var(VAR['by'])), sg(m.var(VAR['pl']))
        if by + 2 < pl + 3: m.type('w')
        elif by + 2 > pl + 5: m.type('s')
    m.step()
    if cyc % 200 == 0: m.log.append((cyc / CPU_HZ, {n: sg(m.var(a)) for n, a in VAR.items()}))
print('frames rendered:', len(m.frames), ' ring TAIL doorbells:', m.var(VAR['tail']), ' cycles:', m.cycles)
for t, s in m.log[::max(1, len(m.log) // 20)]: print('%5.2fs' % t, s)
imageio.mimsave(os.path.join(HERE, 'out', 'pong.gif'), [np.kron(f, np.ones((2, 2, 1), dtype=np.uint8)) for f in m.frames], duration=1 / 16)
pick = np.linspace(0, len(m.frames) - 1, 12).astype(int)
sheet = np.vstack([np.hstack([m.frames[pick[r * 4 + c]] for c in range(4)]) for r in range(3)])
Image.fromarray(sheet).save(os.path.join(HERE, 'out', 'pong_sheet.png'))
