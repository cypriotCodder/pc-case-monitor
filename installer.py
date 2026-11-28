"""PC Case Monitor setup. Built into PCCaseMonitor-Setup.exe by build.ps1.

Installs for the current user only (no admin needed):
  %LOCALAPPDATA%\\Programs\\PCCaseMonitor
"""
import ctypes, os, shutil, subprocess, sys, threading, winreg
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP = "PC Case Monitor"
VERSION = "1.0.1"
DEVELOPER = "Nedim Hüray"

TEXT = {
    "en": {
        "title": f"{APP} Setup",
        "subtitle": "CPU / GPU temperature and load for your case screen.",
        "developer": f"Developer: {DEVELOPER}",
        "language": "Language:",
        "install_to": "Install to:",
        "browse": "Browse...",
        "desktop": "Create Desktop shortcuts",
        "menu": "Add to Start menu",
        "autostart": "Start automatically when Windows starts",
        "lhm": "Set up LibreHardwareMonitor for CPU temperature (asks for admin)",
        "launch": f"Open {APP} when setup finishes",
        "install": "Install", "cancel": "Cancel",
        "s_close": "Closing running copy...", "s_copy": "Copying files...",
        "s_short": "Creating shortcuts...", "s_reg": "Registering uninstaller...",
        "s_lhm": "Starting LibreHardwareMonitor setup (approve the admin prompt)...", "s_done": "Done.",
        "done": f"{APP} is installed.\n\nRight-click the monitor for Settings, themes and Exit.",
        "fail": "Setup failed:\n{e}",
    },
    "tr": {
        "title": f"{APP} Kurulumu",
        "subtitle": "Kasa ekranınız için CPU / GPU sıcaklığı ve kullanımı.",
        "developer": f"Geliştirici: {DEVELOPER}",
        "language": "Dil:",
        "install_to": "Kurulum klasörü:",
        "browse": "Gözat...",
        "desktop": "Masaüstü kısayolları oluştur",
        "menu": "Başlat menüsüne ekle",
        "autostart": "Windows açılınca otomatik başlat",
        "lhm": "CPU sıcaklığı için LibreHardwareMonitor'ü kur (yönetici izni ister)",
        "launch": f"Kurulum bitince {APP}'ü aç",
        "install": "Kur", "cancel": "İptal",
        "s_close": "Çalışan kopya kapatılıyor...", "s_copy": "Dosyalar kopyalanıyor...",
        "s_short": "Kısayollar oluşturuluyor...", "s_reg": "Kaldırma bilgisi kaydediliyor...",
        "s_lhm": "LibreHardwareMonitor kurulumu başlatılıyor (yönetici iznini onaylayın)...", "s_done": "Tamamlandı.",
        "done": f"{APP} kuruldu.\n\nAyarlar, temalar ve Çıkış için monitöre sağ tıklayın.",
        "fail": "Kurulum başarısız oldu:\n{e}",
    },
}
LANGS = [("en", "English"), ("tr", "Türkçe")]


def system_lang():
    try:
        return "tr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F else "en"
    except Exception:
        return "en"
EXE = "PCCaseMonitor.exe"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PCCaseMonitor"
NO_WINDOW = 0x08000000
PAYLOAD = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "app")
DEFAULT_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "PCCaseMonitor")
KEEP = {"config.json"}          # user settings survive an upgrade


def ps(script):
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                   creationflags=NO_WINDOW, check=False)


def make_shortcut(path, target, args, icon, workdir):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    q = lambda s: s.replace("'", "''")
    ps(f"$l=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(path)}');"
       f"$l.TargetPath='{q(target)}';$l.Arguments='{q(args)}';$l.IconLocation='{q(icon)}';"
       f"$l.WorkingDirectory='{q(workdir)}';$l.Save()")


def stop_running(folder):
    exe = os.path.join(folder, EXE).replace("'", "''")
    ps(f"Get-Process PCCaseMonitor -ErrorAction SilentlyContinue | "
       f"Where-Object {{ $_.Path -eq '{exe}' }} | Stop-Process -Force")


class Setup:
    def __init__(self):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PCCaseMonitor.Setup")
        except Exception:
            pass
        self.root = tk.Tk()
        self.root.resizable(False, False)
        try:
            self.root.iconbitmap(default=os.path.join(PAYLOAD, "icon.ico"))
        except Exception:
            pass
        self.lang = system_lang()
        self.w = {}                                   # widgets whose text is translated
        f = ttk.Frame(self.root, padding=18)
        f.pack(fill="both", expand=True)

        top = ttk.Frame(f)
        top.grid(row=0, column=0, columnspan=3, sticky="we")
        top.columnconfigure(0, weight=1)
        ttk.Label(top, text=f"{APP} {VERSION}", font=("Segoe UI", 14, "bold")).grid(row=0, column=0, sticky="w")
        lang_row = ttk.Frame(top)
        lang_row.grid(row=0, column=1, sticky="e")
        self.w["language"] = ttk.Label(lang_row)
        self.w["language"].pack(side="left", padx=(0, 4))
        self.lang_box = ttk.Combobox(lang_row, state="readonly", width=9, values=[n for _, n in LANGS])
        self.lang_box.current([c for c, _ in LANGS].index(self.lang))
        self.lang_box.pack(side="left")
        self.lang_box.bind("<<ComboboxSelected>>", lambda e: self.set_lang(LANGS[self.lang_box.current()][0]))

        self.w["subtitle"] = ttk.Label(f, foreground="#555")
        self.w["subtitle"].grid(row=1, column=0, columnspan=3, sticky="w")
        self.w["developer"] = ttk.Label(f, foreground="#555")
        self.w["developer"].grid(row=2, column=0, columnspan=3, sticky="w", pady=(0, 12))

        self.w["install_to"] = ttk.Label(f)
        self.w["install_to"].grid(row=3, column=0, sticky="w")
        self.dir = tk.StringVar(value=DEFAULT_DIR)
        ttk.Entry(f, textvariable=self.dir, width=52).grid(row=4, column=0, columnspan=2, sticky="we")
        self.w["browse"] = ttk.Button(f, command=self.browse)
        self.w["browse"].grid(row=4, column=2, padx=(6, 0))

        self.opts = {}
        for i, (k, on) in enumerate([("desktop", True), ("menu", True), ("autostart", True),
                                     ("lhm", not self.lhm_set_up()), ("launch", True)]):
            self.opts[k] = tk.BooleanVar(value=on)
            self.w[k] = ttk.Checkbutton(f, variable=self.opts[k])
            self.w[k].grid(row=5 + i, column=0, columnspan=3, sticky="w", pady=(8 if i == 0 else 1, 0))
        self.bar = ttk.Progressbar(f, mode="indeterminate")
        self.bar.grid(row=11, column=0, columnspan=3, sticky="we", pady=(14, 4))
        self.bar.grid_remove()                         # shown only while installing
        self.status = ttk.Label(f, text="")
        self.status.grid(row=12, column=0, columnspan=3, sticky="w")
        btns = ttk.Frame(f)
        btns.grid(row=13, column=0, columnspan=3, sticky="e", pady=(10, 0))
        self.w["install"] = self.go = ttk.Button(btns, command=self.start)
        self.go.pack(side="right")
        self.w["cancel"] = ttk.Button(btns, command=self.root.destroy)
        self.w["cancel"].pack(side="right", padx=6)
        self.set_lang(self.lang)

    def t(self, key, **kw):
        return TEXT[self.lang][key].format(**kw) if kw else TEXT[self.lang][key]

    def set_lang(self, lang):
        self.lang = lang
        self.root.title(self.t("title"))
        for key, widget in self.w.items():
            widget.configure(text=self.t(key))

    @staticmethod
    def lhm_set_up():
        """True when LibreHardwareMonitor's logon task already exists (setup was done before)."""
        try:
            r = subprocess.run(["schtasks", "/query", "/tn", "LibreHardwareMonitor (PC Case Monitor)"],
                               capture_output=True, timeout=5, creationflags=NO_WINDOW)
            return r.returncode == 0
        except Exception:
            return False

    def browse(self):
        d = filedialog.askdirectory(initialdir=os.path.dirname(self.dir.get()))
        if d:
            self.dir.set(os.path.join(os.path.normpath(d), "PCCaseMonitor"))

    def start(self):
        self.go.configure(state="disabled")
        self.bar.grid()
        self.bar.start(12)
        threading.Thread(target=self.install, daemon=True).start()

    def say(self, text):
        self.root.after(0, lambda: self.status.configure(text=text))

    def install(self):
        try:
            self._install()
            self.root.after(0, self.done)
        except Exception as e:
            self.root.after(0, lambda: self.fail(e))

    def _install(self):
        dest = os.path.normpath(self.dir.get())
        exe = os.path.join(dest, EXE)
        icon = os.path.join(dest, "icon.ico")
        o = {k: v.get() for k, v in self.opts.items()}

        self.say(self.t("s_close"))
        stop_running(dest)
        self.say(self.t("s_copy"))
        os.makedirs(dest, exist_ok=True)
        old_internal = os.path.join(dest, "_internal")
        if os.path.isdir(old_internal):
            shutil.rmtree(old_internal, ignore_errors=True)
        for name in os.listdir(PAYLOAD):
            src, dst = os.path.join(PAYLOAD, name), os.path.join(dest, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True)
            elif not (name in KEEP and os.path.exists(dst)):
                shutil.copy2(src, dst)

        self.say(self.t("s_short"))
        desktop = os.path.join(os.environ["USERPROFILE"], "Desktop")
        menu = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs", APP)
        if o["desktop"]:
            make_shortcut(os.path.join(desktop, f"{APP}.lnk"), exe, "", icon, dest)
            make_shortcut(os.path.join(desktop, f"{APP} Settings.lnk"), exe, "--settings", icon, dest)
        if o["menu"]:
            make_shortcut(os.path.join(menu, f"{APP}.lnk"), exe, "", icon, dest)
            make_shortcut(os.path.join(menu, f"{APP} Settings.lnk"), exe, "--settings", icon, dest)
            make_shortcut(os.path.join(menu, f"Uninstall {APP}.lnk"), exe, "--uninstall", icon, dest)

        startup = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup",
                               f"{APP}.bat")
        if o["autostart"]:
            with open(startup, "w", newline="") as f:
                f.write(f'@echo off\r\ntimeout /t 10 /nobreak >nul\r\ncd /d "{dest}"\r\nstart "" "{exe}"\r\n')
        elif os.path.exists(startup):
            os.remove(startup)

        self.say(self.t("s_reg"))
        size_kb = sum(os.path.getsize(os.path.join(r, n)) for r, _, fs in os.walk(dest) for n in fs) // 1024
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            for name, val in [("DisplayName", APP), ("DisplayVersion", VERSION), ("Publisher", DEVELOPER),
                              ("DisplayIcon", icon), ("InstallLocation", dest),
                              ("UninstallString", f'"{exe}" --uninstall')]:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
            for name, val in [("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", size_kb)]:
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, val)

        if o["lhm"]:
            self.say(self.t("s_lhm"))
            script = os.path.join(dest, "setup_lhm.ps1").replace("'", "''")
            ps(f"Start-Process powershell -Verb RunAs -ArgumentList "
               f"'-NoProfile -ExecutionPolicy Bypass -File \"{script}\"'")
        if o["launch"]:
            subprocess.Popen([exe], cwd=dest)
        self.say(self.t("s_done"))

    def done(self):
        self.bar.stop()
        messagebox.showinfo(self.t("title"), self.t("done"))
        self.root.destroy()

    def fail(self, e):
        self.bar.stop()
        self.go.configure(state="normal")
        self.status.configure(text="")
        messagebox.showerror(self.t("title"), self.t("fail", e=e))

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Setup().run()
