"""Search MSI Center's .NET assemblies for the place that maps internal
LED-area enum names (JRAINBOW1, OnboardLED, ...) to the user-friendly
labels MSI Center shows in the UI (JARGB_V2_1, PCH, Audio Line, ...).

Two likely sources:
- Embedded resource streams (.resources / .resx) inside an assembly
- Hardcoded string tables in the API_Mystic Light or MLModule assemblies
"""
from __future__ import annotations

import sys
import clr
from System import AppDomain
from System.IO import StreamReader
from System.Reflection import Assembly
from System.Resources import ResourceReader

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"

LABELS_OF_INTEREST = ("PCH", "Audio Line", "JARGB_V2", "JRAINBOW",
                       "OnboardLED", "JPIPE", "Audio_Line", "AudioLine")


def _r(_s, a):
    name = a.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try: return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except Exception: pass
    return None
AppDomain.CurrentDomain.AssemblyResolve += _r


def scan_assembly(path: str) -> None:
    try:
        asm = Assembly.LoadFrom(path)
    except Exception as e:
        print(f"  load failed: {e}")
        return
    print(f"  {asm.FullName}")
    resnames = list(asm.GetManifestResourceNames())
    if not resnames:
        print(f"    (no embedded resources)")
        return
    for rn in resnames:
        try:
            stream = asm.GetManifestResourceStream(rn)
            size = stream.Length if stream else 0
            print(f"    resource: {rn}  size={size}")
            # If it looks like a .resources stream, parse it
            if rn.endswith(".resources"):
                try:
                    rr = ResourceReader(stream)
                    for entry in rr:
                        key = entry.Key
                        val = entry.Value
                        sval = str(val) if val is not None else ""
                        if any(x.lower() in sval.lower() or x.lower() in key.lower()
                                for x in LABELS_OF_INTEREST):
                            print(f"      {key!r} = {sval!r}")
                except Exception as ex:
                    pass
            else:
                # Try to read as text and scan for our labels
                try:
                    raw = bytearray(size)
                    stream.Read(raw, 0, size)
                    text = bytes(raw).decode("utf-8", errors="ignore")
                    for label in LABELS_OF_INTEREST:
                        if label in text:
                            # Print surrounding context
                            i = text.find(label)
                            ctx = text[max(0, i - 40):i + 60]
                            print(f"      HIT {label!r}: ...{ctx!r}...")
                            break
                except Exception:
                    pass
        except Exception as ex:
            print(f"    resource read failed: {ex}")


def main():
    # Try every .dll in MSI Center and the Mystic Light dir.
    import os
    candidates = []
    for root, _dirs, files in os.walk(MSI_CENTER_DIR):
        for f in files:
            if f.lower().endswith((".dll", ".exe")) and ("Mystic" in f or "API" in f or "MLM" in f):
                candidates.append(os.path.join(root, f))

    print(f"Scanning {len(candidates)} assemblies for label resources...")
    for path in candidates:
        print(f"\n=== {path} ===")
        scan_assembly(path)


if __name__ == "__main__":
    main()
