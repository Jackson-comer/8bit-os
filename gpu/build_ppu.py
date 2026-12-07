# Builds PPU.circ - a 256x240, 16-colour tile PPU with a command ring in RAM (DMA), as its own Logisim file.
#   python build_ppu.py [--sprites N]
#
# The CPU only writes two registers and puts commands in normal RAM:
#   write FA00 TAIL (ring write pointer, 6 bits)    write FA01 RING base (RAM address bits 15-9)
#   read  FA00 HEAD (commands finished)  FA01 RING  FA02 STATUS (bit 0 = busy)  FA03 frame counter  FA04 beam line (0-239)
# The ring is 64 commands x 8 bytes at RING*512. The chip reads them itself (DMA_ADDR / DMA_REQ / DMA_DATA / DMA_ACK):
#   byte 0 = op, 1-7 = arguments (hi byte first)
#   1 TILES  src hi,lo  dst hi,lo  count hi,lo   copy bytes from RAM into tile pattern memory (2 pixels per byte, high nibble = left)
#   2 MAP    src hi,lo  dst hi,lo  count hi,lo   copy bytes into the 32x32 tile map (tile numbers, row by row)
#   3 FILL   value      dst hi,lo  count hi,lo   fill map entries with one tile number
#   4 PAL    index, R, G, B                      palette entry (4 bits each)
#   5 SPRITES src hi,lo dst count hi,lo          copy a sprite table (4 bytes per sprite: Y, tile, attr, X) starting at byte dst
#   6 SCROLL x, y                                background scroll (pixels, wraps at 256)
# Screen: 256 x 240, 12-bit colour from a 16-entry palette, 8x8 tiles (256 of them), a 32x32 scrolling tile map and
# sprites (8x8, tile 0 / colour 0 transparent, sprite 0 on top). The scan runs on a doubled pixel clock: one pixel per tick.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gl import Chip, Project

HERE = os.path.dirname(os.path.abspath(__file__))
NSPR = int(sys.argv[sys.argv.index('--sprites') + 1]) if '--sprites' in sys.argv else 8


def tidy(c, names):
    return c


# ============================================================================================ SCAN
def scan():
    c = Chip('SCAN'); n = c.net
    c.text(100, 120, 'PIXEL CLOCK = clock XOR the clock through 3 buffers (a pulse on both edges = 1 pixel per tick)')
    ck = c.add('clock', 140, 260); x = c.add('xor2', 700, 260)
    b = [c.add('buf', 360 + 110 * i, 380) for i in range(3)]
    n(ck.pin('out'), x.pin('a'), b[0].pin('in')); n(b[0].pin('out'), b[1].pin('in')); n(b[1].pin('out'), b[2].pin('in')); n(b[2].pin('out'), x.pin('b'))
    cnt = c.add('cnt_16f', 900, 200); fr = c.add('cnt_8', 900, 520)
    z = c.add('const_1', 820, 250, value=0); o = c.add('const_1', 820, 330, value=1)
    S = c.add('splitE', 1300, 340, groups=[range(0, 8), range(8, 16)], incoming=16)
    oX, oY, oP, oF = c.output(1600, 250, 'X', 8), c.output(1600, 330, 'Y', 8), c.output(1600, 410, 'PCLK'), c.output(1600, 490, 'FRAME', 8)
    n(x.pin('out'), cnt.pin('clk'), oP.pin('p'), name='PCLK')
    n(z.pin('out'), cnt.pin('load'), fr.pin('load')); n(o.pin('out'), cnt.pin('up'), fr.pin('up'), cnt.pin('en'), fr.pin('en'))
    n(cnt.pin('q'), S.pin('c'), name='PIXEL')
    n(S.pin('t0'), oX.pin('p'), name='X'); n(S.pin('t1'), oY.pin('p'), name='Y')
    n(cnt.pin('carry'), fr.pin('clk'), name='WRAP')
    n(fr.pin('q'), oF.pin('p'), name='FRAME')
    c.text(900, 160, 'pixel counter 0..61439: x = low byte, y = high byte (0..239)')
    c.text(900, 480, 'frame counter')
    return c


# ============================================================================================ BG
def bg():
    c = Chip('BG'); n = c.net
    iX, iY, iSX, iSY = [c.input(100, 100 + 80 * i, nm, 8) for i, nm in enumerate(['X', 'Y', 'SCX', 'SCY'])]
    iWA, iWD = c.input(100, 500, 'WADDR', 13), c.input(100, 580, 'WDATA', 8)
    iPW, iMW = c.input(100, 660, 'PAT_WE'), c.input(100, 740, 'MAP_WE')
    oC = c.output(2900, 700, 'COLOR', 4)
    c.text(300, 60, 'BACKGROUND: sx = x + scroll x, sy = y + scroll y  ->  tile map (sy/8, sx/8)  ->  pattern byte (tile, sy%8, sx%4)  ->  nibble')
    ck = c.add('clock', 200, 900)
    zero, one = c.add('const_1', 300, 980, value=0), c.add('const_1', 300, 1060, value=1)
    ax = c.add('add_8', 700, 300); ay = c.add('add_8', 700, 480)
    SXs = c.add('splitE', 900, 340, groups=[[0], [1, 2], range(3, 8)], incoming=8)       # t0 sx0, t1 sx[2:1], t2 sx[7:3]
    SYs = c.add('splitE', 900, 520, groups=[range(0, 3), range(3, 8)], incoming=8)       # t0 sy[2:0], t1 sy[7:3]
    MA = c.add('splitW', 1200, 400, groups=[range(0, 5), range(5, 10)], incoming=10)     # map address: t0 = column, t1 = row
    WA = c.add('splitE', 300, 400, groups=[range(0, 10), range(10, 13)], incoming=13)
    mp = c.add('ram_10_8', 1400, 200); pt = c.add('ram_13_8', 2000, 200)
    PA = c.add('splitW', 1900, 520, groups=[range(0, 2), range(2, 5), range(5, 13)], incoming=13)   # pattern address
    NB = c.add('splitE', 2400, 640, groups=[range(0, 4), range(4, 8)], incoming=8)       # t0 low nibble, t1 high nibble
    mx = c.add('mux2_4', 2700, 700)
    n(iX.pin('p'), ax.pin('a'), name='X', width=8); n(iSX.pin('p'), ax.pin('b'))
    n(iY.pin('p'), ay.pin('a')); n(iSY.pin('p'), ay.pin('b'))
    n(zero.pin('out'), ax.pin('cin'), ay.pin('cin'), mp.pin('web'), mp.pin('clkb'), pt.pin('web'), pt.pin('clkb'), name='ZERO')
    n(one.pin('out'), mp.pin('oea'), mp.pin('oeb'), pt.pin('oea'), pt.pin('oeb'), name='ONE')
    n(ax.pin('out'), SXs.pin('c'), name='SX', width=8); n(ay.pin('out'), SYs.pin('c'), name='SY', width=8)
    n(SXs.pin('t2'), MA.pin('t0')); n(SYs.pin('t1'), MA.pin('t1'))
    n(MA.pin('c'), mp.pin('addrb'), name='MAPADDR', width=10)
    n(iWA.pin('p'), WA.pin('c'), pt.pin('addra'), name='WADDR', width=13)
    n(WA.pin('t0'), mp.pin('addra'))
    n(iWD.pin('p'), mp.pin('dina'), pt.pin('dina'), name='WDATA', width=8)
    n(iMW.pin('p'), mp.pin('wea')); n(iPW.pin('p'), pt.pin('wea'))
    n(ck.pin('out'), mp.pin('clka'), pt.pin('clka'), name='CK')
    n(mp.pin('doutb'), PA.pin('t2'), name='TILE', width=8)
    n(SXs.pin('t1'), PA.pin('t0')); n(SYs.pin('t0'), PA.pin('t1'))
    n(PA.pin('c'), pt.pin('addrb'), name='PATADDR', width=13)
    n(pt.pin('doutb'), NB.pin('c'), name='BYTE', width=8)
    n(NB.pin('t1'), mx.pin('in0')); n(NB.pin('t0'), mx.pin('in1'))
    n(SXs.pin('t0'), mx.pin('sel'), name='SX0')
    n(mx.pin('out'), oC.pin('p'), name='COLOR', width=4)
    return c


# ============================================================================================ SPRITE
def sprite():
    c = Chip('SPRITE'); n = c.net
    iX, iY = c.input(100, 100, 'X', 8), c.input(100, 180, 'Y', 8)
    iWA, iWD = c.input(100, 260, 'WADDR', 13), c.input(100, 340, 'WDATA', 8)
    iPW, iSW, iID = c.input(100, 420, 'PAT_WE'), c.input(100, 500, 'SPR_WE'), c.input(100, 580, 'ID', 3)
    oC, oH = c.output(3300, 600, 'COLOR', 4), c.output(3300, 700, 'HIT')
    c.text(300, 60, 'SPRITE: registers Y, tile, X written from the sprite table;  dx = x - X, dy = y - Y;  visible when both < 8 and the pixel is not colour 0')
    ck = c.add('clock', 200, 900)
    zero, one = c.add('const_1', 300, 980, value=0), c.add('const_1', 300, 1060, value=1)
    WS = c.add('splitE', 300, 340, groups=[range(0, 2), range(2, 5), range(5, 13)], incoming=13)   # t0 field, t1 sprite number, t2 unused
    cid = c.add('cmp_3', 600, 460); and1 = c.add('and2', 800, 460)
    dc = c.add('dec2', 1000, 440)
    rSY, rST, rSX = c.add('reg_8', 1300, 100), c.add('reg_8', 1300, 300), c.add('reg_8', 1300, 500)
    sx_, sy_ = c.add('sub_8', 1700, 200), c.add('sub_8', 1700, 400)
    DX = c.add('splitE', 1900, 240, groups=[[0], [1, 2], range(3, 8)], incoming=8)       # t0 dx0, t1 dx[2:1], t2 dx[7:3]
    DY = c.add('splitE', 1900, 440, groups=[range(0, 3), range(3, 8)], incoming=8)       # t0 dy[2:0], t1 dy[7:3]
    zx, zy = c.add('const_5', 2100, 300, value=0), c.add('const_5', 2100, 500, value=0)
    ix, iy = c.add('cmp_5', 2300, 280), c.add('cmp_5', 2300, 480)
    PA = c.add('splitW', 2000, 640, groups=[range(0, 2), range(2, 5), range(5, 13)], incoming=13)
    pt = c.add('ram_13_8', 2300, 700)
    NB = c.add('splitE', 2700, 840, groups=[range(0, 4), range(4, 8)], incoming=8)
    mx = c.add('mux2_4', 2900, 900)
    z4 = c.add('const_4', 2800, 1100, value=0); nz = c.add('cmp_4', 3100, 1100)
    hit = c.add('and3', 3200, 1300)
    n(iX.pin('p'), sx_.pin('a'), name='X', width=8); n(rSX.pin('q'), sx_.pin('b'), name='SXR', width=8)
    n(iY.pin('p'), sy_.pin('a'), name='Y', width=8); n(rSY.pin('q'), sy_.pin('b'), name='SYR', width=8)
    n(iWA.pin('p'), WS.pin('c'), pt.pin('addra'), name='WADDR', width=13)
    n(iWD.pin('p'), rSY.pin('d'), rST.pin('d'), rSX.pin('d'), pt.pin('dina'), name='WDATA', width=8)
    n(WS.pin('t1'), cid.pin('a'), name='SPRNO', width=3); n(iID.pin('p'), cid.pin('b'))
    n(cid.pin('eq'), and1.pin('a')); n(iSW.pin('p'), and1.pin('b'))
    n(and1.pin('out'), dc.pin('en'), name='MINE')
    n(WS.pin('t0'), dc.pin('sel'), name='FIELD', width=2)
    n(dc.pin('o0'), rSY.pin('en')); n(dc.pin('o1'), rST.pin('en')); n(dc.pin('o3'), rSX.pin('en'))
    n(ck.pin('out'), rSY.pin('clk'), rST.pin('clk'), rSX.pin('clk'), pt.pin('clka'), name='CK')
    n(zero.pin('out'), pt.pin('web'), pt.pin('clkb'), sx_.pin('cin'), sy_.pin('cin'), name='ZERO'); n(one.pin('out'), pt.pin('oea'), pt.pin('oeb'), name='ONE')
    n(iPW.pin('p'), pt.pin('wea'))
    n(sx_.pin('out'), DX.pin('c'), name='DX', width=8); n(sy_.pin('out'), DY.pin('c'), name='DY', width=8)
    n(DX.pin('t2'), ix.pin('a')); n(zx.pin('out'), ix.pin('b'))
    n(DY.pin('t1'), iy.pin('a')); n(zy.pin('out'), iy.pin('b'))
    n(DX.pin('t1'), PA.pin('t0')); n(DY.pin('t0'), PA.pin('t1')); n(rST.pin('q'), PA.pin('t2'), name='TILE', width=8)
    n(PA.pin('c'), pt.pin('addrb'), name='PATADDR', width=13)
    n(pt.pin('doutb'), NB.pin('c'), name='BYTE', width=8)
    n(NB.pin('t1'), mx.pin('in0')); n(NB.pin('t0'), mx.pin('in1')); n(DX.pin('t0'), mx.pin('sel'), name='DX0')
    n(mx.pin('out'), nz.pin('a'), oC.pin('p'), name='COLOR', width=4); n(z4.pin('out'), nz.pin('b'))
    n(ix.pin('eq'), hit.pin('a'), name='INX'); n(iy.pin('eq'), hit.pin('b'), name='INY'); n(nz.pin('gt'), hit.pin('c'), name='SOLID')
    n(hit.pin('out'), oH.pin('p'), name='HIT')
    return c


# ============================================================================================ PAL
def pal():
    c = Chip('PAL'); n = c.net
    iI, iPI, iPR, iPW = c.input(100, 100, 'IDX', 4), c.input(100, 180, 'PAL_IDX', 4), c.input(100, 260, 'PAL_RGB', 12), c.input(100, 340, 'PAL_WE')
    oR = c.output(900, 300, 'RGB', 12)
    c.text(300, 60, 'PALETTE: 16 x 12-bit (RGB 4-4-4), written by the PAL command, read by the pixel colour')
    ck = c.add('clock', 200, 500); one = c.add('const_1', 200, 600, value=1); zero = c.add('const_1', 200, 680, value=0)
    r = c.add('ram_4_12', 500, 150)
    n(iPI.pin('p'), r.pin('addra')); n(iPR.pin('p'), r.pin('dina')); n(iPW.pin('p'), r.pin('wea')); n(ck.pin('out'), r.pin('clka'))
    n(iI.pin('p'), r.pin('addrb')); n(one.pin('out'), r.pin('oea'), r.pin('oeb')); n(zero.pin('out'), r.pin('web'), r.pin('clkb'))
    n(r.pin('doutb'), oR.pin('p'))
    return c


# ============================================================================================ PRIO
def prio(nspr):
    c = Chip('PRIO'); n = c.net
    iB = c.input(100, 100, 'BG', 4)
    iC = [c.input(100, 180 + 80 * i, 'C%d' % i, 4) for i in range(nspr)]
    iH = [c.input(100, 180 + 80 * nspr + 80 * i, 'H%d' % i) for i in range(nspr)]
    oI = c.output(300 + 260 * (nspr + 1), 300, 'IDX', 4)
    c.text(300, 60, 'PRIORITY: the first sprite that hits wins (sprite 0 on top), else the background colour')
    m = [c.add('mux2_4', 400 + 260 * (nspr - 1 - s), 300 + 40 * s) for s in range(nspr)]      # m[s] = hit s ? colour s : m[s+1]
    n(iB.pin('p'), m[nspr - 1].pin('in0'))
    for s in range(nspr):
        n(iC[s].pin('p'), m[s].pin('in1')); n(iH[s].pin('p'), m[s].pin('sel'))
        if s: n(m[s].pin('out'), m[s - 1].pin('in0'))
    n(m[0].pin('out'), oI.pin('p'))
    return c


# ============================================================================================ CPUIF
def cpuif():
    c = Chip('CPUIF'); n = c.net
    iA, iW, iD, iR = c.input(100, 100, 'ADDR', 16), c.input(100, 180, 'WE'), c.input(100, 260, 'DIN', 8), c.input(100, 340, 'RAMBYTE', 8)
    iH, iB, iF, iY = c.input(100, 420, 'HEAD', 6), c.input(100, 500, 'BUSY'), c.input(100, 580, 'FRAME', 8), c.input(100, 660, 'Y', 8)
    oO, oT, oRB = c.output(2600, 200, 'OUT', 8), c.output(2600, 300, 'TAIL', 6), c.output(2600, 400, 'RB', 7)
    c.text(300, 60, 'CPU SIDE: write FA00 = TAIL, FA01 = ring base;  read FA00 HEAD, FA01 RING, FA02 BUSY, FA03 frame, FA04 beam line;  other reads pass RAMBYTE')
    ck = c.add('clock', 200, 900)
    AS = c.add('splitE', 300, 300, groups=[range(0, 8), range(8, 16)], incoming=16)       # t0 low byte, t1 high byte
    cF = c.add('cmp_8', 700, 200); kF = c.add('const_8', 600, 190, value=0xFA)
    c0 = c.add('cmp_8', 700, 360); k0 = c.add('const_8', 600, 350, value=0)
    c1 = c.add('cmp_8', 700, 520); k1 = c.add('const_8', 600, 510, value=1)
    wT = c.add('and3', 1000, 360); wR = c.add('and3', 1000, 520)
    eT = c.add('ext_8_6', 1000, 700); eR = c.add('ext_8_7', 1000, 800)
    rT = c.add('reg_6', 1300, 620); rR = c.add('reg_7', 1300, 760)
    sel = c.add('ext_8_3', 1000, 960)
    eH = c.add('ext_6_8', 1300, 1100); eRB = c.add('ext_7_8', 1300, 1200); eB = c.add('ext_1_8', 1300, 1300)
    z8 = c.add('const_8', 1300, 1450, value=0)
    m8 = c.add('mux8_8', 1800, 1250); m2 = c.add('mux2_8', 2200, 300)
    n(iA.pin('p'), AS.pin('c')); n(AS.pin('t1'), cF.pin('b'), name='HI', width=8); n(kF.pin('out'), cF.pin('a'))
    n(AS.pin('t0'), c0.pin('b'), c1.pin('b'), sel.pin('in'), name='LO', width=8)
    n(k0.pin('out'), c0.pin('a')); n(k1.pin('out'), c1.pin('a'))
    n(cF.pin('eq'), wT.pin('a'), wR.pin('a'), m2.pin('sel'), name='isFA')
    n(iW.pin('p'), wT.pin('b'), wR.pin('b'), name='WE')
    n(c0.pin('eq'), wT.pin('c')); n(c1.pin('eq'), wR.pin('c'))
    n(iD.pin('p'), eT.pin('in'), eR.pin('in'), name='DIN', width=8)
    n(eT.pin('out'), rT.pin('d')); n(eR.pin('out'), rR.pin('d'))
    n(wT.pin('out'), rT.pin('en'), name='wrTAIL'); n(wR.pin('out'), rR.pin('en'), name='wrRB')
    n(ck.pin('out'), rT.pin('clk'), rR.pin('clk'), name='CK')
    n(rT.pin('q'), oT.pin('p'), name='TAIL', width=6); n(rR.pin('q'), oRB.pin('p'), eRB.pin('in'), name='RB', width=7)
    n(iH.pin('p'), eH.pin('in')); n(iB.pin('p'), eB.pin('in'))
    n(eH.pin('out'), m8.pin('in0')); n(eRB.pin('out'), m8.pin('in1')); n(eB.pin('out'), m8.pin('in2'))
    n(iF.pin('p'), m8.pin('in3')); n(iY.pin('p'), m8.pin('in4'))
    n(z8.pin('out'), m8.pin('in5'), m8.pin('in6'), m8.pin('in7'))
    n(sel.pin('out'), m8.pin('sel'), name='RSEL', width=3)
    n(m8.pin('out'), m2.pin('in1'), name='FAREAD', width=8); n(iR.pin('p'), m2.pin('in0'))
    n(m2.pin('out'), oO.pin('p'))
    return c


# ============================================================================================ CMD
def cmd():
    c = Chip('CMD'); n = c.net
    iT, iRB, iDD, iAK = c.input(100, 100, 'TAIL', 6), c.input(100, 180, 'RB', 7), c.input(100, 260, 'DMA_DATA', 8), c.input(100, 340, 'DMA_ACK')
    outs = [('HEAD', 6), ('BUSY', 1), ('DMA_ADDR', 16), ('DMA_REQ', 1), ('WDATA', 8), ('WADDR', 13), ('PAT_WE', 1), ('MAP_WE', 1), ('SPR_WE', 1),
            ('PAL_WE', 1), ('PAL_IDX', 4), ('PAL_RGB', 12), ('SCX', 8), ('SCY', 8)]
    O = {nm: c.output(4800, 150 + 90 * i, nm, w) for i, (nm, w) in enumerate(outs)}
    c.text(300, 40, 'COMMAND PROCESSOR: IDLE -> FETCH (8 bytes of the command at RING + HEAD*8) -> EXEC -> COPY (src -> memory) -> END (HEAD + 1)')
    ck = c.add('clock', 250, 520); one = c.add('const_1', 250, 620, value=1); zero = c.add('const_1', 250, 720, value=0)
    # ---- state: one flip-flop per state (IDLE = none of them)
    sF, sE, sC, sN = [c.add('reg_1', 600 + 200 * i, 120) for i in range(4)]
    busys = c.add('or4', 1400, 320); idle = c.add('not', 1550, 320)
    head = c.add('cnt_6', 600, 650); kc = c.add('cnt_3', 600, 1000)
    hc = c.add('cmp_6', 1000, 700); ht = c.add('not', 1150, 700)
    k7 = c.add('cmp_3', 1000, 1100); kk = c.add('const_3', 900, 1090, value=7)
    fadv = c.add('and2', 1200, 1100); fend = c.add('and2', 1400, 1100); nfend = c.add('not', 1550, 1100)
    # ---- the 8 fetched command bytes
    dk = c.add('dec3', 600, 1400)
    C = [c.add('reg_8', 800 + 150 * i, 1300) for i in range(8)]
    ops = c.add('splitE', 2100, 1450, groups=[range(0, 3), range(3, 8)], incoming=8)
    od = c.add('dec3', 2300, 1450)
    iscopy = c.add('or4', 2700, 1600); ncopy = c.add('not', 2850, 1600)
    # ---- copy engine: src / dst / count counters
    SA = c.add('splitW', 700, 1900, groups=[range(0, 8), range(8, 16)], incoming=16)
    DA = c.add('splitW', 700, 2200, groups=[range(0, 8), range(8, 16)], incoming=16)
    LA = c.add('splitW', 700, 2500, groups=[range(0, 8), range(8, 16)], incoming=16)
    src, dst, cnt = c.add('cnt_16', 1000, 1800), c.add('cnt_16', 1000, 2150), c.add('cnt_16', 1000, 2500)
    z16 = c.add('const_16', 850, 2650, value=0)
    done = c.add('cmp_16', 1600, 2600); ndone = c.add('not', 1750, 2600)
    ecopy = c.add('and2', 2000, 1900); advc = c.add('or2', 2000, 2100); cpy = c.add('and3', 2200, 2300)
    # ---- state transitions
    a1 = c.add('and2', 2700, 150); a2 = c.add('and2', 2700, 250); fn = c.add('or2', 2900, 200)
    a3 = c.add('and2', 2700, 400); cn = c.add('or2', 2900, 400)
    a4 = c.add('and2', 2700, 550); a5 = c.add('and2', 2700, 650); en_ = c.add('or2', 2900, 600)
    nop3 = c.add('not', 2700, 800); r1 = c.add('and3', 2900, 800); req = c.add('or2', 3100, 800)
    busy = c.add('or2', 3100, 400)
    # ---- outputs
    RA = c.add('splitW', 2900, 2000, groups=[range(0, 3), range(3, 9), range(9, 16)], incoming=16)
    mA = c.add('mux2_16', 3300, 2000)
    mD = c.add('mux2_8', 3300, 2400)
    WA = c.add('splitE', 3000, 2600, groups=[range(0, 13), range(13, 16)], incoming=16)
    pw = c.add('and2', 3500, 1000); mo = c.add('or2', 3300, 1100); mw = c.add('and2', 3500, 1100); sw = c.add('and2', 3500, 1200)
    plw = c.add('and2', 3500, 1300); scw = c.add('and2', 3500, 1400)
    C1s = c.add('ext_8_4', 3700, 1550)
    C2s, C3s, C4s = c.add('ext_8_4', 3500, 1700), c.add('ext_8_4', 3500, 1850), c.add('ext_8_4', 3500, 2000)
    PR = c.add('splitW', 3900, 1850, groups=[range(0, 4), range(4, 8), range(8, 12)], incoming=12)
    rx, ry = c.add('reg_8', 4100, 1400), c.add('reg_8', 4100, 1600)
    # ============ nets
    n(ck.pin('out'), *[r.pin('clk') for r in (sF, sE, sC, sN)], head.pin('clk'), kc.pin('clk'), *[r.pin('clk') for r in C],
      src.pin('clk'), dst.pin('clk'), cnt.pin('clk'), rx.pin('clk'), ry.pin('clk'), name='CK')
    n(one.pin('out'), *[r.pin('en') for r in (sF, sE, sC, sN)], od.pin('en'), head.pin('up'), kc.pin('up'), src.pin('up'), dst.pin('up'), cnt.pin('up'), name='ONE')
    n(zero.pin('out'), head.pin('load'), kc.pin('load'), name='ZERO')
    # one-hot state registers
    n(fn.pin('out'), sF.pin('d')); n(fend.pin('out'), sE.pin('d'), nfend.pin('in'), name='FEND'); n(cn.pin('out'), sC.pin('d')); n(en_.pin('out'), sN.pin('d'))
    n(sF.pin('q'), busys.pin('a'), fadv.pin('a'), a2.pin('a'), req.pin('a'), mA.pin('sel'), name='ST_FETCH')
    n(sE.pin('q'), busys.pin('b'), ecopy.pin('a'), a4.pin('a'), plw.pin('a'), scw.pin('a'), name='ST_EXEC')
    n(sC.pin('q'), busys.pin('c'), a3.pin('a'), a5.pin('a'), r1.pin('a'), cpy.pin('a'), name='ST_COPY')
    n(sN.pin('q'), busys.pin('d'), head.pin('en'), name='ST_END')
    n(busys.pin('out'), idle.pin('in'), busy.pin('b'), name='BUSYST')
    # fetch: HEAD pointer, byte index k, compare with TAIL
    n(head.pin('q'), hc.pin('a'), RA.pin('t1'), O['HEAD'].pin('p'), name='HEAD', width=6); n(iT.pin('p'), hc.pin('b'), name='TAIL', width=6)
    n(hc.pin('eq'), ht.pin('in')); n(ht.pin('out'), a1.pin('b'), busy.pin('a'), name='HT')
    n(idle.pin('out'), a1.pin('a'), name='IDLE')
    n(kc.pin('q'), k7.pin('a'), dk.pin('sel'), RA.pin('t0'), name='K', width=3); n(kk.pin('out'), k7.pin('b'))
    n(iAK.pin('p'), fadv.pin('b'), advc.pin('b'), name='ACK')
    n(fadv.pin('out'), fend.pin('a'), kc.pin('en'), dk.pin('en'), name='FADV'); n(k7.pin('eq'), fend.pin('b'), name='K7')
    n(nfend.pin('out'), a2.pin('b'))
    n(a1.pin('out'), fn.pin('a')); n(a2.pin('out'), fn.pin('b'))
    # command bytes
    for i in range(8): n(dk.pin('o%d' % i), C[i].pin('en'))
    n(iDD.pin('p'), *[r.pin('d') for r in C], mD.pin('in0'), name='DMA_DATA', width=8)
    n(C[0].pin('q'), ops.pin('c'), name='C0', width=8); n(ops.pin('t0'), od.pin('sel'), name='OP', width=3)
    n(od.pin('o1'), iscopy.pin('a'), pw.pin('b'), name='OP_TILES'); n(od.pin('o2'), iscopy.pin('b'), mo.pin('a'), name='OP_MAP')
    n(od.pin('o3'), iscopy.pin('c'), advc.pin('a'), nop3.pin('in'), mo.pin('b'), mD.pin('sel'), name='OP_FILL')
    n(od.pin('o4'), plw.pin('b'), name='OP_PAL'); n(od.pin('o5'), iscopy.pin('d'), sw.pin('b'), name='OP_SPR'); n(od.pin('o6'), scw.pin('b'), name='OP_SCROLL')
    n(iscopy.pin('out'), ecopy.pin('b'), ncopy.pin('in'), name='ISCOPY'); n(ncopy.pin('out'), a4.pin('b'))
    # copy engine
    n(C[1].pin('q'), SA.pin('t1'), mD.pin('in1'), C1s.pin('in'), rx.pin('d'), name='C1', width=8); n(C[2].pin('q'), SA.pin('t0'), ry.pin('d'), C2s.pin('in'), name='C2', width=8)
    n(C[3].pin('q'), DA.pin('t1'), C3s.pin('in'), name='C3', width=8); n(C[4].pin('q'), DA.pin('t0'), C4s.pin('in'), name='C4', width=8)
    n(C[5].pin('q'), LA.pin('t1'), name='C5', width=8); n(C[6].pin('q'), LA.pin('t0'), name='C6', width=8)
    n(SA.pin('c'), src.pin('d'), name='SRC_LOAD', width=16); n(DA.pin('c'), dst.pin('d'), name='DST_LOAD', width=16)
    n(z16.pin('out'), cnt.pin('d'))
    n(ecopy.pin('out'), src.pin('load'), dst.pin('load'), cnt.pin('load'), cn.pin('a'), name='ECOPY')
    n(cnt.pin('q'), done.pin('a'), name='COUNT', width=16); n(LA.pin('c'), done.pin('b'), name='LEN', width=16)
    n(done.pin('eq'), ndone.pin('in'), a5.pin('b'), name='DONE'); n(ndone.pin('out'), cpy.pin('c'), r1.pin('c'), a3.pin('b'), name='NDONE')
    n(advc.pin('out'), cpy.pin('b')); n(cpy.pin('out'), src.pin('en'), dst.pin('en'), cnt.pin('en'), pw.pin('a'), mw.pin('a'), sw.pin('a'), name='CPY')
    n(a3.pin('out'), cn.pin('b')); n(a4.pin('out'), en_.pin('a')); n(a5.pin('out'), en_.pin('b'))
    n(nop3.pin('out'), r1.pin('b')); n(r1.pin('out'), req.pin('b')); n(req.pin('out'), O['DMA_REQ'].pin('p'), name='REQ')
    n(busy.pin('out'), O['BUSY'].pin('p'))
    # outputs
    n(src.pin('q'), mA.pin('in0'), name='SRC', width=16); n(iRB.pin('p'), RA.pin('t2'), name='RB', width=7)
    n(RA.pin('c'), mA.pin('in1'), name='RINGADDR', width=16); n(mA.pin('out'), O['DMA_ADDR'].pin('p'))
    n(mD.pin('out'), O['WDATA'].pin('p'), name='WDATA', width=8)
    n(dst.pin('q'), WA.pin('c'), name='DST', width=16); n(WA.pin('t0'), O['WADDR'].pin('p'), name='WADDR', width=13)
    n(pw.pin('out'), O['PAT_WE'].pin('p')); n(mo.pin('out'), mw.pin('b')); n(mw.pin('out'), O['MAP_WE'].pin('p')); n(sw.pin('out'), O['SPR_WE'].pin('p'))
    n(plw.pin('out'), O['PAL_WE'].pin('p'))
    n(C1s.pin('out'), O['PAL_IDX'].pin('p'))
    n(C2s.pin('out'), PR.pin('t2')); n(C3s.pin('out'), PR.pin('t1')); n(C4s.pin('out'), PR.pin('t0')); n(PR.pin('c'), O['PAL_RGB'].pin('p'), name='PALRGB', width=12)
    n(scw.pin('out'), rx.pin('en'), ry.pin('en'), name='SCROLLW')
    n(rx.pin('q'), O['SCX'].pin('p')); n(ry.pin('q'), O['SCY'].pin('p'))
    return c


# ============================================================================================ GPU (top) + test bench
def gpu(P, nspr):
    g = Chip('GPU'); n = g.net
    ins = [('ADDR', 16), ('WE', 1), ('DIN', 8), ('RAMBYTE', 8), ('DMA_DATA', 8), ('DMA_ACK', 1)]
    I = {nm: g.input(100, 200 + 100 * i, nm, w) for i, (nm, w) in enumerate(ins)}
    outs = [('OUT', 8), ('DMA_ADDR', 16), ('DMA_REQ', 1), ('VX', 8), ('VY', 8), ('VDATA', 12), ('VCLK', 1), ('VWE', 1)]
    X0 = 3800 + 0 * nspr
    O = {nm: g.output(X0, 200 + 100 * i, nm, w) for i, (nm, w) in enumerate(outs)}
    g.text(300, 60, 'PPU: 256x240, 16 colours from a palette, tile map + %d sprites, commands read from a ring in RAM (DMA)' % nspr)
    ci = P.instance(g, 'CPUIF', 500, 300); cm = P.instance(g, 'CMD', 500, 1100)
    sc = P.instance(g, 'SCAN', 1300, 300); b = P.instance(g, 'BG', 1300, 800); pl = P.instance(g, 'PAL', 1300, 1500)
    sp = [P.instance(g, 'SPRITE', 2000 + 500 * (i % 2), 300 + 600 * (i // 2)) for i in range(nspr)]
    pr = P.instance(g, 'PRIO', 3300, 900)
    idc = [g.add('const_3', 1950 + 500 * (i % 2), 250 + 600 * (i // 2), value=i) for i in range(nspr)]
    vw = g.add('const_1', 3500, 1700, value=1)
    n(I['ADDR'].pin('p'), ci.pin('ADDR')); n(I['WE'].pin('p'), ci.pin('WE')); n(I['DIN'].pin('p'), ci.pin('DIN')); n(I['RAMBYTE'].pin('p'), ci.pin('RAMBYTE'))
    n(ci.pin('OUT'), O['OUT'].pin('p'))
    n(ci.pin('TAIL'), cm.pin('TAIL'), name='TAIL'); n(ci.pin('RB'), cm.pin('RB'), name='RING'); n(cm.pin('HEAD'), ci.pin('HEAD'), name='HEAD'); n(cm.pin('BUSY'), ci.pin('BUSY'), name='BUSY')
    n(sc.pin('FRAME'), ci.pin('FRAME'), name='FRAME')
    n(sc.pin('X'), b.pin('X'), O['VX'].pin('p'), *[s_.pin('X') for s_ in sp], name='X')
    n(sc.pin('Y'), ci.pin('Y'), b.pin('Y'), O['VY'].pin('p'), *[s_.pin('Y') for s_ in sp], name='Y')
    n(sc.pin('PCLK'), O['VCLK'].pin('p'), name='PCLK')
    n(I['DMA_DATA'].pin('p'), cm.pin('DMA_DATA')); n(I['DMA_ACK'].pin('p'), cm.pin('DMA_ACK'))
    n(cm.pin('DMA_ADDR'), O['DMA_ADDR'].pin('p')); n(cm.pin('DMA_REQ'), O['DMA_REQ'].pin('p'))
    n(cm.pin('WDATA'), b.pin('WDATA'), *[s_.pin('WDATA') for s_ in sp], name='WDATA')
    n(cm.pin('WADDR'), b.pin('WADDR'), *[s_.pin('WADDR') for s_ in sp], name='WADDR')
    n(cm.pin('PAT_WE'), b.pin('PAT_WE'), *[s_.pin('PAT_WE') for s_ in sp], name='PAT_WE')
    n(cm.pin('MAP_WE'), b.pin('MAP_WE'), name='MAP_WE'); n(cm.pin('SPR_WE'), *[s_.pin('SPR_WE') for s_ in sp], name='SPR_WE')
    n(cm.pin('PAL_WE'), pl.pin('PAL_WE')); n(cm.pin('PAL_IDX'), pl.pin('PAL_IDX')); n(cm.pin('PAL_RGB'), pl.pin('PAL_RGB'))
    n(cm.pin('SCX'), b.pin('SCX')); n(cm.pin('SCY'), b.pin('SCY'))
    n(b.pin('COLOR'), pr.pin('BG'))
    for i, s_ in enumerate(sp):
        n(s_.pin('COLOR'), pr.pin('C%d' % i)); n(s_.pin('HIT'), pr.pin('H%d' % i)); n(idc[i].pin('out'), s_.pin('ID'))
    n(pr.pin('IDX'), pl.pin('IDX'), name='COLOUR'); n(pl.pin('RGB'), O['VDATA'].pin('p'))
    n(vw.pin('out'), O['VWE'].pin('p'))
    return g


def bench(P):
    m = Chip('main'); n = m.net
    ins = [('ADDR', 16), ('WE', 1), ('DIN', 8), ('RAMBYTE', 8)]
    I = {nm: m.input(300, 400 + 100 * i, nm, w) for i, (nm, w) in enumerate(ins)}
    oO = m.output(1700, 400, 'OUT', 8)
    g = P.instance(m, 'GPU', 900, 450)
    ram = m.add('ram_16_8', 1100, 1000)
    vid = m.add('video256', 2000, 800); rst = m.add('const_1', 1700, 700, value=0)
    one, zero = m.add('const_1', 900, 1700, value=1), m.add('const_1', 900, 1800, value=0)
    m.text(300, 250, 'TEST BENCH: the PPU, a system RAM it reads commands/tiles from (DMA), and the screen.  Put the ring at RING*512, write TAIL (FA00).')
    for nm, _ in ins: n(I[nm].pin('p'), g.pin(nm))
    n(g.pin('OUT'), oO.pin('p'))
    n(g.pin('DMA_ADDR'), ram.pin('addrb'), name='DMA_ADDR'); n(ram.pin('doutb'), g.pin('DMA_DATA'), name='DMA_DATA')
    n(g.pin('DMA_REQ'), g.pin('DMA_ACK'), name='REQ=ACK')
    n(g.pin('VX'), vid.pin('x')); n(g.pin('VY'), vid.pin('y')); n(g.pin('VDATA'), vid.pin('data')); n(g.pin('VCLK'), vid.pin('clk')); n(g.pin('VWE'), vid.pin('we'))
    n(rst.pin('out'), vid.pin('rst'))
    n(one.pin('out'), ram.pin('oea'), ram.pin('oeb')); n(zero.pin('out'), ram.pin('wea'), ram.pin('web'), ram.pin('clka'), ram.pin('clkb'))
    return m


if __name__ == '__main__':
    P = Project(os.path.join(HERE, 'PPU.circ'))
    for ch in (scan(), bg(), sprite(), pal(), prio(NSPR), cpuif(), cmd()): P.add(ch)
    P.add(gpu(P, NSPR))
    P.write(bench(P))
    print('wrote', P.path)
