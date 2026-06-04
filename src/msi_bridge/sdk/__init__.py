"""SDK package — sets up the Windows DLL search path so ``import hid``
can find the vendored ``sdk/hidapi.dll``.

The PyPI ``hid`` package is a ctypes shim and does not bundle the
native ``hidapi.dll``. We vendor a known-good x64 build in ``sdk/``
and add that directory to the loader search path on Windows.

Anything in this package that talks to USB must be imported *after*
``msi_bridge.sdk`` itself (which happens automatically for any
sibling module of this file).
"""
from __future__ import annotations

import os
import pathlib

if os.name == "nt":
    _sdk_dir = pathlib.Path(__file__).resolve().parents[3] / "sdk"
    _dll = _sdk_dir / "hidapi.dll"
    if _dll.is_file():
        os.add_dll_directory(str(_sdk_dir))
