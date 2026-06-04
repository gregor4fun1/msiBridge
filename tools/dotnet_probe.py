"""Load MSI Center's .NET API_Mystic Light.dll and dump its public surface.

Strategy:
1. Add MSI Center directories to .NET assembly probing paths (AssemblyResolve).
2. Load CS_CommonAPI.dll (dependency).
3. Load API_Mystic Light.dll.
4. List exported types and their public methods.
5. Highlight methods that look like LED setters (Set*, Color, Style, Brightness, etc).
"""
from __future__ import annotations

import sys
import clr
import System
from System import AppDomain
from System.Reflection import Assembly, BindingFlags

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"

# Add the MSI Center root + Mystic Light directory to .NET's assembly search.
def _on_resolve(_sender, args):
    name = args.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            path = f"{d}\\{name}{ext}"
            try:
                return Assembly.LoadFrom(path)
            except Exception:
                pass
    return None

AppDomain.CurrentDomain.AssemblyResolve += _on_resolve


def load(path: str):
    print(f"loading {path}")
    asm = Assembly.LoadFrom(path)
    print(f"  -> {asm.FullName}")
    return asm


def dump_types(asm, filter_keywords=None):
    print(f"\n=== Public types in {asm.GetName().Name} ===")
    types = list(asm.GetExportedTypes())
    print(f"  ({len(types)} exported types)")
    if filter_keywords:
        types = [t for t in types
                 if any(k.lower() in t.FullName.lower() for k in filter_keywords)]
        print(f"  filtered to {len(types)} matching {filter_keywords}")
    for t in types[:30]:
        print(f"  - {t.FullName}  [{t.IsClass=} {t.IsAbstract=} {t.IsSealed=}]")
    return types


def dump_methods(t, filter_kw=None):
    flags = BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static
    methods = list(t.GetMethods(flags))
    if filter_kw:
        methods = [m for m in methods
                   if any(k.lower() in m.Name.lower() for k in filter_kw)]
    if not methods:
        return
    print(f"\n  Methods on {t.FullName}:")
    for m in sorted(methods, key=lambda x: x.Name):
        params = ", ".join(f"{p.ParameterType.Name} {p.Name}" for p in m.GetParameters())
        ret = m.ReturnType.Name
        print(f"    {ret} {m.Name}({params})")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "MysticLight_AllDevice.dll"
    try:
        load(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    except Exception as e:
        print(f"  CS_CommonAPI load failed: {e}")

    api = load(rf"{ML_DIR}\{target}")
    types = dump_types(api)

    # Show ALL types (not just first 30) for the AllDevice DLL
    print(f"\n=== All {len(types)} exported types ===")
    for t in types:
        print(f"  - {t.FullName}")

    # Look for the main controller / entry-point class
    print("\n=== Likely LED entry-point classes ===")
    for t in types:
        if any(k in t.FullName for k in ("AllDevice", "MSI_800", "DRAM_Control",
                                          "MotherBoardInfo", "Class_Fun")):
            try:
                dump_methods(t, filter_kw=["set", "color", "style", "init",
                                            "led", "brightness", "speed", "control"])
            except Exception as e:
                print(f"  ({t.FullName}: {e})")


if __name__ == "__main__":
    main()
