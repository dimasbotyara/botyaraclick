# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller build spec for botyaraclick.

Build locally:
    pip install -r requirements-build.txt
    pyinstaller --clean --noconfirm botyaraclick.spec
"""

import os
import re
import sys

ROOT = os.path.abspath(SPECPATH)
IGNORED_FILES = {".DS_Store", "Thumbs.db", "desktop.ini", ".gitkeep"}
IGNORED_DIRS = {"__pycache__", ".git"}
SKIPPED_LOCALE_FILES = {"lang_template.py"}


def _read_app_version() -> str:
    env_ver = os.environ.get("RELEASE_VERSION", "").strip().lstrip("vV")
    if env_ver:
        return env_ver
    cfg_path = os.path.join(ROOT, "config.py")
    if os.path.isfile(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as fh:
            match = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)["\']', fh.read(), re.M)
            if match:
                return match.group(1)
    return "1.0.0"


def _collect_tree(rel_root: str) -> list:
    """Recursively collect all files under rel_root preserving relative paths."""
    collected = []
    abs_root = os.path.join(ROOT, rel_root)
    if not os.path.isdir(abs_root):
        return collected

    for dirpath, dirnames, filenames in os.walk(abs_root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        rel_dir = os.path.relpath(dirpath, ROOT)
        for filename in sorted(filenames):
            if filename in IGNORED_FILES or filename.endswith((".pyc", ".pyo")):
                continue
            src = os.path.join(dirpath, filename)
            collected.append((src, rel_dir))
    return collected


def _collect_locales() -> list:
    """Collect dynamically loaded locale files (locales/lang_*.py)."""
    collected = []
    locales_root = os.path.join(ROOT, "locales")
    if not os.path.isdir(locales_root):
        return collected

    for filename in sorted(os.listdir(locales_root)):
        if (
            filename.startswith("lang_")
            and filename.endswith(".py")
            and filename not in SKIPPED_LOCALE_FILES
        ):
            collected.append((os.path.join(locales_root, filename), "locales"))
    return collected


# Включаем все ресурсы из assets/ (шрифты, лицензии, а также будущие звуки, музыку, картинки),
# файлы локализации (подгружаются динамически через importlib) и лицензию проекта.
datas = []
datas += _collect_tree("assets")
datas += _collect_locales()

license_file = os.path.join(ROOT, "LICENSE")
if os.path.isfile(license_file):
    datas.append((license_file, "."))

app_version = _read_app_version()
bundle_short_version = app_version.split("-", 1)[0]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "test", "pytest"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="botyaraclick",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="botyaraclick",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="botyaraclick.app",
        icon=None,
        bundle_identifier="com.dimasbotyara.botyaraclick",
        info_plist={
            "CFBundleName": "botyaraclick",
            "CFBundleDisplayName": "botyaraclick",
            "CFBundleShortVersionString": bundle_short_version,
            "CFBundleVersion": bundle_short_version,
            "NSHighResolutionCapable": True,
        },
    )
