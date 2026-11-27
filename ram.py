# RAM monitor, background-app list, mode detection, and closing logic.
import os, ctypes, subprocess, shutil, time
from ctypes import wintypes
import psutil

user32 = ctypes.WinDLL("user32", use_last_error=True)
# Exact types for every Windows call (HWND/HMONITOR are pointers; wrong types can crash Python).
_H = wintypes.HWND
user32.GetForegroundWindow.restype = _H
user32.GetWindowThreadProcessId.argtypes = [_H, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetClassNameW.argtypes = [_H, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [_H, ctypes.c_void_p]
user32.MonitorFromWindow.argtypes = [_H, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
user32.IsWindowVisible.argtypes = [_H]
user32.GetWindow.argtypes = [_H, wintypes.UINT]
user32.GetWindow.restype = _H
user32.GetWindowTextLengthW.argtypes = [_H]
user32.PostMessageW.argtypes = [_H, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, _H, wintypes.LPARAM)
user32.EnumWindows.argtypes = [_ENUMPROC, wintypes.LPARAM]
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW for subprocess
ME = os.getpid()
WINDIR = os.environ.get("SystemRoot", r"C:\Windows").lower() + "\\"
try:
    USER = psutil.Process().username()
except Exception:
    USER = None

DOCKER = {"docker desktop", "com.docker.backend", "com.docker.build", "com.docker.dev-envs",
          "vmmemwsl", "vmmem", "docker", "docker-sandbox"}
LAUNCHERS = {"steam", "steamwebhelper", "epicgameslauncher", "epicwebhelper", "eadesktop"}
DEV_TOOLS = {"claude", "code", "windowsterminal", "wt", "powershell", "pwsh", "cmd", "node",
             "openconsole", "wsl", "wslhost", "wslservice", "conhost"}
NOT_GAMES = {"brave", "chrome", "msedge", "firefox", "opera", "vlc", "mpv", "mpc-hc64",
             "explorer", "claude", "code", "applicationframehost", "wallpaper64", "wallpaper32"}
GAME_PATH_HINTS = ("steamapps", "epic games", "ea games", "riot games", "xboxgames", "\\games\\")


def short(name):
    """'Discord.exe' -> 'discord' (used to compare names)."""
    name = (name or "").lower()
    return name[:-4] if name.endswith(".exe") else name


def ram_percent():
    return psutil.virtual_memory().percent


def free_gb():
    return psutil.virtual_memory().available / 1024 ** 3


# ---------- windows helpers ----------
class _RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


class _MONINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", wintypes.DWORD)]


def _pid_of(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def foreground():
    """Returns (pid, short name, exe path, is_fullscreen) for the window in front."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None, "", "", False
    pid = _pid_of(hwnd)
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return pid, "explorer", "", False
    try:
        p = psutil.Process(pid)
        name, path = short(p.name()), (p.exe() or "")
    except Exception:
        name, path = "", ""
    r = _RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    mi = _MONINFO()
    mi.cbSize = ctypes.sizeof(_MONINFO)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
    m = mi.rcMonitor
    full = r.l <= m.l and r.t <= m.t and r.r >= m.r and r.b >= m.b
    return pid, name, path, full


def windowed_pids():
    """PIDs that have a visible top-level window (Task Manager's 'Apps')."""
    pids = set()

    @_ENUMPROC
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4) and user32.GetWindowTextLengthW(hwnd):
            pids.add(_pid_of(hwnd))
        return True

    user32.EnumWindows(cb, 0)
    return pids


def _post_close(pids):
    """Politely ask windows of these PIDs to close (like clicking X)."""
    @_ENUMPROC
    def cb(hwnd, _):
        if _pid_of(hwnd) in pids and user32.IsWindowVisible(hwnd):
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        return True

    user32.EnumWindows(cb, 0)


# ---------- mode detection ----------
def running_names():
    out = set()
    for p in psutil.process_iter(["name"]):
        out.add(short(p.info["name"]))
    return out


def detect_mode(fg, names):
    """'game', 'dev' or 'normal'. fg = foreground() result."""
    pid, name, path, full = fg
    lp = path.lower()
    if name and name not in NOT_GAMES and pid != ME:
        if any(h in lp for h in GAME_PATH_HINTS):
            return "game"
        try:
            parent = short(psutil.Process(pid).parent().name())
        except Exception:
            parent = ""
        if parent in LAUNCHERS or (full and not lp.startswith(WINDIR)):
            return "game"
    if names & DOCKER and names & DEV_TOOLS:
        return "dev"
    return "normal"


def protected_for(mode, base, fg_name):
    prot = {short(n) for n in base} | {"python", "pythonw", fg_name}
    if mode == "game":
        prot |= {"steam", "steamwebhelper", "discord", "gameoverlayui", "gamebar", "xboxpcapp"}
    elif mode == "dev":
        prot |= DEV_TOOLS | DOCKER
    return prot


# ---------- background-app scan ----------
# What an app is, and whether it is safe to close while it has no window.
KINDS = {
    "steam": ("game launcher", True), "steamwebhelper": ("game launcher", True),
    "epicgameslauncher": ("game launcher", True), "epicwebhelper": ("game launcher", True),
    "eadesktop": ("game launcher", True), "eabackgroundservice": ("game launcher", True),
    "riotclientservices": ("game launcher", True), "battle.net": ("game launcher", True),
    "discord": ("chat", True), "whatsapp": ("chat", True), "whatsapp.root": ("chat", True),
    "ms-teams": ("chat", True), "teams": ("chat", True), "slack": ("chat", True), "telegram": ("chat", True),
    "spotify": ("music", True), "msedge": ("browser in background", True), "opera": ("browser", True),
    "opera_gx_splash": ("browser", True), "adobecollabsync": ("updater", True), "adobearm": ("updater", True),
    "microsoftstartfeedprovider": ("widgets news feed", True), "razerappengine": ("peripheral app", True),
    "spotifylauncher": ("music", True), "phoneexperiencehost": ("Phone Link", True),
    "wallpaper64": ("live wallpaper · closing it stops it", False),
    "wallpaper32": ("live wallpaper · closing it stops it", False),
    "tabtip": ("touch keyboard (Windows)", False),
    "onedrive": ("cloud sync · may be uploading", False), "googledrivefs": ("cloud sync · may be uploading", False),
    "dropbox": ("cloud sync · may be uploading", False),
    "msedgewebview2": ("helper used by other apps", False),
    "lenovo legion toolkit": ("hardware utility", False), "lenovolegiontoolkit": ("hardware utility", False),
    "translucenttb": ("taskbar tweak", False), "snippingtool": ("screenshot tool", False),
}
IDLE_CPU_SECONDS_PER_HOUR = 30  # barely used the CPU since it started


def scan(protected, min_mb=30):
    """User apps (not Windows system), grouped by name. Safe-to-close apps first, then biggest first.
    Each item: {'name', 'pids', 'mb', 'windowed', 'kind', 'safe', 'idle', 'hours'}."""
    wins = windowed_pids()
    me_parent = psutil.Process(ME).ppid()
    groups = {}
    now = time.time()
    for p in psutil.process_iter(["pid", "name", "exe", "username", "memory_info", "create_time", "cpu_times"]):
        i = p.info
        n = short(i["name"])
        if i["pid"] in (0, 4, ME, me_parent) or n in protected or n in DOCKER:
            continue
        exe = (i["exe"] or "").lower()
        if not exe or exe.startswith(WINDIR) or (USER and i["username"] != USER):
            continue  # system process or another user's process
        mem = i["memory_info"].rss if i["memory_info"] else 0
        g = groups.setdefault(n, {"name": i["name"][:-4] if i["name"].lower().endswith(".exe") else i["name"],
                                  "pids": [], "mb": 0, "windowed": False, "exe": i["exe"],
                                  "started": now, "cpu": 0.0, "key": n})
        g["pids"].append(i["pid"])
        g["mb"] += mem / 1024 ** 2
        g["windowed"] |= i["pid"] in wins
        g["started"] = min(g["started"], i["create_time"] or now)
        if i["cpu_times"]:
            g["cpu"] += i["cpu_times"].user + i["cpu_times"].system
    apps = []
    for g in groups.values():
        if g["mb"] < min_mb:
            continue
        # unknown apps are never pre-ticked: only close them if you know what they are
        g["kind"], g["safe"] = KINDS.get(g["key"], ("unknown app", False))
        g["hours"] = max(0.0, (now - g["started"]) / 3600)
        g["idle"] = g["hours"] >= 0.25 and g["cpu"] / g["hours"] < IDLE_CPU_SECONDS_PER_HOUR
        apps.append(g)
    return sorted(apps, key=lambda g: (not suggested(g), -g["mb"]))


def suggested(app):
    """Ticked by default: safe kind of app with no open window."""
    return app["safe"] and not app["windowed"]


def reason(app):
    """Short text under the app name: why it is (or isn't) suggested."""
    h = app["hours"]
    age = f"running {h:.0f} h" if h >= 1 else f"running {h * 60:.0f} min"
    parts = [app["kind"], "window open" if app["windowed"] else ("idle" if app["idle"] else "busy"), age]
    return " · ".join(parts)


def docker_mb():
    total = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        if short(p.info["name"]) in DOCKER and p.info["memory_info"]:
            total += p.info["memory_info"].rss
    return total / 1024 ** 2


# ---------- closing ----------
def _alive(p):
    try:
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False  # gone, or we may not even look at it (handled when killing)


def close_apps(apps):
    """Close apps politely, force-close after 3 s. Returns (GB freed, names that could not be closed).
    Each process is handled on its own: one app running as admin must never block the others.
    (psutil.wait_procs raised AccessDenied on such an app and stopped everything.)"""
    before = free_gb()
    name_of = {pid: a["name"] for a in apps for pid in a["pids"]}
    for a in apps:
        if a["name"].lower() == "steam" and a.get("exe"):
            try:
                subprocess.Popen([a["exe"], "-shutdown"], creationflags=NO_WINDOW)
            except Exception:
                pass
    try:
        _post_close(set(name_of))
    except Exception:
        pass
    procs = []
    for pid in name_of:
        try:
            procs.append(psutil.Process(pid))
        except psutil.Error:
            pass
    deadline = time.time() + 3
    while time.time() < deadline and any(_alive(p) for p in procs):
        time.sleep(0.2)
    failed = set()
    for p in procs:
        if not _alive(p):
            continue
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass
        except Exception:
            failed.add(name_of[p.pid])  # usually: the app runs as administrator
    time.sleep(1.5)
    return max(0.0, free_gb() - before), sorted(failed)


def stop_docker():
    """Clean Docker shutdown, then stop the WSL VM. Returns GB freed."""
    before = free_gb()
    docker = shutil.which("docker")
    ok = False
    if docker:
        try:
            ok = subprocess.run([docker, "desktop", "stop"], timeout=90,
                                creationflags=NO_WINDOW, capture_output=True).returncode == 0
        except Exception:
            ok = False
    if not ok:
        for p in psutil.process_iter(["name"]):
            if short(p.info["name"]) in {"docker desktop", "com.docker.backend", "com.docker.build"}:
                try:
                    p.terminate()
                except Exception:
                    pass
        time.sleep(3)
    subprocess.run(["wsl", "--shutdown"], creationflags=NO_WINDOW, capture_output=True)
    time.sleep(2)
    return max(0.0, free_gb() - before)
