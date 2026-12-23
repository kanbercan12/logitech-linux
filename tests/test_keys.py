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


def test_text_color_readable_on_light_and_dark():
    from lgk.gui.widgets import text_on
    assert text_on((0, 255, 255)) == "black" and text_on((0, 255, 0)) == "black"
    assert text_on((0, 0, 255)) == "white" and text_on((0, 0, 0)) == "white"
