"""Dump the actual LightingMode enum values from MSI_7B10Led, so we stop
guessing which integer means 'static color, no animation'.

The bridge currently maps:
    NoAnimation -> 1   (assumed "static")
    Disable     -> 0
    ...

But the LEDs show rainbow no matter which mode we send, suggesting the
integer values are wrong.
"""
from __future__ import annotations

import os
import clr  # noqa: F401
from System import AppDomain
from System.Reflection import Assembly

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
SEARCH_PATHS = [r for r, _d, _f in os.walk(MSI_CENTER_DIR)]


def _resolve(_s, args):
    name = args.Name.split(",")[0]
    for d in SEARCH_PATHS:
        for ext in (".dll", ".exe"):
            p = os.path.join(d, name + ext)
            if os.path.isfile(p):
                try:
                    return Assembly.LoadFrom(p)
                except Exception:
                    pass
    return None


AppDomain.CurrentDomain.AssemblyResolve += _resolve


def dump_enum(asm, type_name):
    t = asm.GetType(type_name)
    if t is None or not t.IsEnum:
        print(f"  [NOT FOUND / not enum] {type_name}")
        return
    print(f"\n=== {t.FullName} ({t.GetEnumNames().Length} values) ===")
    names = list(t.GetEnumNames())
    values = list(t.GetEnumValues())
    pairs = sorted(zip(names, values), key=lambda nv: int(nv[1]))
    for n, v in pairs:
        print(f"  {int(v):3d}  0x{int(v):02X}  {n}")


def main():
    asm = Assembly.LoadFrom(
        r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\MysticLight_AllDevice.dll"
    )
    print("Assembly:", asm.FullName)

    parent = "MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led"

    # All nested enums of MSI_7B10Led
    nested_targets = []
    for t in asm.GetTypes():
        if t.FullName.startswith(parent + "+") and t.IsEnum:
            nested_targets.append(t.FullName)

    print(f"\nNested enums of MSI_7B10Led: {len(nested_targets)}")
    for n in nested_targets:
        suffix = n.split("+", 1)[1]
        print(f"  {suffix}")

    # Dump every nested enum whose name hints at mode / style / color
    for n in nested_targets:
        suffix = n.split("+", 1)[1]
        if any(kw in suffix.lower() for kw in (
            "mode", "style", "color", "lighting", "effect", "led"
        )):
            dump_enum(asm, n)

    # Also: try common direct (non-nested) names
    for tn in (
        "MysticLight_AllDevice.LightingMode",
        "MysticLight_AllDevice.Device.MB_Z390.LightingMode",
        "MysticLight_AllDevice.ColorSelection",
    ):
        t = asm.GetType(tn)
        if t is not None:
            dump_enum(asm, tn)


if __name__ == "__main__":
    main()
