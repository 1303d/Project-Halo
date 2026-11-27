# Device connect/disconnect events (Bluetooth, any USB device, USB drives) and Bluetooth on/off.
import asyncio, socket, time
import psutil
from PySide6.QtCore import QObject, Signal

BATTERY_KEY = "{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2"  # Windows' Bluetooth battery property
USB_IFACE = "{A5DCBF10-6530-11D2-901F-00C04FB951ED}"       # every USB device exposes this interface
USB_SELECTOR = (f'System.Devices.InterfaceClassGuid:="{USB_IFACE}" AND '
                'System.Devices.InterfaceEnabled:=System.StructuredQueryType.Boolean#True')
HOST = socket.gethostname().lower()
BT_GONE_SECONDS = 8   # a Bluetooth device must be gone this long before "disconnected" shows
BT_COOLDOWN = 60      # at most one "connected" popup per device per minute

# Segoe Fluent Icons glyphs
USB, DRIVE, BT = "", "", ""


def icon_for(name, default=BT):
    n = name.lower()
    if any(k in n for k in ("controller", "xbox", "gamepad", "dualsense")):
        return ""
    if any(k in n for k in ("airpods", "buds", "momentum", "headphone", "headset", "earbuds", "wh-", "dsp", "dac")):
        return ""
    if any(k in n for k in ("keyboard", "aula", "keychron")):
        return ""
    if any(k in n for k in ("mouse", "receiver", "dongle")):
        return ""
    if any(k in n for k in ("phone", "iphone", "android", "galaxy", "pixel")):
        return ""
    return default


class Devices(QObject):
    event = Signal(str, str)   # icon, text
    bluetooth = Signal(bool)   # Bluetooth radio on/off

    def __init__(self, runner):
        super().__init__()
        runner.submit(self._poll())

    def _bluetooth_changes(self, bt_now, t):
        """Debounced Bluetooth popups. Low-energy devices (keyboards, mice) drop the link when idle and
        reconnect on the next keypress; the query also fails now and then. So:
        - 'disconnected' only after the device has been gone for BT_GONE_SECONDS
        - coming back within that time = a flicker: no popup at all
        - at most one 'connected' popup per device per BT_COOLDOWN seconds"""
        if self.bt_shown is None:  # first round only learns what is already connected
            self.bt_shown = dict(bt_now)
            return
        for k, (name, bat) in bt_now.items():
            self.bt_gone.pop(k, None)  # back (or never left)
            if k not in self.bt_shown:
                self.bt_shown[k] = (name, bat)
                if t - self.bt_last.get(k, float("-inf")) >= BT_COOLDOWN:
                    self.bt_last[k] = t
                    self.bt_silent.discard(k)
                    extra = f"  ·  {bat}%" if bat is not None else ""
                    self.event.emit(icon_for(name), f"{name} connected{extra}")
                else:
                    self.bt_silent.add(k)  # muted reconnect -> its next disconnect is muted too
        for k in list(self.bt_shown.keys() - bt_now.keys()):
            first = self.bt_gone.setdefault(k, t)
            if t - first >= BT_GONE_SECONDS:
                name, _ = self.bt_shown.pop(k)
                del self.bt_gone[k]
                if k in self.bt_silent:
                    self.bt_silent.discard(k)
                else:
                    self.event.emit(icon_for(name), f"{name} disconnected")

    async def _poll(self):
        known = None
        pending = []  # USB events held a moment, so a USB drive can be merged with its drive letter
        self.bt_shown, self.bt_gone, self.bt_last, self.bt_silent = None, {}, {}, set()
        bt_on = None
        tick = 0
        while True:
            now = {}
            try:
                self._bluetooth_changes(await self._bluetooth_devices(), time.time())
            except Exception:
                pass  # a failed query is not a disconnect
            try:
                now.update(await self._usb_devices())
            except Exception:
                if known:
                    now.update({k: v for k, v in known.items() if k.startswith("usbdev:")})
            for part in psutil.disk_partitions(all=False):
                if "removable" in part.opts:
                    now["drive:" + part.mountpoint] = (part.mountpoint.rstrip("\\"), None)

            if known is not None:  # first round only learns what is already connected
                t = time.time()
                changes = [(k, now[k], "connected") for k in now.keys() - known.keys()] + \
                          [(k, known[k], "disconnected") for k in known.keys() - now.keys()]
                for k, (name, bat), what in changes:
                    if k.startswith("usbdev:"):
                        pending.append((t, name, what))
                for k, (letter, _), what in changes:
                    if k.startswith("drive:"):
                        match = next((p for p in reversed(pending) if p[2] == what), None)  # newest USB device
                        if match:  # USB stick: one popup with its name and drive letter
                            pending.remove(match)
                            self.event.emit(DRIVE, f"{match[1]} ({letter}) {what}")
                        else:
                            self.event.emit(DRIVE, f"Drive {letter} {what}")
                for p in [p for p in pending if t - p[0] >= 3]:  # not a drive: show it on its own
                    pending.remove(p)
                    self.event.emit(icon_for(p[1], USB), f"{p[1]} {p[2]}")
            known = now

            if tick % 3 == 0:
                try:
                    on = await self._bt_radio_on()
                    if on != bt_on:
                        bt_on = on
                        self.bluetooth.emit(on)
                except Exception:
                    pass
            tick += 1
            await asyncio.sleep(1)

    @staticmethod
    async def _usb_devices():
        """Every plugged-in USB device by its friendly name (built-in laptop parts are skipped)."""
        from winrt.windows.devices.enumeration import DeviceInformation
        found = {}
        for di in await DeviceInformation.find_all_async(USB_SELECTOR, []):
            name = di.name or ""
            low = name.lower()
            if not name or low.startswith(HOST) or "hub" in low:
                continue
            found["usbdev:" + di.id] = (name, None)
        return found

    @staticmethod
    async def _bluetooth_devices():
        from winrt.windows.devices.enumeration import DeviceInformation
        from winrt.windows.devices.bluetooth import BluetoothDevice, BluetoothLEDevice, BluetoothConnectionStatus
        found = {}
        for cls in (BluetoothDevice, BluetoothLEDevice):
            sel = cls.get_device_selector_from_connection_status(BluetoothConnectionStatus.CONNECTED)
            for di in await DeviceInformation.find_all_async(sel, [BATTERY_KEY]):
                if not (di.name or "").strip():
                    continue  # nameless BLE gadgets nearby blink in and out every minute; nothing useful to show
                bat = None
                try:
                    v = di.properties.lookup(BATTERY_KEY)
                    bat = int(v) if v is not None else None
                except Exception:
                    pass
                key = "bt:" + di.name  # same device can appear as Classic + LE; key by name
                if key not in found or found[key][1] is None:
                    found[key] = (di.name, bat)
        return found

    @staticmethod
    async def _bt_radio_on():
        from winrt.windows.devices.radios import Radio, RadioKind, RadioState
        for r in await Radio.get_radios_async():
            if r.kind == RadioKind.BLUETOOTH:
                return r.state == RadioState.ON
        return False
