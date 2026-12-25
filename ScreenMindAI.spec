# PyInstaller build definition for the Windows desktop app.
from pathlib import Path

root = Path(SPECPATH)
a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[
        (str(root / "assets" / "fonts"), "assets/fonts"),
        (str(root / "assets" / "screenmind-logo.png"), "assets"),
        (str(root / "assets" / "screenmind-logo.svg"), "assets"),
        (str(root / "assets" / "screenmind.ico"), "assets"),
    ],
    hiddenimports=["pyautogui", "pyperclip", "pytesseract", "sounddevice", "win32com.client"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest", "tkinter", "torch", "torchvision", "torchaudio",
        "tensorflow", "keras", "transformers", "scipy", "pandas",
        "pyarrow", "cv2", "moviepy", "matplotlib",
    ],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ScreenMindAI",
    icon=str(root / "assets" / "screenmind.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
