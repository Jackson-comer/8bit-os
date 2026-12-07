"""Fast emulator of 8BITCPU_HIII_sys.circ: CPU + TTY + keyboard + XRAM + WORD port + TIMER + RTC.
python hemu.py prog.hex CYCLES [@cycle:text ...]     (~ = Enter, < = Backspace), prints the TTY like TtyRun.
Or import: m = Machine(words); m.type(text); m.run(n); m.screen()
"""
import sys, time

TIMER_OFS = 1                          # circuit counter value - emulator cycle count at the snapshot

def sext(b): return b - 256 if b & 128 else b

class Machine:
    def __init__(self, words):
        self.ram = [0] * 65536
        for i, w in enumerate(words): self.ram[i] = w
        self.reg = [0] * 16
        self.pc, self.npc = 0, 1
        self.flag = 0                      # A < B (signed), set by CMP
        self.keys = []
        self.rows = ['']
        self.xram = {}
        self.xaddr = 0
        self.word = 0
        self.armed = False
        self.snap = 0                      # TIMER latch (cycle count at the last FC00 write)
        self.clock = time.time             # RTC source (tests replace it with a fake clock)
        self.epoch = 0                     # RTC latch (epoch seconds at the last FB00 write)
        self.tz = 0                        # RTC timezone register (signed hours)
        self.cycles = 0
        self.halted_at = None
        self.trace_uninit = True

    # ---- TTY (12 x 40)
    def tty(self, c):
        if c == 12: self.rows = ['']; return
        if c == 10 or c == 13: self.rows.append(''); return
        if c == 8:
            self.rows[-1] = self.rows[-1][:-1]; return
        if c < 32 or c > 126: return
        if len(self.rows[-1]) >= 40: self.rows.append('')
        self.rows[-1] += chr(c)
    def screen(self):
        r = self.rows[-12:]
        return r + [''] * (12 - len(r))
    def show(self):
        print('+' + '-' * 40 + '+')
        for r in self.screen(): print('|%-40s|' % r)
        print('+' + '-' * 40 + '+')

    def type(self, text):                  # Logisim keyboard holds 32 keys, the rest are dropped
        for ch in text:
            if len(self.keys) < 32: self.keys.append(10 if ch == '~' else 8 if ch == '<' else ord(ch))

    # ---- slots
    def rd(self, s):
        if s == 15:
            a = self.reg[12] << 8 | self.reg[13]
            hi = a >> 8
            if hi == 0xFF: return (0x80 | self.keys[0]) if self.keys else 0
            if hi == 0xFC: return self.snap >> (16 - 8 * min(a & 3, 2)) & 255
            if hi == 0xFB: return self.rtc_byte(a & 15)
            if hi == 0xFE:
                if self.xaddr not in self.xram and self.trace_uninit:
                    raise RuntimeError('read of unwritten XRAM %06X at pc %04X' % (self.xaddr, self.pc))
                v = self.xram.get(self.xaddr, 0)
                if a & 255 == 1: self.xaddr = (self.xaddr + 1) & 0xFFFFFF
                return v
            return self.ram[a] & 255
        if s in (8, 9, 10, 11, 14): raise RuntimeError('read of unconnected slot %d at %04X' % (s, self.pc))
        return self.reg[s]
    def wr(self, s, v):
        v &= 255
        if s == 15:
            a = self.reg[12] << 8 | self.reg[13]
            self.ram[a] = self.word if self.armed else (v | (0xFFFF00 if v & 128 else 0))
            self.armed = (a == 0xFD02)
            hi, lo = a >> 8, a & 255
            if hi == 0xFF:
                if lo == 0: self.tty(v)
                elif lo == 1 and self.keys: self.keys.pop(0)
            elif hi == 0xFE:
                if lo == 0: self.xaddr = (self.xaddr << 8 | v) & 0xFFFFFF
                elif lo == 1: self.xram[self.xaddr] = v; self.xaddr = (self.xaddr + 1) & 0xFFFFFF
            elif hi == 0xFB:
                if lo == 0: self.epoch = int(self.clock()) & 0xFFFFFFFF
                elif lo == 1: self.tz = v - 256 if v & 128 else v
            elif hi == 0xFC:
                if lo == 0: self.snap = (self.cycles + TIMER_OFS) & 0xFFFFFF
            elif hi == 0xFD:
                if lo == 1: self.word = (self.word << 8 | v) & 0xFFFFFF
            return
        if s in (9, 8, 10, 11, 14): return
        self.reg[s] = v

    def rtc_byte(self, i):                 # RTC box read mux (FB00..FB0A), like the circuit
        loc = (self.epoch + self.tz * 3600) & 0xFFFFFFFF
        days, r = divmod(loc, 86400)
        v = [r // 3600, r % 3600 // 60, r % 60, days % 7, days >> 8, days,
             self.epoch >> 24, self.epoch >> 16, self.epoch >> 8, self.epoch, self.tz]
        return v[i] & 255 if i < len(v) else 0

    def step(self):
        w = self.ram[self.pc]
        h, l, op = w >> 16 & 255, w >> 8 & 255, w >> 4 & 15
        nxt = self.npc + 1
        if op == 0: pass
        elif op == 1: self.wr(l, self.rd(h))
        elif op == 2: self.wr(l, h)
        elif op == 3:
            A, B = self.reg[1], self.reg[0]
            if h == 0: r = A + B
            elif h == 1: r = A - B
            elif h == 2: r = A * B
            elif h == 8: self.flag = 1 if sext(A) < sext(B) else 0; r = 0
            else: raise RuntimeError('ALU op %d not modelled (pc %04X)' % (h, self.pc))
            if h != 8: self.wr(l, r)
        elif op == 4: nxt = h << 8 | l
        elif op == 5: nxt = self.reg[12] << 8 | self.reg[13]
        elif op == 7:
            if self.flag: nxt = h << 8 | l
        else: raise RuntimeError('bad opcode %X at %04X: %06X' % (op, self.pc, w))
        if op in (4, 5, 7) and nxt == self.pc and self.ram[self.npc] == 0:
            self.halted_at = self.pc           # jmp-to-self idle loop
        self.pc, self.npc = self.npc, nxt
        self.cycles += 1

    def run(self, n, until_idle=False):
        for _ in range(n):
            self.step()
            if until_idle and self.halted_at is not None: break

def load_hex(path):
    t = open(path).read().split()
    out = []
    for tok in t[2:]:
        if '*' in tok: k, v = tok.split('*'); out += [int(v, 16)] * int(k)
        else: out.append(int(tok, 16))
    return out

if __name__ == '__main__':
    m = Machine(load_hex(sys.argv[1]))
    m.trace_uninit = False
    n = int(sys.argv[2])
    keys = {}
    for a in sys.argv[3:]:
        c, t = a[1:].split(':', 1); keys[int(c)] = t
    for cyc in range(n):
        if cyc in keys: m.type(keys[cyc])
        m.step()
    m.show()
