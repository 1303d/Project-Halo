# Extras: brightness, battery, PC stats (CPU/RAM/GPU), Caps Lock.
import ctypes, threading
import psutil


class BrightnessWatcher(threading.Thread):
    """Waits for Windows' 'brightness changed' event for the laptop panel and calls
    on_change(percent, panel_maker) at once — instant, and no polling.
    panel_maker is the 3-letter display maker code (e.g. 'BOE'), to find the right screen."""

    def __init__(self, on_change):
        super().__init__(daemon=True)
        self.on_change = on_change
        self.ok = False  # True once the event subscription is running

    def run(self):
        try:
            import comtypes, comtypes.client
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            wmi = comtypes.client.CoGetObject("winmgmts:root\\wmi")
            events = wmi.ExecNotificationQuery("SELECT * FROM WmiMonitorBrightnessEvent")
            self.ok = True
            while True:
                ev = events.NextEvent(-1)  # blocks until the brightness changes
                instance = str(ev.Properties_["InstanceName"].Value or "")  # DISPLAY\BOE0C1D\...
                parts = instance.split("\\")
                maker = parts[1][:3] if len(parts) > 1 else ""
                self.on_change(int(ev.Properties_["Brightness"].Value), maker)
        except Exception:
            self.ok = False  # no laptop panel / WMI events unavailable: Halo falls back to polling


class Extras:
    def __init__(self):
        self._wmi = None
        self._gpu = None
        try:
            import comtypes.client
            self._wmi = comtypes.client.CoGetObject("winmgmts:root\\wmi")
        except Exception:
            pass
        try:
            import pynvml
            pynvml.nvmlInit()
            self._nv = pynvml
            self._gpu = pynvml.nvmlDeviceGetHandleByIndex(0)
        except Exception:
            self._gpu = None
        psutil.cpu_percent(None)  # first call primes the counter

    def brightness(self):
        """Laptop screen brightness 0-100, or None (no laptop screen / not supported)."""
        if not self._wmi:
            return None
        try:
            for o in self._wmi.ExecQuery("SELECT CurrentBrightness FROM WmiMonitorBrightness"):
                return int(o.Properties_["CurrentBrightness"].Value)
        except Exception:
            return None

    @staticmethod
    def battery():
        """(percent, plugged_in) or None on a desktop PC."""
        b = psutil.sensors_battery()
        return (round(b.percent), bool(b.power_plugged)) if b else None

    def stats(self):
        """dict with cpu, ram, gpu, gpu_temp (gpu values may be None)."""
        s = {"cpu": round(psutil.cpu_percent(None)), "ram": round(psutil.virtual_memory().percent),
             "gpu": None, "gpu_temp": None}
        if self._gpu:
            try:
                s["gpu"] = self._nv.nvmlDeviceGetUtilizationRates(self._gpu).gpu
                s["gpu_temp"] = self._nv.nvmlDeviceGetTemperature(self._gpu, 0)
            except Exception:
                pass
        return s

    @staticmethod
    def caps_on():
        return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)
