# Ideas and open items

Nothing here is built.

- **PPU on the computer.** Connect `PPU.circ`'s DMA port to the DEV1 port and its registers to the read chain (see [GRAPHICS.md](GRAPHICS.md)).
- **FPGA.** A Tang Nano 20K (Gowin GW2AR-18, about 828 kbit block RAM, 64 Mbit SDRAM, HDMI) should be large enough for the CPU, estimated at 40-75 MHz. The full 64K x 24 RAM (1.5 Mbit) does not fit block RAM; about 24K words (576 kbit) plus the PPU memories would. The Logisim-only parts (TTY, keyboard, RTC, doubler clock trick) become a UART, a counter and a PLL.
- **FPGA as a bridge.** Alternative: the FPGA holds only the CPU and RAM, and a PC emulates the devices over USB serial. Device writes are posted, device reads stall the CPU until the PC replies, a PPU doorbell sends the ring's RAM to the PC. This reuses `hemu.py` and the PPU emulator as they are.
- **Emulator gaps.** `hemu.py` models ADD, SUB, MUL, CMP and only the "A < B" flag; DIV, NEG, EXP, SQRT, ABS and the other ALU flags exist only in the circuit.
- **Hardware stack.** An earlier line of this CPU (`8BITCPU_JMPC_STACK.circ`, not in this repo) had PUSH/POP and CALL/RET; the HIII line uses `R5:R6` and `fn` variables instead (no recursion).
