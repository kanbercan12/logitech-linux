"""Takılı Logitech fare, klavye ve kulaklıkları bulur."""
import re
from dataclasses import dataclass
from pathlib import Path

VENDOR = "046d"
KEY_A, KEY_SPACE, BTN_LEFT = 30, 57, 0x110
KEYBOARD_NAME = re.compile(r"keyboard|keys|combo|\bK\d{3}", re.I)


@dataclass(frozen=True)
class Found:
    kind: str  # "mouse" | "keyboard" | "audio"
    product: str
    name: str


def _bits(path: Path) -> int:
    """sysfs yetenek haritası: boşlukla ayrılmış 64 bitlik onaltılık sözcükler, en anlamlısı başta."""
    return int("".join(w.zfill(16) for w in path.read_text().split()) or "0", 16)


def scan_inputs(root="/sys/class/input") -> list[Found]:
    products: dict[str, list] = {}
    for d in Path(root).glob("event*/device"):
        try:
            if (d / "id" / "vendor").read_text().strip() != VENDOR:
                continue
            product = (d / "id" / "product").read_text().strip()
            name = (d / "name").read_text().strip()
            keys, rel = _bits(d / "capabilities" / "key"), _bits(d / "capabilities" / "rel")
        except (OSError, ValueError):
            continue
        products.setdefault(product, []).append((name, keys, rel))
    found = []
    for product, nodes in products.items():
        name = min((n for n, _, _ in nodes), key=len)  # arayüz adları ana adın uzatılmışıdır
        mouse = any(keys >> BTN_LEFT & 1 and rel & 1 for _, keys, rel in nodes)
        keyboard = any(keys >> KEY_A & 1 and keys >> KEY_SPACE & 1 for _, keys, _ in nodes)
        # oyuncu farelerinin makrolar için bir klavye arayüzü de olur; o ayrı klavye değildir
        if keyboard and (not mouse or (KEYBOARD_NAME.search(name) and "mouse" not in name.lower())):
            found.append(Found("keyboard", product, name))
        if mouse:
            found.append(Found("mouse", product, name))
    return sorted(found, key=lambda f: (f.kind, f.product))


def headsets(dump: list) -> list[Found]:
    """PipeWire dökümünden: hoparlörü olan Logitech ses aygıtları (hoparlör ve web kamerası hariç)."""
    props = [(o, (o.get("info") or {}).get("props") or {}) for o in dump]
    sinks = {p.get("device.id") for _, p in props if p.get("media.class") == "Audio/Sink"}
    found = {}
    for o, p in props:
        if (o.get("id") in sinks and str(p.get("device.vendor.id", "")).endswith(VENDOR)
                and p.get("device.form-factor") not in ("speaker", "webcam")):
            product = str(p.get("device.product.id", ""))[-4:]
            found[product] = Found("audio", product, p.get("device.description") or "Logitech kulaklık")
    return sorted(found.values(), key=lambda f: f.product)
