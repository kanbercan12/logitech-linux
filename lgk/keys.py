"""Tuş adları ve farenin hafızasına yazılan tuş kombinasyonları."""
from evdev import ecodes

ALIASES = {"ctrl": "leftctrl", "shift": "leftshift", "alt": "leftalt", "meta": "leftmeta",
           "super": "leftmeta", "win": "leftmeta", "altgr": "rightalt"}


def key_code(name: str) -> int:
    name = name.strip().lower()
    name = ALIASES.get(name, name)
    code = ecodes.ecodes.get("KEY_" + name.upper())
    if code is None:
        raise ValueError(f"Bilinmeyen tuş: {name}")
    return code


def key_name(code: int) -> str:
    names = ecodes.KEY.get(code) or ecodes.BTN.get(code) or str(code)
    if not isinstance(names, str):
        names = names[0]
    return names.removeprefix("KEY_").lower()


def combo_macro(text: str) -> list[list[int]]:
    """"ctrl+v" -> libratbag makro olayları (1 bas, 2 bırak)."""
    codes = [key_code(p) for p in text.split("+") if p.strip()]
    if not codes:
        raise ValueError("Tuş yazılmadı")
    return [[1, c] for c in codes] + [[2, c] for c in reversed(codes)]


def macro_text(events: list) -> str:
    return "+".join(key_name(code) for kind, code in events if kind == 1)
