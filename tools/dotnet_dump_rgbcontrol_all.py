"""Dump ALL methods (public + private) of RGBControlClass and related classes
without filtering — find the actual translation method UI-area -> byte.
"""
from __future__ import annotations

import os
import clr
from System import AppDomain
from System.Reflection import Assembly, BindingFlags

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
SEARCH_PATHS = [r for r, _d, _f in os.walk(MSI_CENTER_DIR)]


def _resolve(_s, args):
    name = args.Name.split(",")[0]
    for d in SEARCH_PATHS:
        for ext in (".dll", ".exe"):
            p = os.path.join(d, name + ext)
            if os.path.isfile(p):
                try: return Assembly.LoadFrom(p)
                except Exception: pass
    return None


AppDomain.CurrentDomain.AssemblyResolve += _resolve


def dump_methods(t):
    flags = (BindingFlags.Public | BindingFlags.NonPublic |
             BindingFlags.Instance | BindingFlags.Static |
             BindingFlags.DeclaredOnly)
    print(f"\n=== {t.FullName} ===")
    methods = list(t.GetMethods(flags))
    print(f"  ({len(methods)} methods total)")
    for m in methods:
        if m.IsSpecialName:
            continue
        params = ", ".join(f"{p.ParameterType.Name} {p.Name}" for p in m.GetParameters())
        ret = m.ReturnType.Name
        mods = []
        if m.IsStatic: mods.append("static")
        if m.IsPublic: mods.append("public")
        else: mods.append("private")
        mods_s = " ".join(mods)
        # Filter for methods that look like LED control logic
        name = m.Name
        if any(kw in name for kw in (
            "Apply", "Set", "Write", "Send", "Build", "Translate",
            "Convert", "Map", "GetArea", "GetByte", "GetPort",
            "PCH", "Audio", "JRGB", "JARGB", "MB_", "OnBoard",
            "Onboard", "Port", "Area", "Item", "MB7B10",
        )):
            print(f"  {mods_s:25s} {ret:10s} {name}({params})")


def main():
    asm = Assembly.LoadFrom(r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\LEDKeeper2.exe")
    targets = [
        "MSI_LED.RGBControlClass",
        "MSI_LED.SyncStyleControl",
        "MSI_LED.MSI_7B10Led",
        "MSI_LED.JARGBSetting",
        "MSI_LED.PortData",
        "MSI_LED.StyleSetting",
        "MSI_LED.ColorSetting",
    ]
    found = {t.FullName: t for t in asm.GetTypes()}
    for name in targets:
        t = found.get(name)
        if t is None:
            print(f"\n[NOT FOUND] {name}")
            continue
        try:
            dump_methods(t)
        except Exception as e:
            print(f"\n[ERR {name}: {e}]")


if __name__ == "__main__":
    main()
