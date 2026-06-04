"""Dump raw bytes of all embedded resource streams + grep for area labels."""
from __future__ import annotations

import re
import clr
from System import AppDomain
from System.Reflection import Assembly

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"

KEYWORDS = ("PCH", "Audio Line", "Audio_Line", "AudioLine", "JARGB_V2",
             "JARGB", "JRAINBOW", "JRGB", "OnboardLED", "JPIPE",
             "MS-7D93", "7D93")


def _r(_s, a):
    name = a.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try: return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except Exception: pass
    return None
AppDomain.CurrentDomain.AssemblyResolve += _r


def dump_stream_bytes(stream) -> bytes:
    size = int(stream.Length)
    arr = bytearray(size)
    stream.Read(arr, 0, size)
    return bytes(arr)


def scan_assembly(path: str) -> None:
    try:
        asm = Assembly.LoadFrom(path)
    except Exception as e:
        return
    for rn in asm.GetManifestResourceNames():
        try:
            stream = asm.GetManifestResourceStream(rn)
            if stream is None:
                continue
            raw = dump_stream_bytes(stream)
        except Exception:
            continue
        # Try ASCII, UTF-8, UTF-16LE
        for enc in ("ascii", "utf-8", "utf-16-le"):
            try:
                text = raw.decode(enc, errors="ignore")
            except Exception:
                continue
            hits = []
            for kw in KEYWORDS:
                for m in re.finditer(re.escape(kw), text):
                    i = m.start()
                    ctx = text[max(0, i - 30):i + len(kw) + 30]
                    # collapse repeated NULs from UTF-16 representations
                    ctx_clean = ctx.replace("\x00", " ")
                    ctx_clean = re.sub(r"\s+", " ", ctx_clean).strip()
                    if 10 < len(ctx_clean) < 200:
                        hits.append((kw, ctx_clean))
            if hits:
                print(f"\n{path}")
                print(f"  resource: {rn}  enc={enc}")
                seen = set()
                for kw, ctx in hits:
                    if ctx in seen:
                        continue
                    seen.add(ctx)
                    print(f"    [{kw:15s}] ...{ctx}...")
                break  # one encoding's enough


def main():
    import os
    for root, _dirs, files in os.walk(MSI_CENTER_DIR):
        for f in files:
            if f.lower().endswith((".dll", ".exe")):
                p = os.path.join(root, f)
                scan_assembly(p)


if __name__ == "__main__":
    main()
