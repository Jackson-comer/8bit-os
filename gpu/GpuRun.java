import java.io.File;
import com.cburch.logisim.Main;
import com.cburch.logisim.circuit.CircuitState;
import com.cburch.logisim.comp.Component;
import com.cburch.logisim.data.Location;
import com.cburch.logisim.data.Value;
import com.cburch.logisim.file.Loader;
import com.cburch.logisim.proj.Project;
import com.cburch.logisim.std.memory.MemContents;

// GpuRun file.circ cycles out.png [at:CYCLE:PIN=HEX ...] [watch:x,y ...] [grid]
// Runs the main circuit (2 ticks per CPU cycle), sets input pins at given cycles (CPU-bus writes over time),
// prints watched nets and the RGB Video as a PNG (x4) and, with "grid", as 64 text rows of RRGGBB pixels.
class GpuRun {
  static void setPin(com.cburch.logisim.instance.InstanceState is, Value v) throws Exception {
    Object d = is.getData();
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
    Component vid = null, ram = null;
    var pins = new java.util.HashMap<String, Component>();
    for (var x : c.getNonWires()) {
      String n = x.getFactory().getName();
      if (n.equals("RGB Video")) vid = x;
      else if (n.equals("DualRAM") && ram == null) ram = x;
      else if (n.equals("Pin")) { Object l = x.getAttributeSet().getValue(com.cburch.logisim.instance.StdAttr.LABEL); if (l != null) pins.put(l.toString(), x); }
    }
    int cycles = Integer.parseInt(a[1]);
    var events = new java.util.TreeMap<Integer, java.util.List<String>>();
    var watch = new java.util.ArrayList<int[]>();
    boolean grid = false;
    for (int i = 3; i < a.length; i++) {
      if (a[i].startsWith("at:")) { var kv = a[i].substring(3).split(":", 2); events.computeIfAbsent(Integer.parseInt(kv[0]), k -> new java.util.ArrayList<>()).add(kv[1]); }
      else if (a[i].startsWith("watch:")) { var p = a[i].substring(6).split(","); watch.add(new int[]{Integer.parseInt(p[0]), Integer.parseInt(p[1])}); }
      else if (a[i].startsWith("evfile:")) {            // one event per line: CYCLE:PIN=HEX
        for (String line : java.nio.file.Files.readAllLines(new File(a[i].substring(7)).toPath())) {
          if (line.isBlank()) continue;
          var kv = line.trim().split(":", 2); events.computeIfAbsent(Integer.parseInt(kv[0]), k -> new java.util.ArrayList<>()).add(kv[1]);
        }
      }
      else if (a[i].startsWith("ramfile:")) {            // lines ADDR=HEX (word values, hex) loaded into the main circuit's RAM
        var getter = Class.forName("com.cburch.logisim.std.memory.MemState").getDeclaredMethod("getContents");
        getter.setAccessible(true);
        var mem = (MemContents) getter.invoke(st.getInstanceState(ram).getData());
        for (String line : java.nio.file.Files.readAllLines(new File(a[i].substring(8)).toPath())) {
          if (line.isBlank()) continue;
          var kv = line.trim().split("=");
          mem.set(Long.parseLong(kv[0], 16), Long.parseLong(kv[1], 16));
        }
        st.markComponentsDirty(c.getNonWires()); st.getPropagator().propagate();
      }
      else if (a[i].equals("grid")) grid = true;
    }
    var p = st.getPropagator();
    MemContents memc = null;
    if (ram != null) {
      var getter = Class.forName("com.cburch.logisim.std.memory.MemState").getDeclaredMethod("getContents");
      getter.setAccessible(true);
      memc = (MemContents) getter.invoke(st.getInstanceState(ram).getData());
    }
    for (int cyc = 0; cyc <= cycles; cyc++) {
      var ev = events.get(cyc);
      if (ev != null) {
        for (String e : ev) {
          if (e.startsWith("mem:")) { var mv = e.substring(4).split("="); memc.set(Long.parseLong(mv[0], 16), Long.parseLong(mv[1], 16)); continue; }   // the CPU writing RAM at this cycle
          var kv = e.split("=");
          var pin = pins.get(kv[0]);
          int w = pin.getEnd(0).getWidth().getWidth();
          setPin(st.getInstanceState(pin), Value.createKnown(com.cburch.logisim.data.BitWidth.create(w), Long.parseLong(kv[1], 16)));
        }
        st.markComponentsDirty(c.getNonWires()); p.propagate();
      }
      if (cyc == cycles) break;
      for (int k = 0; k < 2; k++) { p.toggleClocks(); p.propagate(); }
    }
    for (var w : watch) { Value v = st.getValue(Location.create(w[0], w[1], true)); System.out.println("net " + w[0] + "," + w[1] + " = " + (v.isFullyDefined() ? Long.toHexString(v.toLongValue()) : v.toString()) + " (w" + v.getWidth() + ")"); }
    if (vid == null) return;
    Object vs = st.getData(vid);
    var imgF = vs.getClass().getDeclaredField("img"); imgF.setAccessible(true);
    var img = (java.awt.image.BufferedImage) imgF.get(vs);
    if (img == null) { System.out.println("video: no image"); return; }
    int W = img.getWidth(), H = img.getHeight(), S = 4;
    var big = new java.awt.image.BufferedImage(W * S, H * S, java.awt.image.BufferedImage.TYPE_INT_RGB);
    var g = big.createGraphics(); g.drawImage(img, 0, 0, W * S, H * S, null); g.dispose();
    javax.imageio.ImageIO.write(big, "png", new File(a[2]));
    if (grid) for (int y = 0; y < H; y++) { var sb = new StringBuilder("row "); for (int x = 0; x < W; x++) sb.append(String.format("%06X ", img.getRGB(x, y) & 0xFFFFFF)); System.out.println(sb.toString().trim()); }
    System.out.println("video " + W + "x" + H);
  }
}
