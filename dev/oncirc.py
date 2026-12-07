# same session in the emulator and on the real circuit (keys at the same cycles), compare the final screens
import subprocess, sys
from drive import M, settle, load_hex
prog = ['; hello from the CPU', 'start: ldi hi(msg), R4', '    ldi lo(msg), R1', 'next: mov R4, MH', '    mov R1, ML',
        '    mov RAM, R2', '    ldi 0, A', '    mov R2, B', '    alu CMP, X', '    jmpc put', '    nop', '    jmp 0', '    nop',
        'put: ldi 0xFF, MH', '    ldi 0, ML', '    mov R2, RAM', '    mov R1, A', '    ldi 1, B', '    alu ADD, R1', '    jmp next', '    nop',
        'msg: .str "HELLO, WORLD"']
steps = ['ed hello~', 'o'] + [l + '~' for l in prog] + ['~', 'q', 'asm hello~', 'run~', 'ls~']
m = M(load_hex('os.hex')); m.trace_uninit = False; settle(m)
sched = []
for s in steps:
    sched.append((m.cycles + 300, s)); m.run(300); m.type(s); settle(m)
total = m.cycles + 2000
m.run(2000)
emu = m.screen()
print('emulator:', total, 'cycles'); m.show()
J = "C:/Program Files/logisim-evolution/app/logisim-evolution-5.0.0-all.jar"
args = ['java', '-cp', J + ';../arb', 'TtyRun', sys.argv[1] if len(sys.argv) > 1 else 'hiii_ide.circ', 'os.hex', str(total)] + ['@%d:%s' % (c, s) for c, s in sched]
out = subprocess.run(args, capture_output=True, text=True).stdout
print(out)
circ = [l[1:41].rstrip() for l in out.splitlines()[1:13]]
print('SAME SCREEN' if circ == [r.rstrip() for r in emu] else 'DIFFERENT')
