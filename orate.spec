# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for Orate (lean standalone Windows bundle)."""

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs

datas = [("assets/orate.ico", "assets"), ("assets/fonts", "assets/fonts"), ("assets/avatar", "assets/avatar")]
binaries = []
hiddenimports = [
    "comtypes",
    "comtypes.stream",
    "pycaw.pycaw",
    "scipy.signal",
    "onnx_asr",
    "kokoro_onnx",
    "espeakng_loader",
    "phonemizer",
    "dlinfo",
    "faster_whisper",
    "ctranslate2",
    "tokenizers",
    "huggingface_hub",
    "hf_xet",
]

for pkg in ("onnx_asr", "kokoro_onnx", "espeakng_loader", "phonemizer", "faster_whisper", "sounddevice"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

for pkg in ("onnxruntime", "ctranslate2", "av"):
    binaries += collect_dynamic_libs(pkg)
    datas += collect_data_files(pkg)

# Strip giant unused Qt/stdlib modules (cuts ~250 MB from the bundle!)
excludes = [
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuick3D",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtSerialBus",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtPrintSupport",
    "tkinter",
    "matplotlib",
    "pytest",
    "IPython",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# Filter out any residual Qt6WebEngine/Qt6Pdf/Qt6Qml/Qt6Quick DLLs PyInstaller might pull transitively
_DROP_DLL_PREFIXES = (
    "qt6webengine",
    "qt6pdf",
    "qt6quick",
    "qt6qml",
    "qt63d",
    "qt6multimedia",
    "qt6charts",
    "qt6designer",
    "qt6sql",
    "qt6opengl",
    "qt6virtualkeyboard",
    "qt6shadertools",
    "d3dcompiler_47",
    "opengl32sw",
)
a.binaries = [
    b for b in a.binaries
    if not any(b[0].lower().replace("\\", "/").split("/")[-1].startswith(p) for p in _DROP_DLL_PREFIXES)
]
a.datas = [
    d for d in a.datas
    if not any(seg in d[0].lower().replace("\\", "/") for seg in ("qtwebengine", "translations/qtwebengine", "resources/qtwebengine"))
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Orate",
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
    icon="assets/orate.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Orate",
)
