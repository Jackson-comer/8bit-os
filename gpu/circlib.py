# Tiny helpers for writing Logisim-evolution .circ files from Python (same style as the TIMER/RTC builders).
import os
from xml.sax.saxutils import escape
HERE = os.path.dirname(os.path.abspath(__file__))
HEADER_FROM = os.path.join(HERE, '..', '8BITCPU_HIII_sys.circ')

def header():
    s = open(HEADER_FROM, encoding='utf-8').read()
    return s[:s.index('<circuit name=')]

def W(x1, y1, x2, y2):
    if (x1, y1) > (x2, y2): x1, y1, x2, y2 = x2, y2, x1, y1
    return '    <wire from="(%d,%d)" to="(%d,%d)"/>' % (x1, y1, x2, y2)

class Circ:
    def __init__(self, name):
        self.name, self.parts = name, []
    def comp(self, lib, x, y, name, **at):
        attrs = ''.join('\n      <a name="%s" val="%s"/>' % (k, escape(str(v), {'"': '&quot;'})) for k, v in at.items())
        l = '' if lib is None else 'lib="%s" ' % lib
        self.parts.append('    <comp %sloc="(%d,%d)" name="%s">%s\n    </comp>' % (l, x, y, name, attrs))
    def path(self, *pts):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]): self.parts.append(W(x1, y1, x2, y2))
    def tunnel(self, x, y, label, facing, width=None):
        at = dict(facing=facing, label=label)
        if width and width > 1: at['width'] = width
        self.comp(0, x, y, 'Tunnel', **at)
    def pin(self, x, y, label, width=1, out=False, facing=None):
        at = dict(appearance='classic')
        if out: at.update(facing=facing or 'west', type='output')
        elif facing: at['facing'] = facing
        at['label'] = label
        if width > 1: at['width'] = width
        self.comp(0, x, y, 'Pin', **at)
    def split(self, x, y, incoming, groups, facing='east'):
        """groups: list of bit lists, port 0 first. East splitter at (x,y): port p at (x+20, y-10*(n-p))."""
        at = dict(facing=facing, fanout=len(groups), incoming=incoming)
        for p, bits in enumerate(groups):
            for i in bits: at['bit%d' % i] = p
        self.comp(0, x, y, 'Splitter', **at)
    def text(self, x, y, t):
        self.comp(9, x, y, 'Text', text=t)
    def xml(self):
        return ('  <circuit name="%s">\n    <a name="appearance" val="logisim_evolution"/>\n    <a name="circuit" val="%s"/>\n'
                % (self.name, self.name) + '\n'.join(self.parts) + '\n  </circuit>\n')

def write(path, circs, extra_libs=''):
    h = header()
    if extra_libs: h = h.replace('  <main name="main"/>', extra_libs + '  <main name="main"/>')
    open(path, 'w', encoding='utf-8').write(h + ''.join(c.xml() for c in circs) + '</project>\n')
