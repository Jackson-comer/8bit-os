# The OS (`os.asm`)

A small operating system that lives in the CPU's own RAM: a shell, a file system on the XRAM, a screen editor, and an assembler that assembles on the CPU itself. You can write a program, assemble it and run it without ever leaving the machine.

Build: `python asm.py os.asm` writes `os.hex` (code 0000-1BE7, strings and tables to 2B5F). In Logisim load it into the Dual Port RAM; in the emulator it is loaded for you.

## Memory map

| address | content |
|---|---|
| `0000`-`1FFF` | OS code |
| `2000`-`2B5F` | tables (mnemonics, register names, hex digits) and message strings |
| `2440`, `2460` | weekday names, month lengths |
| `2470` | the stored timezone (default -5) |
| `2500` | command table (8-word entries) |
| `2C00`- | variables (`.var`) |
| `3000` | line buffer (`LB`), `3100` line order table (`OT`), `3200` token buffer (`TK`) |
| `3300` | decimal digit scratch, `33F0` WORD-port probe word |
| `4000`-`4FFF` | label table of the assembler |
| `8000`- | programs made by `asm` |

`mem` prints the live version of this map, including free words.

## Boot

`boot` sets the timezone in the RTC (and, on the very first boot, remembers the current time as the "up" reference), then looks at XRAM address `00:00:00` for the two bytes `FS`.

- found: the files survive, the shell starts at once (this is what makes `jmp 0` from a program a "return to the shell").
- not found: clear the screen, **format** the file system, print the banner.

Simulate > Reset Simulation in Logisim (or quitting the emulator) clears RAM and XRAM, so the next boot formats.

## File system (on the XRAM)

```
00:00:00      "FS"
00:01:f*16    file f (1..15): name, up to 11 chars, 0; byte 12 = number of lines
f:00:k        which stored ("physical") line is line k of file f      <- the order table
f:p:00..      text of physical line p (1..100), up to 36 chars, 0-terminated
```

Line order is kept in a separate table so inserting or deleting a line only moves table entries, not text. Limits: 15 files, 100 lines of 36 characters each. Line numbers shown by the editor and in assembler errors are hex.

## Shell commands

`help clear echo ls ed asm run rm fetch mem up devs top time tz`

The shell reads a line (`readline`, up to 36 chars, Backspace works), takes the first word, finds it in the command table with `lookup` (8-word `.ent` entries) and jumps to the handler. The command list and what each does are in [README.txt](../README.txt).

## Editor (`ed NAME`)

The whole file's order table is loaded into RAM (`oload`), the screen is redrawn after every command (the TTY cannot move its cursor), and `osave` writes back on `q`. Keys, not arrow keys, because Logisim's keyboard never sends them: `j k J K g G` move, `e` edits the line, `o`/`O` add lines, `d` deletes, `a` saves and assembles, `q` saves and quits. About 2,900 instructions per redraw.

## Assembler (`asm NAME`)

A two-pass assembler running on the CPU. It prints the pass number and a `.` per line.

- **Pass 1** walks every line, counting words, and enters each `label:` into a table at `4000`-`4FFF` (`symadd`).
- **Pass 2** assembles for real. Each instruction line is parsed (`asmline`: mnemonic from a table, operands through `getreg`, `getimm`, `getaddr`, `number`, with `hi()`/`lo()` resolved by `symfind`), and `emit` writes the finished 24-bit word to RAM through the **WORD port** (three bytes shifted in, port armed, one RAM write). Data (`.str`, `.db`) is written with plain byte writes.
- Output starts at `8000`. `ok  8000-xxxx` is the first free address after the program. Errors stop the run and print the line number and text.
- `run` jumps to `8000`. A program ends with `jmp 0` to get back to the shell.

About 2,500 instructions per source line (both passes together).

## System-information commands

All of these only use the memory-mapped devices, none of them touch the CPU circuit:

- `time` reads the RTC (snapshot first, so hours/minutes/seconds belong together) and turns the "days since 1970" count into a calendar date in software: whole 4-year blocks of 1461 days first, then years, then months, valid until 2099 (the result is cached per day).
- `tz [N]` sets the timezone register (signed whole hours); the setting is kept in RAM at `2470` until `os.hex` is reloaded.
- `up` shows real time since the first boot (RTC seconds difference), the cycle count from the TIMER, and the CPU speed in Hz: it counts TIMER cycles between two RTC second ticks, which takes 1-2 real seconds.
- `fetch` is a neofetch-style card: logo, OS, measured speed, free RAM, program, disk, time, uptime, devices.
- `devs` polls each device (keyboard, XRAM write/read-back, WORD probe, TIMER counting, RTC running) and prints `ok` or `MISSING`.
- `top` is a live view that redraws until `q`.

24-bit arithmetic on an 8-bit machine: `sbb` (subtract with borrow, using the `+0x80` trick for unsigned comparison), `div24` (shift-subtract division, up to 2^23), `pdec` (decimal printing with shift-and-add, no divide).

## Writing and testing OS code

- `python asm.py os.asm` builds; `python dev/tests.py` runs the OS in the emulator and checks it (the date routines against Python's `datetime` in three timezones, tz parsing, the editor, the assembler).
- `python emu.py --run "time~" --cycles 400000` is the quick way to look at one command.
- To check against the real circuit: `dev/TtyRun.java` and `dev/oncirc.py` run the same keystrokes on `8BITCPU_HIII_sys.circ` with Logisim's engine and compare screens with the emulator.
