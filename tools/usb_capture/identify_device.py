"""List every HID device on this machine, with VID/PID, manufacturer,
product, usage page. We want to find the one that MSI's lighting
controller exposes.

Run on the 64-bit venv:
    .\\.venv\\Scripts\\python.exe tools\\usb_capture\\identify_device.py
"""
from __future__ import annotations

import msi_bridge.sdk  # noqa: F401  (sets up hidapi.dll search path on Windows)
import hid


def main() -> None:
    for d in hid.enumerate():
        vid = d.get("vendor_id", 0)
        pid = d.get("product_id", 0)
        mfg = d.get("manufacturer_string") or ""
        prod = d.get("product_string") or ""
        up = d.get("usage_page", 0)
        usage = d.get("usage", 0)
        print(
            f"VID=0x{vid:04X} PID=0x{pid:04X} "
            f"usage_page=0x{up:04X} usage=0x{usage:04X} "
            f"  mfg={mfg!r}  product={prod!r}"
        )


if __name__ == "__main__":
    main()
