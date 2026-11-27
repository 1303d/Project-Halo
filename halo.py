# Halo: a Dynamic Island for Windows. Hover the top-middle of the screen to open it.
import sys, os, time, ctypes, threading, glob

from PySide6.QtCore import (Qt, QTimer, QRect, QPropertyAnimation, QEasingCurve, Signal, QObject, QFileInfo,
                            QSize, QPointF, QRectF)
from PySide6.QtGui import (QPainter, QColor, QPainterPath, QPixmap, QCursor, QFontMetrics, QPen, QBrush,
                           QLinearGradient, QRadialGradient)
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QHBoxLayout, QVBoxLayout,
                               QStackedLayout, QCheckBox, QScrollArea, QFileIconProvider, QLayout,
                               QGraphicsOpacityEffect)

import ram, settings
from audio import Audio
from extras import Extras, BrightnessWatcher
from media import AsyncThread, Media
from devices import Devices
from usage import Usage, summary

USAGE = Usage(False)  # replaced in Island.__init__; local usage log (usage.jsonl)

# Every view is a flat, wide rectangle attached to the top edge (like Dynamic Edge).
SIZES = {"pill": (180, 7), "compact": (210, 30), "expanded": (800, 92), "toast": (360, 38),
         "alert": (660, 62), "gamealert": (340, 28), "statpill": (340, 26)}
RADIUS = 8
GLASS_TINT = 105  # 0-255: how dark the glass is (lower = more see-through)
WHITE = QColor("#f5f5f7")

# Segoe Fluent Icons glyphs (built into Windows 11) — one icon set, no emojis.
PREV, PLAY, PAUSE, NEXT, STOP = "", "", "", "", ""
VOL, MUTE, PIN, GEAR = "", "", "", ""
I_BRIGHT, I_MIC, I_MICOFF, I_BATT, I_CHARGE = "", "", "", "", ""
I_STAR = ""
I_WARN, I_CHECK, I_KEY, I_DOCKER ="", "", "", ""
MODE_LABEL = {"game": "Game mode", "dev": "Dev mode", "normal": ""}

FONT = "'Segoe UI Variable Text', 'Segoe UI'"
ICONS = "'Segoe Fluent Icons', 'Segoe MDL2 Assets'"
STYLE = f"""
QWidget {{ color: #f5f5f7; font-family: {FONT}; font-size: 9pt; background: transparent; }}
QLabel#title {{ font-family: 'Segoe UI Variable Display', 'Segoe UI'; font-size: 10pt; font-weight: 600; }}
QLabel#sub {{ color: rgba(235, 235, 245, 190); font-size: 8.5pt; }}
QLabel#tiny {{ color: rgba(235, 235, 245, 190); font-size: 8pt; }}
QLabel#icon {{ font-family: {ICONS}; font-size: 11pt; }}
QLabel#glyphtiny {{ font-family: {ICONS}; font-size: 8pt; color: rgba(235, 235, 245, 150); }}
QLabel#chip {{ background: rgba(255, 255, 255, 26); border: 1px solid rgba(255, 255, 255, 25);
               border-top-color: rgba(255, 255, 255, 80); border-radius: 10px; padding: 0 9px; font-size: 8.5pt; font-weight: 600; }}
QPushButton {{ background: rgba(255, 255, 255, 26); border: 1px solid rgba(255, 255, 255, 25);
              border-top-color: rgba(255, 255, 255, 80); border-radius: 12px; min-height: 22px; padding: 0 11px; }}
QPushButton:hover {{ background: rgba(255, 255, 255, 46); border-top-color: rgba(255, 255, 255, 120); }}
QPushButton#accent {{ background: #f5f5f7; color: #000; font-weight: 600; border: 1px solid #f5f5f7; border-radius: 12px; }}
QPushButton#accent:hover {{ background: #ffffff; }}
QPushButton#accent:disabled {{ background: rgba(255, 255, 255, 30); color: rgba(235, 235, 245, 120); }}
QPushButton#danger {{ background: rgba(255, 69, 58, 50); color: #ff6961; }}
QPushButton#glyph {{ font-family: {ICONS}; font-size: 10.5pt; background: transparent; border: none; border-radius: 14px;
                    min-width: 28px; min-height: 28px; padding: 0; }}
QPushButton#glyph:hover {{ background: rgba(255, 255, 255, 30); }}
QPushButton#glyph[on="true"] {{ color: #000; background: #f5f5f7; }}
QPushButton#play {{ font-family: {ICONS}; font-size: 13pt; background: rgba(255, 255, 255, 34); border-radius: 16px;
                   border: 1px solid rgba(255, 255, 255, 30); border-top-color: rgba(255, 255, 255, 130);
                   min-width: 30px; min-height: 30px; padding: 0; }}
QPushButton#play:hover {{ background: rgba(255, 255, 255, 60); }}
QPushButton#mini {{ background: transparent; border: none; border-radius: 12px; min-width: 24px; min-height: 24px; padding: 0; }}
QPushButton#mini:hover {{ background: rgba(255, 255, 255, 30); }}
QPushButton#ram {{ border-radius: 9px; min-height: 18px; padding: 0 9px; font-size: 8pt; }}
QPushButton#flat {{ background: transparent; border: none; min-height: 20px; font-size: 8.5pt; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1.5px solid #30d158; background: rgba(48, 209, 88, 40); }}
QCheckBox::indicator:checked {{ background: #ff453a; border-color: #ff453a; image: url(CHECK_PNG); }}
QScrollBar:vertical {{ width: 4px; background: transparent; }}
QScrollBar::handle:vertical {{ background: rgba(255, 255, 255, 50); border-radius: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


# ---------- Windows calls ----------
_user32 = ctypes.WinDLL("user32")
_user32.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint]
_user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
_user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_uint]
def apply_glass(hwnd, on):
    """Hide the island from screen capture, so it can capture (and blur) what is behind it.
    Side effect: the island does not show in screenshots / screen sharing. Returns True if it worked."""
    return bool(_user32.SetWindowDisplayAffinity(hwnd, 0x11 if on else 0))  # 0x11 = WDA_EXCLUDEFROMCAPTURE


class CaptureKeys(threading.Thread):
    """Keyboard hook in its own thread. It only looks for PrtSc and Win+Shift+S, so the island can make
    itself visible to the screenshot (normally it hides from capture to do the glass blur)."""
    def __init__(self, on_capture):
        super().__init__(daemon=True)
        self.on_capture = on_capture

    def run(self):
        from ctypes import wintypes
        u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD]
        u.SetWindowsHookExW.restype = ctypes.c_void_p
        u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u.CallNextHookEx.restype = ctypes.c_ssize_t
        u.GetAsyncKeyState.restype = ctypes.c_short
        k.GetModuleHandleW.restype = ctypes.c_void_p
        down = lambda vk: u.GetAsyncKeyState(vk) & 0x8000

        def proc(n, wp, lp):
            if n == 0 and wp in (0x100, 0x104):  # key down
                vk = ctypes.cast(lp, ctypes.POINTER(wintypes.DWORD))[0]
                if vk == 0x2C or (vk == 0x53 and (down(0x5B) or down(0x5C)) and down(0x10)):  # PrtSc / Win+Shift+S
                    try:
                        self.on_capture()
                    except Exception:
                        pass
            return u.CallNextHookEx(None, n, wp, lp)

        self.proc = HOOKPROC(proc)  # keep a reference, or the callback gets freed
        self.hook = u.SetWindowsHookExW(13, self.proc, k.GetModuleHandleW(None), 0)  # 13 = WH_KEYBOARD_LL
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass


def shortcut_icon_path(target):
    """File to take a shortcut's icon from. Store apps (shell:AppsFolder\\Pkg_id!App) live in WindowsApps."""
    if os.path.exists(target):
        return target
    if target.lower().startswith("shell:appsfolder\\"):
        pfn, _, app = target.split("\\", 1)[1].partition("!")
        name = pfn.split("_")[0]
        for d in glob.glob(os.path.join(r"C:\Program Files\WindowsApps", name + "_*")):
            for exe in (app + ".exe", name.split(".")[-1] + ".exe"):
                if os.path.exists(os.path.join(d, exe)):
                    return os.path.join(d, exe)
    return None


def blur_image(img, w, h):
    """Cheap, smooth blur: shrink a lot, then grow back with smoothing (two steps = softer)."""
    a = img.scaled(max(1, w // 6), max(1, h // 6), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    b = a.scaled(max(1, w // 28), max(1, h // 28), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    c = b.scaled(max(1, w // 4), max(1, h // 4), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return QPixmap.fromImage(c.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))


def make_check_png():
    """Draw a small white tick for the 'will close' checkbox; returns its path for the stylesheet."""
    path = os.path.join(settings.DATA, "check.png")
    if not os.path.exists(path):
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("white"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(9, 16.5), QPointF(14, 21.5), QPointF(23, 11)])
        p.end()
        pm.save(path)
    return path.replace("\\", "/")


def button(text, slot=None, tip="", name=None):
    b = QPushButton(text)
    label = tip or text.strip()
    b.clicked.connect(lambda: USAGE.log("click", button=label))  # every button click goes to the usage log
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    return b


def set_on(btn, on):
    btn.setProperty("on", "true" if on else "false")
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def mmss(sec):
    sec = int(max(0, sec))
    h, m, s = sec // 3600, sec // 60 % 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def rounded(data, size, radius):
    """Cover art bytes -> rounded square pixmap (or None)."""
    pm = QPixmap()
    if not data or not pm.loadFromData(data):
        return None
    pm = pm.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    p.setClipPath(path)
    p.drawPixmap((size - pm.width()) // 2, (size - pm.height()) // 2, pm)
    p.end()
    return out


def accent_of(data):
    """Main color of the cover art, made bright enough for a dark background (like iOS)."""
    pm = QPixmap()
    if not data or not pm.loadFromData(data):
        return WHITE
    c = pm.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).toImage().pixelColor(0, 0)
    h, s, v, _ = c.getHsv()
    if s < 40:  # grey artwork -> plain white
        return WHITE
    return QColor.fromHsv(h, min(255, max(s, 140)), max(v, 220))


class GeoAnim(QObject):
    """Window resize animation that runs at the screen's refresh rate (120/240 Hz), not Qt's fixed 60 fps."""
    finished = Signal()

    def __init__(self, widget, duration=0.24):
        super().__init__(widget)
        self.w = widget
        self.duration = duration
        self.curve = QEasingCurve(QEasingCurve.OutCubic)
        self.t = QTimer(self)
        self.t.setTimerType(Qt.PreciseTimer)
        self.t.timeout.connect(self._step)
        self.frames = 0

    def start(self, a, b):
        self.a, self.b = QRect(a), QRect(b)
        self.t0 = time.perf_counter()
        self.frames = 0
        hz = (self.w.screen() or QApplication.primaryScreen()).refreshRate() or 60
        self.t.start(max(1, int(1000 / hz)))

    def running(self):
        return self.t.isActive()

    def stop(self):
        self.t.stop()

    def _step(self):
        p = min(1.0, (time.perf_counter() - self.t0) / self.duration)
        e = self.curve.valueForProgress(p)
        a, b = self.a, self.b
        self.w.setGeometry(QRect(round(a.x() + (b.x() - a.x()) * e), round(a.y() + (b.y() - a.y()) * e),
                                 round(a.width() + (b.width() - a.width()) * e),
                                 round(a.height() + (b.height() - a.height()) * e)))
        self.frames += 1
        if p >= 1.0:
            self.t.stop()
            self.finished.emit()


class WheelButton(QPushButton):
    wheeled = Signal(int)

    def wheelEvent(self, e):
        self.wheeled.emit(1 if e.angleDelta().y() > 0 else -1)


class Visualizer(QWidget):
    """Bars that follow the real sound level, in the cover-art color."""
    def __init__(self, w=26, h=20, bars=5):
        super().__init__()
        self.setFixedSize(w, h)
        self.n = bars
        self.levels = [0.15] * bars
        self.shape = [0.6, 1.0, 0.8, 0.95, 0.55][:bars]
        self.tick = 0
        self.color = WHITE

    def push(self, peak):
        self.tick += 1
        for i in range(self.n):
            wobble = 0.7 + 0.3 * ((self.tick * (i + 2)) % 7) / 6
            target = min(1.0, 0.12 + peak * 1.7 * self.shape[i] * wobble)
            self.levels[i] += (target - self.levels[i]) * 0.45
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        gap = self.width() / self.n
        bw = gap * 0.55
        for i, lv in enumerate(self.levels):
            h = max(bw, lv * self.height())
            p.drawRoundedRect(QRectF(i * gap, (self.height() - h) / 2, bw, h), bw / 2, bw / 2)


class Progress(QWidget):
    """Thin progress bar without a handle. Click or drag to seek."""
    seeked = Signal(float)  # 0..1

    def __init__(self):
        super().__init__()
        self.setFixedHeight(12)
        self.value = 0.0
        self.down = False
        self.color = WHITE
        self.setCursor(Qt.PointingHandCursor)

    def set(self, v):
        if not self.down:
            self.value = max(0.0, min(1.0, v))
            self.update()

    def _at(self, e):
        self.value = max(0.0, min(1.0, e.position().x() / max(1, self.width())))
        self.update()

    def mousePressEvent(self, e):
        self.down = True
        self._at(e)

    def mouseMoveEvent(self, e):
        if self.down:
            self._at(e)

    def mouseReleaseEvent(self, e):
        self._at(e)
        self.down = False
        self.seeked.emit(self.value)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        h = 6 if self.down or self.underMouse() else 4
        y = (self.height() - h) / 2
        p.setBrush(QColor(255, 255, 255, 45))
        p.drawRoundedRect(QRectF(0, y, self.width(), h), h / 2, h / 2)
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(0, y, self.width() * self.value, h), h / 2, h / 2)

    def enterEvent(self, _): self.update()
    def leaveEvent(self, _): self.update()


class LevelBar(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(110, 4)
        self.value = 0

    def set(self, v):
        self.value = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 45))
        p.drawRoundedRect(QRectF(self.rect()), 2, 2)
        p.setBrush(WHITE)
        p.drawRoundedRect(QRectF(0, 0, self.width() * self.value / 100, self.height()), 2, 2)


class Bridge(QObject):
    done = Signal(str, str)  # results from worker threads -> UI thread
    brightness = Signal(int, str)  # laptop brightness event: percent, panel maker code


class Island(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE.replace("CHECK_PNG", make_check_png()))

        self.cfg = settings.load()
        global USAGE
        USAGE = self.usage = Usage(self.cfg.get("record_usage", True))
        self.usage.log("start", screens=len(QApplication.screens()))
        self.opened_at = 0.0
        self.audio, self.extras = Audio(), Extras()
        self.runner = AsyncThread()
        self.media = Media(self.runner)
        self.devices = Devices(self.runner)
        self.bridge = Bridge()

        self.mode = "pill"
        self.pinned = self.hover = self.fs = self.busy = False
        self.app_mode = "normal"
        self.fg = (None, "", "", False)
        self.names = set()
        self.queue = []
        self.toast_kind = None
        self.clean_size = (460, 300)
        self.media_state = {"has": False}
        self._thumb_bytes = None
        self.last_vol = self.last_mic = self.last_caps = self.last_bright = self.last_bat = None
        self.bat_warned = set()
        self.high_since = None
        self.snooze_until = 0.0
        self.docker_confirm = False
        self.cur_screen = QApplication.primaryScreen()
        self.glass_ok = False
        self.backdrop = None
        self.tint = GLASS_TINT
        self.backdrop_at = 0.0  # when the glass was last captured
        self.medium_count = self.stats_count = 0
        self.toast_w = SIZES["toast"][0]
        self.mode_key, self.mode_cache = None, "normal"
        self.hwnd = None
        self.capture_until = 0

        self.stack = QStackedLayout(self)
        self.stack.setSizeConstraint(QLayout.SetNoConstraint)  # window size comes from SIZES, not the pages
        self.pages = {"pill": QWidget(), "blank": QWidget(), "compact": self.build_compact(), "expanded": self.build_expanded(),
                      "toast": self.build_toast(), "alert": self.build_alert(),
                      "gamealert": self.build_gamealert(), "statpill": self.build_statpill(), "clean": QWidget()}
        for p in self.pages.values():
            self.stack.addWidget(p)

        self.anim = GeoAnim(self)
        self.anim.finished.connect(self.anim_done)
        self.fade = None
        self.collapse_timer = self.timer(350, self.collapse_check, single=True)
        self.toast_timer = self.timer(2000, self.toast_end, single=True)
        self.alert_timer = self.timer(30000, self.alert_timeout, single=True)

        self.media.changed.connect(self.on_media)
        self.devices.event.connect(lambda icon, text: self.toast(icon, text, kind="device", ms=3000))
        self.devices.bluetooth.connect(lambda on: self.bt_lbl.setVisible(on))
        self.bridge.done.connect(self.work_done)
        self.bridge.brightness.connect(self.on_brightness)
        self.toast_screen = None  # a popup that belongs to one screen (brightness -> the laptop panel)
        self.bright_watch = BrightnessWatcher(lambda v, maker: self.bridge.brightness.emit(v, maker))
        self.bright_watch.start()

        self.timer(200, self.fast_tick)       # volume, Caps Lock
        self.timer(600, self.medium_tick)     # mic, brightness
        self.timer(1000, self.fs_tick)        # fullscreen / game detection
        self.timer(400, self.follow_tick)     # follow the mouse to the other screen
        self.timer(2000, self.stats_tick)     # RAM, CPU, GPU, alert
        self.timer(3000, self.audio.refresh)  # default speaker changed?
        self.timer(5000, self.battery_tick)
        self.timer(2000, self.keep_on_top)
        self.vis_timer = self.timer(60, self.vis_step)
        self.timer(200, self.refresh_backdrop)  # live blur of what is behind the island
        self.timer(500, self.capture_tick)      # end of the screenshot window
        self.audio_devs = None
        self.timer(2000, self.audio_devices_tick)  # wired/USB earphones, speakers, mics
        self.capture_keys = CaptureKeys(self.on_capture_key)
        self.capture_keys.start()
        self.timer(3600 * 1000, self.weekly_tick)    # once a week: what Halo did
        QTimer.singleShot(90 * 1000, self.weekly_tick)

        self.setGeometry(self.target("pill"))
        self.show()
        self.setup_window()
        self.stats_tick()
        self.battery_tick()

    # ---------- helpers ----------
    def timer(self, ms, slot, single=False):
        t = QTimer(self)
        t.setInterval(ms)
        t.setSingleShot(single)
        t.timeout.connect(slot)
        if not single:
            t.start()
        return t

    def setup_window(self):
        """No focus stealing (important in games) + glass blur."""
        hwnd = int(self.winId())
        _user32.SetWindowLongPtrW(hwnd, -20, _user32.GetWindowLongPtrW(hwnd, -20) | 0x08000000 | 0x80)
        self.hwnd = hwnd
        if time.time() < self.capture_until:
            return  # a screenshot is being taken: stay visible to capture
        self.glass_ok = apply_glass(hwnd, self.cfg.get("glass", True)) and self.cfg.get("glass", True)

    def on_capture_key(self):
        """PrtSc / Win+Shift+S pressed (called from the hook thread): be visible in screenshots for 15 s.
        The blur stays frozen meanwhile (capturing now would capture the island itself)."""
        self.capture_until = time.time() + 15
        if self.hwnd:
            apply_glass(self.hwnd, False)

    def capture_tick(self):
        if self.capture_until and time.time() > self.capture_until:
            self.capture_until = 0
            self.setup_window()

    def refresh_backdrop(self):
        """Capture the screen behind the island (the island itself is hidden from capture) and blur it."""
        if not self.glass_ok or not self.isVisible() or self.animating() or self.capture_until:
            return
        now = time.time()
        if self.mode in ("pill", "compact", "statpill") and now - self.backdrop_at < 2.0:
            return  # resting: the bar is tiny, every 2 s is plenty (open views refresh 5x per second)
        self.backdrop_at = now
        scr = self.screen() or QApplication.primaryScreen()
        sg, r = scr.geometry(), self.geometry()
        pm = scr.grabWindow(0, r.x() - sg.x(), r.y() - sg.y(), r.width(), r.height())
        if pm.isNull():
            return
        img = pm.toImage()
        self.backdrop = blur_image(img, r.width(), r.height())
        # Smart tint: darker glass over bright backgrounds so white text stays readable.
        lum = img.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixelColor(0, 0).lightnessF()
        self.tint = int(GLASS_TINT + lum * 120)
        self.update()

    def keep_on_top(self):
        if self.isVisible():
            _user32.SetWindowPos(int(self.winId()), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def screen_geo(self):
        screens = QApplication.screens()
        if self.cfg["screen"] >= 0:
            return screens[min(self.cfg["screen"], len(screens) - 1)].geometry()
        if self.cur_screen not in screens:  # monitor unplugged
            self.cur_screen = QApplication.primaryScreen()
        return self.cur_screen.geometry()

    def follow_tick(self):
        """Hop to the screen the mouse is on (only while resting)."""
        if self.cfg["screen"] >= 0 or self.mode not in ("pill", "compact", "statpill", "hidden"):
            return
        s = QApplication.screenAt(QCursor.pos())
        if s and s is not self.cur_screen:
            self.cur_screen = s
            if self.mode != "hidden":
                self.setGeometry(self.target(self.mode))

    def target(self, mode):
        w, h = self.clean_size if mode == "clean" else SIZES[mode]
        if mode == "toast":
            w = self.toast_w  # popups grow to fit their text
        if mode == "toast" and self.toast_screen in QApplication.screens():
            g = self.toast_screen.geometry()
        else:
            g = self.screen_geo()
        return QRect(g.x() + (g.width() - w) // 2, g.y(), w, h)

    def go(self, mode):
        self.mode = mode
        if mode != "toast":
            self.toast_timer.stop()  # an old popup timer must not close the new view
            self.toast_screen = None
        if not self.isVisible():
            self.setGeometry(self.target("pill"))
            self.show()
            self.setup_window()
        end = self.target(mode)
        self.anim.stop()
        if QApplication.screenAt(self.geometry().center()) is not QApplication.screenAt(end.center()):
            # moving to the other screen: start there as a small pill instead of sliding across both screens
            self.setGeometry(QRect(end.center().x() - 90, end.y(), 180, 7))
        if self.geometry() == end:
            self.anim_done()
        else:
            # Smooth: only the glass shape animates; the content appears when it stops (no per-frame relayout).
            self.stack.setCurrentWidget(self.pages["blank"])
            self.anim.start(self.geometry(), end)
        if mode in ("expanded", "compact") and self.media_state.get("playing"):
            self.vis_timer.start()
        else:
            self.vis_timer.stop()
        self.update()

    def anim_done(self):
        """Animation finished: show the content with a short fade, then refresh the blur."""
        if self.mode == "hidden":
            return
        page = self.pages[self.mode]
        self.stack.setCurrentWidget(page)
        if self.mode not in ("pill", "blank"):
            eff = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(eff)
            self.fade = QPropertyAnimation(eff, b"opacity", self)
            self.fade.setDuration(140)
            self.fade.setStartValue(0.0)
            self.fade.setEndValue(1.0)
            self.fade.finished.connect(lambda: page.setGraphicsEffect(None))  # effects are slow; remove after
            self.fade.start()
        self.refresh_backdrop()

    def animating(self):
        return self.anim.running()

    def resting(self):
        return "compact" if self.media_state.get("playing") else "pill"

    def rest(self):
        """Go back to the resting state."""
        if self.busy:
            return
        inside = self.geometry().contains(QCursor.pos())
        if self.pinned or (self.hover and inside):
            self.go("expanded")
        elif self.queue:
            self.show_toast(*self.queue.pop(0))
        elif self.fs:
            if self.cfg["stats_pill_in_game"] and self.app_mode == "game":
                self.go("statpill")
            else:
                self.mode = "hidden"
                self.hide()
        else:
            self.go(self.resting())

    # ---------- drawing + hover ----------
    def paintEvent(self, _):
        """Liquid-glass look on top of the Windows blur: clear tint, top sheen, specular glint, light rim."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, RADIUS, RADIUS)
        glass = self.glass_ok and self.backdrop is not None
        if glass:
            p.save()
            p.setClipPath(path)
            p.drawPixmap(self.rect(), self.backdrop)  # blurred background
            inner = QPainterPath()
            inner.addRoundedRect(r.adjusted(5, 5, -5, -5), max(1, RADIUS - 4), max(1, RADIUS - 4))
            p.setClipPath(path.subtracted(inner))  # edge band: slightly magnified = glass bending light
            p.drawPixmap(QRectF(self.rect()).adjusted(-w * 0.04, -h * 0.12, w * 0.04, h * 0.12),
                         self.backdrop, QRectF(self.backdrop.rect()))
            p.restore()
        p.fillPath(path, QColor(16, 16, 22, min(235, self.tint) if glass else 245))  # base tint

        sheen = QLinearGradient(0, 0, 0, h)  # light falling on the top of the glass
        sheen.setColorAt(0.0, QColor(255, 255, 255, 34))
        sheen.setColorAt(0.5, QColor(255, 255, 255, 8))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, sheen)

        glint = QRadialGradient(w * 0.2, 0, max(60.0, w * 0.3))  # specular highlight, top-left
        glint.setColorAt(0.0, QColor(255, 255, 255, 30))
        glint.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, glint)

        rim = QLinearGradient(0, 0, 0, h)  # bright edge at the top, fading down the sides
        rim.setColorAt(0.0, QColor(255, 255, 255, 150))
        rim.setColorAt(0.45, QColor(255, 255, 255, 28))
        rim.setColorAt(1.0, QColor(255, 255, 255, 70))
        p.setPen(QPen(QBrush(rim), 1.2))
        p.drawPath(path)
        p.setPen(QPen(QColor(0, 0, 0, 55), 1))  # thin dark inner line = depth
        p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), RADIUS - 1.5, RADIUS - 1.5)

    def enterEvent(self, _):
        self.hover = True
        self.collapse_timer.stop()
        if self.mode in ("pill", "compact", "statpill"):
            self.opened_at = time.time()
            self.usage.log("hover_open", mode=self.app_mode, playing=bool(self.media_state.get("playing")),
                           app=self.media_state.get("app", ""))
            self.go("expanded")
            QTimer.singleShot(300, self.stats_tick)  # after the animation, so it can't cause a hitch

    def leaveEvent(self, _):
        self.hover = False
        if self.mode == "expanded" and not self.pinned:
            self.collapse_timer.start()

    def collapse_check(self):
        if self.mode == "expanded" and not self.pinned and not self.geometry().contains(QCursor.pos()):
            self.hover = False
            if self.opened_at:
                self.usage.log("collapse", seconds=round(time.time() - self.opened_at, 1))
                self.opened_at = 0.0
            self.rest()

    # ---------- pages ----------
    def build_compact(self):
        """Resting 'live activity' while music plays: cover left, waveform right."""
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(6, 4, 10, 4)
        self.c_cover = QLabel()
        self.c_cover.setFixedSize(22, 22)
        self.c_vis = Visualizer(18, 14, 4)
        h.addWidget(self.c_cover)
        h.addStretch()
        h.addWidget(self.c_vis)
        return page

    def build_expanded(self):
        """Two rows, like Dynamic Edge: [cover, title, controls] and [progress, stats, RAM]."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 8, 12, 6)
        v.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(4)
        self.cover = QLabel()
        self.cover.setFixedSize(40, 40)
        top.addWidget(self.cover)
        top.addSpacing(6)
        text = QVBoxLayout()
        text.setSpacing(0)
        self.title = QLabel("Nothing playing", objectName="title")
        self.artist = QLabel("", objectName="sub")
        for w in (self.title, self.artist):
            w.setFixedWidth(200)
        text.addStretch()
        text.addWidget(self.title)
        text.addWidget(self.artist)
        text.addStretch()
        top.addLayout(text)
        self.vis = Visualizer()
        top.addWidget(self.vis)
        top.addStretch()
        self.chip = QLabel("", objectName="chip")
        self.chip.setFixedHeight(20)
        top.addWidget(self.chip, 0, Qt.AlignVCenter)
        top.addSpacing(4)
        self.shortcut_box = QHBoxLayout()
        self.shortcut_box.setSpacing(2)
        top.addLayout(self.shortcut_box)
        self.build_shortcuts()
        top.addSpacing(6)
        top.addWidget(button(PREV, self.media.prev, "Previous", "glyph"))
        self.play_btn = button(PLAY, self.media.play_pause, "Play / pause", "play")
        top.addWidget(self.play_btn)
        top.addWidget(button(NEXT, self.media.next, "Next", "glyph"))
        top.addWidget(button(STOP, self.media.stop, "Stop", "glyph"))
        self.mute_btn = WheelButton(VOL)
        self.mute_btn.setObjectName("glyph")
        self.mute_btn.setCursor(Qt.PointingHandCursor)
        self.mute_btn.setToolTip("Click: mute · Scroll: volume")
        self.mute_btn.clicked.connect(self.audio.toggle_mute)
        self.mute_btn.wheeled.connect(lambda d: self.audio.set_volume((self.audio.volume() or 0) + 4 * d))
        top.addWidget(self.mute_btn)
        self.pin_btn = button(PIN, self.toggle_pin, "Keep open", "glyph")
        top.addWidget(self.pin_btn)
        top.addWidget(button(GEAR, self.open_settings, "Settings", "glyph"))
        v.addLayout(top)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.pos_lbl = QLabel("", objectName="tiny")
        self.rem_lbl = QLabel("", objectName="tiny")
        self.progress = Progress()
        self.progress.seeked.connect(self.on_seek)
        self.stats_lbl = QLabel("", objectName="tiny")
        self.bat_lbl = QLabel("", objectName="tiny")
        self.bt_lbl = QLabel("", objectName="glyphtiny")
        self.bt_lbl.setToolTip("Bluetooth on")
        self.bt_lbl.hide()
        self.ram_btn = button("RAM –", self.open_clean, "See background apps and free RAM", "ram")
        bottom.addWidget(self.pos_lbl)
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.rem_lbl)
        bottom.addSpacing(8)
        for w in (self.stats_lbl, self.bat_lbl, self.bt_lbl, self.ram_btn):
            bottom.addWidget(w)
        v.addLayout(bottom)
        return page

    def build_shortcuts(self):
        while self.shortcut_box.count():
            self.shortcut_box.takeAt(0).widget().deleteLater()
        icons = QFileIconProvider()
        for name, target in self.cfg["shortcuts"]:
            b = button("", lambda _=False, t=target: self.launch(t), name, "mini")
            path = shortcut_icon_path(target)
            if path:
                b.setIcon(icons.icon(QFileInfo(path)))
                b.setIconSize(QSize(16, 16))
            else:
                b.setText(name[:1])
            self.shortcut_box.addWidget(b)

    def build_toast(self):
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(14, 0, 14, 0)
        h.setSpacing(10)
        self.t_icon = QLabel("", objectName="icon")
        self.t_text = QLabel("")
        self.t_bar = LevelBar()
        h.addWidget(self.t_icon)
        h.addWidget(self.t_text, 1)
        h.addWidget(self.t_bar)
        return page

    def build_alert(self):
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(16, 6, 12, 6)
        h.setSpacing(6)
        self.a_text = QLabel("")
        h.addWidget(self.a_text, 1)
        h.addWidget(button("Not now", self.snooze))
        h.addWidget(button("Choose…", self.open_clean))
        h.addWidget(button("Close all", lambda: (self.usage.log("alert_action", action="close_all"),
                                                 self.start_close(self.alert_apps)), name="accent"))
        return page

    def build_gamealert(self):
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(6, 0, 6, 0)
        self.g_btn = button("", self.open_clean, name="flat")
        h.addWidget(self.g_btn)
        return page

    def build_statpill(self):
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(10, 0, 10, 0)
        self.s_lbl = QLabel("", objectName="tiny")
        self.s_lbl.setAlignment(Qt.AlignCenter)
        h.addWidget(self.s_lbl)
        return page

    # ---------- media ----------
    def on_media(self, d):
        was_playing = self.media_state.get("playing")
        self.media_state = d
        has = bool(d.get("has"))
        for w in (self.progress, self.pos_lbl, self.rem_lbl):
            w.setVisible(has)
        self.vis.setVisible(bool(d.get("playing")))
        if not has:
            self.title.setText("Nothing playing")
            self.artist.setText("")
            self.chip.hide()
            self.cover.clear()
            self._thumb_bytes = None
            self.play_btn.setText(PLAY)
        else:
            self.title.setText(QFontMetrics(self.title.font()).elidedText(d["title"], Qt.ElideRight, 198))
            self.artist.setText(QFontMetrics(self.artist.font()).elidedText(d["artist"], Qt.ElideRight, 198))
            self.chip.setText(d["app"])
            self.chip.setVisible(bool(d["app"]))
            self.play_btn.setText(PAUSE if d["playing"] else PLAY)
            if d["dur"] > 0:
                self.pos_lbl.setText(mmss(d["pos"]))
                self.rem_lbl.setText("-" + mmss(d["dur"] - d["pos"]))
                self.progress.set(d["pos"] / d["dur"])
            if d["thumb"] is not self._thumb_bytes:
                self._thumb_bytes = d["thumb"]
                self.set_cover(d["thumb"])
        if self.mode in ("expanded", "compact"):
            self.vis_timer.start() if d.get("playing") else self.vis_timer.stop()
        if bool(d.get("playing")) != bool(was_playing) and self.mode in ("pill", "compact"):
            self.go(self.resting())  # switch between plain pill and the live activity

    def set_cover(self, data):
        big, small = rounded(data, 40, 8), rounded(data, 22, 6)
        self.cover.setPixmap(big) if big else self.cover.clear()
        self.c_cover.setPixmap(small) if small else self.c_cover.clear()
        color = accent_of(data)
        self.vis.color = self.c_vis.color = self.progress.color = color
        self.progress.update()

    def vis_step(self):
        peak = self.audio.peak()
        (self.vis if self.mode == "expanded" else self.c_vis).push(peak)

    def on_seek(self, frac):
        d = self.media_state
        if d.get("has") and d.get("dur", 0) > 0:
            self.media.seek(d["dur"] * frac)

    # ---------- buttons ----------
    def toggle_pin(self):
        self.pinned = not self.pinned
        set_on(self.pin_btn, self.pinned)
        if not self.pinned:
            self.collapse_timer.start()

    def launch(self, target):
        try:
            os.startfile(target)
        except Exception:
            self.toast(I_WARN, f"Could not open {target}", ms=2500)

    def open_settings(self):
        dlg = settings.SettingsDialog(self.cfg)
        if dlg.exec():
            self.usage.enabled = self.cfg.get("record_usage", True)
            self.build_shortcuts()
            self.setup_window()
            self.backdrop = None
        self.rest()

    # ---------- popups ----------
    def toast(self, icon, text, level=None, kind=None, ms=2200, screen=None):
        if kind == "device":  # one device can be seen by two watchers (e.g. USB earphones = USB + audio)
            now = time.time()
            self.recent_dev = {t: s for t, s in getattr(self, "recent_dev", {}).items() if now - s < 4}
            if text in self.recent_dev:
                return
            self.recent_dev[text] = now
        if kind not in ("volume", "brightness") or time.time() - getattr(self, "_last_level_log", 0) > 3:
            if kind in ("volume", "brightness"):
                self._last_level_log = time.time()  # dragging a slider: log once, not 50 times
            self.usage.log("popup", kind=kind or "info", text=text)
        level_kind = kind in ("volume", "brightness")
        if self.mode == "toast" and self.toast_kind == kind and level_kind:
            self.show_toast(icon, text, level, kind, ms, screen)  # just update the bar
        elif (self.mode in ("clean", "alert", "gamealert") or (self.mode == "expanded" and not level_kind)
              or (self.mode == "toast" and self.busy)):
            if not level_kind:  # a stale volume/brightness bar is useless later, so those are not queued
                self.queue.append((icon, text, level, kind, ms))
        else:  # volume/brightness show at once, even while Halo is open
            self.show_toast(icon, text, level, kind, ms, screen)

    def show_toast(self, icon, text, level=None, kind=None, ms=2200, screen=None):
        self.toast_screen = screen
        self.t_icon.setText(icon)
        self.t_text.setText(text)
        self.t_bar.setVisible(level is not None)
        if level is not None:
            self.t_bar.set(level)
        # width = margins + icon + text (+ level bar), so long device names and summaries fit
        width = 28 + 34 + QFontMetrics(self.t_text.font()).horizontalAdvance(text) + (124 if level is not None else 8)
        new_w = max(300, min(760, width))
        if self.mode == "toast" and new_w != self.toast_w:
            self.toast_w = new_w
            self.setGeometry(self.target("toast"))
        self.toast_w = new_w
        self.toast_kind = kind
        if self.mode != "toast":
            self.go("toast")
        self.toast_timer.start(ms)

    def toast_end(self):
        if self.busy:
            return
        self.toast_kind = None
        self.rest()

    # ---------- polling ----------
    def fast_tick(self):
        v, m = self.audio.volume(), self.audio.muted()
        if v is not None and (v, m) != self.last_vol:
            if self.last_vol is not None:
                self.toast(MUTE if m or v == 0 else VOL, "Muted" if m else f"{v}%",
                           level=0 if m else v, kind="volume", ms=1600)
            self.last_vol = (v, m)
            self.mute_btn.setText(MUTE if m else VOL)
        caps = self.extras.caps_on()
        if caps != self.last_caps:
            if self.last_caps is not None:
                self.toast(I_KEY, "Caps Lock on" if caps else "Caps Lock off", kind="caps", ms=1400)
            self.last_caps = caps

    def audio_devices_tick(self):
        """Popup when wired/USB earphones, speakers or mics are plugged in or out."""
        now = self.audio.endpoints()
        if self.audio_devs is not None:  # first round only learns what is already there
            def nice(name):
                # "Headphones (Chu2 DSP)" -> "Chu2 DSP"; built-in chips keep the type ("Headphones")
                kind, _, inner = name.partition(" (")
                inner = inner[:-1] if inner.endswith(")") else inner
                return kind if not inner or "realtek" in inner.lower() or "high definition" in inner.lower() else inner
            shown = set()
            changes = [(k, now[k], "connected") for k in now.keys() - self.audio_devs.keys()] + \
                      [(k, self.audio_devs[k], "disconnected") for k in self.audio_devs.keys() - now.keys()]
            for _, (flow, name), what in sorted(changes, key=lambda c: c[1][0]):  # outputs first
                label = nice(name)
                if label in shown:
                    continue  # a headset adds an output AND a mic: one popup is enough
                shown.add(label)
                icon = I_MIC if flow == 1 else ("" if name.lower().startswith("speaker") else "")
                self.toast(icon, f"{label} {what}", kind="device", ms=2500)
        self.audio_devs = now

    def weekly_tick(self):
        """Once a week, a short popup with what Halo did (read from the local usage log)."""
        if not self.cfg.get("record_usage", True):
            return
        now = time.time()
        last = self.cfg.get("last_summary")
        if last is None:  # first run: start counting from now
            self.cfg["last_summary"] = now
            settings.save(self.cfg)
            return
        if now - last < 7 * 86400 or self.mode not in ("pill", "compact"):
            return  # not a week yet, or busy: try again next hour
        s = summary(last)
        self.cfg["last_summary"] = now
        settings.save(self.cfg)
        if s["events"] < 5:
            return  # Halo barely ran this week; nothing worth showing
        parts = [f"opened {s['opens']}×"]
        if s["gb"] >= 0.1:
            parts.append(f"freed {s['gb']:.1f} GB")
        if s["popups"]:
            parts.append(f"{s['popups']} popups")
        if s["alerts"]:
            parts.append(f"{s['alerts']} RAM alerts")
        self.usage.log("weekly_summary", **s)
        self.toast(I_STAR, "Your week with Halo  ·  " + "  ·  ".join(parts), kind="summary", ms=9000)

    def on_brightness(self, value, maker):
        """Brightness event from Windows (instant). The popup goes on the laptop panel's screen."""
        if value == self.last_bright:
            return
        self.last_bright = value
        panel = next((s for s in QApplication.screens()
                      if maker and maker.lower() in (s.manufacturer() or "").lower()), None)
        self.toast(I_BRIGHT, f"{value}%", level=value, kind="brightness", ms=1600, screen=panel)

    def medium_tick(self):
        mic = self.audio.mic_muted()
        if mic is not None and mic != self.last_mic:
            if self.last_mic is not None:
                self.toast(I_MICOFF if mic else I_MIC, "Mic off" if mic else "Mic on", kind="mic", ms=1600)
            self.last_mic = mic
        if self.bright_watch.ok:
            return  # brightness arrives as an event; polling is only the fallback
        self.medium_count += 1
        if self.medium_count % 2:
            return  # brightness is a slow WMI query: check it every 1.2 s, not every 0.6 s
        b = self.extras.brightness()
        if b is not None and b != self.last_bright:
            if self.last_bright is not None:
                self.toast(I_BRIGHT, f"{b}%", level=b, kind="brightness", ms=1600)
            self.last_bright = b

    def battery_tick(self):
        bat = self.extras.battery()
        if not bat:
            return
        pct, plugged = bat
        self.bat_lbl.setText(f"{pct}%" + (" ⚡" if plugged else ""))
        if self.last_bat is not None and plugged != self.last_bat[1]:
            self.toast(I_CHARGE if plugged else I_BATT, f"Charging · {pct}%" if plugged else f"On battery · {pct}%",
                       kind="battery", ms=2500)
        if plugged:
            self.bat_warned.clear()
        else:
            for lvl in (20, 10):
                if pct <= lvl and lvl not in self.bat_warned:
                    self.bat_warned.add(lvl)
                    self.toast(I_BATT, f"Battery low · {pct}% — plug in" if lvl == 10 else f"Battery · {pct}%",
                               kind="battery", ms=4000)
                    break
        self.last_bat = bat

    def fs_tick(self):
        fg = ram.foreground()
        if fg[0] == ram.ME:
            return
        self.fg = fg
        fs = fg[3] and fg[1] not in ("explorer", "")
        if fs != self.fs:
            self.fs = fs
            if self.mode in ("pill", "compact", "statpill", "hidden"):
                self.rest()

    def stats_tick(self):
        if self.animating():
            return  # the process scan below takes a moment; never during an animation
        s = self.extras.stats()
        self.stats_count += 1
        if self.mode not in ("pill", "compact", "statpill", "hidden") or self.stats_count % 3 == 0:
            self.names = ram.running_names()  # process scan for game/dev mode: every 6 s while resting
            self.mode_key = None
        key = (self.fg[0], self.fg[3])  # mode only changes when the app in front changes or the scan refreshes
        if key != self.mode_key:
            self.mode_key = key
            self.mode_cache = ram.detect_mode(self.fg, self.names)
        mode = self.mode_cache
        if mode != self.app_mode:
            self.usage.log("mode", mode=mode, ram=s["ram"])
        self.app_mode = mode
        self.ram_btn.setText(f"RAM {s['ram']}%  ·  Clean")
        parts = [f"CPU {s['cpu']}%"]
        if s["gpu"] is not None:
            parts.append(f"GPU {s['gpu']}% {s['gpu_temp']}°")
        if self.app_mode != "normal":
            parts.append(MODE_LABEL[self.app_mode])
        self.stats_lbl.setText("  ·  ".join(parts))
        gpu = f"   GPU {s['gpu']}% {s['gpu_temp']}°" if s["gpu"] is not None else ""
        self.s_lbl.setText(f"CPU {s['cpu']}%{gpu}   RAM {s['ram']}%")
        if self.mode == "statpill" and self.app_mode != "game":
            self.rest()
        self.check_alert(s["ram"])

    # ---------- RAM cleaner ----------
    def protected(self):
        return ram.protected_for(self.app_mode, self.cfg["protected"], self.fg[1])

    def check_alert(self, pct):
        now = time.time()
        if pct < self.cfg["alert_threshold"]:
            self.high_since = None
            return
        self.high_since = self.high_since or now
        if (now - self.high_since < self.cfg["alert_seconds"] or now < self.snooze_until or self.busy
                or self.mode in ("clean", "alert", "gamealert")):
            return
        apps = [a for a in ram.scan(self.protected()) if ram.suggested(a)]
        if not apps:
            self.snooze_until = now + 300  # nothing to suggest; check again in 5 min
            return
        self.alert_apps = apps
        total = sum(a["mb"] for a in apps) / 1024
        self.usage.log("alert_shown", ram=round(pct), mode=self.app_mode, apps=len(apps), gb=round(total, 2))
        if self.app_mode == "game":
            self.g_btn.setText(f"RAM {round(pct)}%  ·  {total:.1f} GB in background  ·  Clean")
            self.alert_timer.start(12000)
            self.go("gamealert")
        else:
            names = ", ".join(a["name"] for a in apps[:3]) + ("…" if len(apps) > 3 else "")
            mode = f"  ·  {MODE_LABEL[self.app_mode]}" if self.app_mode != "normal" else ""
            self.a_text.setText(f"<b>RAM is at {round(pct)}%</b><span style='color:#a0a0a8'>{mode}</span><br>"
                                f"<span style='color:#a0a0a8'>{total:.1f} GB in background: {names}</span>")
            self.alert_timer.start(30000)
            self.go("alert")

    def snooze(self):
        self._snooze("not_now")

    def _snooze(self, action):
        self.usage.log("alert_action", action=action)
        self.alert_timer.stop()
        self.snooze_until = time.time() + self.cfg["snooze_minutes"] * 60
        self.rest()

    def alert_timeout(self):
        if self.mode in ("alert", "gamealert"):
            self._snooze("timeout")

    def open_clean(self):
        if self.mode in ("alert", "gamealert"):
            self.usage.log("alert_action", action="choose")
        self.usage.log("clean_open", source=self.mode, mode=self.app_mode, ram=round(ram.ram_percent()))
        self.alert_timer.stop()
        self.docker_confirm = False
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(18, 12, 18, 12)
        mode = f"  ·  {MODE_LABEL[self.app_mode]}" if self.app_mode != "normal" else ""
        v.addWidget(QLabel(f"<b>Background apps</b><span style='color:#a0a0a8'>   RAM "
                           f"{round(ram.ram_percent())}%{mode}</span>"))
        v.addWidget(QLabel("Ticked apps are safe to close. Others keep running.", objectName="tiny"))
        v.addSpacing(2)
        apps = ram.scan(self.protected())
        safe = [a for a in apps if ram.suggested(a)]
        others = [a for a in apps if not ram.suggested(a)]
        self.clean_rows = []
        box = QWidget()
        lv = QVBoxLayout(box)
        lv.setContentsMargins(0, 0, 6, 0)
        lv.setSpacing(4)
        for a in safe:
            self.add_clean_row(lv, a)
        # apps that are not safe to close by default stay folded away, so the list stays short
        self.more_rows = QWidget()
        ml = QVBoxLayout(self.more_rows)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(4)
        for a in others:
            self.add_clean_row(ml, a)
        self.more_count = len(others)
        if others:
            self.more_btn = button(f"Show {len(others)} more ▸", self.toggle_more, name="flat")
            self.more_btn.setStyleSheet("text-align: left; padding: 0; color: rgba(235, 235, 245, 190);")
            lv.addWidget(self.more_btn)
            lv.addWidget(self.more_rows)
            self.more_rows.hide()
        if not safe:
            lv.insertWidget(0, QLabel("Nothing safe to close right now — your RAM is fine.", objectName="sub"))
        lv.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(box)
        scroll.setStyleSheet("QScrollArea { border: none; }")
        v.addWidget(scroll, 1)

        dmb = ram.docker_mb()
        if dmb > 50:
            row = QHBoxLayout()
            row.addWidget(QLabel(f"Docker / WSL  ·  {dmb / 1024:.1f} GB"), 1)
            if self.app_mode == "dev":
                row.addWidget(QLabel("protected in Dev mode", objectName="tiny"))
            else:
                self.docker_btn = button("Stop Docker", self.docker_click, name="danger")
                row.addWidget(self.docker_btn)
            v.addLayout(row)

        btns = QHBoxLayout()
        btns.addStretch()
        btns.addWidget(button("Cancel", self.rest))
        self.close_btn = button("", self.close_selected, "Close selected apps", "accent")
        btns.addWidget(self.close_btn)
        v.addLayout(btns)
        self.update_close_btn()

        old = self.pages["clean"]
        self.stack.replaceWidget(old, page)
        old.deleteLater()
        self.pages["clean"] = page
        self.clean_extra = (26 if others else 0) + (36 if dmb > 50 else 0)
        self.clean_base_rows = max(1, len(safe))
        self.clean_size = (460, self.clean_height(self.clean_base_rows))
        self.go("clean")

    def clean_height(self, rows):
        return min(440, 112 + 40 * rows + self.clean_extra)

    def add_clean_row(self, layout, a):
        row = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(0)
        cb = QCheckBox(a["name"])
        cb.setChecked(ram.suggested(a))
        cb.toggled.connect(self.update_close_btn)
        why = QLabel(ram.reason(a), objectName="tiny")
        why.setStyleSheet("padding-left: 27px;")  # line up under the app name, past the checkbox
        col.addWidget(cb)
        col.addWidget(why)
        row.addLayout(col, 1)
        row.addWidget(QLabel(f"{a['mb']:.0f} MB", objectName="sub"), 0, Qt.AlignTop)
        layout.addLayout(row)
        self.clean_rows.append((cb, a))

    def toggle_more(self):
        show = not self.more_rows.isVisible()
        self.more_rows.setVisible(show)
        self.more_btn.setText(f"Hide the other {self.more_count} ▾" if show else f"Show {self.more_count} more ▸")
        rows = self.clean_base_rows + (self.more_count if show else 0)
        self.clean_size = (460, self.clean_height(rows))
        self.go("clean")

    def update_close_btn(self):
        sel = [a for cb, a in self.clean_rows if cb.isChecked()]
        gb = sum(a["mb"] for a in sel) / 1024
        self.close_btn.setText(f"Close {len(sel)}  ·  {gb:.1f} GB")
        self.close_btn.setEnabled(bool(sel))

    def close_selected(self):
        self.start_close([a for cb, a in self.clean_rows if cb.isChecked()])

    def start_close(self, apps):
        self.alert_timer.stop()
        self.set_busy()
        self.show_toast(I_CHECK, f"Closing {len(apps)} apps…", ms=60000)

        mode = self.app_mode

        def work():
            freed, failed = 0.0, []
            try:
                freed, failed = ram.close_apps(apps)
            except Exception as e:
                log_errors(type(e), e, e.__traceback__)
            finally:  # always report back, so the popup can never get stuck
                done = len(apps) - len(failed)
                self.usage.log("clean_done", apps=[a["name"] for a in apps], gb=round(freed, 2), mode=mode,
                               failed=failed)
                text = f"Closed {done} apps · {freed:.1f} GB freed"
                if failed:
                    text += f" · {len(failed)} need admin ({', '.join(failed[:2])})"
                self.bridge.done.emit(I_CHECK, text)
        threading.Thread(target=work, daemon=True).start()

    def set_busy(self):
        """Busy with a background job. A safety timer frees the island if the job never reports back."""
        self.busy = True
        self.busy_token = token = object()
        QTimer.singleShot(150 * 1000, lambda: self.busy_timeout(token))

    def busy_timeout(self, token):
        if self.busy and self.busy_token is token:
            self.work_done(I_WARN, "That took too long — some apps may still be running")

    def docker_click(self):
        if not self.docker_confirm:  # two-click confirm
            self.docker_confirm = True
            self.docker_btn.setText("Containers will stop — click again")
            return
        self.set_busy()
        self.show_toast(I_DOCKER, "Stopping Docker…", ms=120000)

        def work():
            freed = 0.0
            try:
                freed = ram.stop_docker()
            except Exception as e:
                log_errors(type(e), e, e.__traceback__)
            finally:
                self.usage.log("docker_stop", gb=round(freed, 2))
                self.bridge.done.emit(I_DOCKER, f"Docker stopped · {freed:.1f} GB freed")
        threading.Thread(target=work, daemon=True).start()

    def work_done(self, icon, text):
        self.busy = False
        self.snooze_until = time.time() + 120  # don't alert again right away
        self.show_toast(icon, text, ms=3500)


def log_errors(kind, value, tb):
    """pythonw has no console, so write crashes to halo.log."""
    import traceback
    with open(os.path.join(settings.DATA, "halo.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "".join(traceback.format_exception(kind, value, tb)))


def main():
    sys.excepthook = log_errors
    threading.excepthook = lambda a: log_errors(a.exc_type, a.exc_value, a.exc_traceback)  # background jobs too
    import faulthandler  # native crashes (inside Qt/ctypes) also go to halo.log
    faulthandler.enable(open(os.path.join(settings.DATA, "halo.log"), "a", encoding="utf-8"), all_threads=True)
    # Only one island at a time.
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\HaloDhanushMutex")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    cfg = settings.load()
    if cfg["start_with_windows"] and (os.path.exists(settings.STARTUP_LNK) or not settings.startup_registered()):
        try:
            settings.set_startup(True)  # also moves old Startup-folder installs to the faster logon task
        except Exception as e:
            log_errors(type(e), e, e.__traceback__)
    island = Island()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
