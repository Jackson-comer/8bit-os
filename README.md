# 8-bit computer: CPU, OS, emulator

A home-built 8-bit CPU in [Logisim-evolution](https://github.com/logisim-evolution/logisim-evolution) (24-bit words, 16 register slots, memory-mapped devices),
plus a self-hosting OS that edits, assembles and runs its own programs on the CPU. Everything here also runs in a fast Python emulator.

> **Heads up: this is a passion project, so the code is messy.** Expect half-finished pieces, dead ends, and a few stale comments. It's closer to a lab notebook than a polished product.

## Try it now: the terminal emulator (TTY + OS)

```
python emu.py                  # boots os.hex, type into it, Ctrl-] quits
python emu.py --hz 0           # no speed cap (~600 kHz in plain Python)
python emu.py --run "fetch~time~" --cycles 1500000    # headless: ~ = Enter, < = Backspace
```

Needs Python 3 only. The emulator is the same machine as `8BITCPU_HIII_sys.circ` (CPU + TTY + keyboard + XRAM + WORD port + TIMER + real-time clock),
about 100x faster than Logisim headless (600 kHz vs 6-9 kHz) and far more than the GUI. Try `help`, `fetch`, `ed hello`, `asm hello`, `run`, `up`, `time`, `top`.
Files live in XRAM and are gone when you quit.

## On the real circuit

Open `8BITCPU_HIII_sys.circ` in Logisim-evolution, Simulate > Reset Simulation, load `os.hex` into the Dual Port RAM, run, and type into the keyboard box.
Full instructions, the shell/editor commands and the device map are in [README.txt](README.txt).

## Documentation

| | |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | the circuit: CPU, memory, the RAM bus and read chain, every device, the spare DMA port, the tools |
| [docs/ISA.md](docs/ISA.md) | instruction format, opcodes, slots, ALU and flags, assembler syntax and pseudo-ops, calling convention |
| [docs/OS.md](docs/OS.md) | memory map, boot, file system, shell, editor, on-CPU assembler, system commands |
| [docs/GRAPHICS.md](docs/GRAPHICS.md) | the doubled pixel clock, the PPU and GPU chips, pong and how it was checked |
| [docs/FUTURE.md](docs/FUTURE.md) | not built yet: plugging in the PPU, FPGA ideas |

## What is where

| path | what |
|---|---|
| `8BITCPU_HIII_sys.circ` | the computer (use this one); `_ide`, `_xram`, `_tty` are older stages |
| `os.asm` / `os.hex` | OS 1.2: shell, files, screen editor, on-CPU assembler, fetch / mem / up / devs / top / time / tz |
| `asm.py` | PC assembler: `python asm.py os.asm` |
| `emu.py` | terminal emulator (above) |
| `dev/` | emulator core `hemu.py`, tests (`python dev/tests.py`), circuit builders, headless Logisim runners |
| `gpu/` | separate graphics chips, each its own Logisim file: `GPU.circ` (64x64 bitmap) and `PPU.circ` (256x240 tiles + sprites, command ring with DMA), Python models and tests |
| `pong/` | pong for the CPU + PPU, with the PPU emulator and a check that the real circuit CPU plays it identically |

Devices (memory-mapped): FFxx TTY / keyboard, FExx XRAM (files), FDxx WORD port, FCxx TIMER (cycle counter), FBxx real-time clock. The graphics chips are not wired into the computer circuit yet.

## Tests

```
python dev/tests.py        # emulator vs expected OS behaviour (date maths against Python's datetime, timezones, editor, assembler)
python gpu/test_ppu.py     # needs Logisim-evolution installed (headless runs of PPU.circ against ppu_model.py)
```
