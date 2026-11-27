"""Paths, launching, and "start with Windows" (per-user Startup folder, no admin needed)."""
import os, sys

FROZEN = getattr(sys, "frozen", False)          # True when running as PCCaseMonitor.exe
HERE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
LINK = os.path.join(os.environ.get("APPDATA", ""),
                    r"Microsoft\Windows\Start Menu\Programs\Startup", "PC Case Monitor.bat")


def _pythonw():
    # Full path, so it works even if Python isn't on PATH at login.
    p = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return p if os.path.exists(p) else "pythonw"


def launch_cmd(what="monitor"):
    """Command line that starts the monitor or the settings window."""
    if FROZEN:
        return [sys.executable] + (["--settings"] if what == "settings" else [])
    return [_pythonw(), os.path.join(HERE, "settings.py" if what == "settings" else "monitor.py")]


def is_enabled():
    return os.path.exists(LINK)


def set_enabled(on):
    if on:
        cmd = " ".join(f'"{a}"' for a in launch_cmd("monitor"))
        with open(LINK, "w", newline="") as f:
            # short delay lets LibreHardwareMonitor start first
            f.write(f'@echo off\r\ntimeout /t 10 /nobreak >nul\r\ncd /d "{HERE}"\r\nstart "" {cmd}\r\n')
    elif os.path.exists(LINK):
        os.remove(LINK)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("on", "off"):
        set_enabled(sys.argv[1] == "on")
    print("Autostart:", "ON" if is_enabled() else "OFF")
