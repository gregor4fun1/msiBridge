"""Decrypt MSI Center's 'Mystic Light Online Data.dat' to reveal the
per-board area mapping. Reproduces the AES-CBC scheme from
SyncData.C_Encrypt (decompiled from MSI Center's SyncData.dll).

Crypto:
  Key  = SHA256(UTF8("DD8127F"))     # 32 bytes
  IV   = MD5   (UTF8("DD8127F"))     # 16 bytes
  Mode = AES-256-CBC, PKCS7 padding

File format:
  bytes[0..7]   = literal "!!MSI!!" magic prefix
  bytes[7..]    = ASCII base64 of AES ciphertext

Decrypted content is text with lines like:
  M01|<MainDevice>|<DisplayName>|<ShowName1>,<HeaderByte>,<Chipest>,<HexBytes>,...|<ShowName2>,...

Where <HexBytes> is the LIST of LED-area bytes that this UI-area writes
to (e.g. '13151B1C1E1F' = bytes 0x13, 0x15, 0x1B, 0x1C, 0x1E, 0x1F).
"""
from __future__ import annotations

import base64
import hashlib
import sys
from pathlib import Path

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

DAT_CANDIDATES = [
    Path(r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\Mystic Light Online Data.dat"),
    Path(r"C:\Program Files (x86)\MSI\MSI Center\Data\Mystic Light Online Data.dat"),
    Path(r"C:\Program Files (x86)\MSI\MSI Center\Data\Mystic Light Support List Data.dat"),
]

CRYPTO_KEY = format(232345599, "X")  # = "DD8127F"


def decrypt(blob: bytes) -> str:
    # Strip the 7-byte "!!MSI!!" magic
    assert blob[:7] == b"!!MSI!!", f"Unexpected magic: {blob[:7]!r}"
    b64 = blob[7:].decode("ascii", errors="ignore").strip()
    ct = base64.b64decode(b64)

    key = hashlib.sha256(CRYPTO_KEY.encode("utf-8")).digest()
    iv = hashlib.md5(CRYPTO_KEY.encode("utf-8")).digest()

    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    padded = decryptor.update(ct) + decryptor.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    plain = unpadder.update(padded) + unpadder.finalize()
    return plain.decode("utf-8")


def parse_board_entries(text: str, board_filter: str | None = None):
    """Yield (board_name, [(show_name, header_byte_hex, chipest, bytes_hex)]) tuples."""
    # Find the [SyncData] section start
    started = False
    for raw_line in text.split("\r\n"):
        if "[SyncData]" in raw_line:
            started = True
            continue
        if not started:
            continue
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("|")
        if len(parts) < 4:
            continue
        item_type = parts[0]
        if not item_type.startswith("M"):  # only motherboards (M01..M03)
            continue
        main_device = parts[1]
        display_name = parts[2]
        if board_filter and board_filter not in main_device and board_filter not in display_name:
            continue
        areas = []
        for entry in parts[3:]:
            fields = entry.split(",")
            if len(fields) < 4:
                continue
            show_name = fields[0]
            header_byte = fields[1]
            chipest = fields[2]
            bytes_hex = fields[3]
            areas.append((show_name, header_byte, chipest, bytes_hex))
        yield (item_type, main_device, display_name, areas)


def main():
    board_id = sys.argv[1] if len(sys.argv) > 1 else "7D93"

    for p in DAT_CANDIDATES:
        if not p.is_file():
            continue
        print(f"\n=== {p}  (size={p.stat().st_size}) ===")
        try:
            text = decrypt(p.read_bytes())
        except Exception as e:
            print(f"  decrypt failed: {e}")
            continue
        print(f"  decrypted: {len(text)} chars")

        # Full raw line dump for our board to see ALL fields
        for raw in text.split("\r\n"):
            if not raw.strip():
                continue
            if board_id not in raw:
                continue
            print(f"\n  RAW: {raw}\n")
            parts = raw.split("|")
            for i, p in enumerate(parts):
                print(f"    [{i}] {p}")
            # Decode each area entry's fields
            print("\n  AREA-ENTRY-FIELDS:")
            for entry_idx, entry in enumerate(parts[3:], start=3):
                fields = entry.split(",")
                print(f"    Area entry #{entry_idx - 3}:")
                for fi, fv in enumerate(fields):
                    print(f"      F[{fi}] = {fv!r}")
                print()


if __name__ == "__main__":
    main()
