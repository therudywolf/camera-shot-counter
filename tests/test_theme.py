from camera_shot_counter import settings, theme


def test_palettes_define_the_same_colors():
    assert theme.LIGHT.keys() == theme.DARK.keys()


def test_system_preference_never_raises():
    assert isinstance(theme.system_prefers_dark(), bool)


def test_settings_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path))
    monkeypatch.setenv('APPDATA', str(tmp_path))
    assert settings.load() == {}
    settings.save({'theme': 'dark'})
    assert settings.load() == {'theme': 'dark'}
