"""Ana pencere: solda cihazlar ve bölümler, sağda sekmeler; tepsi simgesi."""
import sys

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QListWidget, QMainWindow,
                               QMenu, QScrollArea, QStackedWidget, QSystemTrayIcon, QWidget)

from lgk.gui.audio_tab import AudioTab
from lgk.gui.keyboard_tab import KeyboardTab
from lgk.gui.macro_tab import MacroTab
from lgk.gui.mouse_tab import MouseTab
from lgk.gui.profile_tab import ProfileTab
from lgk.gui import client
from lgk import ipc
from lgk.gui.widgets import WheelGuard

PAGES = [("Fare", MouseTab), ("Klavye", KeyboardTab), ("Kulaklık", AudioTab), ("Makrolar", MacroTab), ("Profiller", ProfileTab)]


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Logitech Kontrol")
        self.resize(1100, 720)
        root = QWidget()
        layout = QHBoxLayout(root)
        self.menu = QListWidget()
        self.menu.setFixedWidth(170)
        self.stack = QStackedWidget()
        layout.addWidget(self.menu)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.pages = []
        for title, cls in PAGES:
            page = cls()
            self.pages.append(page)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setWidget(page)
            self.menu.addItem(title)
            self.stack.addWidget(area)
        if not PAGES:
            self.stack.addWidget(QLabel("Henüz bölüm yok"))
        self.menu.currentRowChanged.connect(self.show_page)
        self.menu.setCurrentRow(0)

    def show_page(self, row: int):
        self.stack.setCurrentIndex(row)
        if 0 <= row < len(self.pages):
            self.pages[row].refresh()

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
