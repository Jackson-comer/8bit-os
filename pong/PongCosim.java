import java.io.File;
import java.io.PrintWriter;
import java.nio.file.Files;
import com.cburch.logisim.Main;
import com.cburch.logisim.circuit.CircuitState;
import com.cburch.logisim.comp.Component;
import com.cburch.logisim.file.Loader;
import com.cburch.logisim.proj.Project;
import com.cburch.logisim.std.io.Keyboard;
import com.cburch.logisim.std.memory.MemContents;

// PongCosim circuit.circ prog.hex cycles log.txt [auto]
// Runs the real CPU circuit (8BITCPU_HIII_sys.circ) in Logisim with pong.hex in its RAM. The PPU is NOT in the circuit: whenever the CPU
// writes the doorbell (RAM word FA00), the RAM region the PPU would DMA from (ring, tiles, map, sprite table = 1000-1A1F) is logged,
// so the emulated PPU can pick it up. "auto" types W / S for the left player by reading the game's variables out of RAM.
//   log:  K cycle char          a key typed
//         D cycle ring tail hex  a doorbell: RING (FA01), TAIL (FA00) and the 2592 bytes 1000-1A1F
class PongCosim {
  static final int VARS = 0x2C00, LO = 0x1000, HI = 0x1A20;
  static int sg(long w) { int b = (int) (w & 255); return b > 127 ? b - 256 : b; }
  public static void main(String[] a) throws Exception {
    Main.headless = true;
    var f = new Loader(null).openLogisimFile(new File(a[0]));
    var c = f.getMainCircuit();
    var st = CircuitState.createRootState(new Project(f), c, Thread.currentThread());
    st.markComponentsDirty(c.getNonWires()); st.getPropagator().propagate();
    Component ram = null, kb = null;
    for (var x : c.getNonWires()) {
      String n = x.getFactory().getName();
      if (n.equals("DualRAM")) ram = x; else if (n.equals("Keyboard")) kb = x;
    }
    var getter = Class.forName("com.cburch.logisim.std.memory.MemState").getDeclaredMethod("getContents");
    getter.setAccessible(true);
    var mem = (MemContents) getter.invoke(st.getInstanceState(ram).getData());
    String[] tok = new String(Files.readAllBytes(new File(a[1]).toPath())).trim().split("[ \t\r\n]+");
    long addr = 0;
    for (int i = 2; i < tok.length; i++) mem.set(addr++, Long.parseLong(tok[i], 16));
    st.markComponentsDirty(c.getNonWires()); st.getPropagator().propagate();
    int cycles = Integer.parseInt(a[2]);
    boolean auto = a.length > 4 && a[4].equals("auto");
    var p = st.getPropagator();
    long lastBell = mem.get(0xFA00), lastKey = -1000;
    int bells = 0;
    long t0 = System.nanoTime();
    try (var out = new PrintWriter(a[3])) {
      for (int cyc = 0; cyc < cycles; cyc++) {
        if (auto && cyc % 60 == 0 && cyc - lastKey > 150) {
          int by = sg(mem.get(VARS + 2)), pl = sg(mem.get(VARS + 5));
          char ch = by + 2 < pl + 3 ? 'w' : by + 2 > pl + 5 ? 's' : 0;
          if (ch != 0) { Keyboard.addToBuffer(st.getInstanceState(kb), new char[] {ch}); lastKey = cyc; out.println("K " + cyc + " " + (int) ch); }
        }
        for (int k = 0; k < 2; k++) { p.toggleClocks(); p.propagate(); }
        long bell = mem.get(0xFA00);
        if (bell != lastBell) {                               // the CPU rang the PPU doorbell
          lastBell = bell; bells++;
          var sb = new StringBuilder("D " + (cyc + 1) + " " + (mem.get(0xFA01) & 255) + " " + (bell & 255) + " ");
          for (int ad = LO; ad < HI; ad++) sb.append(String.format("%02x", mem.get(ad) & 255));
          out.println(sb);
        }
      }
    }
    double s = (System.nanoTime() - t0) / 1e9;
    System.out.printf("%d cycles in %.2fs (%.0f cycles/s), %d doorbells%n", cycles, s, cycles / s, bells);
    System.exit(0);
  }
}
