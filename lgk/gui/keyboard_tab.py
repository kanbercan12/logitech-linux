from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from lgk.gui import client
from lgk.gui.widgets import ColorButton, clear, slider, text_on

MODES = {"Direct": "Tuş tuş boyama", "Off": "Kapalı", "Static": "Sabit renk", "Breathing": "Nefes",
         "Spectrum Cycle": "Renk döngüsü", "Color Wave": "Renk dalgası", "Ripple": "Dalgalanma"}
ROW_STARTS = {"Key: Escape", "Key: `", "Key: Tab", "Key: Caps Lock", "Key: Left Shift", "Key: Left Control"}
SHORT = {"Print Screen": "PrtSc", "Scroll Lock": "ScrLk", "Pause/Break": "Pause",
         "Caps Lock Indicator": "⇪ ışığı", "Game Mode Indicator": "Oyun ışığı",
         "Backspace": "⌫", "Left Shift": "Shift", "Right Shift": "Shift", "Left Control": "Ctrl",
         "Right Control": "Ctrl", "Left Windows": "Super", "Left Alt": "Alt", "Right Alt": "AltGr",
         "Right Fn": "Fn", "Up Arrow": "↑", "Down Arrow": "↓", "Left Arrow": "←",
         "Right Arrow": "→", "Page Up": "PgUp", "Page Down": "PgDn", "Num Lock": "Num"}


def label(led: str) -> str:
    name = led.removeprefix("Key: ").replace("Number Pad ", "Np")
    return SHORT.get(name, name).replace("&", "&&")


class KeyboardTab(QWidget):
    def __init__(self, device="keyboard"):
        super().__init__()
        self.device = device
        self.layout_ = QVBoxLayout(self)
        self.painted = {}

    def refresh(self):
        client.call("device.state", {"id": self.device}, self.load, self.message)

    def message(self, text):
        clear(self.layout_)
        out = QLabel(text)
        out.setWordWrap(True)
        self.layout_.addWidget(out)
        self.layout_.addStretch()

    def load(self, state):
        if not state["connected"]:
            return self.message(state["error"] or "Klavye bağlı değil")
        clear(self.layout_)
        caps, s = state["caps"], state["settings"]
        self.painted = dict(s["keys"])

        form = QFormLayout()
        self.mode = QComboBox()
        for m in caps["modes"]:
            self.mode.addItem(MODES.get(m, m), m.lower())
        self.mode.setCurrentIndex(max(0, self.mode.findData(s["mode"].lower())))
        form.addRow("Efekt", self.mode)
        self.color = ColorButton(s["color"])
        self.color.changed.connect(lambda _: self.paint_all())
        form.addRow("Renk", self.color)
        self.brightness = slider(0, 100, s["brightness"])
        form.addRow("Parlaklık", self.brightness)
        self.speed = slider(0, 100, s["speed"])
        form.addRow("Efekt hızı", self.speed)
        self.layout_.addLayout(form)

        box = QGroupBox("Tuş tuş boyama: boya rengini seç, tuşlara tıkla (sağdaki düğme boyayı siler)")
        rows = QVBoxLayout(box)
        tools = QHBoxLayout()
        self.brush = ColorButton((255, 0, 0))
        erase = QPushButton("Boyayı temizle")
        erase.clicked.connect(self.erase)
        tools.addWidget(QLabel("Boya rengi"))
        tools.addWidget(self.brush)
        tools.addWidget(erase)
        tools.addStretch()
        rows.addLayout(tools)
        self.keys, row = {}, None
        for led in caps["leds"]:
            if row is None or led in ROW_STARTS:
                row = QHBoxLayout()
                row.setSpacing(2)
                rows.addLayout(row)
            key = QPushButton(label(led))
            key.setMinimumWidth(30)
            key.clicked.connect(lambda _, k=led: self.paint(k))
            self.keys[led] = key
            row.addWidget(key)
        self.layout_.addWidget(box)
        self.paint_all()

        apply = QPushButton("Klavyeye uygula")
        apply.clicked.connect(self.apply)
        self.layout_.addWidget(apply)
        self.layout_.addStretch()

    def paint_one(self, led):
        rgb = self.painted.get(led, self.color.rgb)
        color, text = QColor(*rgb), text_on(rgb)
        self.keys[led].setStyleSheet(f"background:{color.name()};color:{text};padding:6px 2px")

    def paint_all(self):
        for led in self.keys:
            self.paint_one(led)

    def paint(self, led):
        self.painted[led] = list(self.brush.rgb)
        self.paint_one(led)
        self.mode.setCurrentIndex(self.mode.findData("direct"))

    def erase(self):
        self.painted = {}
        self.paint_all()

    def apply(self):
        settings = {"mode": self.mode.currentData(), "color": self.color.rgb,
                    "brightness": self.brightness.value(), "speed": self.speed.value(),
                    "keys": self.painted}
        client.call("device.apply", {"id": self.device, "settings": settings}, parent=self)
