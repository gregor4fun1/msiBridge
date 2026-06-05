"""Snapshot + diff the MSI Center LED registry key.

Subcommands:
    snapshot <out.json>     -- read HKLM\\SOFTWARE\\WOW6432Node\\MSI\\LED
                               (values + child keys recursively) and dump
                               to a JSON file.
    diff <before.json> <after.json>
                            -- print a human-readable diff of two snapshots.

The path is the 32-bit-virtualised LED key because MSI Center is a 32-bit
process. Recon confirmed it exists with at least the values
``Controller``, ``CMD``, ``Status``. After a user clicks "Apply" in MSI
Center we expect additional values like ``SettingData`` and
``ML_UI_Apply`` to appear (per the LEDKeeper2 decomp).
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import winreg
from pathlib import Path
from typing import Any


DEFAULT_REG_PATH = r"SOFTWARE\WOW6432Node\MSI\LED"
REG_ROOT = winreg.HKEY_LOCAL_MACHINE


def _value_to_json(value: Any, vtype: int) -> dict:
    """Convert a raw winreg value into a JSON-safe dict.

    Binary blobs are base64-encoded so we can round-trip them through
    JSON; the diff tool prints them as hex for readability.
    """
    if vtype == winreg.REG_BINARY:
        b = bytes(value) if value is not None else b""
        return {
            "type": "REG_BINARY",
            "base64": base64.b64encode(b).decode("ascii"),
            "length": len(b),
        }
    if vtype == winreg.REG_DWORD:
        return {"type": "REG_DWORD", "value": int(value)}
    if vtype == winreg.REG_QWORD:
        return {"type": "REG_QWORD", "value": int(value)}
    if vtype in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
        return {"type": "REG_SZ", "value": str(value)}
    if vtype == winreg.REG_MULTI_SZ:
        return {"type": "REG_MULTI_SZ", "value": list(value)}
    # Anything we don't recognise -- preserve raw + type id
    try:
        as_bytes = bytes(value) if not isinstance(value, (int, str, list)) else None
    except Exception:
        as_bytes = None
    out: dict = {"type": f"REG_TYPE_{vtype}", "repr": repr(value)}
    if as_bytes is not None:
        out["base64"] = base64.b64encode(as_bytes).decode("ascii")
        out["length"] = len(as_bytes)
    return out


def _read_key(root: int, path: str) -> dict:
    """Recursively read a registry key's values + child keys."""
    try:
        key = winreg.OpenKey(root, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
    except FileNotFoundError:
        return {"_present": False}
    out: dict[str, Any] = {"_present": True, "values": {}, "children": {}}
    try:
        # Values
        i = 0
        while True:
            try:
                name, data, vtype = winreg.EnumValue(key, i)
            except OSError:
                break
            out["values"][name] = _value_to_json(data, vtype)
            i += 1
        # Children
        i = 0
        while True:
            try:
                child = winreg.EnumKey(key, i)
            except OSError:
                break
            out["children"][child] = _read_key(root, f"{path}\\{child}")
            i += 1
    finally:
        winreg.CloseKey(key)
    return out


def cmd_snapshot(out_path: Path, reg_path: str) -> int:
    data = _read_key(REG_ROOT, reg_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = "absent" if not data.get("_present") else (
        f"{len(data['values'])} values, {len(data['children'])} child keys"
    )
    print(f"wrote {out_path}  (path=HKLM\\{reg_path}, {summary})")
    return 0


def _flatten(prefix: str, snap: dict, into: dict) -> None:
    if not snap.get("_present"):
        into[f"{prefix}/<key>"] = "ABSENT"
        return
    for name, v in snap.get("values", {}).items():
        into[f"{prefix}/values/{name}"] = v
    for name, child in snap.get("children", {}).items():
        _flatten(f"{prefix}/{name}", child, into)


def cmd_diff(before_path: Path, after_path: Path) -> int:
    before = json.loads(before_path.read_text(encoding="utf-8"))
    after = json.loads(after_path.read_text(encoding="utf-8"))
    a_flat: dict = {}
    b_flat: dict = {}
    _flatten("/LED", before, a_flat)
    _flatten("/LED", after, b_flat)
    keys = sorted(set(a_flat) | set(b_flat))
    changes = 0
    for k in keys:
        a = a_flat.get(k, "<missing>")
        b = b_flat.get(k, "<missing>")
        if a == b:
            continue
        changes += 1
        print(f"--- {k}")
        print(f"  before: {_short(a)}")
        print(f"   after: {_short(b)}")
    if changes == 0:
        print("(no differences)")
    return 0


def _short(v: Any) -> str:
    if isinstance(v, dict) and "base64" in v:
        raw = base64.b64decode(v["base64"])
        head = raw[:32].hex()
        tail = raw[-8:].hex() if len(raw) > 40 else ""
        return f"{v['type']} len={v.get('length', len(raw))} hex={head}{'...' + tail if tail else ''}"
    return str(v)


def main() -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("out", type=Path)
    s.add_argument("--path", default=DEFAULT_REG_PATH,
                   help=f"HKLM-relative registry path (default: {DEFAULT_REG_PATH})")
    d = sub.add_parser("diff")
    d.add_argument("before", type=Path)
    d.add_argument("after", type=Path)
    args = p.parse_args()
    if args.cmd == "snapshot":
        return cmd_snapshot(args.out, args.path)
    return cmd_diff(args.before, args.after)


if __name__ == "__main__":
    sys.exit(main())
