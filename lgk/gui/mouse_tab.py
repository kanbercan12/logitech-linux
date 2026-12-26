from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QMessageBox, QPushButton, QRadioButton,
                               QSpinBox, QButtonGroup, QVBoxLayout, QWidget)

from lgk import keys
from lgk.gui import client
from lgk.gui.widgets import ColorButton, clear, slider

BUTTONS = ["Sol tık", "Sağ tık", "Orta tık", "Geri (G4)", "İleri (G5)", "Nişancı (G6)",
           "DPI azalt (G7)", "DPI artır (G8)", "Profil (G9)", "Tekerlek sağa", "Tekerlek sola"]
LEDS = ["DPI göstergesi", "Logo"]
MODES = {"off": "Kapalı", "on": "Sabit renk", "cycle": "Renk döngüsü", "breathing": "Nefes"}
S = 0x40000000
ACTIONS = [("Kapalı", "none", None), ("Sol tık", "button", 1), ("Sağ tık", "button", 2),
           ("Orta tık", "button", 3), ("Geri", "button", 4), ("İleri", "button", 5),
           ("Çift tık", "special", S + 1), ("Tekerlek sola", "special", S + 2),
           ("Tekerlek sağa", "special", S + 3), ("Tekerlek yukarı", "special", S + 4),
           ("Tekerlek aşağı", "special", S + 5), ("DPI kademesi döngüsü", "special", S + 7),
           ("DPI artır", "special", S + 9), ("DPI azalt", "special", S + 10),
           ("Nişancı (basılıyken düşük DPI)", "special", S + 11),
           ("Varsayılan DPI", "special", S + 12), ("Sonraki profil", "special", S + 13),
           ("Önceki profil", "special", S + 14), ("İkinci işlev (G-shift)", "special", S + 17)]
CUSTOM = "Tuş kombinasyonu yaz…"


class ActionBox(QComboBox):
    def __init__(self, mapping):
        super().__init__()
        for label, kind, value in ACTIONS:
            self.addItem(label, (kind, value))
        self.addItem(CUSTOM, None)
        self.select(mapping["type"], mapping["value"])
        self.last = self.currentIndex()
        self.activated.connect(self.chosen)

    def select(self, kind, value):
        for i in range(self.count()):
            data = self.itemData(i)
            if data and data[0] == kind and data[1] == value:
                self.setCurrentIndex(i)
                return
        label = (f"Kombinasyon: {keys.macro_text(value)}" if kind == "macro"
                 else f"Tuş: {keys.key_name(value)}" if kind == "key" else f"Özel ({value})")
        self.insertItem(0, label, (kind, value))
        self.setCurrentIndex(0)

    def chosen(self, _):
        if self.currentData() is not None:
            self.last = self.currentIndex()
            return
        text, ok = QInputDialog.getText(self, "Tuş kombinasyonu", "Örnek: ctrl+c, alt+tab, f5")
        if ok:
            try:
                self.select("macro", keys.combo_macro(text))
                self.last = self.currentIndex()
                return
            except ValueError as e:
                QMessageBox.warning(self, "Logitech Kontrol", str(e))
        self.setCurrentIndex(self.last)  # vazgeçildi: önceki atama kalsın

    def mapping(self):
        kind, value = self.currentData()
        return {"type": kind, "value": value}


class MouseTab(QWidget):
    def __init__(self, device="mouse"):
        super().__init__()
        self.device = device
        self.layout_ = QVBoxLayout(self)
        self.state = None

    def refresh(self):
        client.call("device.state", {"id": self.device}, self.load, self.message)

    def message(self, text):
        clear(self.layout_)
        label = QLabel(text)
        label.setWordWrap(True)
        self.layout_.addWidget(label)
        self.layout_.addStretch()

    def load(self, state):
        if not state["connected"]:
            return self.message(state["error"] or "Fare bağlı değil")
        clear(self.layout_)
        self.state, caps, s = state, state["caps"], state["settings"]

        top = QFormLayout()
        self.profile = QComboBox()
        self.profile.addItems([f"Profil {i + 1}" for i in range(caps["profiles"])])
        self.profile.setCurrentIndex(s["profile"])
        self.profile.activated.connect(self.switch_profile)
        top.addRow("Farenin hafızasındaki profil", self.profile)
        self.rate = QComboBox()
        for hz in caps["report_rates"]:
            self.rate.addItem(f"{hz} Hz", hz)
        self.rate.setCurrentIndex(self.rate.findData(s["report_rate"]))
        top.addRow("Tepki hızı", self.rate)
        self.layout_.addLayout(top)

        box = QGroupBox("DPI kademeleri")
        form = QVBoxLayout(box)
        self.dpi, self.active, self.default = [], QButtonGroup(box), QButtonGroup(box)
        for i, level in enumerate(s["dpi"]):
            row = QHBoxLayout()
            enabled = QCheckBox(f"{i + 1}. kademe")
            enabled.setChecked(level["enabled"])
            value = QSpinBox()
            value.setRange(caps["dpi_values"][0], caps["dpi_values"][-1])
            value.setSingleStep(50)
            value.setValue(level["value"])
            row.addWidget(enabled)
            row.addWidget(value)
            for group, key, text in ((self.active, "active_dpi", "Şu an"), (self.default, "default_dpi", "Varsayılan")):
                radio = QRadioButton(text)
                radio.setChecked(s.get(key) == i)
                group.addButton(radio, i)
                row.addWidget(radio)
            row.addStretch()
            form.addLayout(row)
            self.dpi.append((enabled, value))
        self.layout_.addWidget(box)

        box = QGroupBox("Tuşlar")
        form = QFormLayout(box)
        self.buttons = {}
        for key, mapping in s["buttons"].items():
            self.buttons[key] = ActionBox(mapping)
            i = int(key)  # ilk beş tuş her farede aynı; sonrakilerin adı modele göre değişir
            known = i < (len(BUTTONS) if caps.get("model") == "c08b" else 5)
            form.addRow(BUTTONS[i] if known else f"Tuş {i + 1}", self.buttons[key])
        self.layout_.addWidget(box)

        box = QGroupBox("Işıklar")
        form = QFormLayout(box)
        self.leds = {}
        for led in caps["leds"]:
            key = str(led["index"])
            cur = s["leds"][key]
            row = QHBoxLayout()
            mode = QComboBox()
            for m in led["modes"]:
                mode.addItem(MODES[m], m)
            mode.setCurrentIndex(mode.findData(cur["mode"]))
            color = ColorButton(cur["color"])
            bright = slider(0, 255, cur["brightness"])
            duration = QSpinBox()
            duration.setRange(0, 20000)
            duration.setSingleStep(500)
            duration.setSuffix(" ms")
            duration.setValue(cur["duration"])
            for w in (mode, color, QLabel("Parlaklık"), bright, QLabel("Süre"), duration):
                row.addWidget(w)
            known = caps.get("model") == "c08b" and int(key) < len(LEDS)
            form.addRow(LEDS[int(key)] if known else f"Işık {int(key) + 1}", row)
            self.leds[key] = (mode, color, bright, duration)
        self.layout_.addWidget(box)

        apply = QPushButton("Fareye uygula")
        apply.clicked.connect(self.apply)
        self.layout_.addWidget(apply)
        self.layout_.addStretch()

    def switch_profile(self, index):
        client.call("device.apply", {"id": self.device, "settings": {"profile": index}},
                    lambda _: self.refresh(), parent=self)

    def nearest(self, value):
        return min(self.state["caps"]["dpi_values"], key=lambda v: abs(v - value))

    def settings(self):
        out = {
            "profile": self.profile.currentIndex(),
            "report_rate": self.rate.currentData(),
            "dpi": [{"value": self.nearest(v.value()), "enabled": c.isChecked()} for c, v in self.dpi],
            "buttons": {k: box.mapping() for k, box in self.buttons.items()},
            "leds": {k: {"mode": m.currentData(), "color": c.rgb, "brightness": b.value(),
                         "duration": d.value()} for k, (m, c, b, d) in self.leds.items()},
        }
        for key, group in (("active_dpi", self.active), ("default_dpi", self.default)):
            if group.checkedId() >= 0 and group.checkedId() != self.state["settings"].get(key):
                out[key] = group.checkedId()
        return out

    def apply(self):
        client.call("device.apply", {"id": self.device, "settings": self.settings()},
                    lambda _: self.refresh(), parent=self)
