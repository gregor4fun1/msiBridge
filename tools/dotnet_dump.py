"""Dump all methods of the key LED-control classes in MysticLight_AllDevice.dll.

Focus on:
- Class_Fun_MB (looks like MB-level control)
- Device.AllDevice (top-level coordinator)
- Device.MB_800.MSI_800sLed (X670E-class chipset — the user's board)
- Any other Mainboard LED classes
"""
import sys
import clr
import System
from System import AppDomain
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


def load(path):
    return Assembly.LoadFrom(path)


def dump_class(t):
    flags = BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly
    print(f"\n{'=' * 70}")
    print(f"  {t.FullName}")
    print('=' * 70)
    # Constructors
    ctors = t.GetConstructors(flags)
    if ctors:
        print("\n  Constructors:")
        for c in ctors:
            params = ", ".join(f"{p.ParameterType.Name} {p.Name}" for p in c.GetParameters())
            print(f"    ({params})")
    # Fields (often public constants/enums)
    fields = [f for f in t.GetFields(flags) if not f.Name.startswith("<")]
    if fields:
        print("\n  Fields:")
        for f in sorted(fields, key=lambda x: x.Name):
            print(f"    {f.FieldType.Name} {f.Name}")
    # Properties
    props = t.GetProperties(flags)
    if props:
        print("\n  Properties:")
        for p in sorted(props, key=lambda x: x.Name):
            print(f"    {p.PropertyType.Name} {p.Name} {{get={p.CanRead}, set={p.CanWrite}}}")
    # Methods (filter out property getters/setters and event add/remove)
    methods = [m for m in t.GetMethods(flags)
               if not m.IsSpecialName]
    if methods:
        print("\n  Methods:")
        for m in sorted(methods, key=lambda x: x.Name):
            params = ", ".join(f"{p.ParameterType.Name} {p.Name}" for p in m.GetParameters())
            ret = m.ReturnType.Name
            mods = "static " if m.IsStatic else ""
            print(f"    {mods}{ret} {m.Name}({params})")


def main():
    load(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    asm = load(rf"{ML_DIR}\MysticLight_AllDevice.dll")
    types = list(asm.GetExportedTypes())

    # Pick the most relevant ones for Z790 boards
    targets = [
        "MysticLight_AllDevice.Device.MB_SIO.MB_SIO_LED",
        "MysticLight_AllDevice.Device.MB_SIO.MB_SIO6687_LED",
        "MysticLight_AllDevice.Device.MB_SIO.MB_SIOEC_LED",
        "MysticLight_AllDevice.Device.MB_Renesas.MB_Renesas_LED",
        "MysticLight_AllDevice.Device.MB_Z390.MB_7B17_LED",  # generic Z-series
        "MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led",
        "MysticLight_AllDevice.Device.MB_Z390.MSI_B926_LED",
    ]

    found = {t.FullName: t for t in types}
    for name in targets:
        if name in found:
            dump_class(found[name])
        else:
            print(f"\n  (NOT FOUND: {name})")


if __name__ == "__main__":
    main()
