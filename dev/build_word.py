# Builds 8BITCPU_HIII_ide.circ from hiii_xram.circ: WORD box (own spot, tunnels to the bus).
#   write FD01 = shift one byte into the 24-bit WORD (send 3: H, L, opcode byte)
#   write FD02 = arm: the NEXT RAM write stores the whole WORD instead of the byte
# Only main change: the RAM port A data input now comes from the box (tunnel RAMAdin, 24 bits);
# the old 8->24 sign extender moved inside the box.
import sys
SRC, OUT = sys.argv[1], sys.argv[2]
XO, XY = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (3770, 1530)
XI = int(sys.argv[5]) if len(sys.argv) > 5 else XO - 140
s = open(SRC, encoding='utf-8').read()
a = s.index('<circuit name="main">'); b = s.index('</circuit>', a)
main = s[a:b]
def W(x1, y1, x2, y2):
    if (x1, y1) > (x2, y2): x1, y1, x2, y2 = x2, y2, x1, y1
    return '    <wire from="(%d,%d)" to="(%d,%d)"/>' % (x1, y1, x2, y2)
def drop(text):
    global main
    assert text in main, text; main = main.replace(text, '', 1)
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

# ---------------- main: RAM data-in now from the box
for w in [(3100, 870, 3100, 1120), (3100, 1120, 3110, 1120), (3150, 1120, 3160, 1120),
          (3160, 1100, 3160, 1120), (3160, 1100, 3170, 1100)]:
    drop('\n' + W(*w))
drop('\n    <comp lib="0" loc="(3150,1120)" name="Bit Extender">\n      <a name="out_width" val="24"/>\n    </comp>')
mp, comp, path, tunnel, pin = mk()
tunnel(3170, 1100, 'RAMAdin', 'east', 24)
comp(None, XO, XY, 'WORD')
for i, (lab, w) in enumerate([('RAMaddr', 16), ('RAMwe', None), ('RAMdin', 8)]):
    tunnel(XI, XY + 20 * i, lab, 'east', w)
tunnel(XO, XY, 'RAMAdin', 'west', 24)
comp(9, XO - 70, XY - 30, 'Text', text='WORD  FD01 = byte in (H, L, op)  FD02 = next RAM write stores the word')
main = main + '\n'.join(mp) + '\n  '

# ---------------- WORD subcircuit
xp, comp, path, tunnel, pin = mk()
pin(100, 60, 'ADDR', 16); pin(100, 330, 'WE'); pin(100, 420, 'DIN', 8); pin(1000, 300, 'OUT', 24, out=True)
sa = dict(facing='east', fanout=2, incoming=16)
sa.update({'bit%d' % i: 1 for i in range(8)}); sa.update({'bit%d' % i: 0 for i in range(8, 16)})
comp(0, 140, 60, 'Splitter', **sa); path((100, 60), (140, 60))                 # hi (160,40)  lo (160,50)
comp(3, 260, 50, 'Comparator', mode='unsigned', width=8); path((160, 40), (220, 40))
comp(0, 210, 60, 'Constant', value='0xfd', width=8); path((210, 60), (220, 60))
path((160, 50), (180, 50), (180, 140), (220, 140)); path((180, 140), (180, 240), (220, 240))   # lo
comp(3, 260, 150, 'Comparator', mode='unsigned', width=8)
comp(0, 210, 160, 'Constant', value='0x1', width=8); path((210, 160), (220, 160))
comp(3, 260, 250, 'Comparator', mode='unsigned', width=8)
comp(0, 210, 260, 'Constant', value='0x2', width=8); path((210, 260), (220, 260))
path((260, 50), (300, 50), (300, 140), (390, 140)); path((300, 140), (300, 240), (390, 240))  # address is FDxx
path((260, 150), (390, 150)); path((260, 250), (390, 250))
path((100, 330), (340, 330), (340, 260), (390, 260)); path((340, 260), (340, 160), (390, 160))  # WE
comp(1, 420, 150, 'AND Gate', size=30, inputs=3)     # write FD01: shift a byte in
comp(1, 420, 250, 'AND Gate', size=30, inputs=3)     # write FD02: arm
# WORD register: D = {Q[15:0], DIN}
comp(5, 700, 100, 'Register', width=24, appearance='logisim_evolution')
path((420, 150), (700, 150))                                                       # EN
comp(0, 690, 170, 'Clock', appearance='NewPins'); path((690, 170), (700, 170))
sj = dict(facing='west', fanout=2, incoming=24)
sj.update({'bit%d' % i: 0 for i in range(8)}); sj.update({'bit%d' % i: 1 for i in range(8, 24)})
comp(0, 680, 60, 'Splitter', **sj); path((680, 60), (690, 60), (690, 130), (700, 130))   # D
path((100, 420), (480, 420), (720, 420)); path((480, 420), (480, 70), (660, 70))          # DIN
sq = dict(facing='east', fanout=2, incoming=24)
sq.update({'bit%d' % i: 0 for i in range(16)}); sq.update({'bit%d' % i: 1 for i in range(16, 24)})
path((760, 130), (770, 130), (780, 130)); comp(0, 780, 130, 'Splitter', **sq)
path((800, 110), (820, 110), (820, 20), (640, 20), (640, 80), (660, 80))                  # Q[15:0] back
# ARM register: on every write, ARM = (this write is FD02)
comp(5, 700, 250, 'Register', width=1, appearance='logisim_evolution')
path((420, 250), (600, 250), (600, 280), (700, 280))
path((340, 330), (640, 330), (640, 300), (700, 300))
comp(0, 690, 320, 'Clock', appearance='NewPins'); path((690, 320), (700, 320))
# out = ARM ? WORD : sign-extended byte
comp(0, 760, 420, 'Bit Extender', out_width=24)
comp(2, 900, 300, 'Multiplexer', selloc='tr', width=24)
path((760, 280), (880, 280))
path((770, 130), (770, 310), (870, 310))
path((760, 420), (820, 420), (820, 290), (870, 290))
path((900, 300), (1000, 300))
comp(9, 500, 470, 'Text', text='write FD01 = shift byte into WORD   write FD02 = next RAM write stores WORD')
xcirc = ('  <circuit name="WORD">\n    <a name="appearance" val="logisim_evolution"/>\n    <a name="circuit" val="WORD"/>\n'
         + '\n'.join(xp) + '\n  </circuit>\n')
out = s[:a] + main + s[b:]
out = out.replace('</project>', xcirc + '</project>')
open(OUT, 'w', encoding='utf-8').write(out)
print('ok')
