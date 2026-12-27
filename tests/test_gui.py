import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from lgk.gui import app as gui


class Page(gui.QWidget):
    def __init__(self, *_):
        super().__init__()

    def refresh(self):
        pass


def test_long_device_name_wraps_instead_of_being_cut(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(gui.client, "call", lambda *a, **k: None)
    monkeypatch.setattr(gui, "DEVICE_PAGES", {"keyboard": ("Klavye", Page)})
    monkeypatch.setattr(gui, "PAGES", [("Makrolar", Page)])
    window = gui.Window()
    window.build([{"id": "k", "kind": "keyboard", "name": "Logitech G512 RGB MECHANICAL GAMING KEYBOARD"}])
    window.show()
    app.processEvents()

    menu = window.menu
    assert menu.horizontalScrollBar().maximum() == 0
    long_row = menu.visualItemRect(menu.item(0))
    assert long_row.right() <= menu.viewport().width()
    assert long_row.height() >= 3 * menu.fontMetrics().height()  # "Klavye" + ad en az iki satır
    window.close()
