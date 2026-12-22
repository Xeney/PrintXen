import shutil
import sys
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import flet_build


def test_android_pyproject_bundles_timiniprint_without_pypdfium2(tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    shutil.copy2(ROOT / "pyproject.toml", pyproject)
    flet_build._rewrite_pyproject_for_android(pyproject)
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert not any("timini-print" in dep for dep in deps)
    assert any(dep.startswith("Pillow") for dep in deps)
    for expected in ("bleak", "crc8", "packaging", "pyserial", "platformdirs"):
        assert any(dep.startswith(expected) for dep in deps), expected
    # Flet metadata (Android permissions, app entry point) is preserved.
    assert data["tool"]["flet"]["android"]["permission"]["android.permission.BLUETOOTH_SCAN"] is True
    assert data["tool"]["flet"]["app"]["module"] == "main"


def test_find_artifact_prefers_matching_name(tmp_path, monkeypatch):
    (tmp_path / "build" / "apk").mkdir(parents=True)
    (tmp_path / "build" / "apk" / "app-debug.apk").write_bytes(b"debug")
    (tmp_path / "build" / "apk" / "app-release.apk").write_bytes(b"release")
    monkeypatch.setattr(flet_build, "ROOT", tmp_path)
    found = flet_build.find_artifact("build/apk/*.apk", prefer="release")
    assert found is not None and found.name == "app-release.apk"
    assert flet_build.find_artifact("build/nothing/*.apk") is None
