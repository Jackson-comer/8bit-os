"""Assembler for the 8BITCPU_HIII CPU.  python asm.py shell.asm  -> shell.hex (Logisim RAM image) + shell.lst

word = H<<16 | L<<8 | opcode<<4      opcodes: 0 nop, 1 mov, 2 ldi, 3 alu, 4 jmp, 5 jr, 7 jmpc
instructions:  nop | mov SRC, DST | ldi IMM, DST | alu OP, DST | jmp LABEL | jmpc LABEL | jr
pseudo:        jeq REG, IMM, LABEL   (jump if REG == IMM, 12 words)
               call LABEL            (R5:R6 = return address, jump; 4 words)
               ret                   (jump to R5:R6; 4 words)
               print STRING          (R4:R1 = string, call printr)
more pseudo:   jne REG, IMM, L   jeqr/jner REG, REG, L   jlti REG, IMM, L (REG < IMM)   jgti REG, IMM, L (IMM < REG)
               inc REG   dec REG   load REG, ADDR   store REG, ADDR   storei IMM, ADDR   go L (= jmp L + nop)
               xat H, M, L   point the XRAM at H:M:L (each imm or reg); leaves MAR on FE01
consts:        .equ NAME VALUE      (.equ CODE_END 0x400 moves the code limit)
data:          .org ADDR   label: .str "text\\n"   .word N
IMM: 12, 0x1F, 'c', hi(label), lo(label).  Every jump has a delay slot (the next word always runs);
the pseudo-ops already put a nop there.
"""
import re, sys

SLOTS = dict(B=0, A=1, R6=2, R5=3, R4=4, R3=5, R2=6, R1=7, X=9, MH=12, ML=13, RAM=15)
CONSTS = {}
ALU = dict(ADD=0, SUB=1, MUL=2, DIV=3, NEG=4, EXP=5, SQRT=6, ABS=7, CMP=8)
OPS = dict(nop=0, mov=1, ldi=2, alu=3, jmp=4, jr=5, jmpc=7)

TAG = [0]
CTX = dict(fn=None, leaf=False, var=None)
def srcop(x): return f'mov {x}' if x in SLOTS else f'ldi {x}'
def newvar(name, size=1):
    if CTX['var'] is None: CTX['var'] = CONSTS.get('VARS', 0x2C00)
    if name in CONSTS: return CONSTS[name]
    CONSTS[name] = CTX['var']; CTX['var'] += size
    return CONSTS[name]

def expand(lines):
    out = []
    for ln, raw in lines:
        line = raw.split(';')[0].strip()
        if not line: continue
        m = re.match(r'^(\w+):\s*(.*)$', line)
        if m and not line.startswith('.'):
            out.append((ln, m[1] + ':')); line = m[2].strip()
            if not line: continue
        op, _, rest = line.partition(' ')
        args = [a.strip() for a in re.findall(r"'[^']*'|\"[^\"]*\"|[^,]+", rest)] if rest else []
        TAG[0] += 1; tag = '_%d' % TAG[0]
        if op == 'jeq':
            r, k, lab = args
            out += [(ln, f'mov {r}, A'), (ln, f'{srcop(k)}, B'), (ln, 'alu CMP, X'), (ln, f'jmpc {tag}'), (ln, 'nop'),
                    (ln, f'{srcop(k)}, A'), (ln, f'mov {r}, B'), (ln, 'alu CMP, X'), (ln, f'jmpc {tag}'), (ln, 'nop'),
                    (ln, f'jmp {lab}'), (ln, 'nop'), (ln, tag + ':')]
        elif op in ('jne', 'jeqr', 'jner'):
            r, k, lab = args
            sf = srcop if op == 'jne' else (lambda x: f'mov {x}')
            body = [f'mov {r}, A', f'{sf(k)}, B', 'alu CMP, X', 'jmpc {T}', 'nop',
                    f'{sf(k)}, A', f'mov {r}, B', 'alu CMP, X', 'jmpc {T}', 'nop']
            if op == 'jeqr':
                out += [(ln, t.replace('{T}', tag)) for t in body] + [(ln, f'jmp {lab}'), (ln, 'nop'), (ln, tag + ':')]
            else:
                out += [(ln, t.replace('{T}', lab)) for t in body]
        elif op == 'jlti':      # jump if REG < IMM (signed)
            r, k, lab = args
            out += [(ln, f'mov {r}, A'), (ln, f'ldi {k}, B'), (ln, 'alu CMP, X'), (ln, f'jmpc {lab}'), (ln, 'nop')]
        elif op == 'jgti':      # jump if IMM < REG (signed)
            r, k, lab = args
            out += [(ln, f'ldi {k}, A'), (ln, f'mov {r}, B'), (ln, 'alu CMP, X'), (ln, f'jmpc {lab}'), (ln, 'nop')]
        elif op in ('inc', 'dec'):
            out += [(ln, f'mov {args[0]}, A'), (ln, 'ldi 1, B'), (ln, f"alu {'ADD' if op == 'inc' else 'SUB'}, {args[0]}")]
        elif op == 'load':      # load REG, ADDR16
            out += [(ln, f'ldi hi({args[1]}), MH'), (ln, f'ldi lo({args[1]}), ML'), (ln, f'mov RAM, {args[0]}')]
        elif op == 'store':     # store REG, ADDR16
            out += [(ln, f'ldi hi({args[1]}), MH'), (ln, f'ldi lo({args[1]}), ML'), (ln, f'mov {args[0]}, RAM')]
        elif op == 'storei':    # storei IMM, ADDR16
            out += [(ln, f'ldi hi({args[1]}), MH'), (ln, f'ldi lo({args[1]}), ML'), (ln, f'ldi {args[0]}, RAM')]
        elif op == 'xat':       # xat H, M, L : point the XRAM at H:M:L (imm or reg), leaves MAR on FE01
            out += [(ln, 'ldi 0xFE, MH'), (ln, 'ldi 0x00, ML')]
            out += [(ln, (f'mov {x}, RAM' if x in SLOTS else f'ldi {x}, RAM')) for x in args]
            out += [(ln, 'ldi 0x01, ML')]
        elif op == 'go':
            out += [(ln, f'jmp {args[0]}'), (ln, 'nop')]
        elif op == '.equ':
            name, val = rest.split(); CONSTS[name] = int(val, 0)
            if name == 'VARS': CTX['var'] = None
        elif op in ('call', 'print') and CTX['leaf']:
            raise SyntaxError(f'line {ln}: {op} inside leaf {CTX["fn"]} (use fn)')
        elif op == 'fn':        # function that may call others: return address saved in its own 2 vars
            name = args[0]; CTX.update(fn=name, leaf=False)
            if CTX['var'] is not None and CTX['var'] & 255 == 255: CTX['var'] += 1
            newvar(name + '_ra'); newvar(name + '_rb')
            out += [(ln, name + ':'), (ln, f'ldi hi({name}_ra), MH'), (ln, f'ldi lo({name}_ra), ML'), (ln, 'mov R5, RAM'),
                    (ln, f'ldi lo({name}_rb), ML'), (ln, 'mov R6, RAM')]
        elif op == 'leaf':      # function that calls nothing: returns through R5:R6 directly
            CTX.update(fn=args[0], leaf=True); out.append((ln, args[0] + ':'))
        elif op == '.code':     # back to top-level code
            CTX.update(fn=None, leaf=False)
        elif op == '.var':      # .var NAME [size]
            newvar(args[0].split()[0], int(args[0].split()[1], 0) if len(args[0].split()) > 1 else 1)
        elif op == 'ret' and CTX['fn'] and not CTX['leaf']:
            f = CTX['fn']
            out += [(ln, f'ldi hi({f}_ra), MH'), (ln, f'ldi lo({f}_ra), ML'), (ln, 'mov RAM, R5'), (ln, f'ldi lo({f}_rb), ML'),
                    (ln, 'mov RAM, ML'), (ln, 'mov R5, MH'), (ln, 'jr'), (ln, 'nop')]
        elif op == 'jzp':       # jump if R == 0, R known >= 0 (5 words)
            out += [(ln, f'mov {args[0]}, A'), (ln, 'ldi 1, B'), (ln, 'alu CMP, X'), (ln, f'jmpc {args[1]}'), (ln, 'nop')]
        elif op == 'jnzp':      # jump if R != 0, R known >= 0
            out += [(ln, 'ldi 0, A'), (ln, f'mov {args[0]}, B'), (ln, 'alu CMP, X'), (ln, f'jmpc {args[1]}'), (ln, 'nop')]
        elif op in ('jz', 'jnz'):
            out.append((ln, f"{'jeq' if op == 'jz' else 'jne'} {args[0]}, 0, {args[1]}"))
        elif op in ('jlt', 'jge'):          # signed X < Y (reg or imm)
            x, y, lab = args
            t = lab if op == 'jlt' else tag
            out += [(ln, f'{srcop(x)}, A'), (ln, f'{srcop(y)}, B'), (ln, 'alu CMP, X'), (ln, f'jmpc {t}'), (ln, 'nop')]
            if op == 'jge': out += [(ln, f'jmp {lab}'), (ln, 'nop'), (ln, tag + ':')]
        elif op == 'putc':
            out += [(ln, 'ldi 0xFF, MH'), (ln, 'ldi 0, ML'), (ln, f'{srcop(args[0])}, RAM')]
        elif op in ('add', 'sub', 'mul'):
            out += [(ln, f'mov {args[0]}, A'), (ln, f'{srcop(args[1])}, B'), (ln, f'alu {op.upper()}, {args[0]}')]
        elif op == 'set':
            out.append((ln, f'{srcop(args[1])}, {args[0]}'))
        elif op == 'peek':      # peek R, PAGE, OFF
            out += [(ln, f'{srcop(args[1])}, MH'), (ln, f'{srcop(args[2])}, ML'), (ln, f'mov RAM, {args[0]}')]
        elif op == 'poke':      # poke X, PAGE, OFF
            out += [(ln, f'{srcop(args[1])}, MH'), (ln, f'{srcop(args[2])}, ML'), (ln, f'{srcop(args[0])}, RAM')]
        elif op == 'xr':        # next XRAM byte -> R
            out += [(ln, 'ldi 0xFE, MH'), (ln, 'ldi 1, ML'), (ln, f'mov RAM, {args[0]}')]
        elif op == 'xw':        # X -> next XRAM byte
            out += [(ln, 'ldi 0xFE, MH'), (ln, 'ldi 1, ML'), (ln, f'{srcop(args[0])}, RAM')]
        elif op == 'fail':      # print message + line, back to the shell
            out += [(ln, f'ldi hi({args[0]}), R4'), (ln, f'ldi lo({args[0]}), R1'), (ln, 'jmp asm_err'), (ln, 'nop')]
        elif op == 'call':
            out += [(ln, f'ldi hi({tag}), R5'), (ln, f'ldi lo({tag}), R6'), (ln, f'jmp {args[0]}'), (ln, 'nop'), (ln, tag + ':')]
        elif op == 'ret':
            out += [(ln, 'mov R5, MH'), (ln, 'mov R6, ML'), (ln, 'jr'), (ln, 'nop')]
        elif op == 'print':
            out += [(ln, f'ldi hi({args[0]}), R4'), (ln, f'ldi lo({args[0]}), R1'), (ln, f'call printr')]
        else:
            out.append((ln, line))
    return out

def assemble(src):
    lines = list(enumerate(src.splitlines(), 1))
    for _ in range(5):                      # call inside print needs a second expansion
        lines = expand(lines)
    labels, pc, items = {}, 0, []
    for ln, line in lines:
        if line.endswith(':'):
            assert line[:-1] not in labels, line; labels[line[:-1]] = pc; continue
        if line.startswith('.org'): pc = int(line.split()[1], 0); continue
        if line.startswith('.str'):
            text = bytes(line[4:].strip()[1:-1], 'utf-8').decode('unicode_escape')
            for ch in text: items.append((pc, ord(ch), ln, '.str %r' % ch)); pc += 1
            items.append((pc, 0, ln, '.str end')); pc += 1; continue
        if line.startswith('.ent'):
            text = line[4:].strip()[1:-1]; assert len(text) < 8, line
            for i in range(8): items.append((pc, ord(text[i]) if i < len(text) else 0, ln, '.ent %r' % text)); pc += 1
            continue
        if line.startswith('.hextab'):
            for i in range(512): items.append((pc, ord('0123456789ABCDEF'[(i >> 4) & 15 if i < 256 else i & 15]), ln, '.hextab')); pc += 1
            continue
        if line.startswith('.word'): items.append((pc, int(line.split()[1], 0), ln, line)); pc += 1; continue
        items.append((pc, line, ln, line)); pc += 1
    def imm(t):
        t = t.strip()
        if t.startswith("'"): return ord(t[1:-1].encode().decode('unicode_escape'))
        m = re.match(r'(hi|lo)\((\w+)\)', t)
        if m:
            v = labels[m[2]] if m[2] in labels else CONSTS[m[2]] if m[2] in CONSTS else int(m[2], 0)
            return (v >> 8) & 255 if m[1] == 'hi' else v & 255
        if t in CONSTS: return CONSTS[t] & 255
        return int(t, 0) & 255
    mem = {}
    for pc, ins, ln, text in items:
        if isinstance(ins, int): mem[pc] = ins; continue
        op, _, rest = ins.partition(' ')
        args = [a.strip() for a in re.findall(r"'[^']*'|[^,]+", rest)] if rest else []
        if op in ('nop', 'jr'): h = l = 0
        elif op == 'mov': h, l = SLOTS[args[0]], SLOTS[args[1]]
        elif op == 'ldi': h, l = imm(args[0]), SLOTS[args[1]]
        elif op == 'alu': h, l = ALU[args[0]], SLOTS[args[1]]
        elif op in ('jmp', 'jmpc'):
            a0 = args[0]; t = labels[a0] if a0 in labels else CONSTS[a0] if a0 in CONSTS else int(a0, 0)
            h, l = t >> 8, t & 255
        else: raise SyntaxError(f'line {ln}: {ins}')
        mem[pc] = h << 16 | l << 8 | OPS[op] << 4
    return mem, labels, items

if __name__ == '__main__':
    src = sys.argv[1]; base = src.rsplit('.', 1)[0]
    mem, labels, items = assemble(open(src, encoding='utf-8').read())
    limit = CONSTS.get('CODE_END', 0x300)
    code_end = max(a for a in mem if a < limit)
    top = max(mem)
    words = [mem.get(a, 0) for a in range(top + 1)]
    with open(base + '.hex', 'w') as f:
        f.write('v2.0 raw\n')
        for i in range(0, len(words), 8): f.write(' '.join('%x' % w for w in words[i:i + 8]) + '\n')
    inv = {}
    for k, v in labels.items():
        if not k.startswith('_'): inv.setdefault(v, []).append(k)
    with open(base + '.lst', 'w') as f:
        for pc, ins, ln, text in items:
            for lab in inv.get(pc, []): f.write(f'{lab}:\n')
            f.write('  %04X  %06X   %s\n' % (pc, mem[pc], text))
    print(f'{base}.hex: code 0000-{code_end:04X} ({code_end + 1} words), strings to {top:04X}')
