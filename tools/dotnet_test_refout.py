"""Test pythonnet 3.x ref/out parameter marshalling for MSI_7B10Led reads.

Tries multiple call patterns to find which one actually populates the
output Bytes correctly.

Prerequisite: MSI Center has been used to set each area to a known
distinctive colour. MSI Center is then CLOSED so the hardware handle
is free for us.
"""
from __future__ import annotations

import clr
from System import Activator, AppDomain, Byte, UInt16
from System.Reflection import Assembly

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"


def _r(_s, a):
    name = a.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try: return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except Exception: pass
    return None
AppDomain.CurrentDomain.AssemblyResolve += _r


def main():
    Assembly.LoadFrom(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    asm = Assembly.LoadFrom(rf"{ML_DIR}\MysticLight_AllDevice.dll")

    # Method 1: low-level reflection (what we used before — returned all 0s)
    print("=== Method 1: Reflection.Invoke with positional Byte args ===")
    led_t = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
    instance = Activator.CreateInstance(led_t)

    is_conn = led_t.GetMethod("IsDeviceConnect").Invoke(None, [UInt16(0x7D93)])
    print(f"  IsDeviceConnect(0x7D93) = {is_conn}")
    if not is_conn:
        print("  no device (MSI Center holding handle?)")
        return
    init_ok = led_t.GetMethod("Init").Invoke(instance, [UInt16(0x7D93)])
    print(f"  Init = {init_ok}")
    # Refresh from hardware
    fresh = led_t.GetMethod("Get_CurrentLedSetting").Invoke(instance, [])
    print(f"  Get_CurrentLedSetting = {fresh}")

    # Try Get_ColorSetting for JRGB1 (byte 0x01) - we know its byte value
    area = 0x01
    method = led_t.GetMethod("Get_ColorSetting")
    print(f"\n  signature: {method}")
    args = [Byte(area), Byte(0), Byte(0), Byte(0), Byte(0), Byte(0), Byte(0)]
    result = method.Invoke(instance, args)
    print(f"  Invoke returned: {result}")
    print(f"  args after call: {[int(a) for a in args]}")

    # Method 2: Direct attribute access on the instance — pythonnet 3.x style
    print("\n=== Method 2: Direct .NET-style method call (pythonnet) ===")
    try:
        # In pythonnet 3.x, .NET methods are accessible as attributes on the
        # type/instance. Out params come back as a tuple of return values.
        clr.AddReference(asm.Location)
        from MysticLight_AllDevice.Device.MB_Z390 import MSI_7B10Led as MSI
        print(f"  imported: {MSI}")
        # Try calling Get_ColorSetting; pythonnet should return the out params
        result = instance.Get_ColorSetting(Byte(area), Byte(0), Byte(0), Byte(0),
                                            Byte(0), Byte(0), Byte(0))
        print(f"  Get_ColorSetting via attribute: {result}")
    except Exception as e:
        print(f"  attribute call failed: {type(e).__name__}: {e}")

    # Method 3: Pass clr.Reference[Byte] explicitly for the out params
    print("\n=== Method 3: clr.Reference[Byte] for out params ===")
    try:
        from System import Byte as SysByte
        # In pythonnet 3.x, ref/out are passed as clr.Reference
        r1 = clr.Reference[SysByte]()
        g1 = clr.Reference[SysByte]()
        b1 = clr.Reference[SysByte]()
        r2 = clr.Reference[SysByte]()
        g2 = clr.Reference[SysByte]()
        b2 = clr.Reference[SysByte]()
        instance.Get_ColorSetting(Byte(area), r1, g1, b1, r2, g2, b2)
        print(f"  R1={r1.Value} G1={g1.Value} B1={b1.Value} R2={r2.Value} G2={g2.Value} B2={b2.Value}")
    except Exception as e:
        print(f"  clr.Reference call failed: {type(e).__name__}: {e}")

    led_t.GetMethod("CloseDevice").Invoke(instance, [])


if __name__ == "__main__":
    main()
