"""~/.config/logitech-kontrol altında JSON ayarlar."""
import copy
import json
import os
from pathlib import Path


def directory() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "logitech-kontrol"


def load(name: str, default: dict, valid=None) -> dict:
    path = directory() / f"{name}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or (valid and not valid(data)):
            raise ValueError("beklenen yapıda değil")
        return data
    except FileNotFoundError:
        pass
    except (ValueError, UnicodeDecodeError):
        path.replace(path.with_name(path.name + ".bozuk"))
    return copy.deepcopy(default)


def save(name: str, data: dict) -> None:
    path = directory() / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
