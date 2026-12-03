from camera_shot_counter import profiles


def test_builtin_profiles_load():
    names = {p.name for p in profiles.load_profiles()}
    assert {'Canon EOS R50 V', 'Canon PowerShot G3'} <= names


def test_match_by_model_then_usb_id():
    loaded = profiles.load_profiles()
    assert profiles.match(loaded, None, None, 'canon eos r50 v').name == 'Canon EOS R50 V'
    assert profiles.match(loaded, 0x04A9, 0x306F, '').name == 'Canon PowerShot G3'
    assert profiles.match(loaded, 0x1234, 0x5678, 'Some Camera') is None


def test_user_profiles_take_precedence(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path))
    monkeypatch.setenv('APPDATA', str(tmp_path))
    folder = profiles.user_profile_dir()
    folder.mkdir(parents=True)
    (folder / 'my-g3.toml').write_text(
        'name = "My G3"\nmodels = ["Canon PowerShot G3"]\n[[method]]\ntype = "file_numbering"\n',
        encoding='utf-8')
    (folder / 'broken.toml').write_text('name = ', encoding='utf-8')
    errors: list[str] = []
    loaded = profiles.load_profiles(errors)
    assert profiles.match(loaded, None, None, 'Canon PowerShot G3').name == 'My G3'
    assert len(errors) == 1 and 'broken.toml' in errors[0]
