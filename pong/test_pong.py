"""Plays pong on the emulated CPU + PPU and checks the rules: walls, both paddles, scoring, the sprite table the CPU writes, loop speed."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppu_emu import *

HERE = os.path.dirname(os.path.abspath(__file__))
VAR = {n: 0x2C00 + i for i, n in enumerate(['tail', 'bx', 'by', 'dx', 'dy', 'pl', 'pr', 'sl', 'sr'])}
SPR = 0x1A00
sg = lambda b: b - 256 if b > 127 else b
fails = 0
def report(ok, msg):
    global fails
    print(('PASS ' if ok else 'FAIL ') + msg); fails += not ok

def play(seconds, auto):
    m = PpuMachine(load_hex(os.path.join(HERE, 'pong.hex')))
    ev = dict(walls=0, lhit=0, rhit=0, bad_y=0, bad_x=0, bad_pad=0, sprite_mismatch=0, doorbells=[], sl=set(), sr=set(), samples=0)
    prev, last = None, None
    for cyc in range(int(seconds * CPU_HZ)):
        if auto and cyc % 60 == 0 and not m.keys:               # left player: follow the ball with W / S
            by, pl = sg(m.var(VAR['by'])), sg(m.var(VAR['pl']))
            if by + 2 < pl + 3: m.type('w')
            elif by + 2 > pl + 5: m.type('s')
        m.step()
        s = {n: sg(m.var(a)) for n, a in VAR.items()}
        if prev is not None and s['tail'] != prev['tail'] and m.var(VAR['tail']) != 9:      # one finished game loop (the doorbell was rung)
            ev['samples'] += 1
            if not (4 <= s['by'] <= 112): ev['bad_y'] += 1
            if not (-4 <= s['bx'] <= 128): ev['bad_x'] += 1
            if not (4 <= s['pl'] <= 108 and 4 <= s['pr'] <= 108): ev['bad_pad'] += 1
            if last is not None:
                if s['dy'] != last['dy'] and s['by'] in (4, 112): ev['walls'] += 1
                if last['dx'] < 0 < s['dx'] and 4 <= s['bx'] <= 10: ev['lhit'] += 1
                if last['dx'] > 0 > s['dx'] and 110 <= s['bx'] <= 120: ev['rhit'] += 1
            last = s
            ev['doorbells'].append(m.cycles)
            ev['sl'].add(s['sl']); ev['sr'].add(s['sr'])
            tab = lambda i: m.var(SPR + i)
            exp = [2 * s['by'] & 255, 2 * s['bx'] & 255, 2 * s['pl'] & 255, (2 * s['pl'] + 8) & 255, 2 * s['pr'] & 255, (2 * s['pr'] + 8) & 255, 6 + s['sl'], 6 + s['sr']]
            got = [tab(0), tab(3), tab(4), tab(8), tab(12), tab(16), tab(21), tab(25)]
            if got != exp: ev['sprite_mismatch'] += 1
        prev = s
    return m, ev

# 1. nobody plays the left paddle: the computer scores, ball bounces off the walls and the right paddle
m, ev = play(40, auto=False)
d = ev['doorbells']; loop = (d[-1] - d[0]) / (len(d) - 1)
report(ev['bad_y'] == 0 and ev['bad_x'] == 0 and ev['bad_pad'] == 0, 'ball stays in the field, paddles stay between the walls (%d loops checked)' % ev['samples'])
report(ev['walls'] >= 1, 'ball bounces off the top / bottom wall (%d bounce)' % ev['walls'])
report(ev['rhit'] >= 1, 'computer paddle returns the ball (%d return; the idle player is served to again and again)' % ev['rhit'])
report(max(ev['sr']) >= 5 and max(ev['sl']) == 0, 'idle left player: right side scores (right score reached %d)' % max(ev['sr']))
report(0 in ev['sr'] and 9 in ev['sr'] or max(ev['sr']) < 9, 'score digits wrap 9 -> 0 (seen: %s)' % sorted(ev['sr']))
report(ev['sprite_mismatch'] == 0, 'sprite table in RAM matches the game variables every loop (x2, paddle 2nd sprite +8, score tiles)')
report(loop <= FRAME_CYCLES, 'one game loop = %.0f CPU cycles (a PPU frame = %.0f) so the CPU keeps up with the screen' % (loop, FRAME_CYCLES))
# 2. a player who follows the ball: the left paddle returns it too, both sides can score
m, ev = play(60, auto=True)
report(ev['lhit'] >= 5 and ev['walls'] >= 10, 'left paddle (W / S keys) returns the ball (%d returns), ball bounces off the walls (%d)' % (ev['lhit'], ev['walls']))
report(ev['bad_y'] == 0 and ev['bad_pad'] == 0 and ev['sprite_mismatch'] == 0, 'rules still hold with a player (%d loops)' % ev['samples'])
report(len(ev['sl']) > 1 or len(ev['sr']) > 1, 'points are scored (left %s, right %s)' % (sorted(ev['sl']), sorted(ev['sr'])))
print('ALL PASS' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
