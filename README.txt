8-BIT OS  -  the CPU edits, assembles and runs its own programs

Files
  8BITCPU_HIII_sys.circ  the CPU + IO + TTY + keyboard + XRAM + WORD box + TIMER box + RTC box. Use this one.
  os.hex / os.asm / os.lst   OS 1.2: shell, files, screen editor, on-CPU assembler, fetch/mem/up/devs/top/time/tz
  dev/os_1.0.hex, .asm    the previous OS (no system-info or clock commands)
  8BITCPU_HIII_ide.circ  the same machine without TIMER and RTC (the OS runs there too; time/up read garbage)
  asm.py                 PC assembler (builds os.hex, shell.hex, ...):  python asm.py os.asm
  shell.hex, xram_demo.hex, ptest.hex   older programs, still run on the ide circuit unchanged
  8BITCPU_HIII_xram.circ / _tty.circ   older circuits, untouched
  emu.py                 terminal emulator of this machine:  python emu.py   (Ctrl-] quits)
  dev\                   emulator (hemu.py), tests, the WORD box builder, headless runners

Run it
  1. Open 8BITCPU_HIII_sys.circ in Logisim-evolution.
  2. Simulate > Reset Simulation (clears RAM and XRAM = all files).
  3. Right-click the Dual Port RAM > Load Image... > os.hex
  4. Simulate > Tick Frequency: as high as it goes, then press play.
  5. Click the keyboard box with the hand (poke) tool, then type.
  The keyboard holds 32 keys, so you can type ahead while the CPU is busy.

Shell
  ls              list files (name + line count, hex)
  ed NAME         edit a file (makes it if new). Names 1-11 chars, up to 15 files
  asm NAME        assemble it on the CPU -> program at 8000 ("ok  8000-xxxx" = end)
  run             jump to 8000. A program goes back to the shell with  jmp 0  (files are kept)
  rm NAME   echo TEXT   clear   help
  fetch           neofetch-style card: logo, OS, CPU speed (measured), free RAM, program, disk, time,
                  uptime, devices
  mem             memory map: free RAM words, OS code/data, program size, XRAM files + lines, cache
  up              real time since boot (H:MM:SS), CPU cycles since reset, and the CPU speed in Hz,
                  measured live: it counts the cycles between two ticks of the real clock (takes 1-2 s)
  time            the real date and time:  11:03:17 Sun 2026-12-06 UTC-5
  tz [N]          show / set the timezone in whole hours, -12..14 (starts at -5 = New York winter;
                  summer time is tz -4). Kept until you reload os.hex
  devs            polls every device live: key waiting?, XRAM write/read test, WORD port test,
                  TIMER counting?, RTC running? (a device that does not answer shows MISSING)
  top             live view, redraws until you press q: clock, uptime, frame count, last key, free RAM,
                  disk, device status. Any other key is shown on the key line
  There is no cache: RAM answers in one cycle, so fetch/mem say "cache none".

Editor (10 lines on screen, status line, input line at the bottom)
  j k   down / up one line      J K   page down / up      g G   first / last line
  e     edit this line (the old text is shown, Backspace and retype, Enter)
  o     add lines below,  O  add lines above: type a line + Enter, again for the next,
        Enter on an empty line stops
  d     delete this line        a   save + assemble        q   save + back to the shell
  Lines up to 36 chars, 100 lines per file. Line numbers are hex (the same numbers errors use).
  Why keys instead of arrows: Logisim's keyboard never sends arrow keys to the circuit.
  Why a full redraw: the TTY can only add text, it cannot move its cursor.

On-CPU assembler (same syntax as asm.py, without the pseudo-ops)
  nop  mov SRC, DST  ldi IMM, DST  alu OP, DST  jmp ADDR  jmpc ADDR  jr
  registers B A R1-R6 X MH ML RAM     ALU ops ADD SUB MUL DIV NEG EXP SQRT ABS CMP
  labels  name:  (13 chars)   comments  ; ...
  IMM:  42  0x2A  'c'  hi(label)  lo(label)        ADDR:  label  or  0x8000
  data:  .str "TEXT"  (chars + 0)    .db N  (one word)
  Errors stop the assembly and show the line number and the line.
  Example (prints HELLO, WORLD):
      start: ldi hi(msg), R4
          ldi lo(msg), R1
      next: mov R4, MH
          mov R1, ML
          mov RAM, R2
          ldi 0, A
          mov R2, B
          alu CMP, X
          jmpc put
          nop
          jmp 0
          nop
      put: ldi 0xFF, MH
          ldi 0, ML
          mov R2, RAM
          mov R1, A
          ldi 1, B
          alu ADD, R1
          jmp next
          nop
      msg: .str "HELLO, WORLD"

Speed (instructions; GUI speed depends on your PC)
  editor redraw ~2,900    assembling ~2,500 per line (both passes)    a keypress in a line ~100
  fetch ~48,000 (incl. the 1-2 s speed measurement)   mem ~12,000   time ~3,500 (~7,000 the first
  time each day)   up ~35,000 (incl. measurement)   devs ~6,500   one top frame ~15,000
  Headless Logisim runs this machine at ~6,000-9,500 Hz; "up" tells you what your GUI manages.

Hardware added in the ide circuit: WORD box (below XRAM, tunnels only)
  write FD01  shift one byte into a 24-bit WORD. Send 3: H byte, L byte, opcode byte (op << 4)
  write FD02  arm: the NEXT RAM write (any address) stores the whole WORD, not the byte
  Example: write ldi FF,MH (FF 0C 20) to 8000:
      ldi 0xFD, MH / ldi 1, ML / ldi 0xFF, RAM / ldi 0x0C, RAM / ldi 0x20, RAM
      ldi 2, ML / ldi 0, RAM / ldi 0x80, MH / ldi 0x00, ML / ldi 0, RAM
  The only change in main: the 8->24 sign extender in front of the RAM data input moved into
  the box; the RAM data input is now the tunnel RAMAdin (byte, or WORD when armed).

Hardware added in the sys circuit: TIMER box (below WORD, tunnels only)
  a 24-bit counter that counts every CPU cycle since reset (wraps after 16,777,215)
  write FC00        snapshot: copy the counter into a latch, so the 3 bytes belong together
  read FC00/01/02   latch byte: high / middle / low
  The only change in main: the IO box reads tunnel RAMTbyte (TIMER out) instead of RAMXbyte;
  the TIMER box passes RAMXbyte through for every address outside FCxx.
  Example:  ldi 0xFC, MH / ldi 0, ML / ldi 0, RAM / mov RAM, R1 (high) / ldi 1, ML / mov RAM, R2 ...

Hardware added in the sys circuit: RTC box (below TIMER, tunnels only)
  Logisim's Real-Time Clock (Input/Output library, epoch seconds) -> latch -> + timezone * 3600 ->
  dividers: / 86400 = days since 1970 (and % 7 = weekday), rest / 3600 = hours, / 60 = minutes, seconds
  write FB00   snapshot (all reads below then belong to that one second)
  write FB01   timezone, signed hours
  read  FB00 hours  FB01 minutes  FB02 seconds  FB03 weekday (0 = Thursday)  FB04/FB05 days high/low
        FB06..FB09 raw epoch seconds (UTC), high byte first   FB0A timezone
  The OS turns days into year-month-day itself (4-year blocks, then years, then months; to 2099).
  The only change in main: the IO box reads tunnel RAMRbyte (RTC out) instead of RAMTbyte;
  the RTC box passes RAMTbyte through for every address outside FBxx.

I/O page FFxx:  write FF00 print (10 newline, 8 backspace, 12 clear)  write FF01 drop key
                read FFxx = key (bit 7 = a key is waiting)
XRAM FExx:      write FE00 x3 = 24-bit address   FE01 = data at address, then +1
XRAM layout used by the OS:  00:00:00 "FS"   00:01:f*16 name of file f, byte 12 = line count
                f:00:k = which stored line is line k     f:p:00 = text of stored line p

PC assembler (asm.py) pseudo-ops, used to write the OS (they use A B X MH ML)
  jeq/jne R, X, L   jeqr/jner R, R, L   jz/jnz R, L   jzp/jnzp R, L (R >= 0, 5 words)
  jlt/jge X, Y, L (signed)   jlti/jgti   inc/dec R   add/sub/mul R, X   set R, X
  load/store R, addr   storei IMM, addr   peek R, PAGE, OFF   poke X, PAGE, OFF
  xat H, M, L   xr R   xw X   putc X   go L   print STR
  fn NAME (may call others, return address kept in its own vars)   leaf NAME (calls nothing)
  ret   call L   .code (back to top-level code)   .var NAME [size]   .equ NAME value
  .org ADDR   .str "text"   .word N   .ent "name" (8-word table entry)   .hextab
