PONG for the 8-bit CPU + 256x240 PPU     (left paddle W / S, right paddle = the computer, first digit = left score)

  make_pong.py   writes pong.asm: the game code + the data the PPU pulls from RAM (command ring, 16 tiles, tile map, sprite table)
  pong.asm / pong.hex   python ../asm.py pong.asm  -> 458 words of code, data at 1000-1A1F, variables at 2C00 (the assembler's default)
  ppu_emu.py     dev/hemu.py + the PPU attached (FA00 TAIL, FA01 RING, DMA out of RAM, frames at the PPU's pace: CPU 4 kHz, PPU 1 MHz)
  run_pong.py    python run_pong.py 14 auto   -> out/pong.gif (a player that follows the ball), out/pong_sheet.png
  test_pong.py   plays it and checks the rules (walls, both paddles, scoring, 9 -> 0, the sprite table, loop speed)
  check_on_circuit.py   takes pong's RAM at 3 moments of a game and has the Logisim PPU circuit (gpu/PPU.circ) draw it: 0 pixels differ

How it talks to the chip: at start FA01 = 8 (ring at 8*512 = 0x1000, built into the program image: 8 setup commands = palette x4, TILES,
MAP, SCROLL, SPRITES, then the same SPRITES command in all other slots) and FA00 = 8. Per frame the CPU edits the sprite table in RAM
(2 * game units = pixels, 2nd paddle sprite = +8, score digit = tile 6 + score) and writes FA00 + 1: one doorbell, the chip re-reads the table.
One game loop = ~184 CPU cycles (a PPU frame = 246 at 4 kHz vs 1 MHz).

Not on the real CPU circuit yet: the PPU's DMA port needs an adapter to the computer's RAM port (not built), and Logisim runs the PPU at
~0.3 frames per second, so playing it live needs the emulator.

Real CPU circuit + emulated PPU (cosim): PongCosim.java runs pong on 8BITCPU_HIII_sys.circ in Logisim and logs every PPU doorbell with the RAM the
chip would DMA from; cosim_pong.py feeds those doorbells to the PPU emulator and draws the frames at the PPU's pace. 24,000 cycles: 119 doorbells,
cycle numbers and RAM contents identical to the emulated CPU at every one, and the frames identical to the pure emulator's.
