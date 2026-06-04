"""Drive the Z790 motherboard LED via MSI's .NET MSI_7B10Led class.

Usage:  python dotnet_set_color.py [R G B]   (defaults to 255 0 0)
"""
from __future__ import annotations

import sys
import clr
from System import AppDomain, Activator
from System.Reflection import Assembly, BindingFlags

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"


def _on_resolve(_sender, args):
    name = args.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try:
                return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except Exception:
                pass
    return None


AppDomain.CurrentDomain.AssemblyResolve += _on_resolve


def main():
    print("Loading assemblies...")
    Assembly.LoadFrom(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    asm = Assembly.LoadFrom(rf"{ML_DIR}\MysticLight_AllDevice.dll")

    led_t = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
    print(f"Class: {led_t.FullName}")

    # Read all int/uint16 fields — many of them are PID candidates.
    flags = BindingFlags.Public | BindingFlags.Static | BindingFlags.Instance
    instance = Activator.CreateInstance(led_t)  # for non-static field reads
    print("\n--- PID/VID-related field values ---")
    candidates = []
    for f in led_t.GetFields(flags):
        if "PID" in f.Name or "VID" in f.Name:
            try:
                val = f.GetValue(instance if not f.IsStatic else None)
                print(f"  {f.Name} = {val} (0x{int(val):04X})")
                if "PID" in f.Name and "Boot" not in f.Name and int(val) > 0:
                    candidates.append(int(val))
            except Exception as e:
                print(f"  {f.Name}: <unreadable: {e}>")

    # Also try the board's MS code as PID (Z790 GAMING PRO WIFI = MS-7D93)
    for guess in (0x7D93, 0x7B92, 0x7B12, 0x7C34, 0x7C70):
        if guess not in candidates:
            candidates.append(guess)

    print(f"\n--- Probing {len(candidates)} PID candidates with IsDeviceConnect ---")
    from System import UInt16 as U16
    is_connect = led_t.GetMethod("IsDeviceConnect")
    matched_pid = None
    for pid in candidates:
        try:
            ok = is_connect.Invoke(None, [U16(pid)])
            mark = " <-- MATCH" if ok else ""
            print(f"  IsDeviceConnect(0x{pid:04X}) = {ok}{mark}")
            if ok and matched_pid is None:
                matched_pid = pid
        except Exception as e:
            print(f"  IsDeviceConnect(0x{pid:04X}) raised: {e}")

    if matched_pid is None:
        print("\nNo PID matched. Either MSI Center has the handle, or the class is wrong.")
        return

    print(f"\n=== Init(0x{matched_pid:04X}) ===")
    init_m = led_t.GetMethod("Init")
    ok = init_m.Invoke(instance, [U16(matched_pid)])
    print(f"  Init returned: {ok}")
    if not ok:
        return

    r, g, b = (int(x) for x in (sys.argv[1:4] if len(sys.argv) >= 4 else (255, 0, 0)))
    print(f"\n=== Set_AllStatic({r}, {g}, {b}) ===")
    from System import Byte as B
    setall = led_t.GetMethod("Set_AllStatic")
    setall.Invoke(instance, [B(r), B(g), B(b)])
    print("  done (void return)")

    print("\n=== Set_SendLedSetting(False) — commit to hardware ===")
    commit = led_t.GetMethod("Set_SendLedSetting")
    ok = commit.Invoke(instance, [False])
    print(f"  commit returned: {ok}")

    print("\n=== CloseDevice ===")
    close = led_t.GetMethod("CloseDevice")
    ok = close.Invoke(instance, [])
    print(f"  close returned: {ok}")

    print("\nIf the motherboard LEDs are now RED, this backend works!")
    print("Otherwise tell me what happened — colors changed but to wrong value, etc.")


if __name__ == "__main__":
    main()
