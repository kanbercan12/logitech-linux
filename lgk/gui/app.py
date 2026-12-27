"""Ana pencere: solda cihazlar ve bölümler, sağda sekmeler; tepsi simgesi."""
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QListWidget, QMainWindow,
                               QMenu, QScrollArea, QStackedWidget, QSystemTrayIcon, QWidget)

from lgk.gui.audio_tab import AudioTab
from lgk.gui.keyboard_tab import KeyboardTab
from lgk.gui.macro_tab import MacroTab
from lgk.gui.mouse_tab import MouseTab
from lgk.gui.profile_tab import ProfileTab
from lgk.gui import client
from lgk import ipc
from lgk.gui.widgets import WheelGuard

DEVICE_PAGES = {"mouse": ("Fare", MouseTab), "keyboard": ("Klavye", KeyboardTab), "audio": ("Kulaklık", AudioTab)}
PAGES = [("Makrolar", MacroTab), ("Profiller", ProfileTab)]


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Logitech Kontrol")
        self.resize(1100, 720)
        root = QWidget()
        layout = QHBoxLayout(root)
        self.menu = QListWidget()
        self.menu.setFixedWidth(230)
        # uzun cihaz adları kesilmesin, alt satıra insin
        self.menu.setWordWrap(True)
        self.menu.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.menu.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.menu.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        layout.addWidget(self.menu)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.pages = {}  # anahtar -> (sayfa, kaydırma alanı)
        self.devices = None
        self.first = True  # henüz hiç cihaz görülmedi
        self.menu.currentRowChanged.connect(self.show_page)
        self.build([])
        self.timer = QTimer(self)  # takılan/çıkan cihazlar listeye yansısın
        self.timer.timeout.connect(self.scan)
        self.timer.start(3000)
        self.scan()

    def scan(self):
        client.call("devices.list", ok=self.build, fail=lambda _: None)

    def build(self, devices):
        if devices == self.devices:
            return
        self.devices = devices
        item = self.menu.currentItem()
        selected = item.data(Qt.ItemDataRole.UserRole) if item else None
        entries = []
        for d in devices:
            title, cls = DEVICE_PAGES[d["kind"]]
            entries.append((d["id"], f"{title}\n{d['name'].removeprefix('Logitech ')}",
                            lambda c=cls, i=d["id"]: c(i)))
        entries += [(title, title, cls) for title, cls in PAGES]
        self.menu.blockSignals(True)
        self.menu.clear()
        for key, text, make in entries:
            if key not in self.pages:
                page = make()
                area = QScrollArea()
                area.setWidgetResizable(True)
                area.setWidget(page)
                self.stack.addWidget(area)
                self.pages[key] = (page, area)
            self.menu.addItem(text)
            row = self.menu.item(self.menu.count() - 1)
            row.setData(Qt.ItemDataRole.UserRole, key)
            row.setToolTip(text)
        keys = [key for key, _, _ in entries]
        # ilk cihaz listesi gelince seçim ilk cihaza geçsin
        if selected in keys and not (selected == PAGES[0][0] and self.first and devices):
            self.menu.setCurrentRow(keys.index(selected))
            self.menu.blockSignals(False)
        else:
            self.menu.setCurrentRow(-1)
            self.menu.blockSignals(False)
            self.menu.setCurrentRow(0)
        self.first = self.first and not devices

    def show_page(self, row: int):
        item = self.menu.item(row)
        if not item:
            return
        page, area = self.pages[item.data(Qt.ItemDataRole.UserRole)]
        self.stack.setCurrentWidget(area)
        page.refresh()

    def open(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.show_page(self.menu.currentRow())


def main() -> int:
    app = QApplication(sys.argv)
    guard = WheelGuard(app)
    app.installEventFilter(guard)
    app.setApplicationName("Logitech Kontrol")
    app.setDesktopFileName("logitech-kontrol")
    app.setQuitOnLastWindowClosed(not QSystemTrayIcon.isSystemTrayAvailable())
    window = Window()
    tray = QSystemTrayIcon(QIcon.fromTheme("input-gaming"), app)
    menu = QMenu()
    for text, slot in (("Aç", window.open), ("Çıkış", app.quit)):
        action = QAction(text, menu)
        action.triggered.connect(slot)
        menu.addAction(action)
    profiles = menu.addMenu("Profil")

    def fill():
        profiles.clear()
        try:
            data = ipc.request(ipc.socket_path(), "profile.list", timeout=2)
        except ipc.IpcError as e:
            profiles.addAction(str(e)).setEnabled(False)
            return
        for name in sorted(data["profiles"]):
            action = profiles.addAction(name)
            action.setCheckable(True)
            action.setChecked(name == data["current"])
            action.triggered.connect(lambda _, n=name: client.call("profile.activate", {"name": n}))

    menu.aboutToShow.connect(fill)
    fill()
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: reason == QSystemTrayIcon.ActivationReason.Trigger and window.open())
    tray.show()
    if "--tepsi" not in sys.argv:
        window.open()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
