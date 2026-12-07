"""Python model of the PPU (commands, memories, renderer) - the reference the circuit is tested against and the start of the fast emulator.

The model works on a RAM dict (byte values) and a list of ring commands; render() gives the 256x240 picture as RGB hex strings.
"""
import numpy as np
W, H = 256, 240
TILES, MAP, FILL, PAL, SPRITES, SCROLL = 1, 2, 3, 4, 5, 6


class PPU:
    def __init__(self, nspr=8):
        self.nspr = nspr
        self.pat = [0] * 8192                    # tile pattern bytes (2 pixels each, high nibble = left)
        self.map = [0] * 1024
        self.pal = [0] * 16                      # 12-bit RGB 4-4-4
        self.spr = [[0, 0, 0] for _ in range(nspr)]      # [Y, tile, X]
        self.scx = self.scy = 0
        self.head = 0

    def run(self, ram, ring_base, tail):
        """execute ring commands from HEAD up to TAIL (ring_base = RING register value, the ring sits at RING*512)"""
        while self.head != tail:
            a = (ring_base << 9) | (self.head << 3)
            c = [ram.get((a + k) & 0xFFFF, 0) for k in range(8)]
            self.exec(ram, c)
            self.head = (self.head + 1) & 63

    def exec(self, ram, c):
        op = c[0] & 7
        src, dst, n = (c[1] << 8) | c[2], ((c[3] << 8) | c[4]), (c[5] << 8) | c[6]
        if op == TILES:
            for i in range(n): self.pat[(dst + i) & 0x1FFF] = ram.get((src + i) & 0xFFFF, 0)
        elif op == MAP:
            for i in range(n): self.map[(dst + i) & 0x3FF] = ram.get((src + i) & 0xFFFF, 0)
        elif op == FILL:
            for i in range(n): self.map[(dst + i) & 0x3FF] = c[1]
        elif op == PAL:
            self.pal[c[1] & 15] = ((c[2] & 15) << 8) | ((c[3] & 15) << 4) | (c[4] & 15)
        elif op == SPRITES:
            for i in range(n):
                b = (dst + i) & 0x1F
                s, f = b >> 2, b & 3
                if s < self.nspr and f != 2: self.spr[s][{0: 0, 1: 1, 3: 2}[f]] = ram.get((src + i) & 0xFFFF, 0)
        elif op == SCROLL:
            self.scx, self.scy = c[1], c[2]

    def pixel(self, x, y):
        sx, sy = (x + self.scx) & 255, (y + self.scy) & 255
        tile = self.map[(sy >> 3) * 32 + (sx >> 3)]
        byte = self.pat[tile * 32 + (sy & 7) * 4 + ((sx >> 1) & 3)]
        idx = (byte >> 4) if (sx & 1) == 0 else (byte & 15)
        for s in range(self.nspr):
            sy_, st, sx_ = self.spr[s]
            dx, dy = (x - sx_) & 255, (y - sy_) & 255
            if dx < 8 and dy < 8:
                b = self.pat[st * 32 + dy * 4 + (dx >> 1)]
                c = (b >> 4) if (dx & 1) == 0 else (b & 15)
                if c:
                    idx = c
                    break
        return idx

    def render(self):
        rows = []
        for y in range(H):
            row = []
            for x in range(W):
                v = self.pal[self.pixel(x, y)]
                row.append('%02X%02X%02X' % (((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17))
            rows.append(row)
        return rows


def cmd(op, *args):
    b = [op] + list(args)
    return (b + [0] * 8)[:8]


def render_np(ppu):
    """fast numpy renderer, same picture as PPU.render() (uint8 array 240 x 256 x 3)"""
    pat, mp = np.array(ppu.pat, dtype=np.int32), np.array(ppu.map, dtype=np.int32)
    xs, ys = np.arange(W), np.arange(H)
    sx, sy = (xs[None, :] + ppu.scx) & 255, (ys[:, None] + ppu.scy) & 255
    tile = mp[(sy >> 3) * 32 + (sx >> 3)]
    byte = pat[tile * 32 + (sy & 7) * 4 + ((sx >> 1) & 3)]
    idx = np.where((sx & 1) == 0, byte >> 4, byte & 15)
    for s in reversed(range(ppu.nspr)):                      # sprite 0 ends up on top
        y0, t, x0 = ppu.spr[s]
        for dy in range(8):
            y = (y0 + dy) & 255
            if y >= H: continue
            for dx in range(8):
                x = (x0 + dx) & 255
                b = pat[t * 32 + dy * 4 + (dx >> 1)]
                c = (b >> 4) if (dx & 1) == 0 else (b & 15)
                if c: idx[y, x] = c
    pal = np.array([[((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17] for v in ppu.pal], dtype=np.uint8)
    return pal[idx]
