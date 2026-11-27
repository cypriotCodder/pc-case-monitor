"""Uninstaller, run as: PCCaseMonitor.exe --uninstall (Windows "Installed apps" calls this)."""
import os, subprocess, sys, winreg
import tkinter as tk
from tkinter import messagebox

import autostart

APP = "PC Case Monitor"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PCCaseMonitor"
NO_WINDOW = 0x08000000


def shortcut_paths():
    desktop = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")
    menu = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs", APP)
    return [os.path.join(desktop, f"{APP}.lnk"), os.path.join(desktop, f"{APP} Settings.lnk")], menu


def stop_other_copies():
    try:
        import psutil
        me = os.getpid()
        for p in psutil.process_iter(["pid", "exe"]):
            if p.info["pid"] != me and (p.info["exe"] or "").lower() == sys.executable.lower():
                p.kill()
    except Exception:
        pass


def run():
    root = tk.Tk()
    root.withdraw()
    if not messagebox.askyesno(f"Uninstall {APP}",
                               f"Remove {APP} and its settings from this PC?\n\n"
                               f"LibreHardwareMonitor stays installed (remove it separately if you want)."):
        return
    stop_other_copies()
    autostart.set_enabled(False)
    files, menu = shortcut_paths()
    for f in files:
        if os.path.exists(f):
            os.remove(f)
    if os.path.isdir(menu):
        import shutil
        shutil.rmtree(menu, ignore_errors=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_KEY)
    except OSError:
        pass
    messagebox.showinfo(APP, f"{APP} was removed.")
    # The exe can't delete its own folder while running: let cmd do it after we exit.
    folder = autostart.HERE
    if autostart.FROZEN and os.path.basename(folder).lower() == "pccasemonitor":
        subprocess.Popen(f'cmd /c timeout /t 2 /nobreak >nul & rmdir /s /q "{folder}"',
                         creationflags=NO_WINDOW, cwd=os.environ.get("TEMP", "C:\\"))
