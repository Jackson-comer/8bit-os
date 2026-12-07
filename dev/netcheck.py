# netcheck.py FILE.circ PROBE.txt CIRCUIT : checks one sub-circuit's drawing
#   - no wire ends in the middle of another wire, no port sits in the middle of a wire
#   - every wire group has exactly one driver (output port) and at least one input
#   - lists ports that are left unconnected (so they can be eyeballed)
import re, sys
f, probe, name = sys.argv[1:4]
s = open(f, encoding='utf-8').read()
a = s.index('<circuit name="%s">' % name); b = s.index('</circuit>', a)
wires = [tuple(map(int, m)) for m in re.findall(r'<wire from="\((\d+),(\d+)\)" to="\((\d+),(\d+)\)"/>', s[a:b])]
ports = []                                          # (x, y, kind, comp)
cur = None
for line in open(probe, encoding='utf-8'):
    if line.startswith('== '): cur = line[3:].strip(); continue
    if cur != name or line.startswith(' '): continue
    comp = line.split(' :')[0]
    for x, y, k in re.findall(r'\((\d+),(\d+)\)(i?o?)w', line):
        ports.append((int(x), int(y), k, comp))
def inside(p, w):
    x, y = p; x1, y1, x2, y2 = w
    if x1 == x2 == x: return min(y1, y2) < y < max(y1, y2)
    if y1 == y2 == y: return min(x1, x2) < x < max(x1, x2)
    return False
err = []
ends = {(w[0], w[1]) for w in wires} | {(w[2], w[3]) for w in wires}
for w in wires:
    if w[0] != w[2] and w[1] != w[3]: err.append('diagonal wire %r' % (w,))
for p in ends:
    for w in wires:
        if inside(p, w): err.append('wire end %r in the middle of wire %r' % (p, w))
for x, y, k, c in ports:
    for w in wires:
        if inside((x, y), w): err.append('port %r of %s in the middle of wire %r' % ((x, y), c, w))
for i, w in enumerate(wires):                       # collinear overlap = Logisim merges them
    for v in wires[i + 1:]:
        if w[0] == w[2] == v[0] == v[2] and max(min(w[1], w[3]), min(v[1], v[3])) < min(max(w[1], w[3]), max(v[1], v[3])): err.append('overlap %r %r' % (w, v))
        if w[1] == w[3] == v[1] == v[3] and max(min(w[0], w[2]), min(v[0], v[2])) < min(max(w[0], w[2]), max(v[0], v[2])): err.append('overlap %r %r' % (w, v))
par = {p: p for p in ends}
def find(p):
    while par[p] != p: par[p] = par[par[p]]; p = par[p]
    return p
for w in wires: par[find((w[0], w[1]))] = find((w[2], w[3]))
nets = {}
for x, y, k, c in ports:
    if (x, y) in par: nets.setdefault(find((x, y)), []).append((k, c, (x, y)))
groups = {}
for p in ends: groups.setdefault(find(p), None)
for g in groups:
    ps = nets.get(g, [])
    drv = [p for p in ps if p[0] == 'o']
    bid = [p for p in ps if p[0] == 'io']          # splitter ends / tunnels count both ways
    sink = [p for p in ps if p[0] == 'i']
    if len(drv) > 1: err.append('net %r has %d drivers: %r' % (g, len(drv), drv))
    if not drv and not bid: err.append('net %r has no driver: %r' % (g, ps))
    if not sink and not bid and len(ps) < 2: err.append('net %r goes nowhere: %r' % (g, ps))
conn = {(x, y) for x, y, k, c in ports if (x, y) in par}
touch = {}
for x, y, k, c in ports: touch.setdefault((x, y), []).append(c)
free = [(c, (x, y), k) for x, y, k, c in ports if (x, y) not in par and len(touch[(x, y)]) < 2]
print('%d wires, %d nets, %d errors' % (len(wires), len(groups), len(err)))
for e in err: print('  ' + e)
print('unconnected ports:')
for c, p, k in free: print('  %-40s %r %s' % (c, p, k))
