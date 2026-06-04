"""Decode a USB-HID .pcap to find writes addressed to MSI's LED controller
(VID=0x1462 / PID=0x7D93). Prints every OUT URB with its payload bytes so
we can diff against the buffer our PoC sent.

Usage:
    .\\.venv\\Scripts\\python.exe tools\\usb_capture\\decode_pcap.py path\\to\\capture.pcap [report_id_filter]

Optional second argument: report-id filter (e.g. 0x52 to show only the
185-byte LED feature reports).

Optional flags:
    --tshark-path PATH    Path to tshark.exe if not at the default Windows location.
    --all-hid             Fall back to printing ALL HID-like traffic (useful when VID/PID
                          is never on the wire after enumeration).
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional, Tuple

# ---- constants -----------------------------------------------------------

TARGET_VID = 0x1462
TARGET_PID = 0x7D93
DEFAULT_TSHARK = r"C:\Program Files\Wireshark\tshark.exe"

# USB control request types / codes
LIBUSB_REQUEST_SET_REPORT = 0x09
LIBUSB_REQUEST_GET_REPORT = 0x01
HID_REPORT_TYPE_FEATURE = 0x03
HID_REPORT_TYPE_INPUT = 0x01
HID_REPORT_TYPE_OUTPUT = 0x02

CLUSTER_GAP_S = 0.5  # seconds between packets before we call it a new action


# ---- helpers -------------------------------------------------------------

def _safe_int(value: str, base: int = 16) -> Optional[int]:
    """Parse integer, return None on failure."""
    try:
        return int(str(value).replace(":", "").replace("0x", "").replace("0X", ""), base)
    except (ValueError, TypeError):
        return None


def _hex_dump(data: bytes, indent: int = 2) -> str:
    """Return a hex dump string in 16-byte rows (plain ASCII, no box drawing)."""
    pad = " " * indent
    lines: List[str] = []
    for offset in range(0, len(data), 16):
        chunk = data[offset : offset + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        # pad short last row so ASCII column aligns
        hex_part = f"{hex_part:<47}"
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{pad}{offset:04x}  {hex_part}  {ascii_part}")
    return "\n".join(lines)


def _request_type_str(bm_request_type: int) -> str:
    direction = "IN" if (bm_request_type & 0x80) else "OUT"
    type_bits = (bm_request_type >> 5) & 0x03
    type_name = {0: "Standard", 1: "Class", 2: "Vendor"}.get(type_bits, "Reserved")
    recipient_bits = bm_request_type & 0x1F
    recipient = {0: "Device", 1: "Interface", 2: "Endpoint", 3: "Other"}.get(recipient_bits, "?")
    return f"{direction} {type_name} {recipient}"


def _hid_control_desc(b_request: int, w_value: int) -> str:
    """Human-readable description of an HID control transfer."""
    report_type = (w_value >> 8) & 0xFF
    report_id = w_value & 0xFF
    type_name = {
        HID_REPORT_TYPE_INPUT: "INPUT",
        HID_REPORT_TYPE_OUTPUT: "OUTPUT",
        HID_REPORT_TYPE_FEATURE: "FEATURE",
    }.get(report_type, f"type=0x{report_type:02x}")

    if b_request == LIBUSB_REQUEST_SET_REPORT:
        verb = "SET_REPORT"
    elif b_request == LIBUSB_REQUEST_GET_REPORT:
        verb = "GET_REPORT"
    else:
        verb = f"bRequest=0x{b_request:02x}"

    return f"{verb} type={type_name} id=0x{report_id:02x}"


# ---- packet extraction ---------------------------------------------------

def _get_field(pkt_layer, *names: str) -> Optional[str]:
    """Try multiple field names on a layer, return first match."""
    for name in names:
        try:
            val = getattr(pkt_layer, name)
            if val is not None and str(val) != "":
                return str(val)
        except AttributeError:
            pass
    return None


def _extract_payload(pkt) -> Optional[bytes]:
    """Extract raw payload bytes from a packet.

    USBPcap/pyshark exposes payload in various fields depending on
    transfer type and tshark version.  We try all known locations.
    """
    candidates: List[str] = []

    # Try usb layer fields
    try:
        usb = pkt.usb
        for field_name in (
            "usb_capdata",          # older tshark
            "capdata",
            "usb_data_fragment",    # newer tshark / bulk
            "data_fragment",
            "usb_data",
            "data",
        ):
            raw = _get_field(usb, field_name)
            if raw:
                candidates.append(raw)
    except AttributeError:
        pass

    # Try dedicated DATA layer
    try:
        data_layer = pkt["DATA"]
        raw = _get_field(data_layer, "data")
        if raw:
            candidates.append(raw)
    except (AttributeError, KeyError):
        pass

    # Try usbhid layer
    try:
        hid_layer = pkt.usbhid
        raw = _get_field(hid_layer, "usbhid_data", "data")
        if raw:
            candidates.append(raw)
    except AttributeError:
        pass

    # Decode the first valid candidate
    for raw in candidates:
        # pyshark returns colon-separated hex bytes: "52:01:ff:00:..."
        raw_clean = raw.replace(":", "").replace(" ", "")
        if raw_clean:
            try:
                return bytes.fromhex(raw_clean)
            except ValueError:
                continue
    return None


def _extract_setup(pkt) -> Optional[dict]:
    """Extract USB control-transfer setup packet fields."""
    try:
        usb = pkt.usb
        bm = _get_field(usb, "usb_bmrequesttype", "bmrequesttype")
        br = _get_field(usb, "usb_brequest", "brequest")
        wv = _get_field(usb, "usb_wvalue", "wvalue")
        wi = _get_field(usb, "usb_windex", "windex")
        wl = _get_field(usb, "usb_wlength", "wlength")

        if not all([bm, br, wv]):
            return None

        bm_int = _safe_int(bm) if bm else None
        br_int = _safe_int(br) if br else None
        wv_int = _safe_int(wv) if wv else None
        wi_int = _safe_int(wi) if wi else 0
        wl_int = _safe_int(wl) if wl else None

        if bm_int is None or br_int is None or wv_int is None:
            return None

        return {
            "bmRequestType": bm_int,
            "bRequest": br_int,
            "wValue": wv_int,
            "wIndex": wi_int,
            "wLength": wl_int,
        }
    except AttributeError:
        return None


def _get_direction(pkt) -> str:
    """Return 'IN', 'OUT', or '?'."""
    try:
        endpoint_addr = _get_field(pkt.usb, "usb_endpoint_address", "endpoint_address")
        if endpoint_addr:
            addr = _safe_int(endpoint_addr)
            if addr is not None:
                return "IN" if (addr & 0x80) else "OUT"
        # Fallback: check _ws_expert or src/dst fields
        src = _get_field(pkt.usb, "usb_src", "src")
        if src and "host" in str(src).lower():
            return "OUT"
        if src:
            return "IN"
    except AttributeError:
        pass
    return "?"


def _get_transfer_type(pkt) -> str:
    """Return transfer type string: 'control', 'interrupt', 'bulk', 'isochronous', or '?'."""
    type_map = {"0": "control", "1": "isochronous", "2": "bulk", "3": "interrupt"}
    try:
        raw = _get_field(pkt.usb, "usb_transfer_type", "transfer_type")
        if raw:
            val = str(_safe_int(raw)) if raw.startswith("0x") or raw.startswith("0X") else raw.strip()
            return type_map.get(val, raw.strip())
    except AttributeError:
        pass
    return "?"


def _get_endpoint(pkt) -> str:
    try:
        raw = _get_field(pkt.usb, "usb_endpoint_address", "endpoint_address")
        if raw:
            addr = _safe_int(raw)
            if addr is not None:
                return f"0x{addr:02x}"
    except AttributeError:
        pass
    return "?"


def _get_device_address(pkt) -> Optional[int]:
    """Return the USB device address (not host address)."""
    try:
        raw = _get_field(pkt.usb, "usb_device_address", "device_address")
        if raw:
            return _safe_int(raw, 10) or _safe_int(raw)
    except AttributeError:
        pass
    return None


def _get_bus_id(pkt) -> Optional[int]:
    try:
        raw = _get_field(pkt.usb, "usb_bus_id", "bus_id")
        if raw:
            return _safe_int(raw, 10) or _safe_int(raw)
    except AttributeError:
        pass
    return None


# ---- first pass: find device address -------------------------------------

def find_device_address(cap_path: str, tshark_path: str) -> Optional[Tuple[int, int]]:
    """Return (bus_id, device_address) for VID=0x1462 / PID=0x7D93, or None."""
    import pyshark

    print(f"[pass 1] Scanning {cap_path} for MSI device (VID=0x{TARGET_VID:04X} PID=0x{TARGET_PID:04X}) ...")

    # Try a display filter first; if tshark doesn't know these fields it'll return 0 packets
    for attempt, df in enumerate([
        f"usb.idVendor == 0x{TARGET_VID:04x} && usb.idProduct == 0x{TARGET_PID:04x}",
        None,  # no filter - scan everything
    ]):
        try:
            cap = pyshark.FileCapture(
                cap_path,
                display_filter=df,
                tshark_path=tshark_path,
                keep_packets=False,
            )
            found: Optional[Tuple[int, int]] = None
            for pkt in cap:
                try:
                    # Look for explicit VID/PID fields
                    usb = pkt.usb
                    vid_raw = _get_field(usb, "usb_idvendor", "idvendor")
                    pid_raw = _get_field(usb, "usb_idproduct", "idproduct")
                    if vid_raw and pid_raw:
                        vid = _safe_int(vid_raw)
                        pid = _safe_int(pid_raw)
                        if vid == TARGET_VID and pid == TARGET_PID:
                            bus = _get_bus_id(pkt) or 0
                            addr = _get_device_address(pkt)
                            if addr is not None:
                                found = (bus, addr)
                                break
                except AttributeError:
                    pass
            cap.close()
            if found:
                return found
        except Exception as exc:
            print(f"  [warn] pass-1 attempt {attempt}: {exc}")

    return None


# ---- second pass: collect packets ----------------------------------------

class UrbRecord:
    __slots__ = ("timestamp", "direction", "transfer_type", "endpoint", "payload", "setup")

    def __init__(
        self,
        timestamp: float,
        direction: str,
        transfer_type: str,
        endpoint: str,
        payload: Optional[bytes],
        setup: Optional[dict],
    ):
        self.timestamp = timestamp
        self.direction = direction
        self.transfer_type = transfer_type
        self.endpoint = endpoint
        self.payload = payload
        self.setup = setup


def collect_packets(
    cap_path: str,
    tshark_path: str,
    device_addr: Optional[int],
    bus_id: Optional[int],
    report_id_filter: Optional[int],
    all_hid: bool,
) -> List[UrbRecord]:
    import pyshark

    # Build display filter
    if device_addr is not None and not all_hid:
        df = f"usb.device_address == {device_addr}"
        if bus_id is not None:
            df = f"usb.bus_id == {bus_id} && usb.device_address == {device_addr}"
    else:
        df = "usb"  # all USB traffic

    print(f"[pass 2] Collecting packets with filter: {df!r}")

    try:
        cap = pyshark.FileCapture(
            cap_path,
            display_filter=df,
            tshark_path=tshark_path,
            keep_packets=False,
        )
    except Exception as exc:
        print(f"[error] Could not open capture: {exc}")
        return []

    records: List[UrbRecord] = []
    skipped = 0

    for pkt in cap:
        try:
            ts = float(pkt.sniff_timestamp)
            direction = _get_direction(pkt)
            transfer_type = _get_transfer_type(pkt)
            endpoint = _get_endpoint(pkt)
            payload = _extract_payload(pkt)
            setup = _extract_setup(pkt) if transfer_type == "control" else None

            # Skip packets with no payload if not a control setup stage
            if payload is None and setup is None:
                skipped += 1
                continue

            # Apply report-id filter if requested
            if report_id_filter is not None and payload and len(payload) >= 1:
                if payload[0] != report_id_filter:
                    skipped += 1
                    continue

            records.append(UrbRecord(ts, direction, transfer_type, endpoint, payload, setup))
        except AttributeError:
            skipped += 1
        except Exception:
            skipped += 1

    cap.close()
    if skipped:
        print(f"[pass 2] Skipped {skipped} packets (no payload / filtered out)")
    return records


# ---- clustering and printing ---------------------------------------------

def cluster_records(records: List[UrbRecord]) -> List[List[UrbRecord]]:
    """Group records into actions: consecutive packets within CLUSTER_GAP_S."""
    if not records:
        return []
    clusters: List[List[UrbRecord]] = []
    current: List[UrbRecord] = [records[0]]
    for rec in records[1:]:
        if rec.timestamp - current[-1].timestamp <= CLUSTER_GAP_S:
            current.append(rec)
        else:
            clusters.append(current)
            current = [rec]
    clusters.append(current)
    return clusters


def format_control_header(setup: dict) -> str:
    bm = setup["bmRequestType"]
    br = setup["bRequest"]
    wv = setup["wValue"]
    wi = setup["wIndex"]
    wl = setup["wLength"]
    rt_str = _request_type_str(bm)
    desc = _hid_control_desc(br, wv)
    return (
        f"ctrl [{rt_str}] {desc} "
        f"wIndex=0x{wi:04x} wLength={wl}"
    )


def print_clusters(clusters: List[List[UrbRecord]]) -> None:
    for idx, cluster in enumerate(clusters, 1):
        t0 = cluster[0].timestamp
        print(f"\n--- Action #{idx} at t={t0:.3f}s ({len(cluster)} packet(s)) ---")

        for rec in cluster:
            dir_tag = rec.direction
            tt = rec.transfer_type
            ep = rec.endpoint
            plen = len(rec.payload) if rec.payload else 0

            if tt == "control" and rec.setup is not None:
                ctrl_hdr = format_control_header(rec.setup)
                print(f"[{dir_tag}] {ctrl_hdr} len={plen}")
            else:
                print(f"[{dir_tag}] {tt} EP={ep} len={plen}")

            if rec.payload:
                print(_hex_dump(rec.payload))
            else:
                print("  (no payload data)")


# ---- main ----------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Decode USB .pcap to find HID writes to MSI LED controller."
    )
    parser.add_argument("pcap", help="Path to .pcap / .pcapng file")
    parser.add_argument(
        "report_id",
        nargs="?",
        default=None,
        help="Optional report-ID filter (e.g. 0x52). Only packets whose first byte matches are shown.",
    )
    parser.add_argument(
        "--tshark-path",
        default=None,
        help=f"Path to tshark.exe (default: {DEFAULT_TSHARK!r} if it exists, else PATH)",
    )
    parser.add_argument(
        "--all-hid",
        action="store_true",
        help="Print ALL USB traffic, not just the MSI device (useful when VID/PID never appears)",
    )
    args = parser.parse_args()

    # Resolve tshark path
    tshark_path: Optional[str] = args.tshark_path
    if tshark_path is None:
        if os.path.isfile(DEFAULT_TSHARK):
            tshark_path = DEFAULT_TSHARK
        # else leave None -> pyshark searches PATH

    # Resolve report-id filter
    report_id_filter: Optional[int] = None
    if args.report_id is not None:
        report_id_filter = int(args.report_id, 0)

    pcap_path = os.path.abspath(args.pcap)
    if not os.path.isfile(pcap_path):
        print(f"[error] File not found: {pcap_path}")
        sys.exit(1)

    print(f"=== {pcap_path} ===")
    if tshark_path:
        print(f"[info] Using tshark: {tshark_path}")

    # Pass 1: find device address
    device_addr: Optional[int] = None
    bus_id: Optional[int] = None
    if not args.all_hid:
        result = find_device_address(pcap_path, tshark_path)
        if result:
            bus_id, device_addr = result
            print(f"Found MSI device at USB address {device_addr} (bus {bus_id}).")
        else:
            print(
                "WARNING: MSI device (VID=0x1462/PID=0x7D93) not found by VID/PID scan.\n"
                "         This is normal if the device was already enumerated before capture started.\n"
                "         Falling back to ALL USB traffic -- use --all-hid to silence this warning."
            )

    # Pass 2: collect & print
    records = collect_packets(
        pcap_path,
        tshark_path,
        device_addr,
        bus_id,
        report_id_filter,
        args.all_hid or device_addr is None,
    )

    if not records:
        print("\n[result] No matching packets found.")
        if report_id_filter is not None:
            print(f"         (filter was: first byte == 0x{report_id_filter:02x})")
        sys.exit(0)

    clusters = cluster_records(records)
    print(f"\n[result] {len(records)} packet(s) in {len(clusters)} action(s).")
    print_clusters(clusters)


if __name__ == "__main__":
    main()
