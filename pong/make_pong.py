"""Writes pong.asm: the game code (hand written below) plus the data the PPU pulls out of RAM: command ring, tiles, tile map, sprite table.
   python make_pong.py && python ../asm.py pong.asm
Coordinates in the game are in 2-pixel units (0..127 across, 0..119 down) so signed byte compares work; sprites get 2 * value."""
RING, TILES, MAP, SPR = 0x1000, 0x1200, 0x1600, 0x1A00          # RAM addresses of the data blocks (all below the variables at 0x2C00)
RINGREG = RING >> 9                                             # FA01 = ring base / 512

# ----------------------------------------------------------------------------- tiles (8x8, one hex digit per pixel = palette index)
def rows(*r): return list(r)
T = {}
T[0] = ['00000000'] * 8
T[1] = ['00000033'] * 5 + ['00000000'] * 3                                   # net dash
T[2] = ['00000000'] * 6 + ['11111111'] * 2                                   # top wall
T[3] = ['11111111'] * 2 + ['00000000'] * 6                                   # bottom wall
T[4] = ['11111111'] * 8                                                      # paddle
T[5] = ['00222200', '02222220', '22222222', '22222222', '22222222', '22222222', '02222220', '00222200']   # ball
FONT = {                                                                     # 5x7 digits
 0: ['01110', '10001', '10011', '10101', '11001', '10001', '01110'], 1: ['00100', '01100', '00100', '00100', '00100', '00100', '01110'],
 2: ['01110', '10001', '00001', '00010', '00100', '01000', '11111'], 3: ['11111', '00010', '00100', '00010', '00001', '10001', '01110'],
 4: ['00010', '00110', '01010', '10010', '11111', '00010', '00010'], 5: ['11111', '10000', '11110', '00001', '00001', '10001', '01110'],
 6: ['00110', '01000', '10000', '11110', '10001', '10001', '01110'], 7: ['11111', '00001', '00010', '00100', '01000', '01000', '01000'],
 8: ['01110', '10001', '10001', '01110', '10001', '10001', '01110'], 9: ['01110', '10001', '10001', '01111', '00001', '00010', '01100']}
for d, g in FONT.items(): T[6 + d] = ['0' + ''.join('1' if c == '1' else '0' for c in r) + '00' for r in g] + ['00000000']
NTILES = 16

def pack(t):
    out = []
    for r in t:
        d = [int(c, 16) for c in r]
        out += [(d[i] << 4) | d[i + 1] for i in range(0, 8, 2)]
    return out

tiledata = [b for n in range(NTILES) for b in pack(T[n])]

# ----------------------------------------------------------------------------- tile map 32 x 30: walls, dashed net
tmap = [0] * 960
for x in range(32): tmap[x] = 2; tmap[29 * 32 + x] = 3
for y in range(1, 29): tmap[y * 32 + 15] = 1

# ----------------------------------------------------------------------------- sprite table: 8 sprites x [Y, tile, attr, X]
spr = [0] * 32
def sp(i, y, t, x): spr[4 * i:4 * i + 4] = [y, t, 0, x]
sp(0, 112, 5, 120)                     # ball
sp(1, 104, 4, 8); sp(2, 112, 4, 8)     # left paddle (two sprites)
sp(3, 104, 4, 240); sp(4, 112, 4, 240) # right paddle
sp(5, 24, 6, 104); sp(6, 24, 6, 144)   # score digits
# ----------------------------------------------------------------------------- command ring: 8 setup commands, then SPRITES in every slot
def cmd(op, *a): return ([op] + list(a) + [0] * 7)[:8]
ring = []
for i, v in enumerate([0x000, 0xFFF, 0xFE0, 0x666]): ring.append(cmd(4, i, (v >> 8) & 15, (v >> 4) & 15, v & 15))           # PAL 0..3
ring.append(cmd(1, TILES >> 8, TILES & 255, 0, 0, (NTILES * 32) >> 8, (NTILES * 32) & 255))                                  # TILES src dst count
ring.append(cmd(2, MAP >> 8, MAP & 255, 0, 0, 960 >> 8, 960 & 255))                                                         # MAP
ring.append(cmd(6, 0, 0))                                                                                                    # SCROLL 0,0
ring.append(cmd(5, SPR >> 8, SPR & 255, 0, 0, 0, 32))                                                                        # SPRITES (first frame)
while len(ring) < 64: ring.append(cmd(5, SPR >> 8, SPR & 255, 0, 0, 0, 32))                                                  # the same command in every slot

def words(addr, data, what):
    s = ['.org 0x%04X   ; %s' % (addr, what)]
    for i in range(0, len(data), 8): s.append('    ' + '\n    '.join('.word %d' % b for b in data[i:i + 8]))
    return '\n'.join(s)

equs = '\n'.join('.equ %s 0x%04X' % (n, v) for n, v in [
    ('CODE_END', 0xFFF), ('PPU_TAIL', 0xFA00), ('PPU_RING', 0xFA01), ('PPU_STATUS', 0xFA02), ('KEY', 0xFF00), ('KEYPOP', 0xFF01),
    ('S_BALL_Y', SPR + 0), ('S_BALL_X', SPR + 3), ('S_PL1_Y', SPR + 4), ('S_PL2_Y', SPR + 8), ('S_PR1_Y', SPR + 12), ('S_PR2_Y', SPR + 16),
    ('S_SL_TILE', SPR + 21), ('S_SR_TILE', SPR + 25)])

CODE = r'''
; ============================================================================================================
; PONG for the 8-bit CPU + 256x240 PPU.   Left paddle: W / S keys.   Right paddle: the computer.
; Game units are 2 pixels (x 0..127, y 0..119) so signed compares work; sprites get 2 * the value.
; Per frame the CPU only edits the sprite table in RAM and rings the PPU doorbell (the same SPRITES command sits in every ring slot).
; ============================================================================================================
.var tail
.var bx
.var by
.var dx
.var dy
.var pl
.var pr
.var sl
.var sr

start:
    storei 8, PPU_RING              ; command ring at 8 * 512 = 0x1000 (built into the program image)
    storei 8, PPU_TAIL              ; ring the bell for the 8 setup commands (palette, tiles, map, scroll, sprites)
    storei 9, tail                  ; the next doorbell value
    storei 60, bx
    storei 56, by
    storei 2, dx
    storei 1, dy
    storei 52, pl
    storei 52, pr
    storei 0, sl
    storei 0, sr
wait_setup:                         ; wait until the chip has worked through the setup commands (status bit 0 = busy)
    load R1, PPU_STATUS
    jnz R1, wait_setup

frame:
; ---------------------------------------------------------------- left paddle: W up, S down
    load R1, KEY                    ; bit 7 set (negative) = a key is waiting
    jlti R1, 0, got_key
    go no_key
got_key:
    add R1, 128                     ; strip bit 7 -> the character
    storei 0, KEYPOP                ; drop the key
    jeq R1, 'w', key_up
    jeq R1, 's', key_down
    go no_key
key_up:
    load R2, pl
    sub R2, 3
    jgti R2, 3, key_up_ok           ; stay inside the walls (pl >= 4)
    ldi 4, R2
key_up_ok:
    store R2, pl
    go no_key
key_down:
    load R2, pl
    add R2, 3
    jlti R2, 109, key_down_ok       ; pl <= 108
    ldi 108, R2
key_down_ok:
    store R2, pl
no_key:
; ---------------------------------------------------------------- right paddle: follow the ball, 1 unit per frame
    load R1, pr
    add R1, 4                       ; paddle centre
    load R2, by
    add R2, 2                       ; ball centre
    jlt R2, R1, ai_up
    jlt R1, R2, ai_down
    go ai_done
ai_up:
    load R3, pr
    sub R3, 1
    jgti R3, 3, ai_up_ok
    ldi 4, R3
ai_up_ok:
    store R3, pr
    go ai_done
ai_down:
    load R3, pr
    add R3, 1
    jlti R3, 109, ai_down_ok
    ldi 108, R3
ai_down_ok:
    store R3, pr
ai_done:
; ---------------------------------------------------------------- ball: R1 = bx  R2 = dx  R3 = by  R4 = dy
    load R1, bx
    load R2, dx
    load R3, by
    load R4, dy
    add R1, R2
    add R3, R4
; top / bottom walls: by in 4..112, bounce
    jgti R3, 3, top_ok
    ldi 4, R3
    ldi 0, A
    mov R4, B
    alu SUB, R4                     ; dy = -dy
top_ok:
    jlti R3, 113, bottom_ok
    ldi 112, R3
    ldi 0, A
    mov R4, B
    alu SUB, R4
bottom_ok:
; left paddle plane: ball left edge at x <= 8 and not yet past the paddle (bx >= 4)
    jgti R1, 8, right_plane
    jlti R1, 4, right_plane
    load R5, pl
    mov R3, A
    ldi 4, B
    alu ADD, R6                     ; R6 = by + 4 (ball bottom)
    jlt R5, R6, l_ov1               ; pl < by + 4
    go right_plane
l_ov1:
    add R5, 8                       ; R5 = pl + 8 (paddle bottom)
    jlt R3, R5, l_hit               ; by < pl + 8
    go right_plane
l_hit:
    ldi 9, R1                       ; bounce: bx = 9, dx = +2
    ldi 2, R2
    mov R3, A
    mov R5, B
    alu SUB, R6                     ; R6 = by - (pl + 8): where on the paddle (-12 top .. 4 bottom)
    jgti R6, 251, l_low             ; > -5: lower part of the paddle -> dy = +2
    jlti R6, 248, l_high            ; < -8: upper part -> dy = -2
    go right_plane
l_low:
    ldi 2, R4
    go right_plane
l_high:
    ldi 254, R4
right_plane:
; right paddle plane: ball right edge at x >= 120 and not past the paddle (bx <= 120)
    jlti R1, 116, edges
    jgti R1, 120, edges
    load R5, pr
    mov R3, A
    ldi 4, B
    alu ADD, R6
    jlt R5, R6, r_ov1
    go edges
r_ov1:
    add R5, 8
    jlt R3, R5, r_hit
    go edges
r_hit:
    ldi 115, R1                     ; bounce: bx = 115, dx = -2
    ldi 254, R2
    mov R3, A
    mov R5, B
    alu SUB, R6
    jgti R6, 251, r_low
    jlti R6, 248, r_high
    go edges
r_low:
    ldi 2, R4
    go edges
r_high:
    ldi 254, R4
edges:
; the ball got past a paddle: point for the other side, ball back to the middle
    jlti R1, 0, miss_left
    jgti R1, 124, miss_right
    go save_ball
miss_left:                          ; left player missed: right scores
    load R5, sr
    inc R5
    jlti R5, 10, sr_ok
    ldi 0, R5
sr_ok:
    store R5, sr
    ldi 60, R1
    ldi 254, R2                     ; serve towards the left player
    ldi 56, R3
    ldi 1, R4
    go save_ball
miss_right:
    load R5, sl
    inc R5
    jlti R5, 10, sl_ok
    ldi 0, R5
sl_ok:
    store R5, sl
    ldi 60, R1
    ldi 2, R2
    ldi 56, R3
    ldi 254, R4
save_ball:
    store R1, bx
    store R2, dx
    store R3, by
    store R4, dy
; ---------------------------------------------------------------- sprite table in RAM (x2 = pixels)
    mov R1, A                       ; ball X
    mov R1, B
    alu ADD, R5
    store R5, S_BALL_X
    mov R3, A                       ; ball Y
    mov R3, B
    alu ADD, R5
    store R5, S_BALL_Y
    load R1, pl                     ; left paddle: two sprites
    mov R1, A
    mov R1, B
    alu ADD, R5
    store R5, S_PL1_Y
    add R5, 8
    store R5, S_PL2_Y
    load R1, pr                     ; right paddle
    mov R1, A
    mov R1, B
    alu ADD, R5
    store R5, S_PR1_Y
    add R5, 8
    store R5, S_PR2_Y
    load R1, sl                     ; score digits = tile 6 + score
    add R1, 6
    store R1, S_SL_TILE
    load R1, sr
    add R1, 6
    store R1, S_SR_TILE
; ---------------------------------------------------------------- ring the doorbell: one more SPRITES command for the chip
    load R5, tail
    inc R5
    store R5, tail
    store R5, PPU_TAIL              ; the chip uses the low 6 bits
    go frame
'''

with open('pong.asm', 'w') as f:
    f.write('; pong.asm - generated by make_pong.py\n' + equs + '\n' + CODE + '\n')
    f.write(words(RING, [b for c in ring for b in c], 'command ring: 8 setup commands + SPRITES in every other slot') + '\n')
    f.write(words(TILES, tiledata, 'tile patterns: 16 tiles x 32 bytes') + '\n')
    f.write(words(MAP, tmap, 'tile map 32 x 30') + '\n')
    f.write(words(SPR, spr, 'sprite table: 8 x [Y, tile, attr, X]') + '\n')
print('wrote pong.asm')
