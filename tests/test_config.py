from printxen.config import AppConfig, load_config, save_config


def test_defaults_and_normalization():
    assert AppConfig().theme == "dark"
    config = AppConfig(
        language="EN-us",
        theme="LIGHT",
        blackening=99,
        feed_padding=-5,
        brightness=-999,
        contrast=999,
        sharpness=400,
        gamma=999,
        black_point=-5,
        white_point=999,
        pdf_gap_mm=100,
        text_columns=999,
        paper_preset_key="",
    ).normalized()
    assert config.language == "en"
    assert config.theme == "light"
    assert config.blackening == 5
    assert config.feed_padding == 0
    assert AppConfig(theme="weird").normalized().theme == "dark"
    assert config.brightness == -50
    assert config.contrast == 50
    assert config.sharpness == 100
    assert config.gamma == 50
    assert config.black_point == 0
    assert config.white_point == 60
    assert config.pdf_gap_mm == 30
    assert config.text_columns == 80
    assert config.paper_preset_key is None


def test_save_load_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    config = AppConfig(
        language="en",
        theme="light",
        model_key="phomemo_m02",
        image_mode="bayer_8",
        blackening=4,
        brightness=12,
        contrast=-8,
        sharpness=35,
        gamma=-15,
        black_point=10,
        white_point=20,
        invert=True,
        paper_preset_key="plain_384r",
    )
    save_config(config, path)
    loaded = load_config(path)
    assert loaded.language == "en"
    assert loaded.theme == "light"
    assert loaded.model_key == "phomemo_m02"
    assert loaded.image_mode == "bayer_8"
    assert loaded.blackening == 4
    assert loaded.brightness == 12
    assert loaded.contrast == -8
    assert loaded.sharpness == 35
    assert loaded.gamma == -15
    assert loaded.black_point == 10
    assert loaded.white_point == 20
    assert loaded.invert is True
    assert loaded.paper_preset_key == "plain_384r"


def test_runtime_config_dir_override(tmp_path, monkeypatch):
    from printxen import config as config_module

    monkeypatch.delenv("PRINTXEN_CONFIG_DIR", raising=False)
    try:
        config_module.set_config_dir(tmp_path)
        assert config_module.default_config_path() == tmp_path / "settings.json"
        save_config(AppConfig(language="en", theme="light"))
        loaded = load_config()
        assert loaded.language == "en" and loaded.theme == "light"
    finally:
        config_module.set_config_dir(None)
    monkeypatch.setenv("PRINTXEN_CONFIG_DIR", str(tmp_path / "env"))
    config_module.set_config_dir(tmp_path / "ignored")
    assert config_module.default_config_path() == tmp_path / "env" / "settings.json"
    config_module.set_config_dir(None)


def test_invalid_config_falls_back(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    loaded = load_config(path)
    assert loaded.language == "ru"
    assert loaded.model_key == "gt01"
    missing = load_config(tmp_path / "nope.json")
    assert missing.model_key == "gt01"
