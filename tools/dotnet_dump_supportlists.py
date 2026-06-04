"""Dump every nested type of MSI_7B10Led whose name starts with 'SupportList_'
and check whether MS_7D93 is a member. Each matching list tells us which
hardware feature the user's board supports.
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


def main():
    asm = Assembly.LoadFrom(r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\LEDKeeper2.exe")
    target_pid_name = "MS_7D93"

    # Find every nested type of MSI_7B10Led that's an enum named SupportList_*
    parent = "MSI_LED.MSI_7B10Led"
    print(f"All SupportList_* enums under {parent}:")
    in_lists = []
    not_in_lists = []
    for t in asm.GetTypes():
        if not t.FullName.startswith(parent + "+SupportList"):
            continue
        if not t.IsEnum:
            continue
        names = list(t.GetEnumNames())
        has_us = target_pid_name in names
        sym = "YES" if has_us else " no"
        suffix = t.FullName.split("+", 1)[1]
        print(f"  {sym} {suffix:35s}  ({len(names)} entries)")
        if has_us:
            in_lists.append(suffix)
        else:
            not_in_lists.append(suffix)

    print(f"\n=== Your board MS_7D93 IS IN ({len(in_lists)}): ===")
    for s in in_lists:
        print(f"  {s}")

    print(f"\n=== Your board MS_7D93 IS NOT IN ({len(not_in_lists)}): ===")
    for s in not_in_lists:
        print(f"  {s}")

    # Look at OTHER board-specific lists too (Combine_*, Disable_*, Show_*, etc.)
    print(f"\n=== All other enums under {parent} that mention your board ===")
    for t in asm.GetTypes():
        if not t.FullName.startswith(parent + "+"):
            continue
        if not t.IsEnum:
            continue
        if t.FullName.endswith("+SupportList"):
            continue
        if "SupportList" in t.FullName:
            continue  # already shown
        names = list(t.GetEnumNames())
        if target_pid_name in names:
            suffix = t.FullName.split("+", 1)[1]
            print(f"  {suffix}  ({len(names)} entries)")


if __name__ == "__main__":
    main()
