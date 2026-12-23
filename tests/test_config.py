from lgk import config


def test_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    config.save("a", {"x": 1})
    assert config.load("a", {}) == {"x": 1}


def test_corrupt_file_is_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    d = tmp_path / "logitech-kontrol"
    d.mkdir()
    (d / "a.json").write_text("{")
    assert config.load("a", {"x": 0}) == {"x": 0}
    assert (d / "a.json.bozuk").exists()
