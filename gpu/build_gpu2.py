# Builds GPU.circ - a 64x64, 16-colour graphics chip for the 8-bit computer, as its own Logisim file (v1: no sprites yet).
#   python build_gpu2.py
#
# CPU side (a box on the RAM bus like TIMER/RTC; the CPU itself is not touched):
#   write E000-EFFF   pixel (y*64 + x) = low 4 bits (XTerm16 colour) into the DRAW frame of the VRAM
#   write FA01 / FA02 SHOW frame / DRAW frame (bit 0)        write FA03 / FA04 scroll X / scroll Y (6 bits)
#   write FA07        clear the whole VRAM (both frames) at once
#   read  FA00        frame counter (counts finished screen scans)      read FA06   beam line (the row being drawn)
#   any other read address passes RAMBYTE straight through (so the chip sits in the read chain like TIMER/RTC)
# Screen side: a scan counter on a doubled pixel clock (clock XOR delayed clock = 2 pixels per CPU cycle) reads the
#   VRAM through the scroll adders and pours the pixels into an RGB Video: one full frame every 2048 CPU cycles.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gl import Chip
from circlib import Circ, write

HERE = os.path.dirname(os.path.abspath(__file__))
c = Chip('GPU')
net = c.net

# ------------------------------------------------------------------ pins
pADDR, pWE, pDIN, pRAMB = c.input(100, 300, 'ADDR', 16), c.input(100, 380, 'WE'), c.input(100, 460, 'DIN', 8), c.input(100, 540, 'RAMBYTE', 8)
oOUT, oVX, oVY, oVD, oVC, oVW = [c.output(2300, 300 + 80 * i, n, w) for i, (n, w) in enumerate(
    [('OUT', 8), ('VX', 6), ('VY', 6), ('VDATA', 4), ('VCLK', 1), ('VWE', 1)])]

# ------------------------------------------------------------------ bus decode
c.text(300, 200, 'CPU BUS DECODE: E000-EFFF = VRAM write, FA0x = registers')
S1 = c.add('splitE', 300, 340, groups=[range(0, 4), range(4, 16)], incoming=16)      # t0 = SEL (low nibble), t1 = HI12 (bits 15-4)
S2 = c.add('splitE', 300, 460, groups=[range(0, 12), range(12, 16)], incoming=16)    # t0 = VOFF (bits 11-0), t1 = NIB (bits 15-12)
isFA = c.add('cmp_12', 560, 540); kFA = c.add('const_12', 460, 530, value=0xFA0)
isE = c.add('cmp_4', 560, 660); kE = c.add('const_4', 480, 650, value=0xE)
rd0 = c.add('cmp_4', 560, 780); k0 = c.add('const_4', 480, 790, value=0x0)
rd6 = c.add('cmp_4', 560, 900); k6 = c.add('const_4', 480, 910, value=0x6)
REGEN = c.add('and2', 760, 600); VWR = c.add('and2', 760, 720); RD0 = c.add('and2', 760, 840); RD6 = c.add('and2', 760, 960)
DEC = c.add('dec4', 960, 640)                                                       # o1 SHOW, o2 DRAW, o3 SCX, o4 SCY, o7 CLEAR
net(pADDR.pin('p'), S1.pin('c'), S2.pin('c'), name='ADDR', width=16)
net(S1.pin('t0'), DEC.pin('sel'), rd0.pin('a'), rd6.pin('a'), name='SEL', width=4)
net(S1.pin('t1'), isFA.pin('b'), name='HI12', width=12)
net(kFA.pin('out'), isFA.pin('a'))
net(S2.pin('t1'), isE.pin('b'), name='NIB', width=4)
net(kE.pin('out'), isE.pin('a')); net(k0.pin('out'), rd0.pin('b')); net(k6.pin('out'), rd6.pin('b'))
net(isFA.pin('eq'), REGEN.pin('a'), RD0.pin('a'), RD6.pin('a'), name='isFA')
net(isE.pin('eq'), VWR.pin('a'), name='isE')
net(pWE.pin('p'), REGEN.pin('b'), VWR.pin('b'), name='WE')
net(REGEN.pin('out'), DEC.pin('en'), name='REGEN')
net(rd0.pin('eq'), RD0.pin('b')); net(rd6.pin('eq'), RD6.pin('b'))

# ------------------------------------------------------------------ control registers
c.text(1200, 200, 'CONTROL REGISTERS: FA01 show, FA02 draw, FA03 scroll x, FA04 scroll y')
E1 = c.add('ext_8_1', 1260, 300); E6 = c.add('ext_8_6', 1260, 440); E4 = c.add('ext_8_4', 1260, 800)
regs = {}
for name, kind, y in [('SHOW', 'reg_1', 260), ('DRAW', 'reg_1', 390), ('SCX', 'reg_6', 520), ('SCY', 'reg_6', 650)]:
    r = c.add(kind, 1400, y); k = c.add('clock', 1340, y + 70); regs[name] = r
    net(k.pin('out'), r.pin('clk'))
net(pDIN.pin('p'), E1.pin('in'), E6.pin('in'), E4.pin('in'), name='DIN', width=8)
net(E1.pin('out'), regs['SHOW'].pin('d'), regs['DRAW'].pin('d'), name='DIN0')
net(E6.pin('out'), regs['SCX'].pin('d'), regs['SCY'].pin('d'), name='DIN50', width=6)
for i, name in enumerate(['SHOW', 'DRAW', 'SCX', 'SCY']):
    net(DEC.pin('o%d' % (i + 1)), regs[name].pin('en'))

# ------------------------------------------------------------------ pixel clock (doubler) + scan counter
c.text(200, 1160, 'PIXEL CLOCK = CPU clock XOR the same clock through 3 buffers: a pulse on both edges = 2 pixels per CPU cycle')
ck = c.add('clock', 200, 1260); x = c.add('xor2', 560, 1260)
bufs = [c.add('buf', 330 + 80 * i, 1340) for i in range(3)]
net(ck.pin('out'), x.pin('a'), bufs[0].pin('in'))
net(bufs[0].pin('out'), bufs[1].pin('in')); net(bufs[1].pin('out'), bufs[2].pin('in')); net(bufs[2].pin('out'), x.pin('b'))
cnt = c.add('cnt_12', 800, 1200)
l0, u1 = c.add('const_1', 760, 1240, value=0), c.add('const_1', 760, 1280, value=1)
net(x.pin('out'), cnt.pin('clk'), oVC.pin('p'), name='PCLK')
net(l0.pin('out'), cnt.pin('load')); net(u1.pin('out'), cnt.pin('up'))
S3 = c.add('splitE', 1080, 1310, groups=[range(0, 6), range(6, 12)], incoming=12)  # t0 = X (bits 5-0), t1 = Y (bits 11-6)
net(cnt.pin('q'), S3.pin('c'), name='BEAM12', width=12)
fr = c.add('cnt_8', 800, 1480)
fl0, fu1 = c.add('const_1', 760, 1520, value=0), c.add('const_1', 760, 1560, value=1)
net(cnt.pin('carry'), fr.pin('clk'), name='WRAP')
net(fl0.pin('out'), fr.pin('load')); net(fu1.pin('out'), fr.pin('up'))
c.text(800, 1440, 'frame counter: +1 every time the scan wraps')

# ------------------------------------------------------------------ VRAM: dual port, 2 frames, scroll adders
c.text(1700, 140, 'VRAM 8K x 4: port A = CPU {draw frame, E000-EFFF}   port B = beam {show frame, y + scroll y, x + scroll x}')
E86 = c.add('ext_6_8', 1500, 1340)
XS = c.add('add_6', 1500, 1000); YS = c.add('add_6', 1500, 1160)
cx0, cy0 = c.add('const_1', 1440, 960, value=0), c.add('const_1', 1440, 1120, value=0)
SB = c.add('splitW', 1700, 1020, groups=[range(0, 6), range(6, 12), range(12, 13)], incoming=13)    # t0 xs, t1 ys, t2 SHOW
SA = c.add('splitW', 1700, 400, groups=[range(0, 12), range(12, 13)], incoming=13)                  # t0 VOFF, t1 DRAW
ram = c.add('ram', 1900, 300)
o1a, o1b = c.add('const_1', 1840, 400, value=1), c.add('const_1', 1840, 460, value=1)
z1 = c.add('const_1', 1840, 440, value=0); z2 = c.add('const_1', 1840, 520, value=0)
net(S3.pin('t0'), XS.pin('a'), oVX.pin('p'), name='X', width=6)
net(S3.pin('t1'), YS.pin('a'), oVY.pin('p'), E86.pin('in'), name='Y', width=6)
net(regs['SCX'].pin('q'), XS.pin('b'), name='SCX', width=6)
net(regs['SCY'].pin('q'), YS.pin('b'), name='SCY', width=6)
net(cx0.pin('out'), XS.pin('cin')); net(cy0.pin('out'), YS.pin('cin'))
net(XS.pin('out'), SB.pin('t0'), name='XS', width=6)
net(YS.pin('out'), SB.pin('t1'), name='YS', width=6)
net(regs['SHOW'].pin('q'), SB.pin('t2'), name='SHOW')
net(regs['DRAW'].pin('q'), SA.pin('t1'), name='DRAW')
net(S2.pin('t0'), SA.pin('t0'), name='VOFF', width=12)
net(SB.pin('c'), ram.pin('addrb'), name='RAMB_ADDR', width=13)
net(SA.pin('c'), ram.pin('addra'), name='RAMA_ADDR', width=13)
net(VWR.pin('out'), ram.pin('wea'), name='VWR')
net(DEC.pin('o7'), ram.pin('clear'), name='CLEAR')
kA = c.add('clock', 1840, 380); net(kA.pin('out'), ram.pin('clka'))
net(o1a.pin('out'), ram.pin('oea')); net(o1b.pin('out'), ram.pin('oeb'))
net(z1.pin('out'), ram.pin('web')); net(z2.pin('out'), ram.pin('clkb'))
net(E4.pin('out'), ram.pin('dina'), name='PIXIN', width=4)
net(ram.pin('doutb'), oVD.pin('p'), name='VDATA', width=4)

# ------------------------------------------------------------------ screen drive + read-back
vw = c.add('const_1', 2200, 640, value=1)
net(vw.pin('out'), oVW.pin('p'))
M1 = c.add('mux2_8', 1760, 1480); M2 = c.add('mux2_8', 1960, 1480)
net(pRAMB.pin('p'), M1.pin('in0'), name='RAMBYTE', width=8)
net(fr.pin('q'), M1.pin('in1'), name='FRAME', width=8)
net(RD0.pin('out'), M1.pin('sel'), name='RD0')
net(M1.pin('out'), M2.pin('in0'))
net(E86.pin('out'), M2.pin('in1'), name='BEAMLINE', width=8)
net(RD6.pin('out'), M2.pin('sel'), name='RD6')
net(M2.pin('out'), oOUT.pin('p'))
c.text(1500, 1400, 'READ-BACK  FA00 = frame counter   FA06 = beam line   else = RAMBYTE')

# ------------------------------------------------------------------ write GPU.circ = GPU chip + a test bench main
class Raw:
    def __init__(self, xml): self._x = xml
    def xml(self): return self._x

import re, subprocess
JAR = 'C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar'
CPU_BUILD = os.environ.get('LOGISIM_DUMP_DIR', '.')
OUT = os.path.join(HERE, 'GPU.circ')
gpu_xml = c.xml()
stub = Circ('main'); stub.comp(None, 400, 400, 'GPU')
write(OUT, [Raw(gpu_xml), stub])
dn = subprocess.run(['java', '-cp', JAR + ';' + CPU_BUILD, 'DumpNet', OUT], capture_output=True, text=True).stdout
box = None
for line in dn.splitlines():
    q = line.split('	')
    if q[0] == 'CIRCUIT': cur = q[1]
    if q[0] == 'COMP' and q[1] == 'GPU' and cur == 'main':
        bm = re.match(r'\((-?\d+),(-?\d+)\): (\d+)x(\d+)', q[4])
        ends = []
        for e in q[5:]:
            pt, w, kind = e.rsplit(':', 2); m = re.match(r'\((-?\d+),(-?\d+)\)', pt)
            ends.append((int(m[1]) - 400, int(m[2]) - 400, kind))
        box = (int(bm[1]) - 400, int(bm[2]) - 400, int(bm[3]), int(bm[4]), ends)
ins = sorted([e for e in box[4] if 'i' in e[2]], key=lambda e: (e[1], e[0])); outs = sorted([e for e in box[4] if 'o' in e[2]], key=lambda e: (e[1], e[0]))
names_in, names_out = ['ADDR', 'WE', 'DIN', 'RAMBYTE'], ['OUT', 'VX', 'VY', 'VDATA', 'VCLK', 'VWE']
pins = {n: (e[0], e[1], 'w') for n, e in zip(names_in, ins)}; pins.update({n: (e[0], e[1], 'e') for n, e in zip(names_out, outs)})
from gl import Part, Chip as Chip2
import gl
gl.INFO['gpubox'] = dict(lib=None, name='GPU', attrs={}, pins=pins, box=[box[0], box[1], box[2], box[3]])
m = Chip2('main')
g = m.add('gpubox', 900, 500)
mw = [m.input(300, 400 + 80 * i, n, w) for i, (n, w) in enumerate([('ADDR', 16), ('WE', 1), ('DIN', 8), ('RAMBYTE', 8)])]
mo = m.output(1500, 560, 'OUT', 8)
v = m.add('video', 1300, 400)
k0 = m.add('const_1', 1200, 300, value=0)
for pi, n in zip(mw, names_in): m.net(pi.pin('p'), g.pin(n))
m.net(g.pin('OUT'), mo.pin('p'))
for n, vp in [('VX', 'x'), ('VY', 'y'), ('VDATA', 'data'), ('VCLK', 'clk'), ('VWE', 'we')]: m.net(g.pin(n), v.pin(vp))
m.net(k0.pin('out'), v.pin('rst'))
m.text(300, 250, 'TEST BENCH: the GPU chip + its screen. Set ADDR / WE / DIN to write a pixel (E000+y*64+x) or a register (FA0x)')
write(OUT, [Raw(gpu_xml), Raw(m.xml())])
print('wrote', OUT, 'GPU box ports:', {n: (900 + p[0], 500 + p[1]) for n, p in pins.items()})
