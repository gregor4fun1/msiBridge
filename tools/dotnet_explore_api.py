"""Discover the actual MSI_7B10Led API surface: enum values, current state, etc.

This is non-destructive (no Set calls) — just enumerates and reads.
"""
from __future__ import annotations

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


def dump_enum(asm, type_name: str):
    t = asm.GetType(type_name)
    if t is None:
        print(f"  (NOT FOUND: {type_name})")
        return
    print(f"\n  {type_name}:")
    if not t.IsEnum:
        print("    (not an enum)")
        return
    for name in t.GetEnumNames():
        val = int(t.GetField(name).GetRawConstantValue())
        print(f"    {name:35s} = {val}  (0x{val:02X})")


def main():
    Assembly.LoadFrom(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    asm = Assembly.LoadFrom(rf"{ML_DIR}\MysticLight_AllDevice.dll")

    print("=== Enums on MSI_7B10Led ===")
    base = "MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led+"
    for enum_name in ("Enum_LEDArea", "Enum_LightingMode", "Enum_Speed",
                       "Enum_Brightness", "Enum_ColorSelection",
                       "Enum_OnboardSync", "Enum_CombineJRGB",
                       "Enum_StripeOrFan", "Enum_FanType",
                       "Enum_CycleNum", "Enum_LL120OuterIndividual"):
        dump_enum(asm, base + enum_name)

    # Now actually connect and read CURRENT state
    print("\n\n=== Current hardware state ===")
    led_t = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
    from System import UInt16 as U16, Byte as B
    instance = Activator.CreateInstance(led_t)

    if not led_t.GetMethod("IsDeviceConnect").Invoke(None, [U16(0x7D93)]):
        print("  no device on 0x7D93")
        return
    led_t.GetMethod("Init").Invoke(instance, [U16(0x7D93)])

    # Per-area: query StyleSetting for each LEDArea
    area_enum_t = asm.GetType(base + "Enum_LEDArea")
    if area_enum_t is None or not area_enum_t.IsEnum:
        print("  Enum_LEDArea missing")
    else:
        get_style = led_t.GetMethod("Get_StyleSetting")
        get_color = led_t.GetMethod("Get_ColorSetting")
        # First fetch the current setting from device (so subsequent Get_* read fresh data)
        get_curr = led_t.GetMethod("Get_CurrentLedSetting")
        if get_curr:
            ok = get_curr.Invoke(instance, [])
            print(f"  Get_CurrentLedSetting -> {ok}")

        for area_name in area_enum_t.GetEnumNames():
            area_val = int(area_enum_t.GetField(area_name).GetRawConstantValue())
            try:
                # Get_StyleSetting(Byte LEDArea, out Byte LightingMode, out Byte Speed, out Byte Brightness, out Byte ColorSelection)
                args = [B(area_val), B(0), B(0), B(0), B(0)]
                get_style.Invoke(instance, args)
                lm, sp, br, cs = (int(args[i]) for i in (1, 2, 3, 4))

                # Get_ColorSetting(Byte LEDArea, out Byte R1, out Byte G1, out Byte B1, out Byte R2, out Byte G2, out Byte B2)
                cargs = [B(area_val), B(0), B(0), B(0), B(0), B(0), B(0)]
                get_color.Invoke(instance, cargs)
                r1, g1, b1, r2, g2, b2 = (int(cargs[i]) for i in (1, 2, 3, 4, 5, 6))
                print(f"  Area {area_name:30s} (0x{area_val:02X}): "
                      f"mode={lm} speed={sp} bright={br} colorSel={cs} "
                      f"rgb1=({r1},{g1},{b1}) rgb2=({r2},{g2},{b2})")
            except Exception as e:
                print(f"  Area {area_name}: {e}")

    led_t.GetMethod("CloseDevice").Invoke(instance, [])


if __name__ == "__main__":
    main()
