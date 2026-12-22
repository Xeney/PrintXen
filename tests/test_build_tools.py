import shutil
import sys
import tempfile
import uuid
import zipfile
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
    assert not any("printxen-ble" in dep for dep in deps)
    assert any(dep.startswith("Pillow") for dep in deps)
    for expected in ("bleak", "crc8", "packaging", "pyserial", "platformdirs"):
        assert any(dep.startswith(expected) for dep in deps), expected
    # Flet metadata (Android permissions, app entry point) is preserved.
    assert data["tool"]["flet"]["android"]["permission"]["android.permission.BLUETOOTH_SCAN"] is True
    assert data["tool"]["flet"]["app"]["module"] == "main"
    assert "packages" in data["tool"]["flet"]["app"]["exclude"]


def test_root_pyproject_has_no_android_extension_dependency():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert not any("printxen-ble" in dep for dep in data["project"]["dependencies"])
    assert not any("printxen-ble" in str(key) for key in data["tool"]["flet"].get("dependencies", {}))
    assert not any("printxen-ble" in str(key) for key in data["tool"]["flet"].get("android", {}).get("dependencies", {}))
    assert "packages" in data["tool"]["flet"]["app"]["exclude"]


def test_extension_wheel_contains_python_control_and_flutter_package(tmp_path):
    wheel = flet_build._build_extension_wheel(ROOT / flet_build.EXTENSION_DIR, tmp_path)
    assert wheel.name == "printxen_ble-0.1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        assert "printxen_ble/__init__.py" in names
        assert "printxen_ble/control.py" in names
        assert "flutter/printxen_ble/pubspec.yaml" in names
        assert "flutter/printxen_ble/lib/printxen_ble.dart" in names
        assert "flutter/printxen_ble/lib/src/extension.dart" in names
        assert "flutter/printxen_ble/lib/src/ble_service.dart" in names
        assert "flutter/printxen_ble/lib/src/pdf_renderer.dart" in names
        assert "printxen_ble-0.1.0.dist-info/METADATA" in names
        assert "printxen_ble-0.1.0.dist-info/WHEEL" in names
        metadata = archive.read("printxen_ble-0.1.0.dist-info/METADATA").decode()
        assert "Name: printxen-ble" in metadata
        assert "Version: 0.1.0" in metadata
        record = archive.read("printxen_ble-0.1.0.dist-info/RECORD").decode()
        assert "printxen_ble/control.py,sha256=" in record
        assert "flutter/printxen_ble/pubspec.yaml,sha256=" in record
        assert "printxen_ble-0.1.0.dist-info/RECORD,," in record
        pubspec = archive.read("flutter/printxen_ble/pubspec.yaml").decode()
        assert "name: printxen_ble" in pubspec
        assert "flutter_blue_plus" in pubspec
        assert "pdfx" in pubspec


def test_android_pyproject_adds_extension_wheel_and_excludes_wheel_dir(tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    shutil.copy2(ROOT / "pyproject.toml", pyproject)
    wheel = tmp_path / ".wheels" / "printxen_ble-0.1.0-py3-none-any.whl"
    wheel.parent.mkdir(parents=True)
    wheel.write_bytes(b"PK")
    flet_build._rewrite_pyproject_for_android(pyproject, extension_wheel=wheel)
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert any(dep == f"printxen-ble @ {wheel.as_uri()}" for dep in deps)
    assert ".wheels" in data["tool"]["flet"]["app"]["exclude"]
    assert "packages" in data["tool"]["flet"]["app"]["exclude"]


def test_prepare_android_staging_copies_extension_and_builds_wheel(tmp_path, monkeypatch):
    base = Path(tempfile.gettempdir())
    if not str(base).isascii():
        base = Path("/tmp") if Path("/tmp").is_dir() else tmp_path
    stage = base / f"printxen-stage-{uuid.uuid4().hex[:8]}"
    try:
        monkeypatch.setattr(flet_build, "staging_dir", lambda: stage)
        staging = flet_build.prepare_android_staging()
        assert (staging / "packages" / "printxen_ble" / "flutter" / "printxen_ble" / "pubspec.yaml").is_file()
        assert (staging / "packages" / "printxen_ble" / "printxen_ble" / "control.py").is_file()
        wheels = list((staging / ".wheels").glob("printxen_ble-*.whl"))
        assert len(wheels) == 1
        data = tomllib.loads((staging / "pyproject.toml").read_text(encoding="utf-8"))
        deps = data["project"]["dependencies"]
        assert any(dep.startswith("printxen-ble @ file://") for dep in deps)
        assert not any("timini-print" in dep for dep in deps)
        assert (staging / "timiniprint" / "__init__.py").is_file()
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def test_find_artifact_prefers_matching_name(tmp_path, monkeypatch):
    (tmp_path / "build" / "apk").mkdir(parents=True)
    (tmp_path / "build" / "apk" / "app-debug.apk").write_bytes(b"debug")
    (tmp_path / "build" / "apk" / "app-release.apk").write_bytes(b"release")
    monkeypatch.setattr(flet_build, "ROOT", tmp_path)
    found = flet_build.find_artifact("build/apk/*.apk", prefer="release")
    assert found is not None and found.name == "app-release.apk"
    assert flet_build.find_artifact("build/nothing/*.apk") is None
