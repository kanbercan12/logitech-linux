from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from lgk.gui import client


class ProfileTab(QWidget):
    def __init__(self):
        super().__init__()
        self.data = {"profiles": {}, "current": "", "default": "", "seen": []}
        layout = QVBoxLayout(self)
        intro = QLabel("Fare, klavye, kulaklık ve makro atamalarını istediğin gibi ayarla, sonra burada "
                       "bir adla kaydet. Uygulama adı eklersen o uygulama öne gelince profil kendiliğinden açılır.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.list = QListWidget()
        self.list.currentTextChanged.connect(self.show_profile)
        layout.addWidget(self.list)
        form = QFormLayout()
        self.name = QLineEdit()
        form.addRow("Ad", self.name)
        self.apps = QLineEdit()
        self.apps.setPlaceholderText("virgülle ayır, örn. steam_app_730, firefox")
        form.addRow("Uygulamalar", self.apps)
        self.seen = QComboBox()
        self.seen.textActivated.connect(self.add_app)
        form.addRow("Son açılanlardan ekle", self.seen)
        self.default = QCheckBox("Varsayılan (eşleşen uygulama yokken bu açılsın)")
        form.addRow("", self.default)
        layout.addLayout(form)
        row = QHBoxLayout()
        for text, slot in (("Şu anki ayarlarla kaydet", self.save), ("Etkinleştir", self.activate), ("Sil", self.delete)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        layout.addLayout(row)

    def refresh(self):
        client.call("profile.list", ok=self.load, parent=self)

    def load(self, data):
        self.data = data
        keep = self.name.text()
        self.list.clear()
        self.list.addItems(sorted(data["profiles"]))
        self.seen.clear()
        self.seen.addItem("Seç…")
        self.seen.addItems(data["seen"])
        for i in range(self.list.count()):
            if self.list.item(i).text() == (keep or data["current"]):
                self.list.setCurrentRow(i)

    def show_profile(self, name):
        profile = self.data["profiles"].get(name)
        if profile:
            self.name.setText(name)
            self.apps.setText(", ".join(profile["apps"]))
            self.default.setChecked(self.data["default"] == name)

    def add_app(self, app):
        if self.seen.currentIndex() > 0:
            apps = [a.strip() for a in self.apps.text().split(",") if a.strip()]
            self.apps.setText(", ".join(dict.fromkeys([*apps, app])))

    def save(self):
        client.call("profile.save", {"name": self.name.text(), "apps": self.apps.text().split(","),
                                     "default": self.default.isChecked()},
                    lambda _: self.refresh(), parent=self)

    def activate(self):
        def done(errors):
            if errors:
                QMessageBox.warning(self, "Logitech Kontrol", "\n".join(errors))
            self.refresh()
        client.call("profile.activate", {"name": self.name.text().strip()}, done, parent=self)

    def delete(self):
        client.call("profile.delete", {"name": self.name.text().strip()},
                    lambda _: (self.name.clear(), self.apps.clear(), self.refresh()), parent=self)
