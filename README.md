<div align="center">

# Halo

### The notch Windows never had — and the RAM cleaner it always needed.

![Halo expanded](docs/expanded.png)

**Python · PySide6 · WinRT · Windows 11** &nbsp;|&nbsp; **License:** PolyForm Noncommercial 1.0.0

</div>

---

> ## ⭐ The verdict — 4.5 / 5
> Halo takes the Dynamic Island idea and makes it genuinely *useful* on a PC.
> It looks like liquid glass, stays out of your way, and does one thing no other notch app does:
> **it tells you what is eating your RAM — and closes it in one click, after asking.**
> It replaced a 250 MB notch app on my machine at half the memory.
>
> **Best for:** gamers, developers running Docker, anyone whose RAM is always "somehow full".

---

## Score card

| Category | Score | Notes |
|---|:---:|---|
| **Design** | ★★★★★ | Live liquid-glass blur, rim light, edge "lens" effect, cover-art colors |
| **Smoothness** | ★★★★★ | Animations run at the display's refresh rate — **254 fps on a 240 Hz panel** |
| **Usefulness** | ★★★★★ | Smart RAM cleaner with game / dev modes is the killer feature |
| **Performance** | ★★★★☆ | **~110 MB RAM, ~3–5 % of one CPU core** — half of the app it replaced, but Qt isn't tiny |
| **Setup** | ★★★★☆ | Download, unzip, double-click `Halo.exe` — no Python needed. Not code-signed yet |

---

## First impressions

Halo lives at the top-middle of your screen as a thin sliver of glass.
Move the mouse up and it opens — instantly, at your monitor's full refresh rate.

While music plays, the resting notch turns into a tiny **live activity**: cover art on the left, a waveform on the right.

<p align="center"><img src="docs/compact.png" alt="Live activity" height="30"></p>

Plug something in and the notch tells you *what* it is — not just "a device".

<p align="center">
  <img src="docs/device.png" alt="Device popup" height="38">
  &nbsp;
  <img src="docs/volume.png" alt="Volume popup" height="38">
</p>

---

## The standout feature: a RAM cleaner that thinks

Most "RAM boosters" kill whatever they find. Halo asks first, and it knows what you are doing.

![RAM alert](docs/alert.png)

When RAM stays above **80 %** for 30 seconds, Halo drops down with a short, honest summary:
*how much* is sitting in the background and *which* apps it is. You choose **Close all**, **Choose…**, or **Not now**.

![Clean view](docs/clean.png)

- 🔴 **red ✓** = will close &nbsp;·&nbsp; 🟢 **green** = keep.
- Every app shows **why** it's listed — *"game launcher · idle · running 3 h"*, *"cloud sync · may be uploading"*.
- Only **known-safe** apps without a window start ticked. Unknown apps, cloud sync, helpers other apps rely on, and your live wallpaper start as *keep*.
- Windows system processes are **never** listed, and apps under 30 MB are hidden.
- Apps close politely first (like clicking ✕); force-close only after 3 seconds.

**It reads the room:**

| Mode | Detected when | Never suggests |
|---|---|---|
| 🎮 **Game** | A fullscreen game, or one launched by Steam / Epic / EA | The game, its launcher, Discord |
| 💻 **Dev** | Claude Code / VS Code / a terminal **and** Docker are running | Your editor, terminals, Docker, WSL |
| **Normal** | Everything else | Your "never close" list |

**Docker-aware.** Docker's memory hides inside the WSL virtual machine, so most tools miss it.
Halo shows it on its own line ("Docker / WSL · 3.2 GB"), stops it cleanly with a 2-click confirm, and can cap WSL at 6 GB.

---

## Everything else it does

**Media** — cover art, title, play / pause, next / previous, stop, a seek bar you can click or drag. Works with Spotify, browsers, and anything that uses Windows media controls. The visualizer takes its color from the album art.

**Popups** — volume, brightness, battery and charging (warns at 20 % and 10 %), mic mute, Caps Lock.

**Devices** — every connect and disconnect, by name:
- Bluetooth, with battery % (and no spam: brief drop-outs from sleepy keyboards are ignored)
- Any USB device — mouse, keyboard, wired controller, phone
- USB drives, with name *and* drive letter in one popup
- Wired and USB earphones, speakers, microphones

**PC stats** — CPU %, GPU % and temperature (NVIDIA), RAM %.

**Manners** — never steals focus, hides during fullscreen games and videos, follows your mouse between monitors, and still shows up in screenshots when you press **PrtSc** or **Win + Shift + S**.

**Reliability** — a small watchdog restarts Halo within 2 seconds if it ever crashes, and native crashes are written to a log with the exact location.

**Weekly summary** — once a week: *"Your week with Halo · opened 28× · freed 3.2 GB · 41 popups"*, straight from the local usage log.

---

## Pros and cons

| 👍 Pros | 👎 Cons |
|---|---|
| Liquid-glass look that actually reads well on bright wallpapers | Not code-signed: Windows SmartScreen asks once on first run |
| Animations at 120 / 240 Hz, not stuck at 60 | ~110 MB RAM: better than the competition, but Qt has a floor |
| RAM cleaner that understands games and Docker | NVIDIA-only GPU stats |
| Asks before closing anything | Windows 11 only |
| Names every device you plug in | Hidden from screen *recordings* while the glass effect is on (screenshots work) |
| Local-only usage log to improve it — nothing leaves your PC | |

---

## Spec sheet

| | |
|---|---|
| **Platform** | Windows 11 |
| **Built with** | Python 3.11, PySide6 (Qt 6) |
| **Media** | WinRT `GlobalSystemMediaTransportControlsSessionManager` |
| **Audio & devices** | Windows Core Audio (`pycaw`, `comtypes`), WinRT `DeviceInformation` |
| **Processes** | `psutil` |
| **GPU** | NVIDIA NVML |
| **Glass** | Captures the screen behind the window (`WDA_EXCLUDEFROMCAPTURE`) and blurs it live |
| **Memory** | ~110 MB (+ ~28 MB watchdog) |
| **CPU (resting)** | ~3–5 % of one core |
| **Start-up** | ~1.5 s after sign-in (Task Scheduler logon task) |
| **Animation** | Display refresh rate (measured 125 fps @ 120 Hz, 254 fps @ 240 Hz) |
| **Privacy** | Usage log stays on your PC (`usage.jsonl`), can be turned off |

---

## Try it

### Download (no Python needed)

1. Download **[Halo-windows-x64.zip](https://github.com/1303d/Project-Halo/releases/latest/download/Halo-windows-x64.zip)** from the [latest release](https://github.com/1303d/Project-Halo/releases/latest).
2. Unzip it anywhere you like, e.g. `C:\Users\<you>\Apps\Halo`.
3. Double-click **`Halo.exe`**. Halo isn't code-signed yet, so Windows SmartScreen may say *"Windows protected your PC"* — click **More info → Run anyway** (once).

Settings and logs live in `%LOCALAPPDATA%\Halo`.

### From source

```powershell
git clone https://github.com/1303d/Project-Halo.git
cd Project-Halo
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pythonw run_halo.pyw
```

Either way, Halo registers a sign-in task (Task Scheduler) on first run, so it is up seconds after you log in — turn that off in ⚙ **Settings**, where you can also set the RAM alert level, your "never close" list, shortcuts, and the glass effect.

<details>
<summary><b>Build Halo.exe yourself</b></summary>

```powershell
.venv\Scripts\pip install pyinstaller
.venv\Scripts\python make_icon.py
.venv\Scripts\pyinstaller halo_app.py --name Halo --onedir --windowed --icon halo.ico --exclude-module tkinter
```

The app is in `dist\Halo\`. A folder build (not one-file) is on purpose: one-file exes unpack themselves on every launch, which slows start-up.

</details>

<details>
<summary><b>Under the hood</b></summary>

| File | Job |
|---|---|
| `halo.py` | Window, views, animation, glass, popups, cleaner UI |
| `run_halo.pyw` | Starts Halo from source under the watchdog |
| `watchdog.py` | Restarts Halo after a crash (no Qt, so it stays tiny) |
| `halo_app.py` | Entry point of `Halo.exe` (watchdog + notch in one exe) |
| `make_icon.py`, `halo.ico` | App icon |
| `media.py` | Now playing and media controls |
| `devices.py` | Bluetooth, USB devices, USB drives |
| `audio.py` | Volume, mute, mic, audio devices |
| `ram.py` | Background-app scan, game / dev modes, closing apps, Docker |
| `extras.py` | Brightness, battery, CPU / GPU stats, Caps Lock |
| `settings.py` | Settings window and `config.json` |
| `usage.py`, `usage_report.py` | Local usage log and its summary |

</details>

---

## License

**PolyForm Noncommercial 1.0.0** — see [LICENSE.md](LICENSE.md).
Read it, learn from it, use it personally. **Commercial use is not allowed** without written permission.

© 2026 Dhanush M

<sub>Halo is an independent project. It is not affiliated with or endorsed by Apple, Microsoft, or the makers of any other notch app.</sub>
