import types

from printxen import app as app_module


def test_dropzone_enabled_only_in_built_bundles_or_by_override(monkeypatch):
    monkeypatch.setattr(app_module, "Dropzone", object())
    for name in ("FLET_APP_STORAGE_DATA", "FLET_APP_STORAGE_CACHE", "PRINTXEN_DROPZONE"):
        monkeypatch.delenv(name, raising=False)
    # Development desktop client: no storage env vars, extension not compiled in.
    assert app_module.dropzone_supported() is False
    # Built bundles (serious_python) provide the app storage folders.
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", r"C:\Users\x\AppData\Local\PrintXen")
    assert app_module.dropzone_supported() is True
    monkeypatch.setenv("PRINTXEN_DROPZONE", "0")
    assert app_module.dropzone_supported() is False
    monkeypatch.delenv("FLET_APP_STORAGE_DATA")
    monkeypatch.setenv("PRINTXEN_DROPZONE", "1")
    assert app_module.dropzone_supported() is True
    monkeypatch.delenv("PRINTXEN_DROPZONE")
    monkeypatch.setattr(app_module, "Dropzone", None)
    assert app_module.dropzone_supported() is False


class _DroppedFile:
    def __init__(self, name, path):
        self.name = name
        self.path = path


def test_dropped_files_use_first_supported_path(tmp_path):
    app = app_module.PrintXenApp.__new__(app_module.PrintXenApp)
    app._printing = False
    app._preview_panel = None
    app._drag_active = True
    loaded = []
    toasts = []
    app.load_file = loaded.append
    app._show_toast = lambda text, kind="info": toasts.append((text, kind))
    app._t = lambda key, **kw: key
    app._refresh_view = lambda: None
    app._run_task = lambda coro: coro.close()

    photo = tmp_path / "photo.png"
    photo.write_bytes(b"x")
    notes = tmp_path / "notes.txt"
    notes.write_text("hello", encoding="utf-8")
    event = types.SimpleNamespace(files=[_DroppedFile("photo.png", str(photo)), _DroppedFile("notes.txt", str(notes))])
    app._on_files_dropped(event)
    assert loaded == [str(photo)]
    assert toasts == []
    assert app._drag_active is False

    loaded.clear()
    app._on_files_dropped(types.SimpleNamespace(files=[_DroppedFile("virus.exe", str(tmp_path / "virus.exe"))]))
    assert loaded == [] and toasts and toasts[-1] == ("file.unsupported", "error")
