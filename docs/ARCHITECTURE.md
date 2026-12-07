# Architecture

How the computer in `8BITCPU_HIII_sys.circ` is put together: the CPU, the memory, the bus every device hangs on, and how a read or a write travels through it.
The instruction set is in [ISA.md](ISA.md), the OS in [OS.md](OS.md), the graphics chips in [GRAPHICS.md](GRAPHICS.md).

## Numbers at a glance

| | |
|---|---|
| data path | 8 bits |
| instruction word | 24 bits: `H` byte, `L` byte, opcode nibble, unused nibble |
| RAM | 65,536 words x 24 bits, one Logisim Dual Port RAM, 16-bit address |
| registers | 8 general (`R1`-`R6`, `A`, `B`) plus `MH:ML` = the 16-bit memory address register |
| speed | one instruction per CPU cycle, every jump has a delay slot |
| devices | TTY + keyboard, 16 MB extra RAM (XRAM), WORD port, cycle TIMER, real-time clock; a spare device port (DEV1) |
| real speed | headless Logisim about 6-9.5 kHz; `emu.py` about 600 kHz |

## Block diagram

```mermaid
flowchart LR
  subgraph CPU
    PC["PC counter 16 bit"] --> FETCH["RAM fetch"]
    FETCH --> DEC["opcodedecoder PLA"]
    DEC --> REGS["registers R1-R6, A, B, MH, ML"]
    DEC --> ALU
    REGS <--> BUS[("8-bit bus")]
    ALU --> BUS
  end
  CPU -- "slot 15 = RAM at MH:ML" --> MEM
  subgraph MEM["RAM bus (RAMaddr, RAMwe, RAMdin, RAMout)"]
    RAM[("Dual Port RAM 64K x 24")]
    IO["IO page FFxx"] --- TTY["TTY 12x40"]
    IO --- KB["Keyboard, 32 keys"]
    XRAM["XRAM FExx, 16 MB"]
    WORD["WORD FDxx"]
    TIMER["TIMER FCxx"]
    RTC["RTC FBxx"]
  end
  DEV1(["DEV1 port: spare RAM master"]) -.-> ARB{{"Arbiter"}} --> RAM
```

## The CPU

`main` in the circuit holds the CPU. The parts, left to right:

- **PC**: a 16-bit Counter. It counts up each cycle, loads a new value on a jump (`JMPpcload` / `JMPpcADDR`), and stops while `PChalt` is high (the arbiter drives it).
- **Instruction fetch**: the word at the PC address is read from the RAM and appears as the `instruction` bus, split into H (bits 23-16), L (15-8) and opcode (7-4).
- **`opcodedecoder`** (subcircuit): a 4-input PLA with one row per opcode. Its outputs say whether this is a register move, an immediate load, an ALU operation, a jump or a conditional jump. It also turns the H and L bytes into the register output-enable and write-enable lines (`OEaddr`, `WEaddr`, `ALUADDR`).
  For `mov` the H field is "from" and the L field is "to" (one 4-bit slot number each); demultiplexers (the `WE DMX` and `RST DMX` notes in the circuit) steer the write-enable and reset to the chosen register.
- **Registers**: eight 8-bit registers, each behind a tri-state buffer onto the shared 8-bit bus, plus the two memory address registers `MAR_H` and `MAR_L` (together the 16-bit `MAR_TOTAL`, which addresses the RAM when a program touches slot 15 and is what `jr` jumps to).
- **ALU** (subcircuit): works on `A` and `B`, always. Operation select `OP` (5 bits) = H field of the instruction. It computes `RESULT` and a flags register: `7 ERR | 6 LT | 5 GT | 4 EQ | 3 V | 2 C | 1 N | 0 Z`.
  Only the LT bit goes to the jump logic (`aunderb`); `CMP` stores the comparison, `jmpc` jumps if `A < B` (signed). The flags register holds its value until the next `CMP`.
  The ALU subcircuit contains adder, subtractor, multiplier, divider (error flag on divide by zero), negator, exponentiator, square root, absolute value, min/max, shifter, bit counter and a set of comparators; the instruction set exposes ADD SUB MUL DIV NEG EXP SQRT ABS CMP.
- **RAM Arbiter** (subcircuit): see "The spare device port" below.

### One instruction, one cycle

1. The word at `PC` is fetched.
2. The decoder looks at the opcode.
   - `mov`: the register named by H drives the bus, the register named by L latches it.
   - `ldi`: H itself (the immediate) is put on the bus and latched into L.
   - `alu`: the ALU computes `A op B`; the result is latched into L (or only the flags are written for `CMP`).
   - `jmp`/`jmpc`/`jr`: the new address is loaded into the PC.
3. The PC advances. A jump replaces the *next* PC, so the instruction after a jump always runs first: the **delay slot**. The assembler's pseudo-ops put a `nop` there for you.

Slot 15 is special: reading it reads the RAM word at `MH:ML`, writing it writes there. That one slot is how programs reach memory and every device (see below).

## Memory and the device bus

The RAM bus is a set of named tunnels that every device box sees:

| tunnel | width | meaning |
|---|---|---|
| `RAMaddr` | 16 | the address a program is using (`MH:ML`, or the DEV1 address when a device owns the RAM) |
| `RAMwe` | 1 | a write to that address is happening |
| `RAMdin` / `RAMAdin` | 8 / 24 | the byte being written; `RAMAdin` is what the RAM actually takes: the byte sign-extended to 24 bits, or the whole 24-bit WORD when the WORD port is armed |
| `RAMbyte` | 8 | the low byte of the RAM word (the RAM's read data) |
| `RAMXbyte`, `RAMTbyte`, `RAMRbyte` | 8 | read data after the XRAM, TIMER and RTC boxes |
| `RAMin`, `RAMout` | 1 | the program is writing / reading slot 15 |

**Writes** go to every box at once. Each box compares `RAMaddr` with its own page and acts only on a hit.
The RAM is written on every slot-15 write, including writes to a device page, so a device write also leaves a copy in RAM (the emulator does the same). Programs must not rely on it.

**Reads** go through a chain so the devices do not need a bus arbiter:

```mermaid
flowchart LR
  RAM -->|RAMbyte| XRAM -->|RAMXbyte| TIMER -->|RAMTbyte| RTC -->|RAMRbyte| IO -->|DOUT| BUS["CPU bus"]
```

Every box passes the byte it receives straight through, except for its own page, where it substitutes its own data. Adding a device is therefore: put a box at the end of the chain and change one tunnel name. TIMER and RTC were added to the earlier `_ide` circuit exactly this way; only one line of `main` changed each time.

### Address map

| addresses | what |
|---|---|
| `0000`-`FAFF` | RAM (the OS uses `0000`-`4FFF`, programs `8000`-) |
| `FBxx` | RTC: real-time clock |
| `FCxx` | TIMER: cycle counter |
| `FDxx` | WORD port |
| `FExx` | XRAM |
| `FFxx` | I/O: TTY and keyboard |
| `E000`-`EFFF`, `FAxx` | reserved for the graphics chips (GPU.circ / PPU.circ), not wired into this circuit yet |

### The 24-bit word and the 8-bit data

RAM words are 24 bits wide because instructions are. When a program stores a *byte* (`mov R1, RAM`), the circuit sign-extends it to 24 bits (`Bit Extender`); when it reads a byte it gets the low 8 bits. So data takes one RAM word per byte (RAM is cheap, a 64K-word space is plenty), and the extra 16 bits stay unused.

To store a whole instruction (an assembler needs to), the **WORD port** is used: three writes to `FD01` shift in H, L, and opcode byte, a write to `FD02` arms it, and the *next* RAM write (to any address) stores the whole word instead of the byte. See [OS.md](OS.md) for how the on-CPU assembler uses it.

### Devices

**I/O page `FFxx`** (the `IO` subcircuit):
write `FF00` = print a character (10 newline, 8 backspace, 12 clear screen); write `FF01` = drop the key that was just read.
Read `FFxx` = the oldest key in the keyboard buffer, bit 7 set if a key is waiting (low 7 bits are the ASCII code). The Logisim Keyboard part holds 32 keys. The TTY is Logisim's TTY part, 12 rows x 40 columns; it can only append, so the OS redraws the whole screen to move things around.

**XRAM `FExx`**: a 16 MB RAM behind a counter. Write `FE00` three times to set the 24-bit address (shifted in, high byte first). Reading or writing `FE01` accesses the byte at that address and then adds one, so a sequential copy needs no address arithmetic. The OS keeps its files here.

**WORD `FDxx`**: see above.

**TIMER `FCxx`**: a 24-bit counter that counts every CPU cycle since reset (wraps after 16,777,215). Write `FC00` to copy the counter into a latch so the three bytes belong to one instant; read `FC00`/`FC01`/`FC02` for the high / middle / low byte.

**RTC `FBxx`**: Logisim's Real-Time Clock part (epoch seconds) feeds a latch; the box adds a timezone times 3600 and divides by 86400 / 3600 / 60 with four dividers.
Write `FB00` = snapshot. Write `FB01` = timezone, signed hours. Read `FB00` hours, `FB01` minutes, `FB02` seconds, `FB03` weekday (0 = Thursday), `FB04`/`FB05` days since 1970 (high/low), `FB06`-`FB09` raw epoch seconds (UTC, high byte first), `FB0A` timezone. Turning days into a calendar date is done in software (the OS).

### The spare device port (DEV1)

`main` has an **RAM Arbiter** and six pins: `DEV1req`, `DEV1addr`, `DEV1we`, `DEV1din`, `DEV1dout`, `DEV1halt`. The arbiter has a 16-bit request input; the CPU is request bit 0 (it requests when a program touches slot 15), `DEV1req` is bit 1.
`GRANT = REQ AND (-REQ)` gives the lowest request, so the CPU always wins; `HALT = REQ XOR GRANT` is high for a requester that has been refused. Three multiplexers (`0 = CPU, 1 = DEV1`) swap the RAM's address, write-enable and data between the CPU and the device.
So a device with its own sequencer (a DMA engine, the PPU) can ask for the RAM, wait until `DEV1halt` drops, and read or write it, without any change to the CPU. I have not driven a device through this port yet; it is the intended way to plug the PPU's command-ring reads in.

## The circuit files

| file | what |
|---|---|
| `8BITCPU_HIII_sys.circ` | the current computer: CPU + all devices above |
| `8BITCPU_HIII_ide.circ` | the same without TIMER and RTC (the OS runs on it too) |
| `8BITCPU_HIII_xram.circ`, `_tty.circ` | earlier stages: XRAM only, TTY only |

Subcircuits of the sys circuit: `main`, `ALU`, `opcodedecoder`, `Arbiter`, `IO`, `XRAM`, `WORD`, `TIMER`, `RTC`. The device boxes contain only wires and standard parts, no tunnels inside, so each one can be followed on screen; they connect to `main` by tunnels on their pins.

## The software side of this repository

| tool | what it does |
|---|---|
| `asm.py` | PC assembler for this CPU (`python asm.py os.asm`: writes `os.hex` and `os.lst`) |
| `emu.py`, `dev/hemu.py` | emulator of the whole machine; `hemu.py` is the core |
| `dev/tests.py` | tests of the OS running in the emulator (date maths against Python's `datetime`, timezones, editor, assembler) |
| `dev/TtyRun.java`, `TraceRun.java`, `dev/oncirc.py` | run a program on the *real circuit* headless (Logisim's engine without the window) and compare with the emulator |
| `dev/build_timer.py`, `build_rtc.py`, `build_word.py` | generate those device boxes as Logisim XML |
| `dev/netcheck.py` | checks a subcircuit drawing: dangling wire ends, mid-wire T junctions, several drivers on one net, unconnected ports |

What the emulator does *not* model: the ALU operations other than ADD, SUB, MUL and CMP, and the flags other than "A < B". Programs that use DIV, SQRT and so on run on the circuit only. Reading an unconnected slot (8, 10, 11, 14) stops the emulator with an error; on the circuit it returns garbage.
