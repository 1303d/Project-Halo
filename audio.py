# Volume, mute, sound level (for the visualizer) and mic mute, via Windows Core Audio.
# COM objects are created with QueryInterface (proper reference counting) and only re-created when the
# default device changes. (cast() + re-creating them every few seconds caused double-free crashes.)
import comtypes
from comtypes import CLSCTX_ALL
from pycaw.pycaw import IMMDeviceEnumerator, IAudioEndpointVolume, IAudioMeterInformation
from pycaw.constants import CLSID_MMDeviceEnumerator

from pycaw.api.mmdeviceapi.depend import PROPERTYKEY

E_RENDER, E_CAPTURE, E_MULTIMEDIA = 0, 1, 1


def _pkey(fmtid, pid):
    k = PROPERTYKEY()
    k.fmtid = comtypes.GUID(fmtid)
    k.pid = pid
    return k


PK_NAME = _pkey("{a45c254e-df1c-4efd-8020-67d146a850e0}", 14)        # "Headphones (Chu2 DSP)"
PK_ENUMERATOR = _pkey("{a45c254e-df1c-4efd-8020-67d146a850e0}", 24)  # "USB", "HDAUDIO", "BTHENUM", ...


class Audio:
    def __init__(self):
        self.vol = self.meter = self.mic = None
        self.spk_id = self.mic_id = None
        try:
            self.enum = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator,
                                                  comtypes.CLSCTX_INPROC_SERVER)
        except Exception:
            self.enum = None
        self.refresh()

    def _default(self, flow):
        try:
            dev = self.enum.GetDefaultAudioEndpoint(flow, E_MULTIMEDIA)
            return dev, dev.GetId()
        except Exception:
            return None, None

    def refresh(self):
        """Re-read the default speaker/mic, only if it changed (e.g. headphones connected)."""
        if not self.enum:
            return
        dev, did = self._default(E_RENDER)
        if did != self.spk_id:
            self.spk_id = did
            try:
                self.vol = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
                self.meter = dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None).QueryInterface(IAudioMeterInformation)
            except Exception:
                self.vol = self.meter = None
        dev, did = self._default(E_CAPTURE)
        if did != self.mic_id:
            self.mic_id = did
            try:
                self.mic = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
            except Exception:
                self.mic = None

    def endpoints(self):
        """Active wired/USB audio devices: {id: (flow, name)}. Bluetooth is skipped (the Bluetooth
        watcher already shows those, with battery %)."""
        out = {}
        if not self.enum:
            return out
        for flow in (E_RENDER, E_CAPTURE):
            try:
                col = self.enum.EnumAudioEndpoints(flow, 1)  # 1 = DEVICE_STATE_ACTIVE
                for i in range(col.GetCount()):
                    dev = col.Item(i)
                    store = dev.OpenPropertyStore(0)
                    try:
                        enumerator = str(store.GetValue(PK_ENUMERATOR).GetValue() or "")
                    except Exception:
                        enumerator = ""
                    if enumerator.upper().startswith("BTH"):
                        continue
                    out[dev.GetId()] = (flow, str(store.GetValue(PK_NAME).GetValue()))
            except Exception:
                pass
        return out

    def volume(self):
        try:
            return round(self.vol.GetMasterVolumeLevelScalar() * 100)
        except Exception:
            return None

    def muted(self):
        try:
            return bool(self.vol.GetMute())
        except Exception:
            return False

    def set_volume(self, pct):
        try:
            self.vol.SetMasterVolumeLevelScalar(max(0, min(100, pct)) / 100, None)
            if pct > 0 and self.muted():
                self.vol.SetMute(0, None)
        except Exception:
            pass

    def toggle_mute(self):
        try:
            self.vol.SetMute(0 if self.muted() else 1, None)
        except Exception:
            pass

    def peak(self):
        try:
            return float(self.meter.GetPeakValue())
        except Exception:
            return 0.0

    def mic_muted(self):
        try:
            return bool(self.mic.GetMute())
        except Exception:
            return None
