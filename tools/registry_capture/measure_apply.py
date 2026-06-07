r"""Measure MSI Center's apply/sync timing on the live rig.

Polls SyncMode + ML_UI_Apply at ~5 ms while ONE apply happens (trigger it via
the bridge or click Apply in MSI Center), and prints the transition timeline:
ML_UI_Apply True->False (ack) and SyncMode 1->3->1 (the spinner). Use the
SyncMode 3->1 span to set MSI_BRIDGE_MSI_SYNC_TIMEOUT_S (measured + margin).

Usage:
    python tools/registry_capture/measure_apply.py [seconds]
"""
from __future__ import annotations

import sys
import time
import winreg

REG_PATH = r"SOFTWARE\WOW6432Node\MSI\MSI Center\Component\Mystic Light\LED"
ROOT = winreg.HKEY_LOCAL_MACHINE
WATCH = ("ML_UI_Apply", "SyncMode")


def _read(k, name):
    try:
        return str(winreg.QueryValueEx(k, name)[0])
    except FileNotFoundError:
        return None


def main() -> int:
    duration = float(sys.argv[1]) if len(sys.argv) > 1 else 8.0
    print(f"Watching {WATCH} for {duration:.0f}s — trigger ONE apply now "
          f"(bridge or MSI Center).")
    k = winreg.OpenKey(ROOT, REG_PATH, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
    last = {n: _read(k, n) for n in WATCH}
    t0 = time.monotonic()
    transitions: list[tuple[float, str, str, str]] = []
    while time.monotonic() - t0 < duration:
        for n in WATCH:
            v = _read(k, n)
            if v != last[n]:
                ms = (time.monotonic() - t0) * 1000
                transitions.append((ms, n, last[n], v))
                print(f"+{ms:7.0f} ms  {n}: {last[n]!r} -> {v!r}")
                last[n] = v
        time.sleep(0.005)
    # Summary: SyncMode 3->1 span = the spinner duration.
    busy_start = next((t for t, n, _, nv in transitions if n == "SyncMode" and nv == "3"), None)
    busy_end = next((t for t, n, _, nv in transitions if n == "SyncMode" and nv == "1"), None)
    if busy_start is not None and busy_end is not None:
        print(f"\nSyncMode busy (3->1) span: {busy_end - busy_start:.0f} ms "
              f"-> suggest MSI_BRIDGE_MSI_SYNC_TIMEOUT_S >= {(busy_end - busy_start) / 1000 + 1.5:.1f}")
    else:
        print("\n(no full SyncMode 3->1 cycle captured — re-run and trigger an apply)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
