import java.io.File;
import java.nio.file.Files;
import com.cburch.logisim.Main;
import com.cburch.logisim.circuit.CircuitState;
import com.cburch.logisim.comp.Component;
import com.cburch.logisim.data.Location;
import com.cburch.logisim.data.Value;
import com.cburch.logisim.file.Loader;
import com.cburch.logisim.proj.Project;
import com.cburch.logisim.std.memory.MemContents;
import com.cburch.logisim.std.io.Keyboard;

// GfxRun file.circ ram.hex|- cycles out.png [@cycle:text ...] [pin:LABEL=hex ...] [watch:x,y ...]
// runs the main circuit (2 ticks per CPU cycle), types keys like TtyRun, sets input pins, prints the TTY (if any),
// prints watched main-circuit nets at the end and saves the RGB Video picture as a PNG (scaled x4).
class GfxRun {
  static void setPin(com.cburch.logisim.instance.InstanceState is, Value v) throws Exception {
    Object d = is.getData();                    // PinState: field "intendedValue" / "foundValue"
    for (var f : d.getClass().getDeclaredFields()) {
      f.setAccessible(true);
      if (f.getType() == Value.class && f.getName().toLowerCase().contains("intend")) f.set(d, v);
    }
    is.fireInvalidated();
  }
  public static void main(String[] a) throws Exception {
    try { run(a); } catch (Throwable e) { e.printStackTrace(); }
    System.exit(0);
  }
  static void run(String[] a) throws Exception {
    Main.headless = true;
    var f = new Loader(null).openLogisimFile(new File(a[0]));
    var c = f.getMainCircuit();
    var st = CircuitState.createRootState(new Project(f), c, Thread.currentThread());
    st.markComponentsDirty(c.getNonWires()); st.getPropagator().propagate();
    Component ram = null, kb = null, tty = null, vid = null;
    var pins = new java.util.HashMap<String, Component>();
    for (var x : c.getNonWires()) {
      String n = x.getFactory().getName();
      if (n.equals("DualRAM") && ram == null) ram = x; else if (n.equals("Keyboard")) kb = x; else if (n.equals("TTY")) tty = x;
      else if (n.equals("RGB Video")) vid = x;
      else if (n.equals("Pin")) { Object l = x.getAttributeSet().getValue(com.cburch.logisim.instance.StdAttr.LABEL); if (l != null) pins.put(l.toString(), x); }
    }
    if (!a[1].equals("-")) {
      var getter = Class.forName("com.cburch.logisim.std.memory.MemState").getDeclaredMethod("getContents");
      getter.setAccessible(true);
      var mem = (MemContents) getter.invoke(st.getInstanceState(ram).getData());
      String[] tok = new String(Files.readAllBytes(new File(a[1]).toPath())).trim().split("[ \t\r\n]+");
      long addr = 0;
      for (int i = 2; i < tok.length; i++) mem.set(addr++, Long.parseLong(tok[i], 16));
    }
    int cycles = Integer.parseInt(a[2]);
    var keys = new java.util.TreeMap<Integer, String>();
    var watch = new java.util.ArrayList<int[]>();
    for (int i = 4; i < a.length; i++) {
      if (a[i].startsWith("@")) { var kv = a[i].substring(1).split(":", 2); keys.put(Integer.parseInt(kv[0]), kv[1].replace("~", "\n").replace("<", "\b")); }
      else if (a[i].startsWith("pin:")) {
        var kv = a[i].substring(4).split("=");
        var p = pins.get(kv[0]);
        int w = p.getEnd(0).getWidth().getWidth();
        setPin(st.getInstanceState(p), Value.createKnown(com.cburch.logisim.data.BitWidth.create(w), Long.parseLong(kv[1], 16)));
      } else if (a[i].startsWith("watch:")) { var p = a[i].substring(6).split(","); watch.add(new int[]{Integer.parseInt(p[0]), Integer.parseInt(p[1])}); }
    }
    st.markComponentsDirty(c.getNonWires()); st.getPropagator().propagate();
    var p = st.getPropagator();
    long t = System.nanoTime();
    for (int cyc = 0; cyc < cycles; cyc++) {
      if (keys.containsKey(cyc)) Keyboard.addToBuffer(st.getInstanceState(kb), keys.get(cyc).toCharArray());
      for (int k = 0; k < 2; k++) { p.toggleClocks(); p.propagate(); }
    }
    double s = (System.nanoTime() - t) / 1e9;
    if (tty != null) {
      Object ts = st.getInstanceState(tty).getData();
      var rows = ts.getClass().getMethod("getNrRows"); var row = ts.getClass().getMethod("getRowString", int.class);
      rows.setAccessible(true); row.setAccessible(true);
      int n = (Integer) rows.invoke(ts);
      System.out.println("+" + "-".repeat(40) + "+");
      for (int i = 0; i < n; i++) System.out.printf("|%-40s|%n", row.invoke(ts, i));
      System.out.println("+" + "-".repeat(40) + "+");
    }
    for (var w : watch) { Value v = st.getValue(Location.create(w[0], w[1], true)); System.out.println("net " + w[0] + "," + w[1] + " = " + (v.isFullyDefined() ? Long.toHexString(v.toLongValue()) : v.toString())); }
    if (vid != null) {
      Object vs = st.getData(vid);
      var imgF = vs.getClass().getDeclaredField("img"); imgF.setAccessible(true);
      var img = (java.awt.image.BufferedImage) imgF.get(vs);
      if (img != null) {
        int W = img.getWidth(), H = img.getHeight(), S = 4;
        var big = new java.awt.image.BufferedImage(W * S, H * S, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var g = big.createGraphics(); g.drawImage(img, 0, 0, W * S, H * S, null); g.dispose();
        javax.imageio.ImageIO.write(big, "png", new File(a[3]));
        var sb = new StringBuilder("pixels:");                 // every 8th pixel of rows 0, 8, ... as hex RGB for scripted checks
        System.out.println("video " + W + "x" + H + " saved " + a[3]);
      } else System.out.println("video: no image yet");
    }
    System.out.printf("%d cycles in %.2fs headless (%.0f cycles/s)%n", cycles, s, cycles / s);
  }
}
