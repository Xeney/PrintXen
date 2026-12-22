#!/usr/bin/env python3
"""Build the PrintXen Windows app with ``flet build windows`` and smoke-test it.

The Flet desktop build produces a self-contained folder
(``build/windows/PrintXen.exe`` plus its DLLs and ``data/``).  The script packs
that folder into ``dist/PrintXen-Windows-x64.zip`` and verifies that the built
executable starts and exits cleanly when ``PRINTXEN_SMOKE_TEST=1`` is set.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flet_build import ROOT, find_artifact, run_flet_build


def build() -> Path:
    # Do not pass --arch here: the Flet CLI would forward `--arch x64` to
    # serious_python, whose Windows platform map uses an empty architecture key,
    # so the loop installing Python packages would be skipped and the app would
    # start without its dependencies.  Flutter builds for the host arch (x64).
    # Python 3.12: the pinned timini-print depends on winsdk for Windows, whose
    # wheels exist only for Python 3.10-3.12, while Flet defaults to Python 3.14.
    run_flet_build("windows", ["--artifact", "PrintXen", "--python-version", "3.12"])
    exe = find_artifact("build/windows/PrintXen.exe") or find_artifact("build/windows/**/Release/*.exe")
    if exe is None:
        raise SystemExit("Build finished without producing PrintXen.exe under build/windows/")
    return exe


def package(exe: Path) -> Path:
    release_dir = exe.parent
    dist_dir = ROOT / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    archive = dist_dir / "PrintXen-Windows-x64.zip"
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(release_dir.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(release_dir))
    return archive


def verify(exe: Path) -> None:
    env = os.environ.copy()
    env["PRINTXEN_SMOKE_TEST"] = "1"
    config_dir = tempfile.mkdtemp(prefix="printxen-smoke-")
    env["PRINTXEN_CONFIG_DIR"] = config_dir
    try:
        try:
            result = subprocess.run([str(exe)], env=env, timeout=90, check=False)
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
    archive = package(built)
    print(f"Packaged: {archive} ({archive.stat().st_size} bytes)")
    if not os.environ.get("PRINTXEN_SKIP_SMOKE_TEST"):
        verify(built)
