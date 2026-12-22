#!/usr/bin/env python3
"""Build the PrintXen Android APK with ``flet build apk``.

Requirements (installed automatically by ``flet build --yes`` when missing):
Flutter (the version required by Flet), JDK 17+ and the Android SDK with
accepted licenses.  The resulting APK is copied to ``dist/PrintXen-Android.apk``.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flet_build import ROOT, find_artifact, run_flet_build


def build() -> Path:
    run_flet_build("apk", ["--arch", "arm64-v8a", "--arch", "armeabi-v7a"])
    apk = find_artifact("build/apk/*.apk", prefer="release") or find_artifact(
        "build/app/outputs/flutter-apk/*.apk", prefer="release"
    )
    if apk is None:
        raise SystemExit("Build finished without producing an APK under build/")
    return apk


if __name__ == "__main__":
    built = build()
    dist_dir = ROOT / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    target = dist_dir / "PrintXen-Android.apk"
    shutil.copy2(built, target)
    print(f"Built: {built}")
    print(f"Copied: {target} ({target.stat().st_size} bytes)")
