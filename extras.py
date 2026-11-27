# Extras: brightness, battery, PC stats (CPU/RAM/GPU), Caps Lock.
import ctypes
import psutil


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
