#!/usr/bin/env python3
"""Build PrintXen.exe with PyInstaller and verify that it starts cleanly."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _find_python_dll(name: str) -> Path | None:
    base = Path(sys.base_prefix)
    exe_dir = Path(sys.executable).resolve().parent
    candidates = (
        base / "DLLs" / name,
        base / name,
        exe_dir / "DLLs" / name,
        exe_dir / name,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    found = shutil.which(name)
    return Path(found) if found else None


def _is_windows_system_dll(path: Path) -> bool:
    windir = Path(os.environ.get("WINDIR", r"C:\Windows")).resolve()
    try:
        relative = path.resolve().relative_to(windir)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0].lower() in ("system32", "syswow64", "winsxs")


def _qt_binaries_outside_system() -> list[tuple[str, str]]:
    """Explicitly collect Qt/PySide6 binaries when Python lives under C:\\Windows.

    PyInstaller excludes DLLs located inside the Windows directory tree. This
    is normally fine, but embedded/NuGet Python installations (and some CI
    sandboxes) live under C:\\Windows\\Temp, which makes PyInstaller silently
    drop Qt6*.dll, pyside6.abi3.dll and shiboken6.abi3.dll. Collect them
    explicitly so the frozen executable always contains a complete Qt runtime.
    """
    import PySide6
    import shiboken6
    from PyInstaller.depend.bindepend import get_imports

    pyside_dir = Path(PySide6.__file__).resolve().parent
    shiboken_dir = Path(shiboken6.__file__).resolve().parent
    site_packages = pyside_dir.parent
    windows_dir = Path(os.environ.get("WINDIR", r"C:\Windows")).resolve()
    needs_manual = any(
        windows_dir == candidate or windows_dir in candidate.parents
        for candidate in (pyside_dir, shiboken_dir)
    )
    if not needs_manual:
        return []

    seeds = [
        pyside_dir / "QtCore.pyd",
        pyside_dir / "QtGui.pyd",
        pyside_dir / "QtWidgets.pyd",
        pyside_dir / "QtSvg.pyd",
        shiboken_dir / "Shiboken.pyd",
        pyside_dir / "pyside6.abi3.dll",
        shiboken_dir / "shiboken6.abi3.dll",
    ]
    plugin_root = pyside_dir / "plugins"
    for relative in (
        "platforms/qwindows.dll",
        "platforms/qoffscreen.dll",
        "platforms/qminimal.dll",
        "platforms/qdirect2d.dll",
        "styles/qmodernwindowsstyle.dll",
        "iconengines/qsvgicon.dll",
        "imageformats/qico.dll",
        "imageformats/qsvg.dll",
        "imageformats/qjpeg.dll",
        "imageformats/qgif.dll",
        "imageformats/qwebp.dll",
    ):
        plugin = plugin_root / relative
        if plugin.is_file():
            seeds.append(plugin)

    search_paths = [str(pyside_dir), str(shiboken_dir), str(Path(sys.base_prefix) / "DLLs")]
    collected: dict[Path, str] = {}
    queue: list[Path] = []
    for seed in seeds:
        if not seed.is_file():
            continue
        resolved_seed = seed.resolve()
        queue.append(resolved_seed)
        if resolved_seed.suffix.lower() == ".dll" and not _is_windows_system_dll(resolved_seed):
            try:
                dest = str(resolved_seed.relative_to(site_packages).parent)
            except ValueError:
                dest = "."
            collected[resolved_seed] = dest
    visited: set[Path] = set()
    while queue:
        current = queue.pop()
        if current in visited:
            continue
        visited.add(current)
        for _name, resolved in get_imports(str(current), search_paths):
            if not resolved:
                continue
            dependency = Path(resolved).resolve()
            if dependency.suffix.lower() not in (".dll", ".pyd"):
                continue
            if _is_windows_system_dll(dependency):
                continue
            if dependency in visited:
                continue
            queue.append(dependency)
            try:
                destination = dependency.relative_to(site_packages).parent
                dest_text = str(destination)
            except ValueError:
                dest_text = "."
            collected[dependency] = dest_text

    result: list[tuple[str, str]] = []
    for source, destination in sorted(collected.items()):
        result.extend(["--add-binary", f"{source}{os.pathsep}{destination}"])
    return result


def build() -> Path:
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--paths",
        str(ROOT),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build" / "pyinstaller"),
        "--specpath",
        str(ROOT),
        "--collect-data",
        "printxen",
        "--collect-data",
        "timiniprint",
        "--copy-metadata",
        "timini-print",
        "--collect-all",
        "bleak",
        "--collect-all",
        "pypdfium2",
        "--collect-all",
        "pypdfium2_raw",
        "--icon",
        str(ROOT / "printxen" / "assets" / "app.ico"),
        "--name",
        "PrintXen",
        str(ROOT / "run_printxen.py"),
    ]

    # _ctypes.pyd needs libffi-8.dll next to it at runtime. Some Python
    # distributions (including NuGet/embedded builds) are not picked up by
    # PyInstaller's dependency scan, so add it explicitly when present.
    libffi = _find_python_dll("libffi-8.dll")
    if libffi is None:
        raise SystemExit(
            "Cannot find libffi-8.dll next to the Python installation used for the build. "
            "Install a complete CPython distribution or add libffi-8.dll to PATH."
        )
    args.extend(["--add-binary", f"{libffi}{os.pathsep}."])
    args.extend(_qt_binaries_outside_system())

    subprocess.run(args, check=True, cwd=ROOT)
    exe = ROOT / "dist" / "PrintXen.exe"
    if not exe.is_file():
        raise SystemExit(f"Build finished without producing {exe}")
    return exe


def verify(exe: Path) -> None:
    env = os.environ.copy()
    env["PRINTXEN_SMOKE_TEST"] = "1"
    config_dir = tempfile.mkdtemp(prefix="printxen-smoke-")
    env["PRINTXEN_CONFIG_DIR"] = config_dir
    try:
        try:
            result = subprocess.run([str(exe)], env=env, timeout=40, check=False)
        except subprocess.TimeoutExpired as exc:
            raise SystemExit(
                "Smoke test failed: PrintXen.exe did not exit in time "
                "(a start-up error dialog may be open)."
            ) from exc
    finally:
        shutil.rmtree(config_dir, ignore_errors=True)
    if result.returncode != 0:
        raise SystemExit(f"Smoke test failed: PrintXen.exe exited with code {result.returncode}")
    print("Smoke test passed: PrintXen.exe started and closed cleanly.")


if __name__ == "__main__":
    built = build()
    print(f"Built: {built}")
    verify(built)
