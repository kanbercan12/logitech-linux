"""Servis çağrılarını arayüzü dondurmadan yapar."""
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import QMessageBox

from lgk import ipc

_pool = QThreadPool()
_pool.setMaxThreadCount(1)  # istekler sırayla gitsin
_alive = set()


class _Signals(QObject):
    done = Signal(object, object)


class _Job(QRunnable):
    def __init__(self, cmd, args):
        super().__init__()
        self.cmd, self.args, self.signals = cmd, args, _Signals()

    def run(self):
        try:
            self.signals.done.emit(ipc.request(ipc.socket_path(), self.cmd, self.args), None)
        except Exception as e:
            self.signals.done.emit(None, str(e))


def call(cmd, args=None, ok=None, fail=None, parent=None):
    job = _Job(cmd, args or {})
    signals = job.signals
    _alive.add(signals)

    def finish(data, error):
        _alive.discard(signals)
        if error is None:
            if ok:
                ok(data)
        elif fail:
            fail(error)
        else:
            QMessageBox.warning(parent, "Logitech Kontrol", error)

    signals.done.connect(finish)
    _pool.start(job)
