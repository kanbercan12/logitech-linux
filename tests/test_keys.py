import pytest
from evdev import ecodes as e
from lgk.keys import combo_macro, macro_text


def test_combo_presses_then_releases_in_reverse():
    c, v = e.KEY_LEFTCTRL, e.KEY_V
    assert combo_macro("ctrl+v") == [[1, c], [1, v], [2, v], [2, c]]
    assert macro_text(combo_macro("ctrl+v")) == "leftctrl+v"


def test_unknown_key():
    with pytest.raises(ValueError):
        combo_macro("ctrl+yok")
