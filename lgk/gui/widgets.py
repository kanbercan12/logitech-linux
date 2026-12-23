from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractSpinBox, QColorDialog, QComboBox, QPushButton, QSlider
from PySide6.QtCore import QEvent, QObject, Qt, Signal


def text_on(rgb) -> str:
    """Zemin rengine göre okunur yazı rengi (algılanan parlaklık)."""
    r, g, b = rgb
    return "black" if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "white"


class WheelGuard(QObject):
    """Sayfayı kaydırırken tekerlek ayar değiştirmesin; olay üstteki kaydırma alanına geçer."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel and isinstance(obj, (QComboBox, QAbstractSpinBox, QSlider)):
            event.ignore()
            return True
        return False


class ColorButton(QPushButton):
    changed = Signal(list)

    def __init__(self, rgb=(0, 255, 255)):
        super().__init__()
        self.set(rgb)
        self.clicked.connect(self.pick)

    def set(self, rgb):
        self.rgb = list(rgb)
        color = QColor(*self.rgb)
        text = text_on(self.rgb)
        self.setText(color.name())
        self.setStyleSheet(f"background:{color.name()};color:{text};padding:4px 12px")

    def pick(self):
        color = QColorDialog.getColor(QColor(*self.rgb), self, "Renk seç")
        if color.isValid():
            self.set([color.red(), color.green(), color.blue()])
            self.changed.emit(self.rgb)


def slider(low, high, value=0, vertical=False):
    s = QSlider(Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal)
    s.setRange(low, high)
    s.setValue(value)
    return s


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())
