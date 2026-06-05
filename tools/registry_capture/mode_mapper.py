r"""Interactive mode-mapper: capture (UI-mode-name -> mode-int) pairs for
one area, by reading the SettingData blob after each MSI-Center Apply.

Usage:
    mode_mapper.py PCH
    mode_mapper.py "Audio Line"
    mode_mapper.py JARGB_V2_2
    mode_mapper.py GPU
    mode_mapper.py RAM

Flow per iteration:
    1. You go into MSI Center, pick a mode for that area, click Apply.
    2. You tell this tool the mode name (e.g. "Breathing").
    3. Tool reads the current SettingData, extracts the mode int for
       the requested area, records the pair.
    4. Loop. Type "done" / "q" / empty line to finish.

On exit: writes a JSON file under
    tools/registry_capture/captures/modemap_<area>.json
with the cumulative mappings (re-runs append, so you can split sessions).
"""
from __future__ import annotations

import json
import sys
import winreg
from pathlib import Path

REG_PATH = r"SOFTWARE\WOW6432Node\MSI\MSI Center\Component\Mystic Light\LED"
REG_ROOT = winreg.HKEY_LOCAL_MACHINE
CAPTURES = Path(__file__).parent / "captures"

# Area aliases -> (device-class prefix, name-to-match-or-"*"-for-first)
AREAS = {
    "pch":         ("M", "PCH"),
    "audio_line":  ("M", "Audio Line"),
    "audio line":  ("M", "Audio Line"),
    "audioline":   ("M", "Audio Line"),
    "jrgb1":       ("M", "JRGB1"),
    "jargb_v2_1":  ("M", "JARGB_V2_1"),
    "jargb_v2_2":  ("M", "JARGB_V2_2"),
    "gpu":         ("V", "*"),
    "ram":         ("T", "*"),
}


def read_setting_data() -> str:
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
        v, t = winreg.QueryValueEx(k, "SettingData")
        if t != winreg.REG_SZ:
            raise RuntimeError(f"SettingData has type {t}, expected REG_SZ")
        return str(v)


def extract_mode(blob: str, prefix: str, name: str) -> tuple[int, str]:
    """Return (mode_int, full_entry) for the matched device entry."""
    for entry in blob.split("|"):
        f = entry.split(",")
        if not f or not f[0].startswith(prefix):
            continue
        if prefix == "M":
            if len(f) < 3 or f[2] != name:
                continue
            mode_idx = 4
        elif prefix == "V":
            if name != "*" and not (len(f) >= 4 and (f[2] == name or f[3] == name)):
                continue
            mode_idx = 5  # GPU has extra index column
        else:  # T (RAM)
            if name != "*" and not (len(f) >= 3 and f[2] == name):
                continue
            mode_idx = 4
        if len(f) <= mode_idx:
            raise RuntimeError(f"Entry too short to read mode field: {entry!r}")
        return int(f[mode_idx]), entry
    raise RuntimeError(
        f"No entry with prefix {prefix!r} and name {name!r} found.\n"
        f"Entries: {[e.split(',')[0:4] for e in blob.split('|')]}"
    )


def load_existing(path: Path) -> dict[str, int]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {k: int(v) for k, v in data.get("modes", {}).items()}
    except Exception:
        return {}


def save(path: Path, area_key: str, prefix: str, modes: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "area": area_key,
        "device_class_prefix": prefix,
        "modes": {k: v for k, v in sorted(modes.items(), key=lambda kv: kv[1])},
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        print("known area aliases:", ", ".join(sorted(set(AREAS))))
        return 2
    area_arg = " ".join(sys.argv[1:]).strip().lower()
    if area_arg not in AREAS:
        print(f"unknown area {area_arg!r}", file=sys.stderr)
        print("try one of:", ", ".join(sorted(set(AREAS))), file=sys.stderr)
        return 2
    prefix, name = AREAS[area_arg]

    safe_name = area_arg.replace(" ", "_")
    out_path = CAPTURES / f"modemap_{safe_name}.json"
    modes = load_existing(out_path)
    if modes:
        print(f"loaded {len(modes)} existing mappings from {out_path}:")
        for n, v in sorted(modes.items(), key=lambda kv: kv[1]):
            print(f"  {v:3d}  {n}")
        print()

    print(f"Target: area={area_arg!r}  prefix={prefix!r}  name={name!r}")
    print("In MSI Center: pick a mode for this area, click Apply.")
    print("Then type the mode name here (empty / 'q' / 'done' to finish).")
    print()

    while True:
        try:
            label = input("mode name (or empty to stop): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if label in ("", "q", "done", "exit"):
            break
        try:
            blob = read_setting_data()
            mode_int, entry = extract_mode(blob, prefix, name)
        except RuntimeError as e:
            print(f"  ERROR: {e}")
            continue
        if label in modes and modes[label] != mode_int:
            print(f"  WARN: {label!r} was {modes[label]} before, now {mode_int}; overwriting")
        modes[label] = mode_int
        print(f"  -> recorded {label!r} = {mode_int}")
        print(f"     (entry: {entry})")

    save(out_path, area_arg, prefix, modes)
    print()
    print(f"saved {len(modes)} mappings to {out_path}")
    if modes:
        print("Summary (sorted by mode int):")
        for n, v in sorted(modes.items(), key=lambda kv: kv[1]):
            print(f"  {v:3d}  {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
