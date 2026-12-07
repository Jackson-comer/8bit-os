from drive import M, settle, load_hex
T0 = 1796572800                        # 2026-12-06 16:00:00 UTC (a Sunday); the fake CPU runs at 6000 Hz
def boot(t0=T0):
    m = M(load_hex('os.hex')); m.trace_uninit = False
    m.clock = lambda: t0 + m.cycles / 6000
    settle(m); return m
def do(m, *keys):
    for k in keys: m.type(k); settle(m)
    return m
def scr(m): return '\n'.join(m.screen())
def typefile(m, name, lines):
    do(m, f'ed {name}~', 'o', *[l + '~' for l in lines], '~', 'q')
fails = 0
def check(name, cond, m=None):
    global fails
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        fails += 1
        if m: m.show()

# 1. labels, hi/lo, char literal, hex jump, comments, label-only line, data read through MH:ML
m = boot()
typefile(m, 'p1', [
    '; print a string, then exit',
    'start:',
    '    ldi hi(msg), R4 ; R4:R1',
    '    ldi lo(msg), R1',
    'next: mov R4, MH',
    '    mov R1, ML',
    '    mov RAM, R2',
    '    ldi 0, A',
    '    mov R2, B',
    '    alu CMP, X',
    '    jmpc put',
    '    nop',
    '    jmp 0x0000',
    '    nop',
    'put: ldi 0xFF, MH',
    '    ldi 0, ML',
    '    mov R2, RAM',
    '    mov R1, A',
    '    ldi 1, B',
    '    alu ADD, R1',
    '    jmp next',
    '    nop',
    'msg: .str "HI THERE"',
    '  .db 7',
])
check('file has 24 lines', 'p1 18' in scr(do(m, 'ls~')), m)
do(m, 'asm p1~')
check('asm p1 ok', 'ok  8000-801E' in scr(m), m)
# msg: the word at msg is ldi 0x48,X = 48 09 20: low byte read = 0x20 (space), then next word...
# so just check it runs and comes back to the shell
do(m, 'run~')
check('run p1 prints HI THERE', 'HI THERE' in scr(m) and scr(m).rstrip().endswith('>'), m)

# 2. errors
for line, msg in [('    mvo R1, R2', 'unknown instruction'), ('    mov R1 R2', 'missing comma'), ('    mov R9, R2', 'bad register'),
                  ('    ldi 0xZZ, R1', 'bad number'), ('    jmp nowhere', 'undefined label'), ('    alu ADDD, R1', 'unknown ALU op'),
                  ('    nop R1', 'extra stuff at end'), ('  .str "abc', 'missing quote'), ('  .zz 1', 'unknown directive'), ('x: nop', None), ('averyveryverylonglabel: nop', 'label too long'),
                  ('    ldi hi(nope), R1', 'undefined label')]:
    m = boot()
    typefile(m, 'e', ['    nop', line] + (['x: nop'] if line == 'x: nop' else []))
    do(m, 'asm e~')
    want = msg or 'label used twice'
    check(f'error "{want}" for {line.strip()!r}', want in scr(m) and ('error line 02' if line == 'x: nop' else 'error line 01') in scr(m), m)

# 3. editor: 25 lines, paging, edit, delete, insert above, quit/reopen keeps order
m = boot()
typefile(m, 'big', ['L%02d' % i for i in range(25)])
do(m, 'ed big~')
check('editor opens at top', m.screen()[0].startswith('00>L00') and 'big 00/19' in m.screen()[10], m)
do(m, 'J')
check('J pages down', 'big 0A/19' in m.screen()[10] and '0A>L10' in scr(m), m)
do(m, 'G')
check('G goes to last line', 'big 18/19' in m.screen()[10] and m.screen()[9].startswith('18>L24'), m)
do(m, 'g', 'j', 'j', 'd')
check('d deletes line 2', m.screen()[2].startswith('02>L03') and 'big 02/18' in m.screen()[10], m)
do(m, 'e', '<<XY~')
check('e edits a line', m.screen()[2].startswith('02>LXY'), m)
do(m, 'O', 'new~', '~')
check('O inserts above', m.screen()[2].startswith('02>new') and m.screen()[3].startswith('03 LXY'), m)
do(m, 'k', 'k', 'k')
check('k at top stays', 'big 00/19' in m.screen()[10], m)
do(m, 'q', 'ed big~')
check('order kept after quit', m.screen()[2].startswith('02 new') and m.screen()[3].startswith('03 LXY') and 'big 00/19' in m.screen()[10], m)
do(m, 'q', 'rm big~', 'ls~')
check('rm removes the file', 'big' not in scr(m).split('> ls')[-1], m)

# 4. files survive running a program (warm boot), and 'a' assembles from the editor
m = boot()
typefile(m, 'k', ["    ldi 0xFF, MH", "    ldi 0, ML", "    ldi '!', RAM", "    jmp 0", "    nop"])
do(m, 'ed k~', 'a')
check('a in editor assembles', 'ok  8000-8005' in scr(m), m)
do(m, 'run~', 'ls~')
check('program output + files kept', '!' in scr(m) and 'k 05' in scr(m), m)

# 5. system info: fetch / mem / up / devs / top
import re
m = boot()
do(m, 'fetch~')
f = scr(m)
check('fetch shows logo + info', 'root@logisim' in f and '-|  8BIT  |-os    8-BIT OS 1.2' in f and 'ram   45056 of 65536 free' in f
      and 'prog  none' in f and 'disk  0/15 files, 0 lines' in f and 'dev   kbd xram word tmr rtc' in f
      and 'time  11:00 Sun 2026-12-06' in f and re.search(r'cpu   HIII 8-bit, (599[89]|600[01]) Hz', f), m)
h = re.search(r'up    0:00:(\d\d)  (\d+) cyc', f)
check('fetch uptime: real seconds + cycles', h and int(h[1]) <= m.cycles / 6000 and 0 < int(h[2]) < m.cycles, m)
typefile(m, 'k', ["    ldi 0xFF, MH", "    ldi 0, ML", "    ldi '!', RAM", "    jmp 0", "    nop"])
typefile(m, 'two', ['a', 'b', 'c'])
do(m, 'asm k~', 'mem~')
f = scr(m)
check('mem: program, free RAM, files, lines', 'prog  8000-8005 5 words' in f and 'free 45051' in f and 'files 2/15' in f
      and 'lines 8 of 1500' in f and 'code 0000-' in f, m)
do(m, 'up~')
h = re.search(r'cycles (\d+) \(hex ([0-9A-F]{6})\)', scr(m))
check('up: decimal = hex', h and int(h[1]) == int(h[2], 16) and int(h[1]) < m.cycles, m)
check('up: real time since boot + measured speed', re.search(r'up     0:0\d:\d\d since boot', scr(m)) and re.search(r'speed  (599[89]|600[01]) Hz', scr(m)), m)
do(m, 'devs~')
f = scr(m)
check('devs: all devices answer', 'kbd    FF00  empty' in f and 'xram   FE00  ok' in f and 'word   FD01  ok' in f and 'timer  FC00  ok, at ' in f
      and re.search(r'rtc    FB00  ok, 11:\d\d:\d\d UTC-5', f), m)
m.type('devs~X'); settle(m)
check('devs sees a waiting key without taking it', "key waiting 'X'" in scr(m) and scr(m).rstrip().endswith('> X'), m)
do(m, '<')
def frame(m, n):                        # run n cycles, then on to the end of a full top frame
    m.run(n)
    while 'ok ok ok ok' not in m.screen()[7]: m.step()
    return scr(m)
m.type('top~'); f1 = frame(m, 60000); u1 = int(re.search(r'up     (\d+)', f1)[1])
m.type('z'); f2 = frame(m, 60000); u2 = int(re.search(r'up     (\d+)', f2)[1])
check('top redraws live (uptime grows, key shown, clock)', u2 > u1 and 'key    z' in f2 and 'xram/word/tmr/rtc ok ok ok ok' in f2
      and re.search(r'time   11:\d\d:\d\d Sun 2026-12-06', f2)
      and 'disk   2/15 files, 8 lines' in f2, m)
do(m, 'q', 'ls~')
check('q leaves top', 'k 05' in scr(m) and 'two 03' in scr(m), m)
# decimal printer edge cases: call pdec directly, return into a jmp-to-self at 7000
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/..')
import asm as A
_, LAB, _ = A.assemble(open('os.asm', encoding='utf-8').read())
bad = []
for v in [0, 9, 10, 99, 100, 255, 256, 1000, 65535, 65536, 999999, 1000000, 9999999, 10000000, 16777215]:
    m = M(load_hex('os.hex')); m.trace_uninit = False
    for k, sh in (('N2', 16), ('N1', 8), ('N0', 0)): m.ram[A.CONSTS[k]] = v >> sh & 255
    m.ram[0x7000] = 0x700040
    m.reg[3], m.reg[2] = 0x70, 0x00
    m.pc, m.npc = LAB['pdec'], LAB['pdec'] + 1
    m.run(100000, until_idle=True)
    if m.screen()[0] != str(v): bad.append((v, m.screen()[0]))
check('pdec prints 15 edge values right' + (' %r' % bad if bad else ''), not bad)

# real-time clock: date + weekday for awkward days, against Python, in 3 timezones
import datetime, random
random.seed(1)
cases = [0, 86399, 951782400, 951868799, 951868800, 1709164800, 1709251200, 1798761599, 1798761600,
         4102444799, 1796572800] + [random.randrange(0, 4102444800) for _ in range(12)]
bad = []
for t in cases:
    for tz in (0, -5, 9):
        if not 0 <= t + tz * 3600 < 4102444800: continue      # 1970 .. 2099 (no 2100 century rule)
        m = boot(t)
        do(m, 'tz %d~' % tz, 'time~')
        d = datetime.datetime.fromtimestamp(m.epoch + tz * 3600, datetime.timezone.utc)
        want = d.strftime('%H:%M:%S %a %Y-%m-%d ') + ('UTC' if tz == 0 else 'UTC%+d' % tz)
        got = m.screen()[[i for i, r in enumerate(m.screen()) if r.startswith('> time')][-1] + 1]
        if got != want: bad.append((t, tz, got, want))
check('time: %d dates x 3 timezones match Python' % len(cases) + (' %r' % bad[:3] if bad else ''), not bad)
m = boot()
for arg, want in [('15', 'tz -12..14'), ('-13', 'tz -12..14'), ('x', 'tz -12..14'), ('5x', 'tz -12..14'), ('123', 'tz -12..14'),
                  ('14', 'UTC+14'), ('-12', 'UTC-12'), ('0', 'UTC'), ('', 'UTC')]:
    do(m, 'tz %s~' % arg)
    check('tz %r -> %s' % (arg, want), m.screen()[[i for i, r in enumerate(m.screen()) if r.startswith('> tz')][-1] + 1].startswith(want), m)
print('FAILS:', fails)
