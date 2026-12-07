# Builds GPU.circ: a 64x64, 16-colour graphics chip for the 8-bit computer, as its own Logisim file.
#   python build_gpu.py [probe.txt]     (two passes: the second uses Logisim's real box port positions)
#
# CPU side (plugs onto the RAM bus like TIMER/RTC; the CPU is not touched):
#   write E000-EFFF        pixel (y*64 + x) = low 4 bits (XTerm16 colour) into the DRAW frame of the VRAM
#   write FA01 / FA02      SHOW frame / DRAW frame (0 or 1)          write FA03 / FA04   scroll X / scroll Y
#   write FA05             clear the collision flags                  write FA07          clear all VRAM (instant)
#   sprite s (0..3) at FA10 + 16*s:  +0 X  +1 Y (8-bit, wrap: 250 = 6 left/up of the edge)  +2 colour (0 = off)
#                                    +8..+F pattern rows 0..7 (bit 7 = left pixel)
#   read FA00 frame counter   FA05 collision flags (bit s = sprite s touched a non-black background pixel)
#   read FA06 scan line (beam Y)          any other address: passed through from RAMBYTE
# Screen side: a scan counter runs on a doubled pixel clock (XOR + delay line = 2 pixels per CPU cycle) and pours
#   (VRAM pixel at scroll offset, sprites on top) into an RGB Video: one full frame every 2048 CPU cycles.
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from circlib import Circ, write

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'GPU.circ')
PROBE = sys.argv[1] if len(sys.argv) > 1 else None

def reg(c, x, y, w, clock=True):
    c.comp(5, x, y, 'Register', width=w, appearance='logisim_evolution')
    if clock: c.comp(0, x - 10, y + 70, 'Clock', appearance='NewPins'); c.path((x - 10, y + 70), (x, y + 70))

# ------------------------------------------------------------------ CLK2: pixel clock = CPU clock doubled
k = Circ('CLK2')
k.comp(0, 100, 100, 'Clock', appearance='NewPins')
k.path((100, 100), (120, 100), (120, 90), (260, 90))
k.path((120, 100), (120, 140), (140, 140))
for x in (160, 200, 240): k.comp(1, x, 140, 'Buffer')
k.path((160, 140), (180, 140)); k.path((200, 140), (220, 140)); k.path((240, 140), (250, 140), (250, 110), (260, 110))
k.comp(1, 300, 100, 'XOR Gate', size=30)
k.pin(400, 100, 'PCLK', out=True); k.path((300, 100), (400, 100))
k.comp(0, 380, 200, 'Constant'); k.pin(400, 200, 'ONE', out=True); k.path((380, 200), (400, 200))
k.text(220, 40, 'clock XOR (clock delayed by 3 buffers) = a short pulse on both clock edges = 2 pixel clocks per CPU cycle')

# ------------------------------------------------------------------ SCAN: beam position + frame counter
s = Circ('SCAN')
s.pin(100, 280, 'PCLK')
s.comp(5, 200, 200, 'Counter', width=12, max='0xfff', appearance='logisim_evolution')
s.path((100, 280), (150, 280), (200, 280))
s.comp(0, 190, 230, 'Constant', value='0x0'); s.path((190, 230), (200, 230))
s.comp(0, 190, 270, 'Constant'); s.path((190, 270), (200, 270))
s.split(410, 310, 12, [range(0, 6), range(6, 12)]); s.path((390, 310), (410, 310))
s.pin(600, 290, 'X', 6, out=True); s.path((430, 290), (600, 290))
s.pin(600, 300, 'Y', 6, out=True); s.path((430, 300), (600, 300))
s.comp(5, 200, 400, 'Counter', width=8, max='0xff', appearance='logisim_evolution')
s.path((150, 280), (150, 480), (200, 480))
s.comp(0, 190, 430, 'Constant', value='0x0'); s.path((190, 430), (200, 430))
s.path((390, 250), (450, 250), (450, 370), (170, 370), (170, 470), (200, 470))      # count a frame when the scan wraps
s.pin(600, 510, 'FRAME', 8, out=True); s.path((390, 510), (600, 510))
s.text(400, 160, 'scan counter: x = bits 0-5, y = bits 6-11 (64 x 64)   frame counter counts the wraps')

# ------------------------------------------------------------------ DECODE: which address is the CPU writing
d = Circ('DECODE')
d.pin(100, 100, 'ADDR', 16); d.pin(100, 400, 'WE')
d.path((100, 100), (120, 100), (140, 100))
d.split(140, 100, 16, [range(0, 12), range(12, 16)])                                 # (160,80) low 12  (160,90) top nibble
d.path((120, 100), (120, 180), (140, 180))
d.split(140, 180, 16, [range(0, 8), range(8, 16)])                                   # (160,160) LO  (160,170) HI
d.pin(700, 80, 'VADDR', 12, out=True); d.path((160, 80), (700, 80))
d.comp(3, 300, 120, 'Comparator', width=4, mode='unsigned'); d.path((160, 90), (180, 90), (180, 110), (260, 110))
d.comp(0, 250, 130, 'Constant', value='0xe', width=4); d.path((250, 130), (260, 130))
d.comp(3, 300, 220, 'Comparator', width=8, mode='unsigned'); d.path((160, 170), (200, 170), (200, 210), (260, 210))
d.comp(0, 250, 230, 'Constant', value='0xfa', width=8); d.path((250, 230), (260, 230))
d.pin(700, 160, 'LO', 8, out=True); d.path((160, 160), (240, 160), (700, 160))
d.split(420, 300, 8, [range(0, 4), range(4, 8)]); d.path((240, 160), (240, 300), (420, 300))   # (440,280) SEL (440,290) GRP
d.comp(1, 400, 120, 'AND Gate', size=30); d.path((300, 120), (330, 120), (330, 110), (370, 110))
d.path((100, 400), (350, 400), (350, 250), (350, 130), (370, 130))
d.pin(700, 120, 'VWR', out=True); d.path((400, 120), (700, 120))
d.comp(1, 480, 240, 'AND Gate', size=30); d.path((300, 220), (430, 220), (430, 230), (450, 230)); d.path((350, 250), (450, 250))
d.pin(700, 220, 'ISFA', out=True); d.path((430, 220), (700, 220))
d.pin(700, 260, 'SEL', 4, out=True); d.path((440, 280), (460, 280), (460, 260), (700, 260))
d.comp(2, 560, 300, 'Decoder', select=4, selloc='tr', disabled='0')
d.path((440, 290), (560, 290), (560, 300)); d.path((480, 240), (550, 240), (550, 300))
for i, name in enumerate(['CW', 'SW0', 'SW1', 'SW2', 'SW3']):
    col = 640 - 10 * i; yo = 480 + 20 * i
    d.path((580, 300 + 10 * i), (col, 300 + 10 * i), (col, yo), (700, yo)); d.pin(700, yo, name, out=True)
d.text(400, 30, 'E000-EFFF = VRAM write   FAxx = registers: FA0x control, FA1x-FA4x sprites 0-3')

# ------------------------------------------------------------------ CTRL: control registers
c = Circ('CTRL')
c.pin(100, 100, 'DIN', 8); c.pin(100, 300, 'SEL', 4); c.pin(100, 320, 'CW')
c.path((100, 300), (140, 300), (140, 160), (200, 160), (200, 200))
c.path((100, 320), (150, 320), (150, 170), (190, 170), (190, 200))
c.comp(2, 200, 200, 'Decoder', select=4, selloc='tr', disabled='0')
c.path((100, 100), (130, 100), (130, 60), (160, 60)); c.path((130, 100), (130, 120), (160, 120))
c.comp(0, 200, 60, 'Bit Extender', in_width=8, out_width=1); c.comp(0, 200, 120, 'Bit Extender', in_width=8, out_width=6)
regs = [('SHOW', 1, 1, 300), ('DRAW', 1, 2, 400), ('SCX', 6, 3, 500), ('SCY', 6, 4, 600)]
for i, (name, w, kk, y) in enumerate(regs):
    reg(c, 500, y, w)
    col = 300 + 10 * i
    c.path((220, 200 + 10 * kk), (col, 200 + 10 * kk), (col, y + 50), (500, y + 50))
    c.pin(700, y + 30, name, w, out=True); c.path((560, y + 30), (700, y + 30))
c.path((200, 60), (450, 60), (450, 330), (500, 330)); c.path((450, 330), (450, 430), (500, 430))
c.path((200, 120), (440, 120), (440, 530), (500, 530)); c.path((440, 530), (440, 630), (500, 630))
for i, (name, kk, y) in enumerate([('CCLR', 5, 700), ('CLR', 7, 800)]):          # one-cycle pulses, clean (registered)
    reg(c, 500, y, 1)
    col = 340 + 10 * i
    c.path((220, 200 + 10 * kk), (col, 200 + 10 * kk), (col, y + 30), (500, y + 30))
    c.comp(0, 490, y + 50, 'Constant'); c.path((490, y + 50), (500, y + 50))
    c.pin(700, y + 30, name, out=True); c.path((560, y + 30), (700, y + 30))
c.text(400, 30, 'FA01 show frame  FA02 draw frame  FA03 scroll x  FA04 scroll y  FA05 clear collisions  FA07 clear VRAM')

# ------------------------------------------------------------------ SPRITE: one hardware sprite (used 4 times)
p = Circ('SPRITE')
p.pin(100, 0, 'X', 6); p.pin(100, 20, 'Y', 6); p.pin(100, 40, 'SEL', 4); p.pin(100, 60, 'SW'); p.pin(100, 1300, 'DIN', 8)
p.path((100, 40), (200, 40), (200, 100)); p.path((100, 60), (190, 60), (190, 100))
p.comp(2, 200, 100, 'Decoder', select=4, selloc='tr', disabled='0')
rows = [('RX', 8, 0, 200), ('RY', 8, 1, 300), ('RC', 4, 2, 400)] + [('R%d' % j, 8, 8 + j, 500 + 100 * j) for j in range(8)]
for i, (name, w, kk, y) in enumerate(rows):
    reg(p, 500, y, w)
    col = 300 + 10 * i
    p.path((220, 100 + 10 * kk), (col, 100 + 10 * kk), (col, y + 50), (500, y + 50))
dys = [230, 330, 430] + [530 + 100 * j for j in range(8)]
p.path((100, 1300), (450, 1300), *[(450, y) for y in sorted(dys, reverse=True)])  # DIN bus
for y in dys:
    if y != 430: p.path((450, y), (500, y))
p.comp(0, 490, 430, 'Bit Extender', in_width=8, out_width=4); p.path((490, 430), (500, 430))
for j in range(8):                                                                  # pattern rows -> row mux
    yj = 530 + 100 * j; cj = 600 + 10 * j
    p.path((560, yj), (cj, yj), (cj, 960 + 10 * j), (760, 960 + 10 * j))
p.comp(2, 800, 1000, 'Multiplexer', select=3, width=8, selloc='tr')
# dx = x - RX, inside if dx < 8 (unsigned, so a sprite can hang off any edge)
p.path((100, 0), (780, 0), (780, 230), (800, 230)); p.comp(0, 840, 230, 'Bit Extender', in_width=6, out_width=8, type='zero')
p.path((840, 230), (860, 230)); p.path((560, 230), (700, 230), (700, 250), (860, 250))
p.comp(3, 900, 240, 'Subtractor', width=8)
p.path((900, 240), (920, 240), (960, 240)); p.comp(3, 1000, 250, 'Comparator', width=8, mode='unsigned')
p.comp(0, 950, 260, 'Constant', value='0x8', width=8); p.path((950, 260), (960, 260))
p.path((920, 240), (920, 300), (940, 300)); p.split(940, 300, 8, [range(0, 3), range(3, 8)])   # dx[2:0] (960,280)
p.comp(1, 1000, 280, 'NOT Gate', width=3); p.path((960, 280), (970, 280))
# dy = y - RY
p.path((100, 20), (770, 20), (770, 330), (800, 330)); p.comp(0, 840, 330, 'Bit Extender', in_width=6, out_width=8, type='zero')
p.path((840, 330), (860, 330)); p.path((560, 330), (710, 330), (710, 350), (860, 350))
p.comp(3, 900, 340, 'Subtractor', width=8)
p.path((900, 340), (920, 340), (960, 340)); p.comp(3, 1000, 350, 'Comparator', width=8, mode='unsigned')
p.comp(0, 950, 360, 'Constant', value='0x8', width=8); p.path((950, 360), (960, 360))
p.path((920, 340), (920, 400), (940, 400)); p.split(940, 400, 8, [range(0, 3), range(3, 8)])   # dy[2:0] (960,380)
p.path((960, 380), (990, 380), (990, 940), (780, 940), (780, 960))                              # row select
# pixel bit = row bit (7 - dx)
p.comp(2, 1100, 1000, 'BitSelector', width=8); p.path((800, 1000), (1070, 1000))
p.path((1000, 280), (1050, 280), (1050, 1030), (1090, 1030), (1090, 1010))
# colour, visible
p.path((560, 430), (730, 430), (960, 430)); p.comp(3, 1000, 440, 'Comparator', width=4, mode='unsigned')
p.comp(0, 950, 450, 'Constant', value='0x0', width=4); p.path((950, 450), (960, 450))
p.comp(1, 1060, 440, 'NOT Gate'); p.path((1000, 440), (1030, 440))
p.comp(1, 1200, 1000, 'AND Gate', size=30, inputs=4)
p.path((1000, 260), (1140, 260), (1140, 980), (1170, 980))
p.path((1000, 360), (1130, 360), (1130, 990), (1170, 990))
p.path((1100, 1000), (1120, 1000), (1120, 1010), (1170, 1010))
p.path((1060, 440), (1110, 440), (1110, 1020), (1170, 1020))
p.pin(1300, 1000, 'VIS', out=True); p.path((1200, 1000), (1300, 1000))
p.pin(1300, 1100, 'COL', 4, out=True); p.path((730, 430), (730, 1100), (1300, 1100))
p.text(700, -40, 'sprite: +0 X  +1 Y  +2 colour (0 = off)  +8..+F pattern rows (bit 7 = left)   visible = inside 8x8, bit set, colour on')

# ------------------------------------------------------------------ VRAM: dual-port framebuffer, 2 frames, scroll
v = Circ('VRAM')
for name, y, w in [('CLR', 150, 1), ('DRAW', 200, 1), ('VADDR', 230, 12), ('VWR', 260, 1), ('X', 300, 6), ('SCX', 320, 6),
                   ('DIN', 380, 8), ('Y', 400, 6), ('SCY', 420, 6), ('SHOW', 500, 1), ('PCLK', 600, 1)]:
    v.pin(100, y, name, w)
v.comp(5, 600, 200, 'DualRAM', addrWidth=13, dataWidth=4, asyncread='true', clearpin='true', appearance='logisim_evolution')
v.split(580, 220, 13, [range(0, 12), range(12, 13)], facing='west'); v.path((580, 220), (600, 220))
v.path((100, 230), (560, 230)); v.path((100, 200), (540, 200), (540, 240), (560, 240))
v.path((100, 260), (600, 260))                                                       # port A write enable
v.comp(0, 590, 280, 'Clock', appearance='NewPins'); v.path((590, 280), (600, 280))   # port A clock = CPU clock
v.comp(0, 560, 380, 'Bit Extender', in_width=8, out_width=4); v.path((100, 380), (520, 380)); v.path((560, 380), (600, 380))
v.comp(3, 400, 310, 'Adder', width=6); v.path((100, 300), (360, 300)); v.path((100, 320), (360, 320))
v.comp(3, 400, 410, 'Adder', width=6); v.path((100, 400), (360, 400)); v.path((100, 420), (360, 420))
v.split(580, 300, 13, [range(0, 6), range(6, 12), range(12, 13)], facing='west'); v.path((580, 300), (600, 300))
v.path((400, 310), (560, 310)); v.path((400, 410), (500, 410), (500, 320), (560, 320))
v.path((100, 500), (510, 500), (510, 330), (560, 330))
v.comp(0, 590, 340, 'Constant', value='0x0'); v.path((590, 340), (600, 340))         # port B never writes
v.comp(0, 580, 350, 'Constant'); v.path((580, 350), (600, 350))                       # port B always reads
v.path((100, 600), (570, 600), (570, 360), (600, 360))
v.path((100, 150), (640, 150), (640, 200))
v.pin(900, 460, 'BG', 4, out=True); v.path((840, 460), (900, 460))
v.text(450, 100, 'port A: CPU writes {draw frame, E000-EFFF}   port B: beam reads {show frame, y + scroll y, x + scroll x}')

# ------------------------------------------------------------------ COMPOSE: sprites over background, collisions
o = Circ('COMPOSE')
for name, y, w in [('V0', 100, 1), ('V1', 120, 1), ('V2', 140, 1), ('V3', 160, 1), ('BG', 290, 4), ('C3', 400, 4),
                   ('C2', 420, 4), ('C1', 440, 4), ('C0', 460, 4), ('CCLR', 720, 1), ('PCLK', 950, 1)]:
    o.pin(100, y, name, w)
for i, x in enumerate([400, 500, 600, 700]):                                        # sprite 3 lowest .. sprite 0 on top
    o.comp(2, x, 300, 'Multiplexer', width=4, selloc='tr')
    if i: o.path((x - 100, 300), (x - 70, 300), (x - 70, 290), (x - 30, 290))
o.path((100, 290), (200, 290), (370, 290))
for i, (x, yv, yc) in enumerate([(380, 160, 400), (480, 140, 420), (580, 120, 440), (680, 100, 460)]):
    s_ = 3 - i
    tap = 220 + 10 * s_
    if s_ == 0: o.path((100, yv), (tap, yv), (x, yv), (x, 280))
    else: o.path((100, yv), (tap, yv), (x, yv), (x, 280))
    o.path((100, yc), (x - 20, yc), (x - 20, 310), (x - 10, 310))
o.pin(900, 300, 'PIX', 4, out=True); o.path((700, 300), (900, 300))
o.comp(3, 300, 600, 'Comparator', width=4, mode='unsigned'); o.path((200, 290), (200, 590), (260, 590))
o.comp(0, 250, 610, 'Constant', value='0x0', width=4); o.path((250, 610), (260, 610))
o.comp(1, 340, 600, 'NOT Gate'); o.path((300, 600), (310, 600))
o.path((340, 600), (400, 600), (400, 710), (400, 750), (400, 790), (400, 830))
for sp in range(4):
    yy = 700 + 40 * sp; tap = 220 + 10 * sp; yv = 100 + 20 * sp
    o.comp(1, 500, yy, 'AND Gate', size=30)
    o.path((tap, yv), (tap, yy - 10), (470, yy - 10)); o.path((400, yy + 10), (470, yy + 10))
o.split(600, 760, 4, [[0], [1], [2], [3]], facing='west')
o.path((500, 700), (540, 700), (540, 770), (580, 770)); o.path((500, 740), (530, 740), (530, 780), (580, 780))
o.path((500, 780), (520, 780), (520, 790), (580, 790)); o.path((500, 820), (510, 820), (510, 800), (580, 800))
o.comp(1, 700, 760, 'OR Gate', size=30, width=4); o.path((600, 760), (640, 760), (640, 750), (670, 750))
o.comp(2, 780, 770, 'Multiplexer', width=4, selloc='tr'); o.path((700, 760), (750, 760))
o.comp(0, 740, 780, 'Constant', value='0x0', width=4); o.path((740, 780), (750, 780))
o.path((100, 720), (760, 720), (760, 750))
reg(o, 820, 740, 4, clock=False)
o.comp(0, 810, 790, 'Constant'); o.path((810, 790), (820, 790))
o.path((100, 950), (800, 950), (800, 810), (820, 810))
o.pin(950, 770, 'COLL', 4, out=True); o.path((880, 770), (900, 770), (950, 770)); o.path((900, 770), (900, 850), (650, 850), (650, 770), (670, 770))
o.text(500, 40, 'pixel = first visible sprite (0 wins) else background   collision bit s = sprite s over a non-black pixel (sticky)')

# ------------------------------------------------------------------ READ: what the CPU reads back
r = Circ('READ')
for name, y, w in [('LO', 100, 8), ('ISFA', 140, 1), ('FRAME', 260, 8), ('COLL', 310, 4), ('Y', 340, 6), ('RAMBYTE', 400, 8)]:
    r.pin(100, y, name, w)
r.split(200, 100, 8, [range(0, 3), range(3, 8)]); r.path((100, 100), (200, 100))  # (220,80) lo 3  (220,90) high 5
r.comp(3, 400, 100, 'Comparator', width=5, mode='unsigned'); r.path((220, 90), (360, 90))
r.comp(0, 350, 110, 'Constant', value='0x0', width=5); r.path((350, 110), (360, 110))
r.comp(1, 480, 110, 'AND Gate', size=30); r.path((400, 100), (450, 100)); r.path((100, 140), (430, 140), (430, 120), (450, 120))
r.comp(2, 700, 300, 'Multiplexer', select=3, width=8, selloc='tr'); r.path((220, 80), (680, 80), (680, 260))
r.comp(0, 640, 240, 'Constant', value='0x0', width=8, facing='south')
r.path((640, 240), (640, 270), (640, 280), (640, 290), (640, 300), (640, 330))
for y in (270, 280, 290, 300, 330): r.path((640, y), (660, y))
r.path((100, 260), (660, 260))
r.comp(0, 560, 310, 'Bit Extender', in_width=4, out_width=8, type='zero'); r.path((100, 310), (520, 310)); r.path((560, 310), (660, 310))
r.comp(0, 560, 340, 'Bit Extender', in_width=6, out_width=8, type='zero'); r.path((100, 340), (520, 340)); r.path((560, 340), (600, 340), (600, 320), (660, 320))
r.comp(2, 800, 410, 'Multiplexer', width=8, selloc='tr')
r.path((700, 300), (740, 300), (740, 420), (770, 420)); r.path((100, 400), (770, 400)); r.path((480, 110), (780, 110), (780, 390))
r.pin(900, 410, 'OUT', 8, out=True); r.path((800, 410), (900, 410))
r.text(400, 40, 'FA00 frame counter   FA05 collisions   FA06 beam line   (FA00-FA07 only; everything else = RAMBYTE)')

BLOCKS = [k, s, d, c, p, v, o, r]

# ------------------------------------------------------------------ GPU top: blocks in a row, one line per signal
TOP_IN = [('ADDR', 16), ('WE', 1), ('DIN', 8), ('RAMBYTE', 8)]
TOP_OUT = [('OUT', 8), ('VX', 6), ('VY', 6), ('VDATA', 4), ('VCLK', 1), ('VWE', 1)]
ITEMS = ['DECODE', 'CTRL', 'CLK2', 'SCAN', 'SPRITE0', 'SPRITE1', 'SPRITE2', 'SPRITE3', 'VRAM', 'COMPOSE', 'READ']
SIGS = {                                       # signal: (driver, [sinks])   item.port ; pins are 'IN.x' / 'OUT.x'
    'ADDR': ('IN.ADDR', ['DECODE.ADDR']), 'WE': ('IN.WE', ['DECODE.WE']),
    'DIN': ('IN.DIN', ['CTRL.DIN', 'SPRITE0.DIN', 'SPRITE1.DIN', 'SPRITE2.DIN', 'SPRITE3.DIN', 'VRAM.DIN']),
    'RAMBYTE': ('IN.RAMBYTE', ['READ.RAMBYTE']),
    'VADDR': ('DECODE.VADDR', ['VRAM.VADDR']), 'VWR': ('DECODE.VWR', ['VRAM.VWR']), 'LO': ('DECODE.LO', ['READ.LO']),
    'ISFA': ('DECODE.ISFA', ['READ.ISFA']), 'SEL': ('DECODE.SEL', ['CTRL.SEL'] + ['SPRITE%d.SEL' % i for i in range(4)]),
    'CW': ('DECODE.CW', ['CTRL.CW'])} | {'SW%d' % i: ('DECODE.SW%d' % i, ['SPRITE%d.SW' % i]) for i in range(4)} | {
    'SHOW': ('CTRL.SHOW', ['VRAM.SHOW']), 'DRAW': ('CTRL.DRAW', ['VRAM.DRAW']), 'SCX': ('CTRL.SCX', ['VRAM.SCX']),
    'SCY': ('CTRL.SCY', ['VRAM.SCY']), 'CCLR': ('CTRL.CCLR', ['COMPOSE.CCLR']), 'CLR': ('CTRL.CLR', ['VRAM.CLR']),
    'PCLK': ('CLK2.PCLK', ['SCAN.PCLK', 'VRAM.PCLK', 'COMPOSE.PCLK', 'OUT.VCLK']), 'ONE': ('CLK2.ONE', ['OUT.VWE']),
    'X': ('SCAN.X', ['SPRITE%d.X' % i for i in range(4)] + ['VRAM.X', 'OUT.VX']),
    'Y': ('SCAN.Y', ['SPRITE%d.Y' % i for i in range(4)] + ['VRAM.Y', 'READ.Y', 'OUT.VY']),
    'FRAME': ('SCAN.FRAME', ['READ.FRAME'])} | {'VIS%d' % i: ('SPRITE%d.VIS' % i, ['COMPOSE.V%d' % i]) for i in range(4)} | {
    'COL%d' % i: ('SPRITE%d.COL' % i, ['COMPOSE.C%d' % i]) for i in range(4)} | {
    'BG': ('VRAM.BG', ['COMPOSE.BG']), 'PIX': ('COMPOSE.PIX', ['OUT.VDATA']), 'COLL': ('COMPOSE.COLL', ['READ.COLL']),
    'OUTB': ('READ.OUT', ['OUT.OUT'])}

def box_pins(circ):                            # (inputs, outputs) labels in Logisim's box order (by y, then x)
    ins, outs = [], []
    for part in circ.parts:
        m = re.search(r'loc="\((\d+),(\d+)\)" name="Pin">(.*?)</comp>', part, re.S)
        if not m: continue
        lab = re.search(r'name="label" val="([^"]+)"', m[3])[1]
        (outs if 'type" val="output' in m[3] else ins).append((int(m[2]), int(m[1]), lab))
    return [l for _, _, l in sorted(ins)], [l for _, _, l in sorted(outs)]

def block_of(item): return 'SPRITE' if item.startswith('SPRITE') else item
CIRC = {b.name: b for b in BLOCKS}

g = Circ('GPU')
# provisional box geometry: read from the probe of pass 1 (offsets of each port from the box location)
geo = {}
if PROBE:
    cur = None
    for line in open(PROBE, encoding='utf-8'):
        if line.startswith('== '): cur = line[3:].strip(); continue
        mm = re.match(r'(\w+) @\((\d+),(\d+)\) :(.*)', line)
        if cur == 'GPU' and mm and mm[1] in CIRC:
            bx, by = int(mm[2]), int(mm[3])
            ends = [(int(a) - bx, int(b_) - by, k_, int(w)) for a, b_, k_, w in re.findall(r'\((\d+),(\d+)\)(i?o?)w(\d+)', mm[4])]
            geo[mm[1]] = ends
x = 300
loc = {}
cols_used = []
taps = {}                                      # signal -> list of (port x, port y, column x)
def add_tap(sig, px, py, cx): taps.setdefault(sig, []).append((px, py, cx))
port_sig = {}
for sig, (drv, sinks) in SIGS.items():
    for e in [drv] + sinks: port_sig[e] = sig
# input pins
for i, (name, w) in enumerate(TOP_IN):
    g.pin(x, 100 + 20 * i, name, w)
cx = x + 20
for i, (name, w) in enumerate(TOP_IN):
    add_tap(port_sig['IN.' + name], x, 100 + 20 * i, cx); cx += 10
x = cx + 20
for item in ITEMS:
    b = block_of(item); ins, outs = box_pins(CIRC[b])
    if b in geo:
        e = geo[b]
        wins = [t for t in e if 'o' not in t[2]]; wouts = [t for t in e if 'o' in t[2]]
        west_x = min(t[0] for t in e); east_x = max(t[0] for t in e)
        # west columns
        x += 10 * len(ins)
        bx = x - west_x + 20
        for (ox, oy, kk, w), lab in zip(sorted(wins, key=lambda t: (t[1], t[0])), ins):
            assert ox == west_x, (b, lab)
            assert w == next(int(re.search(r'name="width" val="(\d+)"', pp)[1]) if 'width' in pp else 1 for pp in CIRC[b].parts if 'name="Pin"' in pp and 'val="%s"' % lab in pp), (b, lab, w)
        cxw = x
        for (ox, oy, kk, w), lab in zip(sorted(wins, key=lambda t: (t[1], t[0])), ins):
            add_tap(port_sig['%s.%s' % (item, lab)], bx + ox, 100 + oy, cxw); cxw -= 10
        g.comp(None, bx, 100, b)
        x = bx + east_x + 20
        for (ox, oy, kk, w), lab in zip(sorted(wouts, key=lambda t: (t[1], t[0])), outs):
            add_tap(port_sig['%s.%s' % (item, lab)], bx + ox, 100 + oy, x); x += 10
        x += 30
    else:
        g.comp(None, x + 200, 100, b); x += 800
# output pins
x += 10 * len(TOP_OUT)
cxw = x
for i, (name, w) in enumerate(TOP_OUT):
    g.pin(x + 20, 100 + 20 * i, name, w, out=True)
    add_tap(port_sig['OUT.' + name], x + 20, 100 + 20 * i, cxw); cxw -= 10
if geo:
    bottom = 100 + max(max(t[1] for t in e) for e in geo.values()) + 60
    XL = 200
    for i, (sig, tp) in enumerate(taps.items()):
        ty = bottom + 20 * i
        for px, py, cxx in tp:
            g.path((px, py), (cxx, py), (cxx, ty))
        pts = sorted({(cxx, ty) for _, _, cxx in tp} | {(XL, ty)})
        g.path(*pts)
        g.text(XL - 60, ty, sig)
    g.text(XL + 400, 40, 'GPU  64x64 x 16 colours, 2 frames, scroll, 4 sprites, collisions   pixel clock = 2 x CPU clock')

# ------------------------------------------------------------------ main: test bench (the chip + its screen)
m = Circ('main')
m.comp(None, 400, 200, 'GPU')
TB = {'ADDR': 16, 'WE': 1, 'DIN': 8, 'RAMBYTE': 8}
write(OUT, BLOCKS + [g, m])
print('wrote', OUT, '(pass 2)' if geo else '(pass 1: probe it, then run again with the probe)')
