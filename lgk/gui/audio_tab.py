from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from lgk.devices.audio import FREQS
from lgk.gui import client
from lgk.gui.widgets import clear, slider

PRESETS = {"Düz": [0] * 10,
           "Bas güçlü": [6, 5, 4, 2, 0, 0, 0, 0, 0, 0],
           "Oyun (adım sesi)": [-3, -2, -1, 0, 0, 2, 4, 5, 3, 1],
           "Konuşma": [-6, -4, -2, 0, 2, 4, 4, 2, 0, -2],
           "Müzik": [4, 3, 1, 0, -1, 0, 1, 2, 3, 3]}


class AudioTab(QWidget):
    def __init__(self, device="audio"):
        super().__init__()
        self.device = device
        self.layout_ = QVBoxLayout(self)

    def refresh(self):
        client.call("device.state", {"id": self.device}, self.load, self.message)

    def message(self, text):
        clear(self.layout_)
        label = QLabel(text)
        label.setWordWrap(True)
        self.layout_.addWidget(label)
        self.layout_.addStretch()

    def send(self, settings):
        client.call("device.apply", {"id": self.device, "settings": settings}, parent=self)

    def load(self, state):
        if not state["connected"]:
            return self.message(state["error"] or "Kulaklık bağlı değil")
        clear(self.layout_)
        s = state["settings"]

        form = QFormLayout()
        for title, volume, muted in (("Kulaklık sesi", "volume", "muted"), ("Mikrofon", "mic_volume", "mic_muted")):
            row = QHBoxLayout()
            level = slider(0, 100, min(100, s[volume]))
            level.sliderReleased.connect(lambda w=level, k=volume: self.send({k: w.value()}))
            mute = QCheckBox("Sessiz")
            mute.setChecked(s[muted])
            mute.clicked.connect(lambda on, k=muted: self.send({k: on}))
            row.addWidget(level)
            row.addWidget(mute)
            form.addRow(title, row)
        self.layout_.addLayout(form)

        box = QGroupBox("Ekolayzer")
        inner = QVBoxLayout(box)
        self.eq_on = QCheckBox("Ekolayzer açık")
        self.eq_on.setChecked(s["eq_on"])
        preset = QComboBox()
        preset.addItem("Hazır ayar seç…")
        preset.addItems(PRESETS)
        preset.textActivated.connect(self.use_preset)
        top = QHBoxLayout()
        top.addWidget(self.eq_on)
        top.addWidget(preset)
        top.addStretch()
        inner.addLayout(top)
        bands = QHBoxLayout()
        self.bands = []
        for freq, gain in zip(FREQS, s["eq"]):
            column = QVBoxLayout()
            band = slider(-12, 12, int(gain), vertical=True)
            band.setMinimumHeight(160)
            value = QLabel(f"{int(gain):+d}")
            band.valueChanged.connect(lambda v, out=value: out.setText(f"{v:+d}"))
            for w in (value, band, QLabel(f"{freq // 1000}k" if freq >= 1000 else str(freq))):
                column.addWidget(w, alignment=Qt.AlignmentFlag.AlignHCenter)
            bands.addLayout(column)
            self.bands.append(band)
        inner.addLayout(bands)
        self.layout_.addWidget(box)

        self.surround = QCheckBox("Sanal 7.1 surround")
        self.surround.setChecked(s["surround"])
        self.denoise = QCheckBox("Mikrofonda gürültü engelleme")
        self.denoise.setChecked(s["denoise"])
        self.layout_.addWidget(self.surround)
        self.layout_.addWidget(self.denoise)
        apply = QPushButton("Ses efektlerini uygula")
        apply.clicked.connect(lambda: self.send({
            "eq": [b.value() for b in self.bands], "eq_on": self.eq_on.isChecked(),
            "surround": self.surround.isChecked(), "denoise": self.denoise.isChecked()}))
        self.layout_.addWidget(apply)
        self.layout_.addStretch()

    def use_preset(self, name):
        if name in PRESETS:
            for band, gain in zip(self.bands, PRESETS[name]):
                band.setValue(gain)
            self.eq_on.setChecked(True)
