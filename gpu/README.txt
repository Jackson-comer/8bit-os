PPU.circ  -  256x240 tile PPU with a command ring in RAM (DMA). Its own file; the CPU is not touched.   (GPU.circ below = the older 64x64 bitmap chip)

Open PPU.circ in Logisim-evolution. Circuit "GPU" is the chip (blocks: CPUIF, CMD, SCAN, BG, SPRITE x8, PRIO, PAL), circuit "main" is
a test bench = the chip + a system RAM it reads from + the screen. Put commands in the RAM, ring the doorbell, watch the screen.

What the CPU does: write two registers and put commands in normal RAM. The chip fetches the commands and the data itself.
  write FA01   RING = RAM address bits 15-9 of the command ring (the ring sits at RING*512: 64 commands x 8 bytes)
  write FA00   TAIL = how many commands the CPU has written (the slot after the last one, 0-63, wraps). The chip works until HEAD = TAIL.
  read  FA00   HEAD (commands finished)   FA01 RING   FA02 STATUS (bit 0 = busy)   FA03 frame counter   FA04 beam line 0-239
  any other read address passes RAMBYTE through (the chip sits in the read chain like TIMER / RTC)

A command is 8 bytes: byte 0 = op, bytes 1-7 = arguments (16-bit values high byte first):
  1 TILES    src hi,lo   dst hi,lo   count hi,lo    copy bytes from RAM into tile pattern memory. 2 pixels per byte (high nibble = left),
                                                    a tile is 32 bytes (8 rows x 4 bytes), 256 tiles; dst = byte offset (tile * 32)
  2 MAP      src hi,lo   dst hi,lo   count hi,lo    copy tile numbers into the 32x32 tile map (row by row; the screen shows 32x30 of it)
  3 FILL     value  (unused)  dst hi,lo  count hi,lo   set map entries to one tile number
  4 PAL      index, R, G, B                          palette entry (4 bits each, 16 entries); colour 0 of a sprite = transparent
  5 SPRITES  src hi,lo   dst hi,lo   count hi,lo    copy a sprite table: 4 bytes per sprite (Y, tile, attr, X), 8 sprites, dst = byte offset
  6 SCROLL   x, y                                    background scroll in pixels (wraps at 256)
  0 and 7 do nothing. A copy with count 0 does nothing.
Screen: 256x240, 12-bit colour from the palette, background = 8x8 tiles through the scroll, sprites = one 8x8 tile each (sprite 0 on top).
The scan runs on a doubled pixel clock: one pixel per tick, a whole frame = 61,440 ticks = 30,720 CPU-clock cycles. The CPU never waits for it.

Chip ports:  in ADDR(16) WE DIN(8) RAMBYTE(8) DMA_DATA(8) DMA_ACK     out OUT(8) DMA_ADDR(16) DMA_REQ VX(8) VY(8) VDATA(12) VCLK VWE
  DMA: the chip raises DMA_REQ with an address on DMA_ADDR and expects DMA_DATA + DMA_ACK back (in the bench: a RAM and ACK = REQ).
  When it goes into the computer, a small adapter has to turn that into RAM-port cycles that don't collide with the CPU (not built yet).
  The RGB Video sits in main next to the chip (Logisim does not show a screen inside a subcircuit): custom 256x240, colour 444 RGB (12 bit).

Files
  build_ppu.py   builds PPU.circ (python build_ppu.py --sprites 8): every block = parts placed by coordinates + a netlist, wires are routed
                 automatically (gl.py), widths of every net are checked, named nets get a label
  ppu_model.py   Python model of the PPU (commands, memories, renderer) = the reference and the start of the fast emulator
  test_ppu.py    headless tests against the model (random scene, second batch, ring wrap, odd commands, every CPU-side read)
  demo_ppu.py    draws the demo scene (out\ppu_demo.png)       dbg.py   puts one block alone in a test circuit
  gl.py / partinfo.py / parts.json   drawing library + pin tables probed from Logisim       GpuRun.java   headless runner (pins and RAM over time -> PNG)

------------------------------------------------------------------------------------------------------------------------------------------
GPU.circ  -  64x64, 16-colour graphics chip for the 8-bit computer (its own file, the CPU is not touched)

Open GPU.circ in Logisim-evolution. Circuit "GPU" is the chip, circuit "main" is a test bench (chip + RGB Video screen).
In main set the input pins ADDR / WE / DIN (e.g. ADDR=E1C5 WE=1 DIN=9 puts colour 9 at x=5,y=7) and run the clock.

CPU-side register map (a box on the RAM bus like TIMER / RTC):
  write E000-EFFF   pixel (y*64 + x) = low 4 bits of DIN, XTerm16 colour, into the DRAW frame
  write FA01        SHOW frame (bit 0)         write FA02   DRAW frame (bit 0)      (two frames: draw one, show the other)
  write FA03 / FA04 scroll x / scroll y (0-63, wraps around the edges)
  write FA07        clear the whole VRAM (both frames) at once
  read  FA00        frame counter (+1 each finished scan, wraps at 256)
  read  FA06        beam line = the screen row being drawn right now (0-63)
  any other read    RAMBYTE is passed through to OUT unchanged (the chip sits in the read chain)

How it draws: a scan counter runs on a doubled pixel clock (CPU clock XOR the same clock through 3 buffers = a pulse on
both clock edges), reads the VRAM at (x+scroll x, y+scroll y, show frame) and pours the pixel into the RGB Video:
2 pixels per CPU cycle, one whole screen every 2048 cycles, while the CPU keeps running.

Ports of the GPU box:  in ADDR(16) WE DIN(8) RAMBYTE(8)    out OUT(8) VX(6) VY(6) VDATA(4) VCLK VWE
  The RGB Video itself has to sit in main (Logisim does not show a screen inside a subcircuit): VX VY VDATA VCLK VWE go to
  its X, Y, Data, Clock, Write-enable pins, Reset = 0 (see the test bench). Size 64x64 custom, colour XTerm16 (4 bit).

Files
  build_gpu2.py   builds GPU.circ: part positions + netlist, wires are routed automatically (gl.py), named nets get labels
  gl.py           the router / drawing library      partinfo.py + parts.json   pin and box tables checked against Logisim
  test_gpu.py     headless tests vs a Python model (palette, 150 random pixels, double buffer, scroll, clear, read-back)
  GpuRun.java     headless runner: sets pins at chosen cycles, saves the screen as PNG    out\  pictures
