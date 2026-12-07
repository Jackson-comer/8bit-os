# Graphics chips (`gpu/`)

Two chips, each in its own Logisim file. **They are not wired into `8BITCPU_HIII_sys.circ`**: each file has a test bench `main` (chip + RAM + screen), the CPU circuit is untouched. Full register maps and file lists are in [gpu/README.txt](../gpu/README.txt); this page is the overview.

Both were built the same way: parts placed by coordinates, a netlist, and an automatic orthogonal wire router (`gpu/gl.py`) so no wire ever touches another net. Pin positions and box sizes come from `gpu/parts.json`, probed from Logisim itself. Each chip has a Python reference model and a headless test against the circuit.

## The pixel clock trick

Logisim has one global tick, so no clock can be faster than a 1-high/1-low square wave. But gate delays are simulated *inside* a tick, so:

```
pixel clock = CPU clock XOR (CPU clock through 3 buffers)
```

gives a pulse on **both** edges: two pixel clocks per CPU cycle. The RGB Video part accepts every one of them. The scanner can therefore draw twice as fast as the CPU runs. On real hardware this is replaced by a PLL.

## PPU: `PPU.circ` (the main one)

A tile-based picture processor in the style of a console PPU, 256 x 240, 12-bit colour.

| part | what |
|---|---|
| background | 32 x 32 tile map, 256 tiles of 8 x 8 pixels at 4 bits per pixel, scroll X/Y (wraps at 256) |
| sprites | 8, each one tile: Y, tile, attributes, X; colour 0 is transparent, sprite 0 on top |
| palette | 16 entries x 12 bits (4 bits per colour) |
| command ring | the CPU writes commands into **normal RAM** and rings a doorbell; the chip reads them (and the tile data they point at) by DMA |

CPU side, two registers on the RAM bus (the chip sits in the read chain like TIMER and RTC):

| address | write | read |
|---|---|---|
| `FA01` | `RING`: ring base = value x 512 | `RING` |
| `FA00` | `TAIL`: commands the CPU has written (0-63, wraps) | `HEAD`: commands finished |
| `FA02` | | status (bit 0 = busy) |
| `FA03` | | frame counter |
| `FA04` | | beam line 0-239 |

A command is 8 bytes: `op` then 7 argument bytes (16-bit values high byte first).

| op | name | does |
|---|---|---|
| 1 | `TILES src dst count` | copy RAM bytes into tile pattern memory (2 pixels per byte, high nibble left) |
| 2 | `MAP src dst count` | copy tile numbers into the map |
| 3 | `FILL value dst count` | set map entries to one tile |
| 4 | `PAL index R G B` | one palette entry |
| 5 | `SPRITES src dst count` | copy a sprite table (4 bytes per sprite) |
| 6 | `SCROLL x y` | background scroll |

The chip works until `HEAD = TAIL`. The CPU never waits for the scan: one frame is 61,440 pixel ticks = 30,720 CPU cycles.

Blocks: `CPUIF`, `CMD`, `SCAN`, `BG`, 8 x `SPRITE`, `PRIO`, `PAL`. Ports: in `ADDR WE DIN RAMBYTE DMA_DATA DMA_ACK`, out `OUT DMA_ADDR DMA_REQ VX VY VDATA VCLK VWE`. The RGB Video itself sits in `main` (Logisim cannot show a screen inside a subcircuit).

Tests: `python gpu/test_ppu.py` (needs Logisim-evolution): random scene, a second batch, ring wrap, odd commands, every CPU-side read, all against `gpu/ppu_model.py`.

## GPU: `GPU.circ` (the first, simpler chip)

A 64 x 64, 16-colour bitmap chip: write a pixel directly (`E000`-`EFFF` = pixel `y*64+x`, low 4 bits = XTerm16 colour), two frames (draw one, show the other: `FA01`/`FA02`), scroll (`FA03`/`FA04`), instant clear (`FA07`), frame counter at `FA00`, beam line at `FA06`. VRAM is a Dual Port RAM: the CPU writes through port A, the scanner reads through port B. A whole screen every 2,048 CPU cycles. Tests: `python gpu/test_gpu.py`.

## Pong (`pong/`)

`make_pong.py` generates `pong.asm`: 458 words of game code plus the data the PPU pulls from RAM (command ring, 16 tiles, map, sprite table). Left paddle W/S, right paddle is the computer, 7 sprites, scores as tiles. Per frame the CPU edits the sprite table in RAM and writes `FA00 + 1`: one doorbell and the chip re-reads the table.

Three ways it was checked:

- `test_pong.py`: plays it in the emulator (`ppu_emu.py` = `hemu` plus the PPU) and checks the rules (walls, paddles, scoring, 9 wraps to 0, loop speed).
- `check_on_circuit.py`: takes pong's RAM at 3 moments and has the Logisim PPU draw it; 0 pixels differ from the emulator's picture.
- `cosim_pong.py` + `PongCosim.java`: runs pong on the real CPU circuit (`8BITCPU_HIII_sys.circ`), logs each doorbell with the RAM the chip would read, and feeds that to the PPU emulator. 24,000 cycles, 119 doorbells, identical cycle numbers, RAM contents and frames. It is a loose coupling (logs, not a live wire).

`python pong/run_pong.py 14 auto` writes `pong/out/pong.gif`.

## Plugging a chip into the computer

Not done. The PPU needs its DMA port connected to RAM; the computer has a spare master port for exactly that (see "The spare device port" in [ARCHITECTURE.md](ARCHITECTURE.md)): `DMA_REQ` to `DEV1req`, `DMA_ADDR` to `DEV1addr`, `DMA_DATA` from `DEV1dout`, and `DMA_ACK` when `DEV1halt` is low. The register boxes (`FA00`-`FA04`) then go on the end of the read chain like TIMER and RTC. At Logisim's speed the PPU draws about 0.3 frames per second, so playing live needs the emulator or real hardware.
