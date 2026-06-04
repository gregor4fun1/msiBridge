"""Reflect on LEDKeeper2.exe to find the board->area->bytes mapping data.

LEDKeeper2 is the .NET daemon MSI Center uses for LED control. If MSI
hardcoded the per-board area definitions anywhere, this is the most
likely place — the binary strings already show PCH_1..6 / JARGB_V2_1 etc.

Strategy:
1. Load LEDKeeper2 with all its dependencies via AssemblyResolve.
2. List every exported type whose name hints at board/area/mapping.
3. For each promising type, dump its public static fields (those often
   hold lookup tables / data registries).
4. Special-case static dictionaries / arrays containing strings like
   'PCH', 'Audio Line', 'JARGB_V2_1' — those are the goldmine.
"""
from __future__ import annotations

import os
import re
import clr
from System import AppDomain
from System.Reflection import Assembly, BindingFlags

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"

# Search every MSI Center subfolder for dependencies.
SEARCH_PATHS = []
for root, dirs, _files in os.walk(MSI_CENTER_DIR):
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


def dump_static_data(t):
    """Dump every public static field of `t` and look for the labels."""
    flags = BindingFlags.Public | BindingFlags.Static | BindingFlags.NonPublic
    interesting_strings = ("PCH", "Audio Line", "JARGB_V2", "JRAINBOW", "7D93", "MS_7D93")
    for f in t.GetFields(flags):
        if f.Name.startswith("<"):
            continue
        try:
            v = f.GetValue(None)
        except Exception:
            continue
        if v is None:
            continue
        # Stringify and check for our keywords
        try:
            s = str(v)
        except Exception:
            s = "<unstr>"
        if any(kw in s for kw in interesting_strings):
            # Truncate
            short = s[:600] if len(s) > 600 else s
            print(f"    [{f.FieldType.Name}] {f.Name} = {short}")
            if len(s) > 600:
                print(f"        ... (+{len(s)-600} more chars)")
        elif "Dictionary" in f.FieldType.Name or "List" in f.FieldType.Name:
            # Worth peeking at collections even without keyword match
            try:
                count = v.Count if hasattr(v, "Count") else len(v)
                print(f"    [{f.FieldType.Name}] {f.Name} count={count}")
            except Exception:
                pass


def main():
    # Load LEDKeeper2 + dependencies
    print("Loading LEDKeeper2 with dependency resolution...")
    asm = Assembly.LoadFrom(rf"{ML_DIR}\LEDKeeper2.exe")
    print(f"  {asm.FullName}")

    types = list(asm.GetExportedTypes())
    print(f"\n{len(types)} exported types")

    # Print every type whose name hints at LED area mapping
    print("\n=== Promising types (name match) ===")
    pat = re.compile(r"Board|Area|Map|Setting|Effect|Layout|Hardware|MB_|Z790|7D93|PCH|Audio|Item|Profile|Config|Data|Sync", re.IGNORECASE)
    promising = [t for t in types if pat.search(t.FullName)]
    for t in promising[:100]:
        print(f"  - {t.FullName}")
    if len(promising) > 100:
        print(f"  ... ({len(promising) - 100} more)")

    # For each, dump static data fields and see if any contain our labels
    print("\n\n=== Static data dump (only fields whose values mention PCH/Audio Line/...) ===")
    for t in promising:
        try:
            dump_static_data(t)
        except Exception as e:
            pass


if __name__ == "__main__":
    main()
