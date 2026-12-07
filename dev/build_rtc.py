# Adds the RTC box (real-time clock, page FBxx) to a circuit that already has the TIMER box.
#   python build_rtc.py IN.circ OUT.circ
# Inside: Logisim's Real-Time Clock (epoch seconds, ticks on its own) -> latch -> + timezone -> dividers.
#   write FB00 = snapshot the clock          write FB01 = timezone in signed hours (e.g. -5)
#   read  FB00 hours  FB01 minutes  FB02 seconds  FB03 weekday (0 = Thursday, 1970-01-01 was one)
#         FB04 days since 1970 high byte  FB05 low byte    (hours..days are local = UTC + timezone)
#         FB06..FB09 raw epoch seconds (UTC) bytes, high first     FB0A timezone read back
# Only main change: the IO box now reads RAMRbyte (= RTC out) instead of RAMTbyte (= TIMER out);
# the RTC box passes RAMTbyte through for every address outside FBxx.
import sys
SRC, OUT = sys.argv[1], sys.argv[2]
XO, XY = 3770, 1870
XI = int(sys.argv[3]) if len(sys.argv) > 3 else XO - 130
s = open(SRC, encoding='utf-8').read()
a = s.index('<circuit name="main">'); b = s.index('</circuit>', a)
main = s[a:b]
def W(x1, y1, x2, y2):
    if (x1, y1) > (x2, y2): x1, y1, x2, y2 = x2, y2, x1, y1
    return '    <wire from="(%d,%d)" to="(%d,%d)"/>' % (x1, y1, x2, y2)
def mk():
    parts = []
    def comp(lib, x, y, name, **at):
        attrs = ''.join('\n      <a name="%s" val="%s"/>' % (k, v) for k, v in at.items())
        l = '' if lib is None else 'lib="%s" ' % lib
        parts.append('    <comp %sloc="(%d,%d)" name="%s">%s\n    </comp>' % (l, x, y, name, attrs))
    def path(*pts):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]): parts.append(W(x1, y1, x2, y2))
    def tunnel(x, y, label, facing, width=None):
        at = dict(facing=facing, label=label)
        if width: at['width'] = width
        comp(0, x, y, 'Tunnel', **at)
    def pin(x, y, label, width=1, out=False):
        at = dict(appearance='classic')
        if out: at.update(facing='west', type='output')
        at['label'] = label
        if width > 1: at['width'] = width
        comp(0, x, y, 'Pin', **at)
    return parts, comp, path, tunnel, pin
def split(comp, x, y, incoming, groups):        # groups: list of bit lists, port 0 first
    at = dict(facing='east', fanout=len(groups), incoming=incoming)
    for p, bits in enumerate(groups):
        for i in bits: at['bit%d' % i] = p
    comp(0, x, y, 'Splitter', **at)

# ---------------- main: IO box input now from the RTC box
old = '<comp lib="0" loc="(3700,1100)" name="Tunnel">\n      <a name="facing" val="east"/>\n      <a name="label" val="RAMTbyte"/>'
assert main.count(old) == 1
main = main.replace(old, old.replace('RAMTbyte', 'RAMRbyte'))
mp, comp, path, tunnel, pin = mk()
comp(None, XO, XY, 'RTC')
for i, (lab, w) in enumerate([('RAMaddr', 16), ('RAMwe', None), ('RAMdin', 8), ('RAMTbyte', 8)]):
    tunnel(XI, XY + 20 * i, lab, 'east', w)
tunnel(XO, XY, 'RAMRbyte', 'west', 8)
comp(9, XO - 70, XY - 30, 'Text', text='RTC  real time   write FB00 = snapshot  FB01 = timezone   read FB00.. = h m s weekday days epoch tz')
main = main + '\n'.join(mp) + '\n  '

# ---------------- RTC subcircuit
xp, comp, path, tunnel, pin = mk()
pin(100, 60, 'ADDR', 16); pin(100, 330, 'WE'); pin(100, 590, 'DIN', 8); pin(100, 760, 'RAMBYTE', 8)
pin(1540, 600, 'OUT', 8, out=True)
# address decode: page FB, low byte 00 (snapshot) / 01 (timezone)
split(comp, 140, 60, 16, [range(8, 16), range(0, 8)]); path((100, 60), (140, 60))      # hi (160,40) lo (160,50)
comp(3, 260, 50, 'Comparator', mode='unsigned', width=8); path((160, 40), (220, 40))
comp(0, 210, 60, 'Constant', value='0xfb', width=8); path((210, 60), (220, 60))
path((160, 50), (180, 50), (180, 140), (220, 140)); path((180, 140), (180, 240), (220, 240))
comp(3, 260, 150, 'Comparator', mode='unsigned', width=8)
comp(0, 210, 160, 'Constant', value='0x0', width=8); path((210, 160), (220, 160))
comp(3, 260, 250, 'Comparator', mode='unsigned', width=8)
comp(0, 210, 260, 'Constant', value='0x1', width=8); path((210, 260), (220, 260))
path((260, 50), (300, 50), (300, 140), (390, 140)); path((300, 140), (300, 240), (390, 240))   # page is FB
path((260, 150), (390, 150)); path((260, 250), (390, 250))
path((100, 330), (340, 330), (340, 260), (390, 260)); path((340, 260), (340, 160), (390, 160))  # WE
comp(1, 420, 150, 'AND Gate', size=30, inputs=3)      # write FB00: snapshot
comp(1, 420, 250, 'AND Gate', size=30, inputs=3)      # write FB01: timezone
# real-time clock (epoch seconds) -> latch E on snapshot
comp(6, 140, 480, 'RealTimeClock', timeType=2)
split(comp, 160, 480, 64, [range(0, 32), range(32, 64)]); path((140, 480), (160, 480))       # low 32 at (180,460)
comp(5, 300, 430, 'Register', width=32, appearance='logisim_evolution')
path((180, 460), (300, 460))
path((420, 150), (450, 150), (450, 400), (280, 400), (280, 480), (300, 480))                # EN
comp(0, 290, 500, 'Clock', appearance='NewPins'); path((290, 500), (300, 500))
# timezone register (signed hours) -> * 3600
comp(5, 500, 560, 'Register', width=8, appearance='logisim_evolution')
path((100, 590), (500, 590))                                                                  # D = DIN
path((420, 250), (470, 250), (470, 610), (500, 610))                                          # EN
comp(0, 490, 630, 'Clock', appearance='NewPins'); path((490, 630), (500, 630))
comp(0, 640, 590, 'Bit Extender', in_width=8, out_width=32, type='sign'); path((560, 590), (580, 590), (600, 590))
comp(3, 740, 600, 'Multiplier', width=32); path((640, 590), (700, 590))
comp(0, 690, 610, 'Constant', value='0xe10', width=32); path((690, 610), (700, 610))           # 3600
# local seconds = E + tz * 3600
comp(3, 800, 470, 'Adder', width=32)
path((360, 460), (400, 460), (760, 460)); path((740, 600), (750, 600), (750, 480), (760, 480))
# days = local / 86400, rest / 3600 = hours, rest / 60 = minutes, rest = seconds, days % 7 = weekday
comp(3, 900, 480, 'Divider', width=32); path((800, 470), (860, 470))
comp(0, 850, 490, 'Constant', value='0x15180', width=32); path((850, 490), (860, 490))
comp(3, 1000, 520, 'Divider', width=32); path((880, 500), (880, 510), (960, 510))
comp(0, 950, 530, 'Constant', value='0xe10', width=32); path((950, 530), (960, 530))
comp(3, 1100, 560, 'Divider', width=32); path((980, 540), (980, 550), (1060, 550))
comp(0, 1050, 570, 'Constant', value='0x3c', width=32); path((1050, 570), (1060, 570))
comp(3, 1000, 420, 'Divider', width=32); path((900, 480), (920, 480), (920, 410), (920, 250), (1000, 250))
path((920, 410), (960, 410))
comp(0, 950, 430, 'Constant', value='0x7', width=32); path((950, 430), (960, 430))
# bytes for the read mux
comp(0, 1060, 520, 'Bit Extender', in_width=32, out_width=8); path((1000, 520), (1020, 520))  # hours
comp(0, 1160, 560, 'Bit Extender', in_width=32, out_width=8); path((1100, 560), (1120, 560))  # minutes
comp(0, 1160, 600, 'Bit Extender', in_width=32, out_width=8); path((1080, 580), (1080, 600), (1120, 600))  # seconds
comp(0, 1080, 440, 'Bit Extender', in_width=32, out_width=8); path((980, 440), (1040, 440))   # weekday
B4 = [range(24, 32), range(16, 24), range(8, 16), range(0, 8)]
split(comp, 1000, 250, 32, B4)                                    # days: (1020,230) high byte, (1020,240) low
split(comp, 400, 700, 32, B4); path((400, 460), (400, 700))      # raw epoch bytes (420,660..690)
# 16-way read mux, select = address bits 3..0
comp(2, 1400, 400, 'Multiplexer', select=4, width=8, selloc='tr')
path((180, 50), (180, 10), (1300, 10), (1300, 280), (1320, 280))
split(comp, 1320, 280, 8, [range(0, 4), range(4, 8)]); path((1340, 260), (1380, 260), (1380, 320))
src = [(1060, 520), (1160, 560), (1160, 600), (1080, 440), (1020, 230), (1020, 240),
       (420, 660), (420, 670), (420, 680), (420, 690)]
for i, (sx, sy) in enumerate(src):
    c = 1190 + 10 * i; ty = 320 + 10 * i
    path((sx, sy), (c, sy), (c, ty), (1360, ty))
path((580, 590), (580, 640), (1290, 640), (1290, 420), (1360, 420))                         # 10: timezone
# out = page FB ? mux : what the TIMER box passed on
comp(2, 1500, 600, 'Multiplexer', selloc='tr', width=8)
path((1400, 400), (1420, 400), (1420, 610), (1470, 610))
path((300, 50), (300, 20), (1480, 20), (1480, 580))
path((100, 760), (1440, 760), (1440, 590), (1470, 590))
path((1500, 600), (1540, 600))
comp(9, 700, 820, 'Text', text='write FB00 = snapshot   FB01 = timezone (signed hours)   read FB00 h  01 m  02 s  03 weekday (0 = Thu)  04/05 days since 1970  06-09 epoch (UTC)  0A timezone')
xcirc = ('  <circuit name="RTC">\n    <a name="appearance" val="logisim_evolution"/>\n    <a name="circuit" val="RTC"/>\n'
         + '\n'.join(xp) + '\n  </circuit>\n')
out = s[:a] + main + s[b:]
out = out.replace('</project>', xcirc + '</project>')
open(OUT, 'w', encoding='utf-8').write(out)
print('ok')
