# Builds 8BITCPU_HIII_sys.circ from 8BITCPU_HIII_ide.circ: TIMER box (own spot below WORD, tunnels only).
#   a 24-bit counter that counts every CPU cycle since reset (free running, wraps at 16,777,216)
#   write FC00      = snapshot: copy the counter into a 24-bit latch (so the 3 bytes belong together)
#   read FC00/01/02 = latch byte: high / middle / low
# Only main change: the IO box now reads RAMTbyte (= TIMER out) instead of RAMXbyte (= XRAM out);
# the TIMER box passes RAMXbyte through for every address outside FCxx.
import sys
SRC, OUT = sys.argv[1], sys.argv[2]
XO, XY = 3770, 1700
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

# ---------------- main: IO box input now from the TIMER box
old = '<comp lib="0" loc="(3700,1100)" name="Tunnel">\n      <a name="facing" val="east"/>\n      <a name="label" val="RAMXbyte"/>'
assert main.count(old) == 1
main = main.replace(old, old.replace('RAMXbyte', 'RAMTbyte'))
mp, comp, path, tunnel, pin = mk()
comp(None, XO, XY, 'TIMER')
for i, (lab, w) in enumerate([('RAMaddr', 16), ('RAMwe', None), ('RAMXbyte', 8)]):
    tunnel(XI, XY + 20 * i, lab, 'east', w)
tunnel(XO, XY, 'RAMTbyte', 'west', 8)
comp(9, XO - 70, XY - 30, 'Text', text='TIMER  cycles since reset   write FC00 = snapshot   read FC00/01/02 = high/mid/low byte')
main = main + '\n'.join(mp) + '\n  '

# ---------------- TIMER subcircuit
xp, comp, path, tunnel, pin = mk()
pin(100, 60, 'ADDR', 16); pin(100, 330, 'WE'); pin(100, 600, 'RAMBYTE', 8); pin(1000, 590, 'OUT', 8, out=True)
sa = dict(facing='east', fanout=2, incoming=16)
sa.update({'bit%d' % i: 1 for i in range(8)}); sa.update({'bit%d' % i: 0 for i in range(8, 16)})
comp(0, 140, 60, 'Splitter', **sa); path((100, 60), (140, 60))                 # hi (160,40)  lo (160,50)
comp(3, 260, 50, 'Comparator', mode='unsigned', width=8); path((160, 40), (220, 40))
comp(0, 210, 60, 'Constant', value='0xfc', width=8); path((210, 60), (220, 60))
path((160, 50), (180, 50), (180, 140), (220, 140))                              # lo
comp(3, 260, 150, 'Comparator', mode='unsigned', width=8)
comp(0, 210, 160, 'Constant', value='0x0', width=8); path((210, 160), (220, 160))
path((260, 50), (300, 50), (300, 140), (390, 140))                              # address is FCxx
path((260, 150), (390, 150))                                                    # low byte is 00
path((100, 330), (340, 330), (340, 160), (390, 160))                            # WE
comp(1, 420, 150, 'AND Gate', size=30, inputs=3)                                # write FC00: snapshot
# free-running counter: counts every CPU cycle
comp(5, 300, 400, 'Counter', width=24, max='0xffffff', appearance='logisim_evolution')
comp(0, 280, 430, 'Constant', value='0x0'); path((280, 430), (300, 430))        # load = 0
comp(0, 280, 470, 'Constant'); path((280, 470), (300, 470))                     # count = 1
comp(0, 280, 480, 'Clock', appearance='NewPins'); path((280, 480), (300, 480))
# latch
comp(5, 700, 480, 'Register', width=24, appearance='logisim_evolution')
path((520, 510), (700, 510))                                                    # D = count
path((420, 150), (600, 150), (600, 530), (700, 530))                            # EN = write FC00
comp(0, 690, 550, 'Clock', appearance='NewPins'); path((690, 550), (700, 550))
st = dict(facing='east', fanout=3, incoming=24)
st.update({'bit%d' % i: 2 for i in range(8)}); st.update({'bit%d' % i: 1 for i in range(8, 16)})
st.update({'bit%d' % i: 0 for i in range(16, 24)})
path((760, 510), (780, 510)); comp(0, 780, 510, 'Splitter', **st)              # hi (800,480) mid (800,490) lo (800,500)
# byte select by address bits 1..0
sl = dict(facing='east', fanout=2, incoming=8)
sl.update({'bit%d' % i: 0 for i in range(2)}); sl.update({'bit%d' % i: 1 for i in range(2, 8)})
path((180, 140), (180, 370), (810, 370), (810, 420), (820, 420)); comp(0, 820, 420, 'Splitter', **sl)  # a1..a0 (840,400)
comp(2, 880, 500, 'Multiplexer', select=2, width=8, selloc='tr')
path((800, 480), (840, 480)); path((800, 490), (840, 490)); path((800, 500), (820, 500), (840, 500))
path((820, 500), (820, 510), (840, 510))                                        # FC03 = low byte too
path((840, 400), (860, 400), (860, 480))                                        # select
# out = address is FCxx ? timer byte : RAMBYTE (what the XRAM box passed on)
comp(2, 960, 590, 'Multiplexer', selloc='tr', width=8)
path((100, 600), (890, 600), (890, 580), (930, 580))
path((880, 500), (910, 500), (910, 600), (930, 600))
path((300, 50), (300, 20), (940, 20), (940, 570))
path((960, 590), (1000, 590))
comp(9, 500, 680, 'Text', text='cycles since reset   write FC00 = snapshot   read FC00/01/02 = high/mid/low byte of the snapshot')
xcirc = ('  <circuit name="TIMER">\n    <a name="appearance" val="logisim_evolution"/>\n    <a name="circuit" val="TIMER"/>\n'
         + '\n'.join(xp) + '\n  </circuit>\n')
out = s[:a] + main + s[b:]
out = out.replace('</project>', xcirc + '</project>')
open(OUT, 'w', encoding='utf-8').write(out)
print('ok')
