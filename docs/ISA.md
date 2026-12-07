# Instruction set and assembler

## Word format

Every instruction is one 24-bit RAM word:

```
 23        16 15         8 7    4 3    0
+------------+------------+------+------+
|     H      |     L      | op   |  --  |      word = H << 16 | L << 8 | op << 4
+------------+------------+------+------+
```

Example: `ldi 0x2A, R1` is `H=2A, L=07 (slot R1), op=2` = `2A0720`. `mov R1, A` is `H=07, L=01, op=1` = `000710`.

## Opcodes

| op | name | H | L | effect |
|---|---|---|---|---|
| 0 | `nop` | - | - | nothing |
| 1 | `mov SRC, DST` | source slot | destination slot | `DST = SRC` |
| 2 | `ldi IMM, DST` | 8-bit immediate | destination slot | `DST = IMM` |
| 3 | `alu OP, DST` | ALU operation | destination slot | `DST = A op B` (CMP only sets the flag) |
| 4 | `jmp ADDR` | address high | address low | `PC = H:L` |
| 5 | `jr` | - | - | `PC = MH:ML` |
| 7 | `jmpc ADDR` | address high | address low | `PC = H:L` if the last `CMP` found `A < B` (signed) |

Opcodes 6 and 8-15 are not implemented; the emulator stops with `bad opcode`.

**Every jump has a delay slot**: the instruction right after a `jmp`, `jmpc` or `jr` always executes, whether or not the jump is taken. Put a `nop` there unless you have something useful to do. The assembler's pseudo-instructions do this for you.

## Slots (the 4-bit register numbers in H and L)

| slot | name | notes |
|---|---|---|
| 0 | `B` | ALU operand B |
| 1 | `A` | ALU operand A |
| 2-7 | `R6` `R5` `R4` `R3` `R2` `R1` | general registers (the numbers run backwards: `R1` is slot 7) |
| 9 | `X` | write-only: results go nowhere. `alu CMP, X` uses it |
| 12 | `MH` | high byte of the memory address register |
| 13 | `ML` | low byte of the memory address register |
| 15 | `RAM` | the byte at address `MH:ML`, or the device page if the address is `FBxx`-`FFxx` |
| 8, 10, 11, 14 | | not connected |

All registers are 8 bits.

## ALU

The operands are always `A` and `B`; `alu OP, DST` writes the result into `DST`. Results are 8 bits and wrap: there is no carry between instructions that a program can read, so multi-byte arithmetic is done in software (the OS has 24-bit subtract and divide routines).

| OP | name | H value | modelled in the emulator |
|---|---|---|---|
| ADD | `A + B` | 0 | yes |
| SUB | `A - B` | 1 | yes |
| MUL | `A * B` (low 8 bits) | 2 | yes |
| DIV | divide | 3 | circuit only |
| NEG, EXP, SQRT, ABS | unary and power operations | 4, 5, 6, 7 | circuit only |
| CMP | compare `A` with `B` | 8 | yes |

`CMP` sets the flag **A < B**, compared **signed**: values 128-255 count as negative. `jmpc` tests that flag. The flag stays set until the next `CMP`, so several `jmpc` can follow one `CMP`.

Only "less than" exists as a jump condition. Everything else is built from it by swapping the operands:

| test | how |
|---|---|
| `a < b` | `mov a,A / mov b,B / alu CMP,X / jmpc yes / nop` |
| `a > b` | swap A and B |
| `a == b` | neither `a < b` nor `b < a` (the `jeq` pseudo-op does both compares) |
| unsigned `a < b` | add `0x80` to both first (flips the sign bit); the OS routine `sbb` does this |

## Memory and devices

A program reaches memory by loading an address into `MH` and `ML` and then reading or writing slot `RAM`:

```
ldi 0x2C, MH
ldi 0x10, ML
ldi 42, RAM        ; mem[2C10] = 42
mov RAM, R1        ; R1 = mem[2C10]
```

Devices are the same, at their own pages (see [ARCHITECTURE.md](ARCHITECTURE.md)): print a character with `ldi 0xFF, MH / ldi 0, ML / mov R1, RAM`.

## Assembler (`asm.py`, and the same syntax on the CPU)

```
label:  mnemonic arg, arg      ; comment
```

Immediates: `42`, `0x2A`, `'c'`, `hi(label)`, `lo(label)` (high and low byte of a 16-bit address). Jump targets: a label, or a number like `0x8000`.

Data: `.str "text"` stores the characters and a 0 (one RAM word per character), `.word N` one word, `.org ADDR` sets the address, `.equ NAME VALUE` defines a constant.

The assembler on the CPU (the OS command `asm`) knows `nop mov ldi alu jmp jmpc jr`, labels, `.str`, `.db N`, and registers `B A R1-R6 X MH ML RAM`. The PC assembler (used to write the OS itself) adds the pseudo-instructions below. They expand to ordinary instructions and clobber `A`, `B`, `X`, `MH`, `ML`.

| pseudo | meaning | words |
|---|---|---|
| `jeq R, IMM, L` / `jne` | jump if equal / not equal | 12 / 10 |
| `jeqr R, R2, L` / `jner` | same, two registers | |
| `jz R, L` / `jnz R, L` | jump if `R` is zero / not zero | |
| `jlt X, Y, L` `jge` | signed less-than / greater-or-equal | |
| `jlti R, IMM, L` / `jgti` | `R < IMM` / `IMM < R` | 5 |
| `inc R` / `dec R` | add / subtract 1 | 3 |
| `add R, X` `sub` `mul` `set R, X` | arithmetic into a register | |
| `load R, ADDR` / `store R, ADDR` / `storei IMM, ADDR` | memory access with a 16-bit address | 3 |
| `peek R, PAGE, OFF` / `poke X, PAGE, OFF` | device-page read / write | |
| `xat H, M, L` | point the XRAM at a 24-bit address (leaves `ML` at `FE01`) | |
| `putc X` | print a character | |
| `go L` | `jmp L` plus the delay-slot `nop` | 2 |
| `call L` / `ret` | call and return through `R5:R6` | 4 each |
| `fn NAME` / `leaf NAME` / `.code` / `.var NAME [size]` | functions and variables (below) | |
| `print STR` | print a string | |
| `.ent "name"` / `.hextab` | 8-word table entry / the hex digit tables | |

### Calling convention

There is no hardware stack. `call L` puts the return address in `R5:R6` and jumps; `ret` jumps back through them.

- A `leaf` function calls nothing; it returns directly through `R5:R6`.
- An `fn` function may call others; it saves its own return address into two private variables on entry and restores it at `ret`. So functions can nest but **cannot recurse**.
- Arguments and results travel in `R1`-`R4` by convention of each function (the comment above it in `os.asm` says which).
- `.var NAME` allocates a RAM byte starting at `0x2C00`; variables are plain addresses, not stack slots.

### Hex image

`asm.py` writes Logisim's `v2.0 raw` format: one line per 8 words, hex, with `N*value` run-length entries accepted on load. It also writes a `.lst` listing (address, word, source) that the debugging scripts use.
