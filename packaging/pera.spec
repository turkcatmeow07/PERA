# -*- mode: python ; coding: utf-8 -*-
# Kullanım: pyinstaller --noconfirm --clean packaging/pera.spec
from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821  (SPECPATH PyInstaller tarafından tanımlanır)

EXCLUDES = [
    "tkinter", "unittest", "pydoc", "test",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuick3D",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtBluetooth",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtPositioning", "PySide6.QtLocation",
    "PySide6.QtRemoteObjects", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtScxml", "PySide6.QtStateMachine",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "assets" / "pear" / "sprites"), "assets/pear/sprites"),
        (str(ROOT / "assets" / "pear" / "props"), "assets/pear/props"),         # masa, sandalye, kitap, yiyecek-içecek vb. katman proplari (4.16.1; koda Tur 9–11'de bağlanır)
        (str(ROOT / "assets" / "brand" / "pera.ico"), "assets/brand"),
        (str(ROOT / "assets" / "fonts"), "assets/fonts"),                      # Anton (SIL OFL) + lisans dosyası
        (str(ROOT / "pera" / "data" / "sozler.json"), "pera/data"),            # Odak Köşesi sözleri
        (str(ROOT / "extension"), "extension"),                                # tarayıcı eşlikçisi (4.27.0; kullanıcı elle yükler)
    ],
    hiddenimports=[],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Pera",
    icon=str(ROOT / "assets" / "brand" / "pera.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
    console=False,
    uac_admin=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Pera", upx=False)  # noqa: F821
