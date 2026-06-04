"""Deep-dump MSI_LED.RGBControlClass and friends from LEDKeeper2.exe.

This is where MSI Center's LED logic lives. We're looking for static data
that maps board IDs (like '7D93') to lists of (friendly_name, area_bytes).
"""
from __future__ import annotations

import os
import clr
from System import AppDomain
from System.Reflection import Assembly, BindingFlags

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"

SEARCH_PATHS = []
for root, _d, _f in os.walk(MSI_CENTER_DIR):
    SEARCH_PATHS.append(root)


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


def dump_class_full(t):
    print(f"\n{'='*70}")
    print(f"  {t.FullName}")
    print('='*70)

    flags = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance | BindingFlags.DeclaredOnly

    # All fields (static and instance)
    print("\n  FIELDS:")
    for f in t.GetFields(flags):
        if f.Name.startswith("<"):
            continue
        mods = "static " if f.IsStatic else ""
        access = "public" if f.IsPublic else "private"
        type_name = f.FieldType.Name if f.FieldType else "?"
        # Read static fields' values
        v_repr = ""
        if f.IsStatic:
            try:
                v = f.GetValue(None)
                if v is None:
                    v_repr = " = null"
                elif hasattr(v, "Count"):
                    v_repr = f" = <count={v.Count}>"
                elif hasattr(v, "Length"):
                    v_repr = f" = <length={v.Length}>"
                else:
                    s = str(v)
                    v_repr = f" = {s[:100]}" + (" ..." if len(s) > 100 else "")
            except Exception as e:
                v_repr = f" <read err: {type(e).__name__}>"
        print(f"    [{access:7s}] {mods}{type_name} {f.Name}{v_repr}")

    # Methods (public only, declared)
    print("\n  METHODS (public, declared-on-this-type):")
    pflags = BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly
    for m in t.GetMethods(pflags):
        if m.IsSpecialName:
            continue
        params = ", ".join(f"{p.ParameterType.Name} {p.Name}" for p in m.GetParameters())
        ret = m.ReturnType.Name
        mods = "static " if m.IsStatic else ""
        if any(kw in m.Name for kw in ("Init", "Get", "Set", "Load", "Build", "Create", "Reset", "Area", "Item", "Board", "Map")):
            print(f"    {mods}{ret} {m.Name}({params})")

    # Nested types
    print("\n  NESTED TYPES:")
    for nt in t.GetNestedTypes(flags):
        print(f"    {nt.FullName}")


def main():
    asm = Assembly.LoadFrom(rf"{ML_DIR}\LEDKeeper2.exe")

    targets = [
        "MSI_LED.RGBControlClass",
        "MSI_LED.MotherBoardInfo",
        "MSI_LED.MSI_7B10Led",
        "MSI_LED.MSI_7B10Led+SupportList_MixEffect",
        "MSI_LED.MSI_7D26Led",
        "MSI_LED.MSI_7D26Led+Class_BoardSyncSetting",
        "MSI_LED.RGBControlClass+MB_Port",
        "MSI_LED.SyncStyleControl",
    ]

    found = {t.FullName: t for t in asm.GetTypes()}  # include non-public

    for name in targets:
        t = found.get(name)
        if t is None:
            print(f"\n[NOT FOUND] {name}")
            continue
        try:
            dump_class_full(t)
        except Exception as e:
            print(f"\n[DUMP ERROR for {name}: {e}]")


if __name__ == "__main__":
    main()
