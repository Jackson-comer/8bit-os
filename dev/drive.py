import sys
from hemu import Machine, load_hex
class M(Machine):
    def rd(self, s):
        if s == 15 and self.reg[12] == 0xFF and not self.keys: self.idle += 1
        return super().rd(s)
def settle(m, limit=3_000_000):
    m.idle = 0; c0 = m.cycles
    while m.idle < 3 and m.cycles - c0 < limit: m.step()
    return m.cycles - c0
def session(steps, show_each=False, hexf='os.hex'):
    m = M(load_hex(hexf)); m.trace_uninit = False
    log = [('boot', settle(m))]
    for s in steps:
        m.type(s); n = settle(m); log.append((s, n))
        if show_each: print(repr(s), n); m.show()
    return m, log
if __name__ == '__main__':
    steps = [a.replace('\n', '~') for a in sys.argv[1:]]
    m, log = session(steps, show_each=True)
