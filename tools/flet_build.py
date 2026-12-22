#!/usr/bin/env python3
"""Shared helpers for the Flet build scripts (Windows / Android).

Two platform quirks are handled here:

* **Non-ASCII project paths.** Flutter/Dart tooling on Windows fails when the
  project path contains non-ASCII characters (for example a Cyrillic user
  folder such as ``C:\\Users\\Дамир\\Проекты\\PrintXen``): ``dart run
  serious_python:main`` reports ``package_config.json did not contain its own
  root package``.  The scripts stage a clean copy in an ASCII-only directory
  (``%PUBLIC%\\PrintXenBuild`` by default, override with ``PRINTXEN_BUILD_DIR``),
  build there and copy the artifacts back to ``build/<target>``.

* **Android dependencies.** The pinned ``timini-print`` package requires
  ``pypdfium2`` (PDF rendering), which ships no Android wheels, so
  ``flet build apk`` cannot install it for Android.  For the APK build the
  staged project bundles the installed ``timiniprint`` package inside the app
  folder and replaces the requirement with its Android-compatible runtime
  dependencies.  The native BLE/PDF bridge from ``packages/printxen_ble`` is
  packed into a local wheel and added as a dependency only to the staged
  Android ``pyproject.toml``; Windows builds never install or import it.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parent.parent

# Everything the Flet build needs from the project (no build/, dist/, VCS data).
STAGING_ITEMS = (
    "pyproject.toml",
    "main.py",
    "run_printxen.py",
    "printxen",
    "assets",
    "packages",
    "README.md",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
)

# Local Flet/Flutter extension (Android BLE + PDF bridge) and its wheel folder
# inside the Android staging directory.
EXTENSION_DIR = "packages/printxen_ble"
EXTENSION_WHEEL_DIR = ".wheels"

# Runtime dependencies of timiniprint that work on Android (pure Python wheels).
ANDROID_EXTRA_DEPENDENCIES = (
    "bleak>=0.22",
    "crc8>=0.2.0",
    "packaging>=21.0",
    "pyserial>=3.5",
    "platformdirs>=4.0",
)


def app_version() -> str:
    sys.path.insert(0, str(ROOT))
    from printxen import __version__

    return __version__


def flet_command() -> list[str]:
    """Return the command prefix that runs the Flet CLI."""
    exe = shutil.which("flet")
    if exe:
        return [exe]
    scripts_dir = Path(sys.executable).resolve().parent
    for name in ("flet.exe", "flet"):
        candidate = scripts_dir / name
        if candidate.is_file():
            return [str(candidate)]
    return [sys.executable, "-c", "from flet.cli import main; main()"]


def staging_dir() -> Path:
    override = os.environ.get("PRINTXEN_BUILD_DIR")
    if override:
        return Path(override)
    if os.name == "nt":
        public = os.environ.get("PUBLIC") or r"C:\Users\Public"
        return Path(public) / "PrintXenBuild"
    return Path(tempfile.gettempdir()) / "PrintXenBuild"


def tools_root() -> Path:
    """ASCII-only directory for tool caches (Flutter SDK copy, pub/gradle caches)."""
    override = os.environ.get("PRINTXEN_BUILD_TOOLS_DIR")
    if override:
        return Path(override)
    if os.name == "nt":
        public = os.environ.get("PUBLIC") or r"C:\Users\Public"
        return Path(public) / "PrintXenBuildTools"
    return Path(tempfile.gettempdir()) / "PrintXenBuildTools"


def build_env() -> dict[str, str]:
    """Environment for ``flet build`` that avoids non-ASCII tool paths on Windows.

    Flutter's shader compiler fails when the Flutter SDK or the pub cache live
    under a non-ASCII path (e.g. a Cyrillic user profile).  When the user's
    home directory is not ASCII, the SDK is copied once to an ASCII location,
    put first on PATH, and PUB_CACHE / GRADLE_USER_HOME point to ASCII folders.
    """
    env = os.environ.copy()
    # The Flet CLI prints Unicode symbols (e.g. "√"); make sure its output
    # stream is UTF-8 on Windows consoles that default to a legacy code page.
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if os.name != "nt" or str(Path.home()).isascii():
        return env
    tools = tools_root()
    if not str(tools).isascii():
        raise SystemExit(f"PRINTXEN_BUILD_TOOLS_DIR must be an ASCII path: {tools}")

    import flet.version as flet_version

    version = flet_version.flutter_version
    home_sdk = Path.home() / "flutter" / version
    target = tools / "flutter" / version
    flutter_bat = target / "bin" / "flutter.bat"
    if not flutter_bat.is_file():
        which = shutil.which("flutter")
        if not (which and str(Path(which)).isascii()) and home_sdk.is_dir():
            print(f"Moving Flutter SDK to an ASCII path (one-time): {target}", flush=True)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(home_sdk), str(target))
    if home_sdk.exists() and flutter_bat.is_file():
        # The Flet CLI prefers its managed SDK in the (non-ASCII) home folder;
        # move it aside so the CLI falls back to the ASCII SDK on PATH.
        backup = home_sdk.with_name(home_sdk.name + ".nonascii-backup")
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
        home_sdk.rename(backup)
        print(f"Moved Flutter SDK out of the non-ASCII home to {backup}; using {target}", flush=True)
    if flutter_bat.is_file():
        env["PATH"] = str(target / "bin") + os.pathsep + env.get("PATH", "")
        env["FLUTTER_ROOT"] = str(target)

    pub_cache = tools / "pub-cache"
    pub_cache.mkdir(parents=True, exist_ok=True)
    env["PUB_CACHE"] = str(pub_cache)
    gradle_home = tools / "gradle"
    gradle_home.mkdir(parents=True, exist_ok=True)
    env["GRADLE_USER_HOME"] = str(gradle_home)
    return env


def prepare_ascii_staging(*, force: bool = False) -> Path | None:
    """Copy the project to an ASCII-only folder when needed (or when forced)."""
    if not force and str(ROOT).isascii():
        return None
    staging = staging_dir()
    if not str(staging).isascii():
        raise SystemExit(
            f"Build staging directory must contain ASCII characters only: {staging}. "
            "Set PRINTXEN_BUILD_DIR to an ASCII path."
        )
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    for item in STAGING_ITEMS:
        source = ROOT / item
        target = staging / item
        if source.is_dir():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        elif source.is_file():
            shutil.copy2(source, target)
    print(f"Staged project copy for building: {staging}", flush=True)
    return staging


def _timiniprint_source() -> Path:
    spec = importlib.util.find_spec("timiniprint")
    if spec is None or spec.origin is None:
        raise SystemExit("timini-print must be installed in the build environment (run: pip install .)")
    return Path(spec.origin).resolve().parent


def _extension_metadata(package_dir: Path) -> tuple[str, str]:
    data = tomllib.loads((package_dir / "pyproject.toml").read_text(encoding="utf-8"))
    project = data.get("project") or {}
    name = str(project.get("name") or "printxen-ble")
    version = str(project.get("version") or "0.0.0")
    return name, version


def _extension_files(package_dir: Path) -> list[tuple[str, bytes]]:
    files: list[tuple[str, bytes]] = []
    python_root = package_dir / "printxen_ble"
    for path in sorted(python_root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        arcname = f"printxen_ble/{path.relative_to(python_root).as_posix()}"
        files.append((arcname, path.read_bytes()))
    flutter_root = package_dir / "flutter"
    if flutter_root.is_dir():
        for path in sorted(flutter_root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(flutter_root)
            if any(part in {"__pycache__", ".dart_tool", "build", ".idea"} for part in relative.parts):
                continue
            if relative.name in {"pubspec.lock", ".packages", ".flutter-plugins", ".flutter-plugins-dependencies"}:
                continue
            files.append((f"flutter/{relative.as_posix()}", path.read_bytes()))
    return files


def _record_line(arcname: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
    return f"{arcname},sha256={digest},{len(data)}"


def _build_extension_wheel(package_dir: Path, wheel_dir: Path) -> Path:
    """Pack ``packages/printxen_ble`` into a pure-Python wheel (no build backend).

    The wheel contains both the Python ``printxen_ble`` control and the
    top-level ``flutter/printxen_ble`` extension folder.  Flet's packaging step
    installs the wheel into the app site-packages, moves ``flutter/*`` into
    ``flutter-packages`` and registers each package there as a Flutter path
    dependency.
    """
    name, version = _extension_metadata(package_dir)
    dist_name = re.sub(r"[-_.]+", "_", name)
    dist_info = f"{dist_name}-{version}.dist-info"
    wheel_dir.mkdir(parents=True, exist_ok=True)
    wheel_path = wheel_dir / f"{dist_name}-{version}-py3-none-any.whl"

    metadata = (
        f"Metadata-Version: 2.1\n"
        f"Name: {name}\n"
        f"Version: {version}\n"
        "Summary: Native Bluetooth LE and PDF bridge for PrintXen on Android (Flet extension)\n"
        "Requires-Python: >=3.10\n"
        "Requires-Dist: flet>=1.1.4,<2\n"
    ).encode()
    wheel_meta = (
        b"Wheel-Version: 1.0\n"
        b"Generator: printxen-flet-build\n"
        b"Root-Is-Purelib: true\n"
        b"Tag: py3-none-any\n"
    )
    entries: list[tuple[str, bytes]] = list(_extension_files(package_dir))
    entries.extend(
        [
            (f"{dist_info}/METADATA", metadata),
            (f"{dist_info}/WHEEL", wheel_meta),
            (f"{dist_info}/top_level.txt", b"printxen_ble\nflutter\n"),
        ]
    )
    record_lines = [_record_line(arcname, data) for arcname, data in entries]
    record_lines.append(f"{dist_info}/RECORD,,")
    entries.append((f"{dist_info}/RECORD", ("\n".join(record_lines) + "\n").encode("utf-8")))

    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for arcname, data in entries:
            info = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return wheel_path


def _rewrite_pyproject_for_android(pyproject: Path, extension_wheel: Path | None = None) -> None:
    lines = pyproject.read_text(encoding="utf-8").splitlines()
    kept: list[str] = []
    removed = False
    for line in lines:
        if line.strip().startswith('"timini-print @'):
            removed = True
            continue
        kept.append(line)
    if not removed:
        raise SystemExit("pyproject.toml does not contain the timini-print dependency")

    result: list[str] = []
    inserted = False
    for line in kept:
        result.append(line)
        if not inserted and line.strip() == '"Pillow>=10",':
            indent = line[: len(line) - len(line.lstrip())]
            result.extend(f'{indent}"{dep}",' for dep in ANDROID_EXTRA_DEPENDENCIES)
            if extension_wheel is not None:
                wheel_uri = extension_wheel.resolve().as_uri()
                result.append(f'{indent}"printxen-ble @ {wheel_uri}",')
            inserted = True
    if not inserted:
        raise SystemExit("pyproject.toml does not contain the Pillow dependency")
    if extension_wheel is not None:
        for index, line in enumerate(result):
            stripped = line.strip()
            if stripped.startswith("exclude = [") and stripped.endswith("]"):
                if '".wheels"' not in stripped:
                    result[index] = line.rstrip()[:-1].rstrip() + ', ".wheels"]'
                break

    header = [
        "# Generated for the Android build by tools/flet_build.py.",
        "# timiniprint is bundled inside the app folder (pypdfium2 has no Android wheels),",
        "# so only Android-compatible runtime dependencies are installed here.",
        "",
    ]
    pyproject.write_text("\n".join(header + result) + "\n", encoding="utf-8")
    tomllib.loads(pyproject.read_text(encoding="utf-8"))


def prepare_android_staging() -> Path:
    """Stage the project for ``flet build apk`` with bundled ``timiniprint`` and extensions."""
    staging = prepare_ascii_staging(force=True)
    assert staging is not None
    source = _timiniprint_source()
    target = staging / "timiniprint"
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    package_dir = staging / EXTENSION_DIR
    if not package_dir.is_dir():
        raise SystemExit(f"Flutter extension package not found: {package_dir}")
    wheel = _build_extension_wheel(package_dir, staging / EXTENSION_WHEEL_DIR)
    print(f"Built Flutter extension wheel: {wheel}", flush=True)
    _rewrite_pyproject_for_android(staging / "pyproject.toml", extension_wheel=wheel)
    print(f"Bundled timiniprint {source} into the Android app package", flush=True)
    return staging


def _copy_outputs(staging: Path, target: str) -> None:
    built = staging / "build" / target
    if not built.exists():
        return
    destination = ROOT / "build" / target
    if destination.exists():
        shutil.rmtree(destination, ignore_errors=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(built, destination)
    print(f"Copied build output to: {destination}", flush=True)


def run_flet_build(target: str, extra_args: list[str] | None = None) -> None:
    """Run ``flet build <target>``, staging the project when required."""
    args = [
        *flet_command(),
        "build",
        target,
        "--yes",
        "-v",
        "--build-version",
        app_version(),
        "--build-number",
        os.environ.get("PRINTXEN_BUILD_NUMBER", "1"),
        *(extra_args or []),
    ]
    staging = prepare_android_staging() if target == "apk" else prepare_ascii_staging()
    cwd = staging if staging is not None else ROOT
    env = build_env()
    print("Running:", " ".join(args), flush=True)
    result = subprocess.run(args, cwd=cwd, env=env, check=False)
    if result.returncode != 0:
        raise SystemExit(f"flet build {target} failed with exit code {result.returncode}")
    if staging is not None:
        _copy_outputs(staging, target)


def find_artifact(pattern: str, *, prefer: str | None = None) -> Path | None:
    """Find a build artifact matching ``pattern`` (relative glob from ROOT)."""
    candidates = [path for path in ROOT.glob(pattern) if path.exists()]
    if prefer:
        preferred = [path for path in candidates if prefer in path.as_posix()]
        if preferred:
            candidates = preferred
    if not candidates:
        return None
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return candidates[0]
