"""The 8-bit CPU emulator (dev/hemu.py) with the PPU attached: FA00/FA01 registers, DMA out of RAM, frames at the PPU's own pace.
CPU ~4 kHz, PPU 1 MHz (1 pixel per PPU clock): one 256x240 frame = 61.44 ms = 245.76 CPU cycles, decoupled from the CPU."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dev')); sys.path.insert(0, os.path.join(HERE, '..', 'gpu'))
from hemu import Machine, load_hex
from ppu_model import PPU, render_np

CPU_HZ, PPU_HZ = 4000, 1_000_000
FRAME_CYCLES = 256 * 240 / PPU_HZ * CPU_HZ        # CPU cycles per PPU frame


class RamView:
    def __init__(self, m): self.m = m
    def get(self, a, d=0): return self.m.ram[a & 0xFFFF] & 255


class PpuMachine(Machine):
    def __init__(self, words, nspr=8):
        super().__init__(words)
        self.trace_uninit = False
        self.ppu, self.ring, self.busy_until, self.frame_no = PPU(nspr), 0, 0.0, 0
        self.next_frame = FRAME_CYCLES
        self.frames, self.log = [], []
        self.view = RamView(self)

    def addr(self): return self.reg[12] << 8 | self.reg[13]

    def rd(self, s):
        if s == 15 and self.addr() >> 8 == 0xFA:
            lo = self.addr() & 255
            if lo == 0: return self.ppu.head
            if lo == 1: return self.ring
            if lo == 2: return 1 if self.cycles < self.busy_until or self.ppu.head != getattr(self, 'tail', 0) else 0
            if lo == 3: return self.frame_no & 255
            if lo == 4: return int(((self.cycles % FRAME_CYCLES) / FRAME_CYCLES) * 240) & 255
            return 0
        return super().rd(s)

    def wr(self, s, v):
        super().wr(s, v)
        if s == 15 and self.addr() >> 8 == 0xFA:
            lo = self.addr() & 255
            if lo == 1: self.ring = v & 127
            elif lo == 0:
                tail = v & 63; self.tail = tail
                cost, h = 0, self.ppu.head
                while h != tail:
                    c = [self.view.get((self.ring << 9) | (h << 3) | k) for k in range(8)]
                    n = ((c[5] << 8) | c[6]) if (c[0] & 7) in (1, 2, 3, 5) else 0
                    cost += 12 + n; h = (h + 1) & 63
                self.ppu.run(self.view, self.ring, tail)
                self.busy_until = max(self.busy_until, self.cycles) + cost / (PPU_HZ / CPU_HZ)

    def step(self):
        super().step()
        if self.cycles >= self.next_frame:             # the PPU finished a frame
            self.next_frame += FRAME_CYCLES; self.frame_no += 1
            self.frames.append(render_np(self.ppu))

    def var(self, addr): return self.ram[addr] & 255
