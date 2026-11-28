"""PC Case Monitor - shows CPU/GPU temperature and utilization.

Data sources (each one optional, failures never crash the app):
  * CPU load   : psutil
  * GPU temp/load : nvidia-smi (NVIDIA), else LibreHardwareMonitor
  * CPU temp   : LibreHardwareMonitor web server (Windows doesn't expose it otherwise)
Edit config.json to change theme/layout/position. Changes reload automatically.
Keys: Esc = quit, T = next theme, L = toggle layout (grid/list).
"""
import ctypes, json, os, subprocess, sys, threading, time, urllib.request
import tkinter as tk

import psutil

import autostart
HERE = autostart.HERE      # folder with config.json / icon.ico (exe folder when packaged)
CFG_PATH = os.path.join(HERE, "config.json")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

LABELS = {"cpu_temp": "CPU TEMP", "cpu_load": "CPU LOAD",
          "gpu_temp": "GPU TEMP", "gpu_load": "GPU LOAD"}


def set_app_id():
    """Own taskbar identity, so Windows shows our icon instead of Python's."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PCCaseMonitor.App")
    except Exception:
        pass


def set_icon(root):
    try:
        root.iconbitmap(default=os.path.join(HERE, "icon.ico"))
    except Exception:
        pass


def load_config():
    with open(CFG_PATH, encoding="utf-8-sig") as f:
        return json.load(f)


# ---------------------------------------------------------------- sensors
def _num(text):
    try:
        return float(str(text).split()[0].replace(",", "."))
    except (ValueError, IndexError):
        return None


def read_lhm(url):
    """Return dict with cpu_temp/gpu_temp/gpu_load from LibreHardwareMonitor."""
    out = {}
    try:
        with urllib.request.urlopen(url, timeout=0.8) as r:
            root = json.load(r)
    except Exception:
        return out

    cpu_temps, gpu_temps, gpu_loads = [], [], []

    def walk(node, hw):
        sid = node.get("SensorId", "") or ""
        img = node.get("ImageURL", "") or ""
        if "cpu.png" in img:
            hw = "cpu"
        elif "nvidia" in img or "ati" in img or "amd.png" in img or "intel.png" in img:
            hw = "gpu"
        if sid.startswith("/"):
            first = sid.split("/")[1]
            hw = "cpu" if "cpu" in first else ("gpu" if "gpu" in first else hw)
        text = node.get("Text", "")
        val = node.get("Value", "")
        if not node.get("Children"):
            v = _num(val)
            if v is not None:
                if "°C" in val:
                    (cpu_temps if hw == "cpu" else gpu_temps if hw == "gpu" else []).append((text, v))
                elif "%" in val and hw == "gpu" and text.lower() in ("gpu core", "d3d 3d"):
                    gpu_loads.append((text, v))
        for c in node.get("Children", []):
            walk(c, hw)

    walk(root, None)

    def pick(items, prefs):
        for p in prefs:
            for t, v in items:
                if p in t.lower():
                    return v
        return max((v for _, v in items), default=None)

    out["cpu_temp"] = pick(cpu_temps, ["tctl", "package", "tdie", "cpu"])
    out["gpu_temp"] = pick(gpu_temps, ["gpu core", "core"])
    out["gpu_load"] = pick(gpu_loads, ["gpu core"])
    return {k: v for k, v in out.items() if v is not None}


def read_nvidia():
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2, creationflags=NO_WINDOW)
        t, u = [float(x) for x in r.stdout.strip().splitlines()[0].split(",")]
        return {"gpu_temp": t, "gpu_load": u}
    except Exception:
        return {}


LHM_TASK = "LibreHardwareMonitor (PC Case Monitor)"   # created by setup_lhm.ps1


def start_lhm_task():
    """Start LibreHardwareMonitor through its logon task (already elevated: no UAC prompt).
    Returns False if the task doesn't exist, i.e. LHM was never set up."""
    try:
        r = subprocess.run(["schtasks", "/run", "/tn", LHM_TASK], capture_output=True,
                           timeout=5, creationflags=NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


def install_lhm():
    """Run setup_lhm.ps1 elevated (Windows asks for admin once)."""
    script = os.path.join(HERE, "setup_lhm.ps1")
    try:
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "powershell.exe",
            f'-NoProfile -ExecutionPolicy Bypass -File "{script}"', HERE, 1)
    except Exception:
        pass


class Sensors(threading.Thread):
    """Polls in the background so the UI never freezes."""
    RETRY_S = 30            # how often to try starting LHM again while it's down

    def __init__(self, cfg_getter):
        super().__init__(daemon=True)
        self.cfg = cfg_getter
        self.data = {}
        self.lhm_state = "ok"           # ok / starting / missing
        self._next_lhm_try = 0
        psutil.cpu_percent(None)

    def keep_lhm_running(self, got_data):
        """If LibreHardwareMonitor stopped answering, start it again (at most every RETRY_S)."""
        if got_data:
            self.lhm_state = "ok"
            return
        now = time.time()
        if now < self._next_lhm_try:
            return
        self._next_lhm_try = now + self.RETRY_S
        self.lhm_state = "starting" if start_lhm_task() else "missing"

    def run(self):
        while True:
            cfg = self.cfg()
            d = {}
            try:
                d["cpu_load"] = psutil.cpu_percent(None)
            except Exception:
                pass
            lhm = read_lhm(cfg.get("lhm_url", ""))
            d.update(lhm)
            if cfg.get("auto_start_lhm", True):
                self.keep_lhm_running(bool(lhm))
            # nvidia-smi starts a whole process, so only use it when LHM has no GPU data
            if "gpu_temp" not in d or "gpu_load" not in d:
                for k, v in read_nvidia().items():
                    d.setdefault(k, v)
            self.data = d
            time.sleep(max(0.3, cfg.get("refresh_ms", 1000) / 1000))


# ---------------------------------------------------------------- UI helpers
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(c1, c2, t):
    """Blend two hex colors (t=0 -> c1, t=1 -> c2)."""
    a, b = _rgb(c1), _rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def round_rect(c, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def fmt(key, v, cfg):
    """Return (number text, unit text)."""
    if v is None:
        return "--", ""
    if key.endswith("temp"):
        unit = cfg.get("temp_unit", "C")
        return f"{(v * 9 / 5 + 32) if unit == 'F' else v:.0f}", f"°{unit}"
    return f"{v:.0f}", "%"


# ---------------------------------------------------------------- UI
class App:
    FPS = 30

    def __init__(self):
        self.cfg = load_config()
        self.mtime = os.path.getmtime(CFG_PATH)
        set_app_id()
        self.root = tk.Tk()
        self.root.title("PC Case Monitor")
        set_icon(self.root)
        self.canvas = tk.Canvas(self.root, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.root.bind("<t>", lambda e: self.cycle_theme())
        self.root.bind("<l>", lambda e: self.toggle_layout())
        open_settings = lambda e=None: subprocess.Popen(
            autostart.launch_cmd("settings"), cwd=HERE, creationflags=NO_WINDOW)
        self.root.bind("<s>", open_settings)
        # Right-click menu: always a way out, even in borderless mode
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="Settings...", command=open_settings)
        self.menu.add_command(label="Toggle title bar", command=self.toggle_border)
        self.menu.add_command(label="Next theme", command=self.cycle_theme)
        self.menu.add_command(label="Switch layout", command=self.toggle_layout)
        self.menu.add_separator()
        self.auto_var = tk.BooleanVar(value=autostart.is_enabled())
        self.menu.add_checkbutton(label="Start with Windows", variable=self.auto_var,
                                  command=lambda: autostart.set_enabled(self.auto_var.get()))
        self.menu.add_command(label="Set up CPU temperature (LibreHardwareMonitor)...", command=install_lhm)
        self.menu.add_separator()
        self.menu.add_command(label="Exit", command=self.root.destroy)
        self.canvas.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self.canvas.bind("<Double-Button-1>", lambda e: self.toggle_border())
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self.apply_window()
        self.root.after(300, self.root.focus_force)   # so Esc / keys work right away
        self.sensors = Sensors(lambda: self.cfg)
        self.sensors.start()
        self.shown = {}      # animated values
        self.history = {k: [] for k in LABELS}
        self.last_sample = 0
        self.tick()

    # ---- window / config
    def apply_window(self):
        w = self.cfg["window"]
        self.root.overrideredirect(bool(w.get("fullscreen_borderless", True)))
        self.root.geometry(f'{w["width"]}x{w["height"]}+{w["monitor_x"]}+{w["monitor_y"]}')
        self.root.attributes("-topmost", bool(w.get("always_on_top")))
        self.canvas.config(cursor="none" if w.get("hide_cursor") else "")

    def toggle_border(self):
        w = self.cfg["window"]
        w["fullscreen_borderless"] = not w.get("fullscreen_borderless", False)
        self.root.overrideredirect(w["fullscreen_borderless"])

    def cycle_theme(self):
        names = list(self.cfg["themes"])
        cur = self.cfg["theme"] if self.cfg["theme"] in names else names[0]
        self.cfg["theme"] = names[(names.index(cur) + 1) % len(names)]

    def toggle_layout(self):
        self.cfg["layout"] = "list" if self.cfg.get("layout") == "grid" else "grid"

    def check_reload(self):
        try:
            m = os.path.getmtime(CFG_PATH)
            if m != self.mtime:
                self.mtime = m
                self.cfg = load_config()
                self.apply_window()
        except Exception:
            pass  # bad JSON while editing: keep old config

    # ---- loop
    def tick(self):
        now = time.time()
        if now - getattr(self, "_last_reload", 0) >= 1:
            self._last_reload = now
            self.check_reload()
        data = self.sensors.data
        if now - self.last_sample >= self.cfg.get("refresh_ms", 1000) / 1000:
            self.last_sample = now
            n = int(self.cfg.get("graph_points", 60))
            for k in LABELS:
                h = self.history[k]
                h.append(data.get(k))
                del h[:-n]
        speed = 0.25 if self.cfg.get("animate", True) else 1.0
        moving = False
        for k in LABELS:
            target = data.get(k)
            cur = self.shown.get(k)
            if target is None or cur is None or abs(target - cur) < 0.15:
                self.shown[k] = target                      # snap when close
            else:
                self.shown[k] = cur + (target - cur) * speed
                moving = True
        # Only redraw when something visible changed: values, clock second, or config.
        state = (tuple(None if v is None else round(v, 1) for v in self.shown.values()),
                 self.clock_key(now), self.cfg.get("theme"), self.cfg.get("layout"),
                 self.canvas.winfo_width(), self.canvas.winfo_height(), self.mtime,
                 self.sensors.lhm_state)
        if state != getattr(self, "_last_state", None) and self.root.state() != "iconic":
            self._last_state = state
            try:
                self.render()
            except Exception as e:
                print("render error:", e)
        # ~30 fps only while a value is sliding; otherwise wake 4x/second.
        self.root.after(1000 // self.FPS if moving else 250, self.tick)

    # ---- drawing
    def color_for(self, key, v, th):
        base = th["accent"] if key.startswith("cpu") else th["accent2"]
        if v is not None and key.endswith("temp"):
            if v >= self.cfg["crit_temp"]:
                return th["crit"]
            if v >= self.cfg["warn_temp"]:
                return th["warn"]
        return base

    def sparkline(self, key, x1, y1, x2, y2, color, th):
        pts = [v for v in self.history[key] if v is not None]
        if len(pts) < 2:
            return
        n = int(self.cfg.get("graph_points", 60))
        step = (x2 - x1) / max(n - 1, 1)
        off = n - len(pts)
        lo, hi = (0, 100)
        coords = []
        for i, v in enumerate(pts):
            coords += [x1 + (i + off) * step, y2 - (min(max(v, lo), hi) - lo) / (hi - lo) * (y2 - y1)]
        fill = mix(th["card"], color, 0.18)
        self.canvas.create_polygon([coords[0], y2] + coords + [coords[-2], y2], fill=fill, outline="")
        self.canvas.create_line(coords, fill=mix(th["card"], color, 0.7), width=2, smooth=True)

    def card(self, x, y, w, h, th):
        rad = min(w, h) * 0.08
        round_rect(self.canvas, x, y, x + w, y + h, rad, fill=th["card"],
                   outline=mix(th["card"], th["label"], 0.15))

    def draw_ring(self, key, x, y, w, h, th):
        c, cfg = self.canvas, self.cfg
        v = self.shown.get(key)
        color = self.color_for(key, v, th)
        self.card(x, y, w, h, th)
        graph = cfg.get("show_graph", True)
        if graph:
            self.sparkline(key, x + 2, y + h * 0.62, x + w - 2, y + h - min(w, h) * 0.08, color, th)
        size = min(w, h * 0.92) * 0.78
        cx, cy = x + w / 2, y + h * 0.5
        r = size / 2
        lw = max(6, size * 0.075)
        box = (cx - r, cy - r, cx + r, cy + r)
        frac = 0 if v is None else min(max(v, 0) / 100, 1)
        c.create_arc(*box, start=225, extent=-270, style="arc", width=lw, outline=th["track"])
        if frac > 0:
            # soft glow + main arc
            c.create_arc(*box, start=225, extent=-270 * frac, style="arc",
                         width=lw * 1.9, outline=mix(th["card"], color, 0.22))
            c.create_arc(*box, start=225, extent=-270 * frac, style="arc", width=lw, outline=color)
            # end dot
            import math
            a = math.radians(225 - 270 * frac)
            ex, ey = cx + r * math.cos(a), cy - r * math.sin(a)
            d = lw * 0.75
            c.create_oval(ex - d, ey - d, ex + d, ey + d, fill=mix(color, "#ffffff", 0.5), outline="")
        num, unit = fmt(key, v, cfg)
        scale = size / 200
        vs = max(int(th["value_size"] * scale * 0.8), 10)
        c.create_text(cx, cy - size * 0.06, text=num, fill=th["value"],
                      font=(th["font"], vs, "bold"))
        c.create_text(cx, cy + size * 0.22, text=unit, fill=color,
                      font=(th["font"], max(int(vs * 0.35), 8), "bold"))
        c.create_text(cx, cy + r * 0.92, text=LABELS[key], fill=th["label"],
                      font=(th["font"], max(int(th["label_size"] * scale), 8), "bold"))

    def draw_row(self, key, x, y, w, h, th):
        c, cfg = self.canvas, self.cfg
        v = self.shown.get(key)
        color = self.color_for(key, v, th)
        self.card(x, y, w, h, th)
        pad = h * 0.18
        if cfg.get("show_graph", True):
            self.sparkline(key, x + w * 0.35, y + pad, x + w * 0.7, y + h - pad, color, th)
        # accent stripe
        round_rect(c, x + pad * 0.5, y + pad, x + pad * 0.5 + max(4, h * 0.05), y + h - pad,
                   4, fill=color, outline="")
        fs = max(int(h * 0.42), 10)
        c.create_text(x + pad * 1.4, y + h * 0.4, anchor="w", text=LABELS[key],
                      fill=th["label"], font=(th["font"], max(int(fs * 0.42), 8), "bold"))
        num, unit = fmt(key, v, cfg)
        c.create_text(x + w - pad, y + h * 0.46, anchor="e", text=unit, fill=color,
                      font=(th["font"], max(int(fs * 0.45), 8), "bold"))
        c.create_text(x + w - pad - fs * 0.9, y + h * 0.46, anchor="e", text=num,
                      fill=th["value"], font=(th["font"], fs, "bold"))
        by, bh = y + h * 0.72, max(h * 0.07, 4)
        bx1, bx2 = x + pad * 1.4, x + w * 0.3
        round_rect(c, bx1, by, bx2, by + bh, bh / 2, fill=th["track"], outline="")
        frac = 0 if v is None else min(max(v, 0) / 100, 1)
        if frac > 0:
            round_rect(c, bx1, by, bx1 + max((bx2 - bx1) * frac, bh), by + bh, bh / 2,
                       fill=color, outline="")

    # ================================================================ styles
    def clock_key(self, now):
        """Changes only as often as the visible clock does (seconds only in cockpit style)."""
        if not self.cfg.get("show_clock", True):
            return None
        th = self.cfg["themes"].get(self.cfg.get("theme"), {})
        return int(now) if th.get("style") == "cockpit" else int(now // 60)

    def measure(self, family, size, text):
        """Text width in pixels; font objects are cached instead of re-created every frame."""
        from tkinter import font as tkfont
        cache = self.__dict__.setdefault("_fonts", {})
        key = (family, size)
        if key not in cache:
            cache[key] = tkfont.Font(root=self.root, family=family, size=size, weight="bold")
        return cache[key].measure(text)

    def val(self, key, keys):
        return self.shown.get(key) if key in keys else None

    def temp_color(self, v, base, th):
        if v is None:
            return base
        if v >= self.cfg["crit_temp"]:
            return th["crit"]
        if v >= self.cfg["warn_temp"]:
            return th["warn"]
        return base

    # ---- "cockpit": two glowing dials with angled side panels
    def render_cockpit(self, th, W, H, keys):
        c, cfg = self.canvas, self.cfg
        bg = th["bg"]
        clock_h = H * 0.13 if cfg.get("show_clock", True) else 0
        cy = (H - clock_h) / 2
        R = min((H - clock_h) * 0.46, W * 0.205)
        groups = [(p, th["accent"] if p == "cpu" else th["accent2"]) for p in ("cpu", "gpu")
                  if p + "_temp" in keys or p + "_load" in keys]
        if not groups:
            return
        if len(groups) == 1:
            centers = [W / 2]
        else:
            centers = [W / 2 - R * 0.97, W / 2 + R * 0.97]
        span = R * (1.97 if len(groups) == 2 else 1.0)
        free = W / 2 - span - W * 0.02           # visible width for a side panel
        for (p, acc), cx in zip(groups, centers):
            side = -1 if cx < W / 2 or len(groups) == 1 and p == "cpu" else 1
            if p + "_load" in keys and free > 70:
                self.cockpit_panel(p, side, cx, cy, R, free, acc, th)
        for (p, acc), cx in zip(groups, centers):
            self.cockpit_dial(p, cx, cy, R, acc, th, keys)
        if clock_h:
            fs = max(int(clock_h * 0.42), 9)
            c.create_text(W / 2, H - clock_h * 0.7, text=time.strftime("%H:%M:%S"),
                          fill=th["value"], font=(th["font"], fs, "bold"))
            c.create_text(W / 2, H - clock_h * 0.22, text=time.strftime("%d.%m.%Y"),
                          fill=th["label"], font=(th["font"], max(int(fs * 0.5), 8)))

    def cockpit_dial(self, p, cx, cy, R, acc, th, keys):
        c, bg = self.canvas, th["bg"]
        t, l = self.val(p + "_temp", keys), self.val(p + "_load", keys)
        hi = mix(acc, "#ffffff", 0.35)
        # glow halo
        for i, a in enumerate((0.07, 0.12, 0.2)):
            rr = R * (1.09 - i * 0.03)
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline=mix(bg, acc, a), width=R * 0.04)
        # outer body
        c.create_oval(cx - R, cy - R, cx + R, cy + R, fill=mix(bg, acc, 0.14), outline=acc, width=max(2, R * 0.025))
        # load ring
        r1, w1 = R * 0.86, R * 0.1
        c.create_oval(cx - r1, cy - r1, cx + r1, cy + r1, outline=mix(bg, th["track"], 0.9), width=w1)
        if l is not None and l > 0.3:
            c.create_arc(cx - r1, cy - r1, cx + r1, cy + r1, start=90, extent=-min(l, 99.9) * 3.6,
                         style="arc", outline=acc, width=w1)
        # inner disc
        r2 = R * 0.72
        c.create_oval(cx - r2, cy - r2, cx + r2, cy + r2, fill=th["card"], outline=hi, width=max(2, R * 0.03))
        r3 = R * 0.62
        c.create_oval(cx - r3, cy - r3, cx + r3, cy + r3, outline=mix(th["card"], acc, 0.35), width=max(1, R * 0.012))
        # temperature arc on the inner disc
        tc = self.temp_color(t, hi, th)
        if t is not None:
            c.create_arc(cx - r3, cy - r3, cx + r3, cy + r3, start=225, extent=-270 * min(max(t, 0), 100) / 100,
                         style="arc", outline=tc, width=max(3, R * 0.04))
        f = th["font"]
        c.create_text(cx, cy - R * 0.33, text=f"{p.upper()} TEMP" if t is not None else p.upper(),
                      fill=th["label"], font=(f, max(int(R * 0.09), 8), "bold"))
        if p + "_temp" in keys:
            num, unit = fmt(p + "_temp", t, self.cfg)
            c.create_text(cx, cy + R * 0.02, text=num + (unit[0] if unit else ""), fill=th["value"],
                          font=(f, max(int(R * 0.3), 12), "bold"))
        elif l is not None:
            c.create_text(cx, cy + R * 0.02, text=f"{l:.0f}%", fill=th["value"], font=(f, max(int(R * 0.3), 12), "bold"))
        if l is not None and p + "_temp" in keys:
            c.create_text(cx, cy + R * 0.36, text=f"LOAD {l:.0f}%", fill=acc,
                          font=(f, max(int(R * 0.085), 8), "bold"))

    def cockpit_panel(self, p, side, cx, cy, R, free, acc, th):
        c, bg = self.canvas, th["bg"]
        l = self.shown.get(p + "_load")
        ph = R * 0.95
        top, bot = cy - ph / 2, cy + ph / 2
        sl = ph * 0.22
        if side < 0:
            x_out, x_in = cx - R - free, cx - R * 0.3
            pts = [x_out + sl, top, x_in, top, x_in, bot, x_out + sl, bot, x_out, cy]
            stripe = [x_out + sl * 0.2, cy - ph * 0.35, x_out + sl * 0.55, cy - ph * 0.35,
                      x_out + sl * 0.55, cy + ph * 0.35, x_out + sl * 0.2, cy + ph * 0.35]
            tx, anchor = x_out + sl * 1.1, "w"
            bx1, bx2 = x_out + sl * 1.1, x_out + free - R * 0.05
        else:
            x_out, x_in = cx + R + free, cx + R * 0.3
            pts = [x_out - sl, top, x_in, top, x_in, bot, x_out - sl, bot, x_out, cy]
            stripe = [x_out - sl * 0.2, cy - ph * 0.35, x_out - sl * 0.55, cy - ph * 0.35,
                      x_out - sl * 0.55, cy + ph * 0.35, x_out - sl * 0.2, cy + ph * 0.35]
            tx, anchor = x_out - sl * 1.1, "e"
            bx1, bx2 = x_out - free + R * 0.05, x_out - sl * 1.1
        c.create_polygon(pts, fill=mix(bg, acc, 0.13), outline=mix(bg, acc, 0.7), width=2)
        c.create_polygon(stripe, fill=acc, outline="")
        f = th["font"]
        c.create_text(tx, top + ph * 0.2, anchor=anchor, text=f"{p.upper()} LOAD", fill=th["label"],
                      font=(f, max(int(ph * 0.1), 8), "bold"))
        c.create_text(tx, cy + ph * 0.02, anchor=anchor, text="--" if l is None else f"{l:.0f}%",
                      fill=th["value"], font=(f, max(int(ph * 0.2), 10), "bold"))
        # segmented bar
        n = 10
        lit = 0 if l is None else max(1 if l >= 1 else 0, round(min(max(l, 0), 100) / 10))
        if side < 0:
            bx2 = min(bx2, cx - R * 1.02)
        else:
            bx1 = max(bx1, cx + R * 1.02)
        seg = (bx2 - bx1) / n
        y1, y2 = bot - ph * 0.24, bot - ph * 0.13
        order = range(n) if side < 0 else range(n - 1, -1, -1)
        for k, i in enumerate(order):
            x = bx1 + i * seg
            c.create_rectangle(x + 1, y1, x + seg - 2, y2, outline="",
                               fill=acc if k < lit else mix(bg, acc, 0.22))

    # ---- "panel": flat information tiles
    def draw_icon(self, kind, x, y, s, col, bg):
        c = self.canvas
        if kind == "cpu":
            m = s * 0.22
            c.create_rectangle(x + m, y + m, x + s - m, y + s - m, outline=col, width=2)
            c.create_rectangle(x + s * 0.38, y + s * 0.38, x + s * 0.62, y + s * 0.62, fill=col, outline="")
            for i in range(3):
                o = s * (0.33 + i * 0.17)
                for a, b, cc, d in ((x + o, y, x + o, y + m), (x + o, y + s - m, x + o, y + s),
                                    (x, y + o, x + m, y + o), (x + s - m, y + o, x + s, y + o)):
                    c.create_line(a, b, cc, d, fill=col, width=2)
        elif kind == "gpu":
            c.create_rectangle(x, y + s * 0.2, x + s, y + s * 0.75, outline=col, width=2)
            for fx in (0.3, 0.7):
                r = s * 0.17
                c.create_oval(x + s * fx - r, y + s * 0.475 - r, x + s * fx + r, y + s * 0.475 + r,
                              outline=col, width=2)
            c.create_line(x + s * 0.1, y + s * 0.75, x + s * 0.1, y + s * 0.9, fill=col, width=2)
        else:  # clock
            c.create_rectangle(x + s * 0.1, y + s * 0.2, x + s * 0.9, y + s * 0.9, outline=col, width=2)
            c.create_line(x + s * 0.1, y + s * 0.38, x + s * 0.9, y + s * 0.38, fill=col, width=2)
            for fx in (0.3, 0.7):
                c.create_line(x + s * fx, y + s * 0.1, x + s * fx, y + s * 0.28, fill=col, width=2)

    def render_panel(self, th, W, H, keys):
        c, cfg = self.canvas, self.cfg
        gap = min(W, H) * 0.025
        top = gap
        f = th["font"]
        border = mix(th["card"], th["label"], 0.25)
        if cfg.get("show_clock", True):
            hh = H * 0.15
            round_rect(c, gap, top, W - gap, top + hh, 8, fill=th["card"], outline=border)
            s = hh * 0.62
            self.draw_icon("clock", gap * 2, top + (hh - s) / 2, s, th["value"], th["card"])
            tx = gap * 3 + s
            c.create_text(tx, top + hh * 0.32, anchor="w", text=time.strftime("%d/%m/%Y"),
                          fill=th["label"], font=(f, max(int(hh * 0.22), 8), "bold"))
            c.create_text(tx, top + hh * 0.68, anchor="w", text=time.strftime("%H:%M"),
                          fill=th["value"], font=(f, max(int(hh * 0.3), 9), "bold"))
            top += hh + gap
        groups = [p for p in ("cpu", "gpu") if p + "_temp" in keys or p + "_load" in keys]
        if not groups:
            return
        AH = H - top - gap
        n = len(groups)
        if W >= H * 1.1:
            tw, tht = (W - gap * (n + 1)) / n, AH
            pos = [(gap + i * (tw + gap), top) for i in range(n)]
        else:
            tw, tht = W - 2 * gap, (AH - gap * (n - 1)) / n
            pos = [(gap, top + i * (tht + gap)) for i in range(n)]
        for p, (x, y) in zip(groups, pos):
            self.panel_tile(p, x, y, tw, tht, th, keys, border)

    def panel_tile(self, p, x, y, w, h, th, keys, border):
        c, f = self.canvas, th["font"]
        acc = th["accent"] if p == "cpu" else th["accent2"]
        round_rect(c, x, y, x + w, y + h, 8, fill=th["card"], outline=border)
        pad = min(w, h) * 0.06
        ih = min(h * 0.14, 44)
        self.draw_icon(p, x + pad, y + pad, ih, th["value"], th["card"])
        c.create_text(x + pad * 1.6 + ih, y + pad + ih / 2, anchor="w", text=p.upper(),
                      fill=th["value"], font=(f, max(int(ih * 0.42), 9), "bold"))
        t, l = self.val(p + "_temp", keys), self.val(p + "_load", keys)
        body_top = y + pad * 1.6 + ih
        bar_h = h * 0.12 if l is not None or p + "_load" in keys else 0
        body_h = y + h - pad - bar_h - body_top
        # gauge (temp, or load if temp hidden)
        gkey = p + "_temp" if p + "_temp" in keys else p + "_load"
        gv = self.shown.get(gkey)
        size = min(w * 0.55, body_h) * 0.95
        gx, gy = x + pad * 1.5 + size / 2, body_top + body_h / 2
        r, lw = size / 2, max(6, size * 0.09)
        c.create_arc(gx - r, gy - r, gx + r, gy + r, start=225, extent=-270, style="arc",
                     outline=th["track"], width=lw)
        col = self.temp_color(gv, acc, th) if gkey.endswith("temp") else acc
        if gv is not None and gv > 0.3:
            c.create_arc(gx - r, gy - r, gx + r, gy + r, start=225, extent=-270 * min(gv, 100) / 100,
                         style="arc", outline=col, width=lw)
        num, unit = fmt(gkey, gv, self.cfg)
        fs = max(int(size * 0.22), 10)
        us = max(int(fs * 0.4), 8)
        nw = self.measure(f, fs, num)
        uw = self.measure(f, us, unit) if unit else 0
        left = gx - (nw + uw) / 2                     # center number+unit as one block
        c.create_text(left, gy, anchor="w", text=num, fill=th["value"], font=(f, fs, "bold"))
        if unit:
            c.create_text(left + nw, gy - fs * 0.3, anchor="w", text=unit, fill=th["value"],
                          font=(f, us, "bold"))
        # right side: load history as a block grid
        if p + "_load" in keys:
            rx1, rx2 = gx + r + pad, x + w - pad
            if rx2 - rx1 > 40:
                c.create_text(rx2, body_top + body_h * 0.1, anchor="e", text="Utilization",
                              fill=th["label"], font=(f, max(int(fs * 0.3), 8)))
                hist = [v for v in self.history[p + "_load"] if v is not None][-12:]
                cols, rows = 12, 5
                cell = min((rx2 - rx1) / cols, body_h * 0.6 / rows)
                gx1 = rx2 - cell * cols
                gy2 = body_top + body_h * 0.9
                for i in range(cols):
                    v = hist[i - (cols - len(hist))] if i >= cols - len(hist) else 0
                    lit = round(min(max(v, 0), 100) / 100 * rows)
                    for j in range(rows):
                        yy = gy2 - (j + 1) * cell
                        c.create_rectangle(gx1 + i * cell + 1, yy + 1, gx1 + (i + 1) * cell - 1, yy + cell - 1,
                                           outline="", fill=acc if j < lit else th["track"])
            # bottom load bar
            by = y + h - pad - bar_h * 0.45
            bh = max(bar_h * 0.22, 4)
            bx2 = x + w - pad - bar_h * 1.6
            c.create_rectangle(x + pad, by, bx2, by + bh, fill=th["track"], outline="")
            if l:
                c.create_rectangle(x + pad, by, x + pad + (bx2 - x - pad) * min(l, 100) / 100, by + bh,
                                   fill=acc, outline="")
            c.create_text(x + w - pad, by + bh / 2, anchor="e", text="--" if l is None else f"{l:.0f}%",
                          fill=th["value"], font=(f, max(int(bar_h * 0.38), 8), "bold"))

    def render(self):
        self.render_style()
        cfg = self.cfg
        th = cfg["themes"].get(cfg["theme"]) or next(iter(cfg["themes"].values()))
        W, H = self.canvas.winfo_width(), self.canvas.winfo_height()
        if W >= 50 and H >= 50:
            self.draw_lhm_hint(th, W, H, [k for k in cfg.get("show", LABELS) if k in LABELS])

    def render_style(self):
        cfg = self.cfg
        th = cfg["themes"].get(cfg["theme"]) or next(iter(cfg["themes"].values()))
        c = self.canvas
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if W < 50 or H < 50:
            return
        c.configure(bg=th["bg"])
        keys = [k for k in cfg.get("show", LABELS) if k in LABELS]
        style = th.get("style", "rings")
        if style == "cockpit":
            return self.render_cockpit(th, W, H, keys)
        if style == "panel":
            return self.render_panel(th, W, H, keys)
        gap = max(W, H) * 0.018
        top = gap
        if cfg.get("show_clock", True):
            hh = H * 0.1
            fs = max(int(hh * 0.45), 9)
            c.create_text(gap * 1.5, gap + hh / 2, anchor="w", text=time.strftime("%H:%M"),
                          fill=th["value"], font=(th["font"], fs, "bold"))
            c.create_text(W - gap * 1.5, gap + hh / 2, anchor="e",
                          text=time.strftime("%a %d %b").upper(),
                          fill=th["label"], font=(th["font"], max(int(fs * 0.6), 8), "bold"))
            top = gap + hh
        if not keys:
            return
        AH = H - top
        if cfg.get("layout") == "list":
            rh = (AH - gap * (len(keys) + 1)) / len(keys)
            for i, k in enumerate(keys):
                self.draw_row(k, gap, top + gap + i * (rh + gap), W - 2 * gap, rh, th)
        else:
            n = len(keys)
            if W >= H * 2.4 and n <= 4:
                cols = n                       # wide strip screen: one row
            else:
                cols = 1 if n == 1 else 2
            rows = (n + cols - 1) // cols
            cw = (W - gap * (cols + 1)) / cols
            ch = (AH - gap * (rows + 1)) / rows
            for i, k in enumerate(keys):
                r, col = divmod(i, cols)
                self.draw_ring(k, gap + col * (cw + gap), top + gap + r * (ch + gap), cw, ch, th)
    def draw_lhm_hint(self, th, W, H, keys):
        """Small status line when CPU temp is missing, for every style."""
        if "cpu_temp" not in keys or self.sensors.data.get("cpu_temp") is not None or not self.sensors.data:
            return
        state = self.sensors.lhm_state
        if state == "missing":
            text = "CPU temp: LibreHardwareMonitor not set up. Right-click > Set up CPU temperature"
        elif state == "starting":
            text = "CPU temp: starting LibreHardwareMonitor..."
        else:
            text = "CPU temp: LibreHardwareMonitor isn't answering (Options > Remote Web Server)"
        self.canvas.create_text(W / 2, H - 4, anchor="s", fill=th["label"], font=(th["font"], 9), text=text)

    def run(self):
        self.root.mainloop()


def single_instance(name):
    """False if another copy is already running (so autostart + double-click can't open two)."""
    try:
        k = ctypes.windll.kernel32
        single_instance.handle = k.CreateMutexW(None, False, name)
        return k.GetLastError() != 183          # ERROR_ALREADY_EXISTS
    except Exception:
        return True


if __name__ == "__main__":
    if "--settings" in sys.argv:
        import settings
        settings.Settings().run()
    elif "--uninstall" in sys.argv:
        import uninstall
        uninstall.run()
    elif "--probe" in sys.argv:
        cfg = load_config()
        print("psutil cpu:", psutil.cpu_percent(1))
        print("nvidia-smi:", read_nvidia())
        print("LHM:", read_lhm(cfg["lhm_url"]))
    elif single_instance("PCCaseMonitor.Monitor"):
        App().run()
