import java.io.*;
import java.nio.file.Files;
import com.cburch.logisim.Main;
import com.cburch.logisim.circuit.CircuitState;
import com.cburch.logisim.comp.Component;
import com.cburch.logisim.data.Location;
import com.cburch.logisim.file.Loader;
import com.cburch.logisim.proj.Project;
import com.cburch.logisim.std.memory.MemContents;
import com.cburch.logisim.std.io.Keyboard;

// TraceRun file.circ ram.hex cycles out.txt [@cycle:text ...]  writes "cycle fetchaddr" per cycle
class TraceRun {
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
    var keys = new java.util.TreeMap<Integer, String>();
    for (int i = 4; i < a.length; i++) { var kv = a[i].substring(1).split(":", 2); keys.put(Integer.parseInt(kv[0]), kv[1].replace("~", "\n").replace("<", "\b")); }
    var p = st.getPropagator();
    Location pb = ram.getEnd(1).getLocation();
    var out = new PrintWriter(new BufferedWriter(new FileWriter(a[3])));
    for (int cyc = 0; cyc < cycles; cyc++) {
      if (keys.containsKey(cyc)) Keyboard.addToBuffer(st.getInstanceState(kb), keys.get(cyc).toCharArray());
      for (int k = 0; k < 2; k++) { p.toggleClocks(); p.propagate(); }
      out.println(cyc + " " + st.getValue(pb).toHexString());
    }
    out.close();
    for (long x = 0x8000; x < 0x8024; x++) System.out.printf("%04X %06X%n", x, mem.get(x));
    System.exit(0);
  }
}
