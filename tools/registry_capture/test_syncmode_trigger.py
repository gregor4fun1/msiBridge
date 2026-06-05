r"""Hypothesis test: pre-setting SyncMode=3 before ML_UI_Apply=True
might make LEDKeeper2 actually push mode changes (not just RGB
changes) when WE trigger an apply from outside MSI Center.

Test target: GPU. Change from whatever mode it currently is to a
visually distinct different mode.

Usage:
    test_syncmode_trigger.py <gpu_mode_int>
    e.g.  test_syncmode_trigger.py 6   # set GPU to Lightning
          test_syncmode_trigger.py 9   # set GPU to Breathing
"""
from __future__ import annotations

import sys
import time
import winreg

REG_PATH = r"SOFTWARE\WOW6432Node\MSI\MSI Center\Component\Mystic Light\LED"
REG_ROOT = winreg.HKEY_LOCAL_MACHINE
WRITE = winreg.KEY_READ | winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY
READ = winreg.KEY_READ | winreg.KEY_WOW64_64KEY


def read_str(k_handle, name: str) -> str:
    v, _ = winreg.QueryValueEx(k_handle, name)
    return str(v)


def patch_gpu_mode(blob: str, new_mode: int) -> str:
    entries = blob.split("|")
    for i, entry in enumerate(entries):
        if entry.startswith("V01,"):
            f = entry.split(",")
            # V01 has 12 fields: mode is at index 5
            f[5] = str(new_mode)
            entries[i] = ",".join(f)
            return "|".join(entries)
    raise RuntimeError("no V01 entry found")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__); return 2
    new_mode = int(sys.argv[1])

    # Read current state
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, READ) as k:
        current_blob = read_str(k, "SettingData")
        current_sync = read_str(k, "SyncMode")
        current_status = read_str(k, "SyncStatus")
    print(f"current SettingData GPU entry: {[e for e in current_blob.split('|') if e.startswith('V01,')][0]}")
    print(f"current SyncMode: {current_sync}")
    print(f"current SyncStatus: {current_status}")

    new_blob = patch_gpu_mode(current_blob, new_mode)
    print(f"\nnew GPU entry:                 {[e for e in new_blob.split('|') if e.startswith('V01,')][0]}")

    # Write sequence: SettingData, then SyncMode=3, then ML_UI_Apply=True
    print("\nWriting SettingData...")
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, WRITE) as k:
        winreg.SetValueEx(k, "SettingData", 0, winreg.REG_SZ, new_blob)
    time.sleep(0.05)

    print("Setting SyncMode = 3 (mimicking LEDKeeper2's sync-in-progress state)...")
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, WRITE) as k:
        # SyncMode is REG_DWORD per earlier poll output; but try REG_DWORD value 3
        winreg.SetValueEx(k, "SyncMode", 0, winreg.REG_DWORD, 3)
    time.sleep(0.05)

    print("Setting ML_UI_Apply = True...")
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, WRITE) as k:
        winreg.SetValueEx(k, "ML_UI_Apply", 0, winreg.REG_SZ, "True")

    # Poll for ack
    print("\nPolling for LEDKeeper2 ack (up to 5s)...")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with winreg.OpenKey(REG_ROOT, REG_PATH, 0, READ) as k:
            apply_val = read_str(k, "ML_UI_Apply")
        if apply_val != "True":
            print(f"  ML_UI_Apply flipped to {apply_val!r} after {time.monotonic() - (deadline - 5):.2f}s")
            break
        time.sleep(0.05)
    else:
        print("  TIMEOUT: ML_UI_Apply still True")

    # Final readback
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, READ) as k:
        final_blob = read_str(k, "SettingData")
        final_sync = read_str(k, "SyncMode")
        final_status = read_str(k, "SyncStatus")
    print(f"\nfinal SettingData GPU entry:   {[e for e in final_blob.split('|') if e.startswith('V01,')][0]}")
    print(f"final SyncMode: {final_sync}")
    print(f"final SyncStatus: {final_status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
