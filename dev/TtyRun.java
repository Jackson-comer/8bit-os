import java.io.File;
import java.nio.file.Files;
import com.cburch.logisim.Main;
import com.cburch.logisim.circuit.CircuitState;
import com.cburch.logisim.comp.Component;
import com.cburch.logisim.file.Loader;
import com.cburch.logisim.proj.Project;
import com.cburch.logisim.std.memory.MemContents;
import com.cburch.logisim.std.io.Keyboard;

// TtyRun file.circ ram.hex cycles [@cycle:text ...]   types text into the keyboard at that CPU cycle, prints the TTY
class TtyRun {
  public static void main(String[] a) throws Exception {
    Main.headless = true;
    var f = new Loader(null).openLogisimFile(new File(a[0]));
    var c = f.getMainCircuit();
    var st = CircuitState.createRootState(new Project(f), c, Thread.currentThread());
    st.markComponentsDirty(c.getNonWires()); st.getPropagator().propagate();
    Component ram = null, kb = null, tty = null;
    for (var x : c.getNonWires()) {
      String n = x.getFactory().getName();
      if (n.equals("DualRAM")) ram = x; else if (n.equals("Keyboard")) kb = x; else if (n.equals("TTY")) tty = x;
    }
    var getter = Class.forName("com.cburch.logisim.std.memory.MemState").getDeclaredMethod("getContents");
    getter.setAccessible(true);
    var mem = (MemContents) getter.invoke(st.getInstanceState(ram).getData());
    String[] tok = new String(Files.readAllBytes(new File(a[1]).toPath())).trim().split("[ \t\r\n]+");
    long addr = 0;
    for (int i = 2; i < tok.length; i++) mem.set(addr++, Long.parseLong(tok[i], 16));   // skip "v2.0 raw"
    st.markComponentsDirty(c.getNonWires()); st.getPropagator().propagate();
    int cycles = Integer.parseInt(a[2]);
    var keys = new java.util.TreeMap<Integer, String>();
    for (int i = 3; i < a.length; i++) { var kv = a[i].substring(1).split(":", 2); keys.put(Integer.parseInt(kv[0]), kv[1].replace("~", "\n").replace("<", "\b")); }
    var p = st.getPropagator();
    long t = System.nanoTime();
    for (int cyc = 0; cyc < cycles; cyc++) {
      if (keys.containsKey(cyc)) Keyboard.addToBuffer(st.getInstanceState(kb), keys.get(cyc).toCharArray());
      for (int k = 0; k < 2; k++) { p.toggleClocks(); p.propagate(); }
    }
    double s = (System.nanoTime() - t) / 1e9;
    Object ts = st.getInstanceState(tty).getData();
    var rows = ts.getClass().getMethod("getNrRows"); var row = ts.getClass().getMethod("getRowString", int.class);
    rows.setAccessible(true); row.setAccessible(true);
    int n = (Integer) rows.invoke(ts);
    System.out.println("+" + "-".repeat(40) + "+");
    for (int i = 0; i < n; i++) System.out.printf("|%-40s|%n", row.invoke(ts, i));
    System.out.println("+" + "-".repeat(40) + "+");
    System.out.printf("%d cycles in %.2fs headless (%.0f instr/s)%n", cycles, s, cycles / s);
    System.exit(0);
  }
}
