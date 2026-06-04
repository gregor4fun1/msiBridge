"""Find the MB_Port -> area_byte mapping logic.

Searches LEDKeeper2.exe AND MLModule.dll for:
1. Methods accepting MB_Port enum (translation logic)
2. Static fields/dicts holding board-specific data
3. Any class whose name contains '7D93' or 'Z790'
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


def find_methods_with_port(asm):
    """Find every method whose signature mentions MB_Port."""
    print(f"\n=== Methods in {asm.GetName().Name} with MB_Port param ===")
    flags = (BindingFlags.Public | BindingFlags.NonPublic |
             BindingFlags.Instance | BindingFlags.Static |
             BindingFlags.DeclaredOnly)
    count = 0
    for t in asm.GetTypes():
        try:
            for m in t.GetMethods(flags):
                params = m.GetParameters()
                if any("MB_Port" in p.ParameterType.Name for p in params):
                    sig = ", ".join(f"{p.ParameterType.Name} {p.Name}" for p in params)
                    mods = "static " if m.IsStatic else ""
                    print(f"  {t.FullName}.{m.Name}({sig}) -> {m.ReturnType.Name}")
                    count += 1
                    if count > 50:
                        print("  ... (capped at 50)")
                        return
        except Exception:
            continue


def find_static_data_with_7d93(asm):
    """Find every static field whose stringified value contains '7D93'."""
    print(f"\n=== Static fields in {asm.GetName().Name} mentioning '7D93' ===")
    flags = (BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static |
             BindingFlags.DeclaredOnly)
    for t in asm.GetTypes():
        try:
            for f in t.GetFields(flags):
                if f.Name.startswith("<"):
                    continue
                try:
                    v = f.GetValue(None)
                except Exception:
                    continue
                if v is None:
                    continue
                try:
                    s = str(v)
                except Exception:
                    continue
                if "7D93" in s or "PCH" in s and ("Audio" in s or "JARGB" in s):
                    short = s[:600] + ("..." if len(s) > 600 else "")
                    print(f"  {t.FullName}.{f.Name} = {short}")
        except Exception:
            continue


def find_classes_named_7D93(asm):
    """Find classes whose name itself contains '7D93' or 'Z790'."""
    print(f"\n=== Classes in {asm.GetName().Name} named *7D93* or *Z790* ===")
    for t in asm.GetTypes():
        if "7D93" in t.FullName or "Z790" in t.FullName:
            print(f"  {t.FullName}")


def main():
    paths = [
        r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\LEDKeeper2.exe",
        r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\MLModule.dll",
        r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\API_Mystic Light.dll",
    ]
    for p in paths:
        if not os.path.isfile(p):
            print(f"\n(skipping missing: {p})")
            continue
        try:
            asm = Assembly.LoadFrom(p)
            print(f"\n\n{'#' * 70}")
            print(f"# {asm.GetName().Name}")
            print('#' * 70)
        except Exception as e:
            print(f"\nload failed {p}: {e}")
            continue
        try:
            find_classes_named_7D93(asm)
        except Exception as e:
            print(f"  class scan err: {e}")
        try:
            find_methods_with_port(asm)
        except Exception as e:
            print(f"  method scan err: {e}")
        try:
            find_static_data_with_7d93(asm)
        except Exception as e:
            print(f"  static scan err: {e}")


if __name__ == "__main__":
    main()
