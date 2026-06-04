"""Print the exact signatures of Set_ColorSetting / Set_StyleSetting /
Set_SendLedSetting / Set_LEDGlobal on MSI_7B10Led — parameter names AND
types. We're seeing rainbow effects regardless of which mode/color we
send; the most likely cause is a wrong argument order.
"""
from __future__ import annotations

import os
import clr  # noqa: F401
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
                try:
                    return Assembly.LoadFrom(p)
                except Exception:
                    pass
    return None


AppDomain.CurrentDomain.AssemblyResolve += _resolve


def main():
    asm = Assembly.LoadFrom(
        r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\MysticLight_AllDevice.dll"
    )
    t = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
    flags = (BindingFlags.Public | BindingFlags.NonPublic |
             BindingFlags.Instance | BindingFlags.Static |
             BindingFlags.DeclaredOnly)

    interesting = ("Set_ColorSetting", "Set_StyleSetting", "Set_SendLedSetting",
                   "Set_LEDGlobal", "Init", "IsDeviceConnect", "CloseDevice",
                   "Get_ColorSetting", "Get_StyleSetting")
    print("=== Methods on MSI_7B10Led ===\n")
    for m in t.GetMethods(flags):
        if m.Name not in interesting:
            continue
        params = m.GetParameters()
        parts = []
        for p in params:
            attr = ""
            if p.IsOut: attr += "[out] "
            if p.ParameterType.IsByRef: attr += "[ref] "
            parts.append(f"{attr}{p.ParameterType.Name} {p.Name}")
        sig = ", ".join(parts)
        ret = m.ReturnType.Name
        print(f"  {ret:8s} {m.Name}({sig})")


if __name__ == "__main__":
    main()
