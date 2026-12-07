# dbg.py BLOCK : writes DBG.circ whose main is just that block, so its pins can be set / watched with GpuRun (watch x,y = port positions printed here)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = [sys.argv[0], '--sprites', '2'] + sys.argv[1:]
import build_ppu as B
from gl import Chip, Project, INFO
blk = sys.argv[3]
P = Project(os.path.join(B.HERE, 'DBG.circ'))
chips = dict(SCAN=B.scan, BG=B.bg, SPRITE=B.sprite, PAL=B.pal, PRIO=lambda: B.prio(2), CPUIF=B.cpuif, CMD=B.cmd)
for nm, f in chips.items():
    P.add(f())
    if nm == blk: break
m = Chip('main'); g = P.instance(m, blk, 600, 400)
P.write(m)
inf = INFO['inst_' + blk]
print({k: (600 + v[0], 400 + v[1]) for k, v in inf['pins'].items()})
