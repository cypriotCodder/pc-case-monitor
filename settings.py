"""Settings window for PC Case Monitor. Edits config.json; the monitor reloads it live."""
import copy, ctypes, json, os, subprocess, sys
import tkinter as tk
from tkinter import ttk, colorchooser, messagebox, simpledialog, font as tkfont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autostart
HERE = autostart.HERE

CFG_PATH = os.path.join(HERE, "config.json")
STATS = [("cpu_temp", "CPU temperature"), ("cpu_load", "CPU load"),
         ("gpu_temp", "GPU temperature"), ("gpu_load", "GPU load")]
COLOR_KEYS = [("bg", "Background"), ("card", "Card"), ("label", "Labels"),
              ("value", "Numbers"), ("accent", "CPU accent"), ("accent2", "GPU accent"),
              ("track", "Gauge track"), ("warn", "Warning"), ("crit", "Critical")]


def load():
    with open(CFG_PATH, encoding="utf-8-sig") as f:
        return json.load(f)


def save(cfg):
    tmp = CFG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CFG_PATH)          # atomic: monitor never reads half a file


def monitors():
    """List of (label, x, y, w, h) for every connected display."""
    out = []
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDPIAware()

        class RECT(ctypes.Structure):
            _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                        ("r", ctypes.c_long), ("b", ctypes.c_long)]
        CB = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                ctypes.POINTER(RECT), ctypes.c_double)

        def cb(h, dc, rc, _):
            r = rc.contents
            out.append((f"Display {len(out) + 1}: {r.r - r.l}x{r.b - r.t} at ({r.l},{r.t})",
                        r.l, r.t, r.r - r.l, r.b - r.t))
            return 1
        user32.EnumDisplayMonitors(None, None, CB(cb), 0)
    except Exception:
        pass
    return out


class Settings:
    def __init__(self):
        self.cfg = load()
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PCCaseMonitor.Settings")
        except Exception:
            pass
        self.root = tk.Tk()
        self.root.title("PC Case Monitor - Settings")
        try:
            self.root.iconbitmap(default=os.path.join(HERE, "icon.ico"))
        except Exception:
            pass
        self.root.resizable(False, False)
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=10, pady=10)
        self.v = {}
        nb.add(self.tab_display(nb), text="Display")
        nb.add(self.tab_theme(nb), text="Theme")
        nb.add(self.tab_window(nb), text="Window")
        nb.add(self.tab_sensors(nb), text="Sensors")
        bar = ttk.Frame(self.root)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bar, text="Save & close", command=self.save_close).pack(side="right")
        ttk.Button(bar, text="Apply", command=self.apply).pack(side="right", padx=6)
        ttk.Button(bar, text="Start monitor", command=self.start_monitor).pack(side="left")
        ttk.Label(self.root, text="PC Case Monitor 1.0.1  ·  Developer: Nedim Hüray",
                  foreground="#888").pack(anchor="w", padx=12, pady=(0, 8))

    # -- helpers
    def var(self, key, value, kind=tk.StringVar):
        self.v[key] = kind(value=value)
        return self.v[key]

    def row(self, parent, r, label, widget):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        widget.grid(row=r, column=1, sticky="w", pady=3)

    # -- tabs
    def tab_display(self, nb):
        f = ttk.Frame(nb, padding=12)
        c = self.cfg
        ttk.Label(f, text="Stats to show", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        shown = c.get("show", [])
        for i, (k, name) in enumerate(STATS):
            ttk.Checkbutton(f, text=name, variable=self.var("show_" + k, k in shown, tk.BooleanVar)) \
                .grid(row=1 + i, column=0, columnspan=2, sticky="w")
        r = 6
        self.row(f, r, "Layout", ttk.Combobox(f, state="readonly", width=12, values=["grid", "list"],
                                              textvariable=self.var("layout", c.get("layout", "grid"))))
        self.row(f, r + 1, "Temperature unit", ttk.Combobox(f, state="readonly", width=12, values=["C", "F"],
                                                             textvariable=self.var("temp_unit", c.get("temp_unit", "C"))))
        self.row(f, r + 2, "Warning temp (°C)", ttk.Spinbox(f, from_=30, to=110, width=8,
                                                             textvariable=self.var("warn_temp", c.get("warn_temp", 75), tk.IntVar)))
        self.row(f, r + 3, "Critical temp (°C)", ttk.Spinbox(f, from_=30, to=120, width=8,
                                                              textvariable=self.var("crit_temp", c.get("crit_temp", 88), tk.IntVar)))
        self.row(f, r + 4, "Refresh (ms)", ttk.Spinbox(f, from_=250, to=10000, increment=250, width=8,
                                                        textvariable=self.var("refresh_ms", c.get("refresh_ms", 1000), tk.IntVar)))
        self.row(f, r + 5, "Graph history (points)", ttk.Spinbox(f, from_=10, to=600, increment=10, width=8,
                                                                  textvariable=self.var("graph_points", c.get("graph_points", 60), tk.IntVar)))
        for i, (k, name) in enumerate([("show_clock", "Show clock bar"), ("show_graph", "Show history graphs"),
                                       ("animate", "Smooth animation")]):
            ttk.Checkbutton(f, text=name, variable=self.var(k, c.get(k, True), tk.BooleanVar)) \
                .grid(row=r + 6 + i, column=0, columnspan=2, sticky="w")
        return f

    def tab_theme(self, nb):
        f = ttk.Frame(nb, padding=12)
        top = ttk.Frame(f)
        top.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        ttk.Label(top, text="Theme").pack(side="left")
        self.theme_box = ttk.Combobox(top, state="readonly", width=14, values=list(self.cfg["themes"]),
                                      textvariable=self.var("theme", self.cfg.get("theme")))
        self.theme_box.pack(side="left", padx=6)
        self.theme_box.bind("<<ComboboxSelected>>", lambda e: self.show_theme())
        ttk.Button(top, text="Duplicate", command=self.dup_theme).pack(side="left")
        ttk.Button(top, text="Delete", command=self.del_theme).pack(side="left", padx=4)
        ttk.Label(top, text="Style").pack(side="left", padx=(10, 4))
        self.style_box = ttk.Combobox(top, state="readonly", width=9, values=["rings", "cockpit", "panel"])
        self.style_box.pack(side="left")
        self.style_box.bind("<<ComboboxSelected>>", lambda e: self.store_theme())
        self.swatches = {}
        for i, (k, name) in enumerate(COLOR_KEYS):
            ttk.Label(f, text=name).grid(row=1 + i, column=0, sticky="w", pady=2)
            b = tk.Button(f, width=6, relief="groove", command=lambda k=k: self.pick(k))
            b.grid(row=1 + i, column=1, sticky="w", padx=8)
            self.swatches[k] = b
        r = 1 + len(COLOR_KEYS)
        fonts = sorted(set(tkfont.families()))
        self.font_box = ttk.Combobox(f, values=fonts, width=22)
        self.row(f, r, "Font", self.font_box)
        self.vsize = tk.IntVar(); self.lsize = tk.IntVar()
        self.row(f, r + 1, "Number size", ttk.Spinbox(f, from_=20, to=160, width=8, textvariable=self.vsize))
        self.row(f, r + 2, "Label size", ttk.Spinbox(f, from_=8, to=60, width=8, textvariable=self.lsize))
        self.font_box.bind("<<ComboboxSelected>>", lambda e: self.store_theme())
        self.show_theme()
        return f

    def tab_window(self, nb):
        f = ttk.Frame(nb, padding=12)
        w = self.cfg["window"]
        mons = monitors()
        ttk.Label(f, text="Put the monitor on a display:").grid(row=0, column=0, columnspan=2, sticky="w")
        box = ttk.Combobox(f, state="readonly", width=38, values=[m[0] for m in mons])
        box.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 10))

        def use(e):
            m = mons[box.current()]
            for k, val in zip(("monitor_x", "monitor_y", "width", "height"), m[1:]):
                self.v[k].set(val)
        box.bind("<<ComboboxSelected>>", use)
        for i, k in enumerate(("monitor_x", "monitor_y", "width", "height")):
            self.row(f, 2 + i, k.replace("monitor_", "").upper() if "monitor" in k else k.capitalize(),
                     ttk.Spinbox(f, from_=-10000, to=10000, width=8,
                                 textvariable=self.var(k, w.get(k, 0), tk.IntVar)))
        for i, (k, name) in enumerate([("fullscreen_borderless", "Borderless (no title bar)"),
                                       ("always_on_top", "Always on top"),
                                       ("hide_cursor", "Hide mouse cursor over it")]):
            ttk.Checkbutton(f, text=name, variable=self.var(k, w.get(k, False), tk.BooleanVar)) \
                .grid(row=6 + i, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(f, text="Start monitor when Windows starts",
                        variable=self.var("autostart", autostart.is_enabled(), tk.BooleanVar)) \
            .grid(row=9, column=0, columnspan=2, sticky="w", pady=(8, 0))
        return f

    def tab_sensors(self, nb):
        f = ttk.Frame(nb, padding=12)
        self.row(f, 0, "LibreHardwareMonitor URL", ttk.Entry(f, width=36, textvariable=self.var(
            "lhm_url", self.cfg.get("lhm_url", "http://localhost:8085/data.json"))))
        self.status = ttk.Label(f, text="", wraplength=380, justify="left")
        self.status.grid(row=2, column=0, columnspan=2, sticky="w", pady=10)
        ttk.Button(f, text="Test sensors", command=self.test).grid(row=1, column=1, sticky="w")
        ttk.Checkbutton(f, text="Keep LibreHardwareMonitor running (start it if it's closed)",
                        variable=self.var("auto_start_lhm", self.cfg.get("auto_start_lhm", True), tk.BooleanVar)) \
            .grid(row=3, column=0, columnspan=2, sticky="w")
        btns = ttk.Frame(f)
        btns.grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Button(btns, text="Install / repair LibreHardwareMonitor", command=self.install_lhm).pack(side="left")
        ttk.Button(btns, text="Start it now", command=self.start_lhm).pack(side="left", padx=6)
        return f

    def install_lhm(self):
        import monitor
        monitor.install_lhm()
        self.status.configure(text="Setup started in a PowerShell window. Approve the admin prompt, "
                                   "then press Test sensors when it says OK.")

    def start_lhm(self):
        import monitor
        ok = monitor.start_lhm_task()
        self.status.configure(text="LibreHardwareMonitor is starting. Press Test sensors in a few seconds."
                              if ok else "LibreHardwareMonitor isn't set up yet. Use Install / repair.")

    # -- theme editing
    def cur_theme(self):
        return self.cfg["themes"][self.v["theme"].get()]

    def show_theme(self):
        th = self.cur_theme()
        for k, b in self.swatches.items():
            b.configure(bg=th.get(k, "#000000"), activebackground=th.get(k, "#000000"))
        self.font_box.set(th.get("font", "Segoe UI"))
        self.style_box.set(th.get("style", "rings"))
        self.vsize.set(th.get("value_size", 64)); self.lsize.set(th.get("label_size", 18))

    def store_theme(self):
        th = self.cur_theme()
        th["font"] = self.font_box.get() or th.get("font")
        th["style"] = self.style_box.get() or th.get("style", "rings")
        try:
            th["value_size"] = int(self.vsize.get()); th["label_size"] = int(self.lsize.get())
        except (tk.TclError, ValueError):
            pass

    def pick(self, k):
        th = self.cur_theme()
        col = colorchooser.askcolor(th.get(k), title=k)[1]
        if col:
            th[k] = col
            self.show_theme()

    def dup_theme(self):
        name = simpledialog.askstring("New theme", "Name for the copy:", parent=self.root)
        if name and name not in self.cfg["themes"]:
            self.store_theme()
            self.cfg["themes"][name] = copy.deepcopy(self.cur_theme())
            self.theme_box["values"] = list(self.cfg["themes"])
            self.v["theme"].set(name)
            self.show_theme()

    def del_theme(self):
        if len(self.cfg["themes"]) <= 1:
            return
        name = self.v["theme"].get()
        if messagebox.askyesno("Delete theme", f"Delete theme '{name}'?"):
            del self.cfg["themes"][name]
            self.theme_box["values"] = list(self.cfg["themes"])
            self.v["theme"].set(next(iter(self.cfg["themes"])))
            self.show_theme()

    # -- actions
    def set_autostart(self, on):
        try:
            autostart.set_enabled(on)
        except OSError as e:
            messagebox.showerror("Autostart", str(e))

    def collect(self):
        c, g = self.cfg, lambda k: self.v[k].get()
        self.store_theme()
        c["show"] = [k for k, _ in STATS if g("show_" + k)]
        for k in ("layout", "temp_unit", "theme", "lhm_url"):
            c[k] = g(k)
        for k in ("warn_temp", "crit_temp", "refresh_ms", "graph_points"):
            c[k] = int(g(k))
        c["refresh_ms"] = max(250, c["refresh_ms"])
        for k in ("show_clock", "show_graph", "animate", "auto_start_lhm"):
            c[k] = bool(g(k))
        for k in ("monitor_x", "monitor_y", "width", "height"):
            c["window"][k] = int(g(k))
        for k in ("fullscreen_borderless", "always_on_top", "hide_cursor"):
            c["window"][k] = bool(g(k))

    def apply(self):
        try:
            self.collect()
        except (tk.TclError, ValueError):
            messagebox.showerror("Settings", "One of the number fields isn't a valid number.")
            return False
        save(self.cfg)
        self.set_autostart(self.v["autostart"].get())
        return True

    def save_close(self):
        if self.apply():
            self.root.destroy()

    def start_monitor(self):
        subprocess.Popen(autostart.launch_cmd("monitor"), cwd=HERE)

    def test(self):
        sys.path.insert(0, HERE)
        import monitor
        lhm = monitor.read_lhm(self.v["lhm_url"].get())
        nv = monitor.read_nvidia()
        lines = [f"LibreHardwareMonitor: {lhm or 'not reachable'}", f"nvidia-smi: {nv or 'not available'}"]
        if "cpu_temp" not in lhm:
            lines.append("\nNo CPU temp: press Install / repair LibreHardwareMonitor below.")
        self.status.configure(text="\n".join(lines))

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Settings().run()
