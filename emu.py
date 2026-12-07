#!/usr/bin/env python3
"""Terminal emulator for the 8-bit computer: CPU + TTY + keyboard + XRAM + WORD port + TIMER + RTC, running the OS.

    python emu.py                      boot os.hex and type into it (Ctrl-] quits)
    python emu.py --hz 0               no speed cap (about 600 kHz in plain Python)
    python emu.py --hex prog.hex       boot another image
    python emu.py --run "help~fetch~" --cycles 400000     headless: type the text (~ = Enter, < = Backspace), print the screen

It is the same machine as 8BITCPU_HIII_sys.circ (the Logisim circuit), 1000x faster. Files made with `ed` live in XRAM and
are lost when you quit, like Reset Simulation in Logisim. No graphics chip here: this is the TTY + OS machine only.
"""
import argparse, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'dev'))
sys.dont_write_bytecode = True
from hemu import Machine, load_hex

QUIT = '\x1d'                              # Ctrl-]


def make_machine(path):
    m = Machine(load_hex(path))
    m.trace_uninit = False                 # unwritten XRAM reads as 0, like the circuit
    return m


def headless(a):
    m = make_machine(a.hex)
    todo = a.run
    for _ in range(a.cycles // 200):               # feed the text as the 32-key keyboard buffer drains
        room = 16 - len(m.keys)
        if todo and room > 0:
            m.type(todo[:room]); todo = todo[room:]
        try:
            m.run(200)
        except RuntimeError as e:
            print('CPU error:', e); break
    m.show()


# ---- keyboard: one function that returns the typed characters since the last call
if os.name == 'nt':
    import msvcrt
    os.system('')                          # switches the Windows console to ANSI escapes

    def keys():
        out = []
        while msvcrt.kbhit():
            c = msvcrt.getwch()
            if c in ('\x00', '\xe0'):      # arrow / function key: second code follows, ignore
                msvcrt.getwch(); continue
            out.append(c)
        return out

    class Raw:
        def __enter__(self): return self
        def __exit__(self, *x): pass
else:
    import select, termios, tty

    class Raw:
        def __enter__(self):
            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
            return self
        def __exit__(self, *x): termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def keys():
        out = []
        while select.select([sys.stdin], [], [], 0)[0]:
            c = os.read(sys.stdin.fileno(), 64).decode('utf-8', 'ignore')
            if not c: break
            out.extend(c)
        return out


def draw(m, status):
    sys.stdout.write('\x1b[H')             # cursor home, redraw the whole frame
    lines = ['+' + '-' * 40 + '+'] + ['|%-40s|' % r for r in m.screen()] + ['+' + '-' * 40 + '+', status.ljust(42)]
    sys.stdout.write('\n'.join(lines) + '\n')
    sys.stdout.flush()


def interactive(a):
    m = make_machine(a.hex)
    sys.stdout.write('\x1b[2J')
    last_screen, last_draw, t0 = None, 0.0, time.time()
    last = time.time()
    done = False
    with Raw():
        while not done:
            now = time.time()
            for c in keys():
                if c == QUIT: done = True; break
                code = 10 if c in '\r\n' else 8 if c in '\x7f\x08' else ord(c) if ' ' <= c <= '~' else 0
                if code and len(m.keys) < 32: m.keys.append(code)      # the circuit's keyboard holds 32 keys
            dt = min(now - last, 0.1)
            last = now
            n = int(a.hz * dt) if a.hz else 20000
            try:
                m.run(n)
            except RuntimeError as e:
                draw(m, 'CPU error: %s' % e); print(); break
            scr = m.screen()
            if scr != last_screen or now - last_draw > 0.5:
                run = now - t0
                draw(m, 'cycles %d  (%.0f kHz)   Ctrl-] quits' % (m.cycles, m.cycles / max(run, 1e-9) / 1000))
                last_screen, last_draw = scr, now
            if a.hz:
                time.sleep(0.005)
    sys.stdout.write('\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Emulator of the 8-bit computer (TTY + OS).')
    p.add_argument('--hex', default=os.path.join(HERE, 'os.hex'), help='program image (default os.hex)')
    p.add_argument('--hz', type=float, default=200000, help='CPU speed cap in cycles per second, 0 = as fast as possible')
    p.add_argument('--run', help='headless: type this text and print the screen; ~ = Enter, < = Backspace')
    p.add_argument('--cycles', type=int, default=300000, help='headless: how many cycles to run')
    a = p.parse_args()
    headless(a) if a.run is not None else interactive(a)
