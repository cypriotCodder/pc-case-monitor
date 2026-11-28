# PC Case Monitor

A small, lightweight Windows app that shows **CPU and GPU temperature and load** on the little screen inside your PC case.

![Cockpit style](cockpit-ice.png)
![Panel style](panel.png)

## Features

- CPU temperature, CPU load, GPU temperature, GPU load
- 3 layout styles — **rings**, **cockpit**, **panel** — and 8 ready-made color themes
- Full theme editor: colors, fonts, sizes, or make your own theme
- Grid or list layout, °C / °F, warning and critical temperature colors
- Clock bar, history graphs, smooth animations (all optional)
- Pick which display to show it on; borderless full-screen mode for case screens
- Starts with Windows (optional)
- Very low resource use: about 0.2% CPU and ~45 MB RAM
- Settings window, plus live reload when `config.json` changes
- Installer in English and Turkish, no admin rights needed

## Install

1. Download **PCCaseMonitor-Setup.exe** from the [latest release](../../releases/latest).
2. Run it. If Windows SmartScreen warns, click **More info → Run anyway** (the installer is not code-signed).
3. Leave **"Set up LibreHardwareMonitor"** ticked to get CPU temperature (it asks for admin once).

## Usage

| Action | How |
|---|---|
| Settings, themes, exit | Right-click the monitor |
| Show/hide title bar | Double-click the monitor |
| Next theme / switch layout | `T` / `L` |
| Open settings | `S` |
| Quit | `Esc` |

To put it on your case screen: **Settings → Window**, choose the display, then tick **Borderless** and **Hide mouse cursor**.

## Sensors

| Reading | Source |
|---|---|
| CPU load | [psutil](https://github.com/giampaolo/psutil) |
| CPU temperature | [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) web server (`localhost:8085`) |
| GPU temperature / load | LibreHardwareMonitor, or `nvidia-smi` as a fallback |

Windows does not expose CPU temperature to normal apps, so LibreHardwareMonitor is needed for it. The installer sets it up for you (`setup_lhm.ps1`): installs it with winget, enables its web server and adds a logon task so it starts without a UAC prompt.

PC Case Monitor keeps LibreHardwareMonitor running: if it stops answering, the monitor starts it again through that task (no admin prompt). If it was never set up, right-click the monitor → **Set up CPU temperature**, or use **Settings → Sensors → Install / repair**.

## Run from source

Requires Python 3.10+ on Windows.

```powershell
pip install psutil pillow pyinstaller
python monitor.py            # the monitor
python monitor.py --settings # settings window
python monitor.py --probe    # print sensor readings
```

## Build the installer

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Output: `release\PCCaseMonitor-Setup.exe`.

## Project files

| File | Purpose |
|---|---|
| `monitor.py` | The monitor window and sensor reading |
| `settings.py` | Settings window |
| `autostart.py` | Start-with-Windows and launch helpers |
| `installer.py` / `uninstall.py` | Setup and uninstall |
| `config.json` | All settings and themes |
| `setup_lhm.ps1` | LibreHardwareMonitor setup |
| `make_icon.py` | Draws `icon.ico` |
| `build.ps1` | Builds the app and the installer |

## Developer

**Nedim Hüray** — [@cypriotCodder](https://github.com/cypriotCodder)

## License

[MIT](LICENSE)
