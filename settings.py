# Settings: config.json load/save, the settings window, Start-with-Windows shortcut, Docker memory cap.
import json, os, sys
from PySide6.QtWidgets import (QDialog, QFormLayout, QSpinBox, QCheckBox, QComboBox, QPlainTextEdit,
                               QDialogButtonBox, QPushButton, QMessageBox, QApplication)

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "config.json")
STARTUP_LNK = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\Halo.lnk")
WSLCONFIG = os.path.join(os.path.expanduser("~"), ".wslconfig")

DEFAULTS = {
    "screen": -1,                # -1 = follow the mouse, 0 = main screen, 1.. = other screens
    "alert_threshold": 80,       # RAM % that triggers the alert
    "alert_seconds": 30,         # RAM must stay high this long
    "snooze_minutes": 15,
    "stats_pill_in_game": False, # keep a tiny CPU/GPU/RAM pill visible while gaming
    "glass": True,               # see-through blurred background (iOS-style glass)
    "record_usage": True,        # local usage log (usage.jsonl) to improve Halo; never sent anywhere
    "start_with_windows": True,
    # Apps the cleaner never suggests (process names, without .exe)
    "protected": ["claude", "brave", "explorer", "WindowsTerminal", "Code", "NVIDIA Overlay",
                  "nvcontainer", "NVDisplay.Container", "SecurityHealthSystray", "RtkAudUService64",
                  "ShellExperienceHost", "TextInputHost"],
    # App shortcuts: name | target (exe path, command, or shell: link)
    "shortcuts": [
        ["Brave", r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"],
        ["Spotify", r"shell:AppsFolder\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"],
        ["Calculator", r"C:\Windows\System32\calc.exe"],
        ["Files", r"C:\Windows\explorer.exe"],
    ],
}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        save(cfg)
    except Exception:
        pass
    return cfg


def save(cfg):
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def set_startup(on):
    """Create/remove the Startup-folder shortcut that runs the island with pythonw (no console)."""
    if not on:
        if os.path.exists(STARTUP_LNK):
            os.remove(STARTUP_LNK)
        return
    import comtypes.client
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    lnk = comtypes.client.CreateObject("WScript.Shell", dynamic=True).CreateShortcut(STARTUP_LNK)
    lnk.TargetPath = pythonw
    lnk.Arguments = f'"{os.path.join(HERE, "run_halo.pyw")}"'  # watchdog restarts it after a crash
    lnk.WorkingDirectory = HERE
    lnk.Save()


class SettingsDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Halo settings")
        self.setMinimumWidth(460)
        form = QFormLayout(self)

        self.screen = QComboBox()
        self.screen.addItem("Follow mouse (screen you're using)")
        for i, s in enumerate(QApplication.screens()):
            g = s.geometry()
            self.screen.addItem(f"{'Main' if s == QApplication.primaryScreen() else 'Screen'} {i}  ({g.width()}x{g.height()})")
        self.screen.setCurrentIndex(min(cfg["screen"] + 1, self.screen.count() - 1))
        form.addRow("Show island on", self.screen)

        self.threshold = QSpinBox(minimum=30, maximum=99, suffix=" %", value=cfg["alert_threshold"])
        form.addRow("RAM alert at", self.threshold)
        self.seconds = QSpinBox(minimum=5, maximum=600, suffix=" s", value=cfg["alert_seconds"])
        form.addRow("…when high for", self.seconds)
        self.snooze = QSpinBox(minimum=1, maximum=240, suffix=" min", value=cfg["snooze_minutes"])
        form.addRow("'Not now' snoozes for", self.snooze)

        self.pill = QCheckBox("Show tiny CPU/GPU/RAM pill while gaming", checked=cfg["stats_pill_in_game"])
        form.addRow(self.pill)
        self.glass = QCheckBox("Glass effect (hides the island from screenshots)", checked=cfg.get("glass", True))
        form.addRow(self.glass)
        self.usage = QCheckBox("Record usage on this PC (usage.jsonl, never sent anywhere)",
                               checked=cfg.get("record_usage", True))
        form.addRow(self.usage)
        self.startup = QCheckBox("Start with Windows", checked=cfg["start_with_windows"])
        form.addRow(self.startup)

        self.protected = QPlainTextEdit("\n".join(cfg["protected"]))
        self.protected.setFixedHeight(110)
        form.addRow("Never close\n(one per line)", self.protected)
        self.shortcuts = QPlainTextEdit("\n".join(f"{n} | {t}" for n, t in cfg["shortcuts"]))
        self.shortcuts.setFixedHeight(90)
        form.addRow("Shortcuts\n(name | path)", self.shortcuts)

        dock = QPushButton("Limit Docker RAM to 6 GB…")
        dock.clicked.connect(self.docker_cap)
        form.addRow(dock)
        quit_btn = QPushButton("Quit Halo")
        quit_btn.clicked.connect(QApplication.quit)
        form.addRow(quit_btn)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)

    def accept(self):
        c = self.cfg
        c["screen"] = self.screen.currentIndex() - 1
        c["alert_threshold"] = self.threshold.value()
        c["alert_seconds"] = self.seconds.value()
        c["snooze_minutes"] = self.snooze.value()
        c["stats_pill_in_game"] = self.pill.isChecked()
        c["glass"] = self.glass.isChecked()
        c["record_usage"] = self.usage.isChecked()
        c["start_with_windows"] = self.startup.isChecked()
        c["protected"] = [l.strip() for l in self.protected.toPlainText().splitlines() if l.strip()]
        c["shortcuts"] = [[p.strip() for p in l.split("|", 1)]
                          for l in self.shortcuts.toPlainText().splitlines() if "|" in l]
        save(c)
        set_startup(c["start_with_windows"])
        super().accept()

    def docker_cap(self):
        if os.path.exists(WSLCONFIG):
            QMessageBox.information(self, "Docker RAM",
                                    f"You already have {WSLCONFIG}.\nOpen it in Notepad and set:\n\n"
                                    "[wsl2]\nmemory=6GB\n\n[experimental]\nautoMemoryReclaim=dropcache")
            return
        ok = QMessageBox.question(self, "Docker RAM",
                                  "Create C:\\Users\\<you>\\.wslconfig with:\n\n[wsl2]\nmemory=6GB\n\n"
                                  "[experimental]\nautoMemoryReclaim=dropcache\n\n"
                                  "Docker/WSL will use max 6 GB and give back unused RAM.\n"
                                  "It takes effect after Docker restarts (or 'wsl --shutdown').")
        if ok == QMessageBox.Yes:
            with open(WSLCONFIG, "w", encoding="utf-8") as f:
                f.write("[wsl2]\nmemory=6GB\n\n[experimental]\nautoMemoryReclaim=dropcache\n")
            QMessageBox.information(self, "Docker RAM", "Done. Restart Docker to apply it.")
