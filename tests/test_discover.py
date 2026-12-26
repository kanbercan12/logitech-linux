import asyncio

from lgk.devices.discover import Found, headsets, scan_inputs
from lgk.devices.registry import Registry

KEY_A_SPACE = (1 << 30) | (1 << 57)
BTN_LEFT = 1 << 0x110


def inp(root, n, name, product, key=0, rel=0, vendor="046d"):
    d = root / f"event{n}" / "device"
    (d / "id").mkdir(parents=True)
    (d / "capabilities").mkdir()
    (d / "id" / "vendor").write_text(vendor + "\n")
    (d / "id" / "product").write_text(product + "\n")
    (d / "name").write_text(name + "\n")
    words = [f"{(key >> s) & (2**64 - 1):x}" for s in range(320, -1, -64)]
    (d / "capabilities" / "key").write_text(" ".join(words))
    (d / "capabilities" / "rel").write_text(f"{rel:x}")


def test_mouse_keyboard_interface_is_not_a_keyboard(tmp_path):
    inp(tmp_path, 0, "Logitech G502 HERO Gaming Mouse", "c08b", BTN_LEFT, 3)
    inp(tmp_path, 1, "Logitech G502 HERO Gaming Mouse Keyboard", "c08b", KEY_A_SPACE)
    inp(tmp_path, 2, "Logitech G Pro Keyboard", "c339", KEY_A_SPACE)
    inp(tmp_path, 3, "Logitech G Pro Keyboard Keyboard", "c339", KEY_A_SPACE)
    inp(tmp_path, 4, "Other Keyboard", "0001", KEY_A_SPACE, vendor="1234")
    inp(tmp_path, 5, "Logitech G432 Gaming Headset", "0a9c", 1 << 115)
    assert scan_inputs(tmp_path) == [
        Found("keyboard", "c339", "Logitech G Pro Keyboard"),
        Found("mouse", "c08b", "Logitech G502 HERO Gaming Mouse")]


def test_keyboard_with_touchpad_is_both(tmp_path):
    inp(tmp_path, 0, "Logitech K400 Plus", "404d", KEY_A_SPACE | BTN_LEFT, 3)
    assert [f.kind for f in scan_inputs(tmp_path)] == ["keyboard", "mouse"]


def pw(id, product, factor, vendor="0x046d", sink=True):
    out = [{"id": id, "type": "PipeWire:Interface:Device", "info": {"props": {
        "device.vendor.id": vendor, "device.product.id": "0x" + product,
        "device.form-factor": factor, "device.description": f"D{product}"}}}]
    if sink:
        out.append({"id": id + 1, "type": "PipeWire:Interface:Node", "info": {"props": {
            "media.class": "Audio/Sink", "node.name": f"sink{product}", "device.id": id}}})
    return out


def test_headsets_skip_webcams_speakers_and_other_vendors():
    dump = (pw(1, "0a9c", "headset") + pw(3, "0825", "webcam", sink=False)
            + pw(5, "0a1b", "speaker") + pw(7, "1111", "headset", vendor="0x1234"))
    assert headsets(dump) == [Found("audio", "0a9c", "D0a9c")]


def test_registry_keeps_unplugged_devices_and_survives_missing_backends(tmp_path):
    inp(tmp_path, 0, "Logitech G Pro Mouse", "c088", BTN_LEFT, 3)
    dump = []

    async def run(args):
        if args[0] == "pw-dump":
            import json
            return json.dumps(dump)
        raise OSError("yok")

    reg = Registry(run, None, None, root=tmp_path)
    dump += pw(1, "0a9c", "headset") + pw(3, "0ab5", "headset")
    asyncio.run(reg.refresh())
    assert sorted(reg.devices) == ["audio:0a9c", "audio:0ab5", "mouse:c088"]
    a, b = reg.devices["audio:0a9c"], reg.devices["audio:0ab5"]
    assert not set(a.nodes.values()) & set(b.nodes.values())
    dump.clear()
    asyncio.run(reg.refresh())
    assert reg.devices["audio:0a9c"] is a and not a.present()
    assert reg.devices["mouse:c088"].present()
