from evdev import ecodes
from PySide6.QtWidgets import (QComboBox, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from lgk import keys
from lgk.gui import client

REPEATS = [("Bir kez", "once"), ("Basılı tuttukça", "hold"), ("Bas: başla / bas: dur", "toggle")]
SOURCES = [("Fare: orta tık", ecodes.BTN_MIDDLE), ("Fare: yan tuş (geri)", ecodes.BTN_SIDE),
           ("Fare: yan tuş (ileri)", ecodes.BTN_EXTRA), ("Fare: sağ tık", ecodes.BTN_RIGHT)]


def source_label(code: int) -> str:
    return next((t for t, c in SOURCES if c == code), f"Tuş: {keys.key_name(code)}")


class MacroTab(QWidget):
    def __init__(self):
        super().__init__()
        self.data = {"macros": {}, "bindings": {}}
        self.steps = []
        layout = QVBoxLayout(self)

        box = QGroupBox("Makrolar")
        inner = QVBoxLayout(box)
        top = QHBoxLayout()
        self.saved = QComboBox()
        self.saved.textActivated.connect(self.open)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Makro adı")
        self.repeat = QComboBox()
        for text, value in REPEATS:
            self.repeat.addItem(text, value)
        for w in (self.saved, self.name, self.repeat):
            top.addWidget(w)
        inner.addLayout(top)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Tuş", "Hareket", "Sonraki adıma kadar (ms)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(220)
        inner.addWidget(self.table)
        buttons = QHBoxLayout()
        self.record = QPushButton("Kayda başla")
        self.record.setCheckable(True)
        self.record.clicked.connect(self.toggle_record)
        buttons.addWidget(self.record)
        for text, slot in (("Kombinasyon ekle", self.add_combo), ("Adımı sil", self.remove_step),
                           ("Kaydet", self.save), ("Makroyu sil", self.delete)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        inner.addLayout(buttons)
        inner.addWidget(QLabel("Kayıt Logitech klavye ve farenin tuşlarını alır (sol tık hariç)."))
        layout.addWidget(box)

        box = QGroupBox("Atamalar (program çalışırken geçerli)")
        inner = QVBoxLayout(box)
        self.bound = QTableWidget(0, 2)
        self.bound.setHorizontalHeaderLabels(["Tuş", "Ne yapar"])
        self.bound.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.bound.setMinimumHeight(160)
        inner.addWidget(self.bound)
        row = QHBoxLayout()
        self.source = QComboBox()
        self.source.setEditable(True)
        self.source.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for text, code in SOURCES:
            self.source.addItem(text, code)
        self.source.setCurrentIndex(-1)
        self.source.lineEdit().setPlaceholderText("Kaynak: listeden seç ya da tuş adı yaz (f1, capslock)")
        self.target = QComboBox()
        row.addWidget(self.source, 2)
        row.addWidget(self.target, 1)
        for text, slot in (("Ata", self.bind), ("Seçili atamayı kaldır", self.unbind)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        inner.addLayout(row)
        layout.addWidget(box)

    def warn(self, text):
        QMessageBox.warning(self, "Logitech Kontrol", text)

    def refresh(self):
        client.call("macro.list", ok=self.load, parent=self)

    def load(self, data):
        self.data = data
        self.saved.clear()
        self.saved.addItem("Yeni makro…")
        self.saved.addItems(sorted(data["macros"]))
        self.target.clear()
        for name in sorted(data["macros"]):
            self.target.addItem(f"Makro: {name}", {"type": "macro", "name": name})
        self.target.addItem("Başka tuş…", {"type": "key"})
        self.target.addItem("Hiçbir şey yapmasın", {"type": "none"})
        self.bound.setRowCount(len(data["bindings"]))
        for row, (code, b) in enumerate(data["bindings"].items()):
            what = (f"Makro: {b['name']}" if b["type"] == "macro"
                    else f"Tuş: {keys.key_name(b['code'])}" if b["type"] == "key" else "Kapalı")
            item = QTableWidgetItem(source_label(int(code)))
            item.setData(256, code)
            self.bound.setItem(row, 0, item)
            self.bound.setItem(row, 1, QTableWidgetItem(what))

    def open(self, name):
        m = self.data["macros"].get(name)
        self.name.setText(m["name"] if m else "")
        self.repeat.setCurrentIndex(self.repeat.findData(m["repeat"]) if m else 0)
        self.show_steps(m["steps"] if m else [])

    def show_steps(self, steps):
        self.steps = [dict(s) for s in steps]
        self.table.setRowCount(len(self.steps))
        for row, s in enumerate(self.steps):
            self.table.setItem(row, 0, QTableWidgetItem(keys.key_name(s["code"])))
            self.table.setItem(row, 1, QTableWidgetItem("Bas" if s["down"] else "Bırak"))
            delay = QSpinBox()
            delay.setRange(0, 60000)
            delay.setValue(s["delay_ms"])
            self.table.setCellWidget(row, 2, delay)

    def current_steps(self):
        return [{**s, "delay_ms": self.table.cellWidget(i, 2).value()} for i, s in enumerate(self.steps)]

    def toggle_record(self, on):
        self.record.setText("Kaydı bitir" if on else "Kayda başla")
        if on:
            client.call("macro.record_start", parent=self)
        else:
            client.call("macro.record_stop", ok=self.show_steps, parent=self)

    def add_combo(self):
        text, ok = QInputDialog.getText(self, "Kombinasyon", "Örnek: ctrl+c")
        if not ok:
            return
        try:
            events = keys.combo_macro(text)
        except ValueError as e:
            return self.warn(str(e))
        self.show_steps(self.current_steps() + [
            {"code": c, "down": kind == 1, "delay_ms": 20} for kind, c in events])

    def remove_step(self):
        steps = self.current_steps()
        if 0 <= self.table.currentRow() < len(steps):
            del steps[self.table.currentRow()]
            self.show_steps(steps)

    def save(self):
        macro = {"name": self.name.text().strip(), "repeat": self.repeat.currentData(),
                 "steps": self.current_steps()}
        client.call("macro.save", {"macro": macro}, lambda _: self.refresh(), parent=self)

    def delete(self):
        client.call("macro.delete", {"name": self.name.text().strip()},
                    lambda _: (self.open(""), self.refresh()), parent=self)

    def send_bindings(self, bindings):
        client.call("macro.bind", {"bindings": bindings}, lambda _: self.refresh(), parent=self)

    def bind(self):
        try:
            text = self.source.currentText()
            index = self.source.findText(text)
            code = self.source.itemData(index) if index >= 0 else keys.key_code(text)
            binding = dict(self.target.currentData())
            if binding["type"] == "key":
                name, ok = QInputDialog.getText(self, "Başka tuş", "Tuş adı (örnek: esc, leftctrl)")
                if not ok:
                    return
                binding["code"] = keys.key_code(name)
        except ValueError as e:
            return self.warn(str(e))
        self.send_bindings({**self.data["bindings"], str(code): binding})

    def unbind(self):
        item = self.bound.item(self.bound.currentRow(), 0)
        if item:
            self.send_bindings({c: b for c, b in self.data["bindings"].items() if c != item.data(256)})
