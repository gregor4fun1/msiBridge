# installer/msi-bridge.spec
# PyInstaller one-dir build of the MSI Bridge. Build via installer/build.ps1.
# SPECPATH is injected by PyInstaller (the dir containing this spec).
import os

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.dirname(SPECPATH)   # repo root (installer/ is one level down)

hiddenimports = collect_submodules("uvicorn") + collect_submodules("msi_bridge")

a = Analysis(
    [os.path.join(ROOT, "src", "msi_bridge", "__main__.py")],
    pathex=[os.path.join(ROOT, "src")],
    binaries=[],
    datas=[(os.path.join(ROOT, "web"), "web")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="msi-bridge",
    console=False,            # silent background, no console window
    disable_windowed_traceback=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="msi-bridge")
