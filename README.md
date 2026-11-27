# Halo

**A liquid-glass notch for Windows — media controls, device popups, and a smart RAM cleaner.**

Halo sits at the top-middle of your screen as a thin glass bar. Hover it and it opens.

![Halo expanded](docs/expanded.png)

<p>
  <img src="docs/compact.png" alt="Live activity while music plays" height="30">
  &nbsp;
  <img src="docs/device.png" alt="Device popup" height="38">
  &nbsp;
  <img src="docs/volume.png" alt="Volume popup" height="38">
</p>

## Why

My RAM always felt full — games, launchers, Docker, Claude Code, a live wallpaper.
The notch app I used took ~250 MB just to show media controls.
So I built my own: a notch that **also tells me what is eating my RAM and closes it in one click** — and asks first.

## Features

### Notch
- **Media player** — cover art, title, play/pause, next/previous, seek bar (Spotify, browsers, any app using Windows media controls)
- **Visualizer** in the cover-art color
- **Popups** — volume, brightness, battery/charging, mic mute, Caps Lock
- **Device popups** for everything: Bluetooth (with battery %), any USB device, USB drives (name + drive letter), wired/USB earphones and mics
- **PC stats** — CPU %, GPU % and temperature (NVIDIA), RAM %
- App shortcuts, pin, settings

### Smart RAM cleaner
![Clean view](docs/clean.png)

- One click lists your **background apps** (Windows system processes are never shown)
  - 🔴 red ✓ = will close · 🟢 green = keep
- **Alert at 80% RAM** — *Close all / Choose / Not now*. Nothing closes without a click.

![RAM alert](docs/alert.png)

- **Smart modes**
  - 🎮 **Game mode** — never suggests the game, its launcher, or Discord
  - 💻 **Dev mode** (Claude Code / VS Code / terminal + Docker) — never suggests your dev tools or Docker
- **Docker aware** — shows Docker/WSL memory on its own line, stops it cleanly (2-click confirm), optional 6 GB WSL cap
- Polite close first (like clicking ✕), force-close only after 3 s

### Look and feel
- **Liquid glass** — live blur of what is behind it, edge "lens" effect, rim light, smart tint for readability
- Animations run at your **display's refresh rate** (120 / 240 Hz)
- Follows your mouse between monitors
- Hides during fullscreen games and videos, and never steals focus
- Shows in screenshots when you press **PrtSc** or **Win + Shift + S**

## Install

Requires **Windows 11** and **Python 3.11+**.

```powershell
git clone https://github.com/1303d/Halo.git
cd Halo
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pythonw run_halo.pyw
```

Halo adds itself to the Windows Startup folder on first run (turn this off in ⚙ Settings).

## How it works

| Part | Built with |
|---|---|
| UI | Python + PySide6 (Qt) |
| Media info and controls | WinRT `GlobalSystemMediaTransportControlsSessionManager` |
| Volume, mic, audio devices | Windows Core Audio (`pycaw`, `comtypes`) |
| Bluetooth and USB devices | WinRT `DeviceInformation` |
| Processes and RAM | `psutil` |
| GPU | NVIDIA NVML (`nvidia-ml-py`) |
| Glass blur | Captures the screen behind the window (`WDA_EXCLUDEFROMCAPTURE`) and blurs it |

| File | Job |
|---|---|
| `halo.py` | Window, views, animation, glass, popups, cleaner UI |
| `run_halo.pyw` | Watchdog — starts Halo and restarts it after a crash |
| `media.py` | Now playing and media controls |
| `devices.py` | Bluetooth, USB devices, USB drives |
| `audio.py` | Volume, mute, mic, audio device list |
| `ram.py` | Background-app scan, game/dev modes, closing apps, Docker |
| `extras.py` | Brightness, battery, CPU/GPU stats, Caps Lock |
| `settings.py` | Settings window and `config.json` |

## License

**PolyForm Noncommercial 1.0.0** — see [LICENSE.md](LICENSE.md).
You can read, learn from, and use Halo for personal and noncommercial purposes.
**Commercial use is not allowed** without written permission.

© 2026 Dhanush M

*Halo is an independent project. It is not affiliated with or endorsed by Apple, Microsoft, or the makers of any other notch app.*
