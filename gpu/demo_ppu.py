"""Draws a demo scene through the ring-of-commands interface: tile art, a clouded sky, ground, a smiley made of 4 sprites + 2 balls."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ppu as T
from ppu_model import TILES, MAP, FILL, PAL, SPRITES, SCROLL

def pack(rows):                                  # 8 strings of 8 hex digits -> 32 bytes
    out = []
    for r in rows:
        d = [int(ch, 16) for ch in r]
        out += [(d[i] << 4) | d[i + 1] for i in range(0, 8, 2)]
    return out

PAL16 = [0x6BF, 0xFFF, 0xA32, 0x521, 0x3A3, 0x161, 0xFD0, 0x000, 0x888, 0xFC9, 0x23C, 0xD11, 0xF80, 0xCEF, 0x9AF, 0x333]
brick = pack(['22222222', '22222232', '33333333', '22232222', '22222222', '23222222', '33333333', '22222322'])
grass = pack(['44444444', '45454544', '54545454', '33333333', '33433333', '33333343', '33333333', '33333333'])
dirt = pack(['33333333', '33353333', '33333333', '33333533', '35333333', '33333333', '33333353', '33333333'])
def cloud(l):
    rows = []
    for y in range(8):
        r = ''
        for x in range(8):
            gx = x + 8 * l
            on = ((gx - 12) ** 2 / 100 + (y - 4) ** 2 / 9 < 1) or ((gx - 6) ** 2 / 30 + (y - 5) ** 2 / 6 < 1) or ((gx - 18) ** 2 / 30 + (y - 5) ** 2 / 6 < 1)
            r += 'D' if y > 5 and on else ('1' if on else '0')
        rows.append(r)
    return pack(rows)
def face():                                      # 16x16 smiley, split into 4 tiles: top-left, top-right, bottom-left, bottom-right
    g = [['0'] * 16 for _ in range(16)]
    for y in range(16):
        for x in range(16):
            r = math.hypot(x - 7.5, y - 7.5)
            if r < 7.5: g[y][x] = '7' if r > 6.3 else '6'
    for (ex, ey) in ((5, 5), (10, 5)):
        for dy in (0, 1):
            for dx in (0, 1): g[ey + dy][ex + dx] = '7'
    for x in range(4, 12):
        y = 10 + (1 if 5 < x < 10 else 0) if 4 < x < 11 else 9
        g[y][x] = '7'
    g[9][4] = g[9][11] = '7'
    tiles = []
    for ty in (0, 8):
        for tx in (0, 8): tiles.append(pack([''.join(g[ty + y][tx:tx + 8]) for y in range(8)]))
    return tiles
ball = pack(['00BBBB00', '0BCCBBB0', 'BCCBBBBB', 'BCBBBBBB', 'BBBBBBBB', 'BBBBBBBB', '0BBBBBB0', '00BBBB00'])

TILESET = [[0] * 32, brick, grass, dirt, cloud(0), cloud(1), cloud(2), ball] + face()      # tile numbers 0..11
s = T.Scene()
for i, v in enumerate(PAL16): s.command(PAL, i, (v >> 8) & 15, (v >> 4) & 15, v & 15)
data = [b for t in TILESET for b in t]
s.put(0x9000, data); s.command(TILES, 0x90, 0x00, 0x00, 0x00, len(data) >> 8, len(data) & 255)
tmap = [0] * 960
for y in range(30):
    for x in range(32):
        if y == 26: tmap[y * 32 + x] = 2
        elif y > 26: tmap[y * 32 + x] = 1 if (x + y) % 2 == 0 else 3
for (cx, cy) in ((3, 3), (14, 5), (24, 2), (9, 9)):
    for k in range(3): tmap[cy * 32 + cx + k] = 4 + k
s.put(0xA000, tmap); s.command(MAP, 0xA0, 0x00, 0x00, 0x00, 0x03, 0xC0)
s.command(SCROLL, 16, 0)
spr = [192, 8, 0, 100, 192, 9, 0, 108, 200, 10, 0, 100, 200, 11, 0, 108,     # the smiley: 2x2 sprites
       188, 7, 0, 112, 160, 7, 0, 150, 120, 7, 0, 60, 90, 7, 0, 200]       # balls (the first one overlaps the smiley)
s.put(0xB000, spr); s.command(SPRITES, 0xB0, 0x00, 0x00, 0x00, 0x00, 32)
s.ring_bell()
rows, _ = s.run()
exp = s.model.render()
print('demo matches the model:', rows == exp)
import shutil; shutil.copy(os.path.join(T.HERE, 'out', 'ppu_last.png'), os.path.join(T.HERE, 'out', 'ppu_demo.png'))
