# gl.py - draws a Logisim circuit from a netlist: parts are placed at given spots, every net is wired automatically
# with an orthogonal router (never touches another net, never runs through a part), and named nets get a tunnel label.
#   chip = Chip('GPU');  a = chip.add('and2', 400, 300);  chip.net(a.pin('out'), b.pin('a'), name='SIG')
#   chip.xml() routes everything and returns the circuit as Logisim XML.
import heapq, json, os, re
from circlib import Circ

HERE = os.path.dirname(os.path.abspath(__file__))
INFO = json.load(open(os.path.join(HERE, 'parts.json')))
D = {'e': (10, 0), 'w': (-10, 0), 'n': (0, -10), 's': (0, 10)}
OPP = {'e': 'w', 'w': 'e', 'n': 's', 's': 'n'}
LABEL_W = lambda t: 10 * len(t) + 14                         # width of a tunnel box for a label (Logisim's font is big)


class Pin(tuple):                                            # (x, y, exit direction)
    pass


class Part:
    def __init__(self, kind, x, y, attrs, label=None):
        self.kind, self.x, self.y, self.attrs, self.label = kind, x, y, attrs, label
        self.info = self.info_of(kind, attrs)

    @staticmethod
    def info_of(kind, attrs):
        if kind in INFO: return INFO[kind]
        if kind.startswith('split'):                         # splitE / splitW : attrs groups=[(bits...), ...], incoming
            n = len(attrs['groups'])
            gl_ = [len(list(gr)) for gr in attrs['groups']]
            if kind == 'splitE':
                pins = {'c': (0, 0, 'w', attrs['incoming'])}; pins.update({'t%d' % p: (20, -10 * (n - p), 'e', gl_[p]) for p in range(n)})
                box = [0, -10 * n, 20, 10 * n]
            else:
                pins = {'c': (0, 0, 'e', attrs['incoming'])}; pins.update({'t%d' % p: (-20, 10 * (p + 1), 'w', gl_[p]) for p in range(n)})
                box = [-20, 0, 20, 10 * (n + 1)]
            return dict(pins=pins, box=box)
        if kind == 'pin_in': return dict(pins={'p': (0, 0, 'e', attrs.get('width', 1))}, box=[-30, -10, 30, 20])
        if kind == 'pin_out': return dict(pins={'p': (0, 0, 'w', attrs.get('width', 1))}, box=[0, -10, 30, 20])
        if kind == 'text': return dict(pins={}, box=[0, -8, 10 * len(attrs['text']) + 4, 16])
        raise KeyError(kind)

    def pin(self, name):
        e = self.info['pins'][name]
        p = Pin((self.x + e[0], self.y + e[1], e[2]))
        p.w = e[3] if len(e) > 3 else None
        p.owner = '%s.%s' % (self.label or self.kind, name)
        return p

    def box(self):
        bx, by, w, h = self.info['box']
        return (self.x + bx, self.y + by, self.x + bx + w, self.y + by + h)


class Chip:
    def __init__(self, name):
        self.name, self.parts, self.nets = name, [], []

    def add(self, kind, x, y, label=None, **attrs):
        p = Part(kind, x, y, attrs, label); self.parts.append(p); return p

    def text(self, x, y, t):                                 # left aligned: (x, y) is the left end of the text
        return self.add('text', x, y, text=t)

    def input(self, x, y, label, width=1): return self.add('pin_in', x, y, label=label, width=width)
    def output(self, x, y, label, width=1): return self.add('pin_out', x, y, label=label, width=width)

    def net(self, *pins, name=None, width=1):
        self.nets.append(dict(pins=list(pins), name=name, width=width))

    # ------------------------------------------------------------------ routing
    def resolve_widths(self):
        for net in self.nets:
            ws = {}
            for p in net['pins']:
                if getattr(p, 'w', None): ws.setdefault(p.w, []).append(getattr(p, 'owner', '?'))
            if len(ws) > 1: raise ValueError('width mismatch on net %r: %r' % (net['name'], ws))
            if ws:
                w = next(iter(ws))
                if net.get('width', 1) not in (1, w) and net['width'] != w: raise ValueError('net %r declared %d wide but pins are %d wide' % (net['name'], net['width'], w))
                net['width'] = w

    def route_all(self, margin=200):
        self.resolve_widths()
        boxes = [p.box() for p in self.parts]
        xs = [b[0] for b in boxes] + [b[2] for b in boxes]; ys = [b[1] for b in boxes] + [b[3] for b in boxes]
        self.bounds = (min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin)
        self.solid = set()                                   # cells inside parts (edges included)
        for p in self.parts:
            x1, y1, x2, y2 = p.box()
            for x in range(-(-x1 // 10) * 10, x2 + 1, 10):
                for y in range(-(-y1 // 10) * 10, y2 + 1, 10): self.solid.add((x, y))
        self.pin_cells = set()
        for p in self.parts:
            for k in p.info['pins']:
                px, py, d = tuple(p.pin(k)); self.pin_cells.add((px, py)); self.solid.discard((px, py))
        self.owner = {}                                      # cell -> net index of the wire running through it (-1: unconnected pin, -2: label box)
        self.axes = {}                                       # cell -> set of 'h' / 'v' (directions a wire runs through it)
        self.nodes = set()                                   # corners, junctions, pins: foreign wires may not cross these
        self.crossed = set()                                 # cells where a foreign wire hops over this net
        self.edges = [set() for _ in self.nets]
        self.conn = [set() for _ in self.nets]
        self.reserved = []
        self.tunnels = []
        used = set()
        for p in self.parts:
            for k in p.info['pins']: used.add(tuple(p.pin(k)[:2]))
        for c in self.pin_cells: self.owner[c] = -1
        for ni, net in enumerate(self.nets):                 # reserve every pin cell and its port cell for its net
            for p in net['pins']:
                c = (p[0], p[1]); q = self.port(p)
                assert self.owner.get(c) == -1, ('pin used by two nets or not a part pin', p, net['name'])
                if q in self.solid or q in self.pin_cells: raise RuntimeError('pin port blocked %r net %r' % (p, net['name']))
                assert self.owner.get(q) in (None, ni), ('port cell shared', q)
                self.owner[c] = ni; self.owner[q] = ni; self.nodes.add(c); self.nodes.add(q)
        for ni, net in enumerate(self.nets):                 # keep two more cells straight out of each pin free for its net,
            for p in net['pins']:                            # so neighbouring pins can't wall each other in
                dx, dy = D[p[2]]
                for k in (2, 3):
                    r = (p[0] + dx * k, p[1] + dy * k)
                    if r not in self.solid and r not in self.pin_cells and self.owner.get(r) is None:
                        self.owner[r] = ni; self.reserved.append((ni, r))
        order = sorted(range(len(self.nets)), key=lambda i: self.hpwl(i))
        for i in order:
            self.route_net(i)
            for ni2, r in self.reserved:                     # give back the reserved cells this net did not use
                if ni2 == i and self.owner.get(r) == i and r not in self.edges_cells(i): del self.owner[r]
        for i in order:
            if self.nets[i]['name']: self.label_net(i)

    def edges_cells(self, i):
        out = set()
        for a, b in self.edges[i]: out.add(a); out.add(b)
        return out

    def hpwl(self, i):
        ps = self.nets[i]['pins']
        return (max(p[0] for p in ps) - min(p[0] for p in ps)) + (max(p[1] for p in ps) - min(p[1] for p in ps))

    def port(self, pin):
        x, y, d = pin
        dx, dy = D[d]
        return (x + dx, y + dy)

    def route_net(self, ni):
        net = self.nets[ni]; pins = net['pins']; conn = self.conn[ni]; edges = self.edges[ni]
        for k, p in enumerate(pins):
            c = (p[0], p[1]); q = self.port(p)
            edges.add((c, q)); self.axes.setdefault(c, set()).add('h' if p[2] in 'ew' else 'v'); self.axes.setdefault(q, set()).add('h' if p[2] in 'ew' else 'v')
            if k == 0: conn.update((c, q)); continue
            if q in conn: conn.add(c); continue              # an earlier path already ran through this port cell
            self.connect(ni, q)
            conn.add(c); conn.add(q)

    def connect(self, ni, start):
        conn = self.conn[ni]
        goals = {c for c in conn if c not in self.crossed and c not in self.pin_cells}
        xs = [c[0] for c in goals] + [start[0]]; ys = [c[1] for c in goals] + [start[1]]
        win = (min(xs) - 300, min(ys) - 300, max(xs) + 300, max(ys) + 300)
        TURN, CROSS = 4, 12
        ok = lambda n: (n not in self.solid and n not in self.pin_cells and win[0] <= n[0] <= win[2] and win[1] <= n[1] <= win[3])
        pq = [(0, start, None)]; best = {(start, None): 0}; prev = {}; end = None
        while pq:
            cost, c, d = heapq.heappop(pq)
            if best.get((c, d), 1e18) < cost: continue
            if c in goals and c != start: end = (c, d); break
            for nd, (dx, dy) in D.items():
                if d is not None and nd == OPP[d]: continue
                n = (c[0] + dx, c[1] + dy)
                if not ok(n): continue
                o = self.owner.get(n)
                step = 1 + (TURN if d is not None and nd != d else 0)
                if o is None or o == ni:
                    if o == ni and n in conn and n not in goals: continue          # a crossed cell of our own tree
                    nc = cost + step
                    if best.get((n, nd), 1e18) > nc:
                        best[(n, nd)] = nc; prev[(n, nd)] = (c, d, None); heapq.heappush(pq, (nc, n, nd))
                elif o >= 0 and n not in self.nodes and n not in self.crossed:     # hop over one or more straight foreign wires
                    perp = {'v' if nd in 'ew' else 'h'}
                    mids = []; m = n
                    while (self.owner.get(m) is not None and self.owner.get(m) >= 0 and self.owner.get(m) != ni and m not in self.nodes
                           and m not in self.crossed and self.axes.get(m) == perp and ok(m) and len(mids) < 12):
                        mids.append(m); m = (m[0] + dx, m[1] + dy)
                    if mids and ok(m) and self.owner.get(m) in (None, ni) and m not in self.crossed:
                        nc = cost + step + CROSS * len(mids)
                        if best.get((m, nd), 1e18) > nc:
                            best[(m, nd)] = nc; prev[(m, nd)] = (c, d, tuple(mids)); heapq.heappush(pq, (nc, m, nd))
        if end is None: raise RuntimeError('no route for net %r from %r' % (self.nets[ni]['name'] or ni, start))
        c, d = end; chain = [c]; hops = []
        while (c, d) in prev:
            a, ad, mid = prev[(c, d)]
            if mid is not None:
                for q in reversed(mid): chain.append(q); hops.append(q)
            chain.append(a); c, d = a, ad
        chain.reverse()
        for a, b in zip(chain, chain[1:]):
            self.edges[ni].add((a, b))
            ax = 'h' if a[1] == b[1] else 'v'
            for cell in (a, b):
                self.axes.setdefault(cell, set()).add(ax)
                if self.owner.get(cell) is None: self.owner[cell] = ni
                if cell not in hops: self.conn[ni].add(cell)
        for mid in hops:
            self.crossed.add(mid); self.axes[mid] = {'h', 'v'}
        for i, cell in enumerate(chain):
            if cell in hops: continue
            if i == 0 or i == len(chain) - 1: self.nodes.add(cell); continue
            p0, p1 = chain[i - 1], chain[i + 1]
            if (cell[0] - p0[0], cell[1] - p0[1]) != (p1[0] - cell[0], p1[1] - cell[1]): self.nodes.add(cell)

    def label_net(self, ni):
        net = self.nets[ni]; text = net['name']; w = LABEL_W(text)
        cands = sorted((c for c in self.conn[ni] if c not in self.nodes and c not in self.crossed and self.axes.get(c) == {'h'}),
                       key=lambda c: (c[0], c[1]))
        free = lambda q: q not in self.solid and q not in self.pin_cells and self.owner.get(q) is None
        for dist in (2, 3, 4, 5, 6, 8):
            for c in cands:
                for dy in (-1, 1):
                    a = (c[0], c[1] + dy * 10 * dist)
                    stub = [(c[0], c[1] + dy * 10 * k) for k in range(1, dist + 1)]
                    box = [(x, y) for x in range(a[0], a[0] + w + 10, 10) for y in range(a[1] - 10, a[1] + 11, 10)]
                    if all(free(q) for q in stub) and all(free(q) or q in stub for q in box):
                        self.tunnels.append((a, text, net['width']))
                        prevc = c
                        for s_ in stub: self.edges[ni].add((prevc, s_)); self.owner[s_] = ni; self.axes.setdefault(s_, set()).add('v'); prevc = s_
                        self.nodes.add(c); self.axes[c] = self.axes[c] | {'v'}
                        for q in box:
                            if self.owner.get(q) is None: self.owner[q] = -2
                        return
        print('  (no room for a label on net %r)' % text)

    # ------------------------------------------------------------------ output
    def segments(self, ni):
        """maximal straight wire segments of one net (split at nodes and junctions)"""
        adj = {}
        for a, b in self.edges[ni]:
            if a == b: continue
            adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
        segs = []
        seen = set()
        for a in sorted(adj):
            for b in sorted(adj[a]):
                if frozenset((a, b)) in seen: continue
                dx, dy = b[0] - a[0], b[1] - a[1]
                path = [a, b]; seen.add(frozenset((a, b)))
                cur = b
                while len(adj[cur]) == 2 and cur not in self.nodes and cur not in self.pin_cells:
                    nxt = [n for n in adj[cur] if n != path[-2]][0]
                    if (nxt[0] - cur[0], nxt[1] - cur[1]) != (dx, dy): break
                    seen.add(frozenset((cur, nxt))); path.append(nxt); cur = nxt
                segs.append((path[0], path[-1]))
        return segs

    def xml(self, circ_attrs=None):
        self.route_all()
        c = Circ(self.name)
        for p in self.parts:
            if p.kind == 'text':
                c.comp(9, p.x, p.y, 'Text', text=p.attrs['text'], halign='left'); continue
            if p.kind.startswith('split'):
                n = len(p.attrs['groups']); at = dict(facing='east' if p.kind == 'splitE' else 'west', fanout=n, incoming=p.attrs['incoming'])
                for gi, bits in enumerate(p.attrs['groups']):
                    for b in bits: at['bit%d' % b] = gi
                c.comp(0, p.x, p.y, 'Splitter', **at); continue
            if p.kind in ('pin_in', 'pin_out'):
                at = dict(appearance='classic', label=p.label)
                if p.kind == 'pin_out': at.update(facing='west', type='output')
                if p.attrs.get('width', 1) > 1: at['width'] = p.attrs['width']
                c.comp(0, p.x, p.y, 'Pin', **at); continue
            inf = p.info; at = dict(inf['attrs']); at.update(p.attrs)
            if p.kind.startswith('const'):
                at['value'] = hex(p.attrs.get('value', 0)) if isinstance(p.attrs.get('value', 0), int) else p.attrs['value']
            c.comp(inf['lib'], p.x, p.y, inf['name'], **at)
        for ni in range(len(self.nets)):
            for a, b in self.segments(ni): c.path(a, b)
        for a, text, w in self.tunnels:
            c.tunnel(a[0], a[1], text, 'west', w)
        return c.xml()


# ---------------------------------------------------------------------------------- multi-circuit projects
import subprocess
from circlib import write
JAR = 'C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar'
DUMP_DIR = os.environ.get('LOGISIM_DUMP_DIR', '.')


class Raw:
    def __init__(self, xml): self._x = xml
    def xml(self): return self._x


def pin_names(chip):
    """names of a chip's input and output pins in the order Logisim lists them on the box (by y, then x)"""
    ins = sorted([(p.y, p.x, p.label) for p in chip.parts if p.kind == 'pin_in'])
    outs = sorted([(p.y, p.x, p.label) for p in chip.parts if p.kind == 'pin_out'])
    return [n for _, _, n in ins], [n for _, _, n in outs]


class Project:
    """several circuits in one file; instance(name, x, y) places a sub-circuit box with ports probed from Logisim"""
    def __init__(self, path): self.path, self.chips, self.xmls = path, {}, []

    def add(self, chip):
        xml = chip.xml(); self.chips[chip.name] = chip; self.xmls.append(Raw(xml)); return chip

    def probe(self, name):
        key = 'inst_' + name
        if key in INFO: return
        stub = Circ('main'); stub.comp(None, 400, 400, name)
        tmp = self.path + '.probe.circ'
        write(tmp, self.xmls + [stub])
        dn = subprocess.run(['java', '-cp', JAR + ';' + DUMP_DIR, 'DumpNet', tmp], capture_output=True, text=True).stdout
        os.remove(tmp)
        cur = None; box = None
        for line in dn.splitlines():
            q = line.split('	')
            if q[0] == 'CIRCUIT': cur = q[1]
            if q[0] == 'COMP' and q[1] == name and cur == 'main':
                bm = re.match(r'\((-?\d+),(-?\d+)\): (\d+)x(\d+)', q[4]); ends = []
                for e in q[5:]:
                    pt, w, kind = e.rsplit(':', 2); m = re.match(r'\((-?\d+),(-?\d+)\)', pt)
                    ends.append((int(m[1]) - 400, int(m[2]) - 400, kind, int(w)))
                box = (int(bm[1]) - 400, int(bm[2]) - 400, int(bm[3]), int(bm[4]), ends)
        assert box, 'could not probe ' + name
        ins_n, outs_n = pin_names(self.chips[name])
        ins = sorted([e for e in box[4] if 'i' in e[2]], key=lambda e: (e[1], e[0])); outs = sorted([e for e in box[4] if 'o' in e[2]], key=lambda e: (e[1], e[0]))
        assert len(ins) == len(ins_n) and len(outs) == len(outs_n), (name, len(ins), len(ins_n), len(outs), len(outs_n))
        pins = {n: (e[0], e[1], 'w', e[3]) for n, e in zip(ins_n, ins)}; pins.update({n: (e[0], e[1], 'e', e[3]) for n, e in zip(outs_n, outs)})
        INFO[key] = dict(lib=None, name=name, attrs={}, pins=pins, box=[box[0], box[1], box[2], box[3]])

    def instance(self, chip, name, x, y):
        self.probe(name); return chip.add('inst_' + name, x, y, label=None)

    def write(self, main_chip=None):
        circs = list(self.xmls)
        if main_chip is not None: circs.append(Raw(main_chip.xml()))
        write(self.path, circs)
