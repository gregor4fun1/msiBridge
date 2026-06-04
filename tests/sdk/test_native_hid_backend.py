"""Unit tests for NativeHidBackend with hid module monkey-patched.

Hardware-required integration tests (if any) live in tests/integration/
and skip by default per pyproject's pytest addopts.
"""
import pytest

from msi_bridge.sdk import native_hid_backend as nhb
from msi_bridge.sdk.native_hid_protocol import (
    ALL_AREA_OFFSETS,
    AREA_OFFSETS,
    LIGHTING_MODES,
)


class FakeHidDevice:
    def __init__(self) -> None:
        self.feature_writes: list[bytes] = []
        self.output_writes: list[bytes] = []
        self.closed = False

    def send_feature_report(self, data: bytes) -> int:
        self.feature_writes.append(bytes(data))
        return len(data)

    def write(self, data: bytes) -> int:
        self.output_writes.append(bytes(data))
        return len(data)

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def fake_hid(monkeypatch) -> FakeHidDevice:
    dev = FakeHidDevice()
    monkeypatch.setattr(
        nhb.hid, "enumerate",
        lambda vid=None, pid=None: [
            {"path": b"\\\\?\\fake", "vendor_id": 0x1462, "product_id": 0x7D93}
        ],
    )
    monkeypatch.setattr(nhb.hid, "Device", lambda path: dev)
    return dev


def test_initialize_sets_initialized_and_board_pid(fake_hid):
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    assert not b.initialized
    b.initialize()
    assert b.initialized
    assert b.board_pid == 0x7D93


def test_initialize_falls_back_to_protocol_pid_if_wmic_silent(fake_hid, monkeypatch):
    # Force the WMIC fallback to None so we exercise the final default.
    monkeypatch.setattr(nhb, "_baseboard_pid", lambda: None)
    b = nhb.NativeHidBackend(board_pid=None)
    b.initialize()
    assert b.board_pid == nhb.PID


def test_initialize_raises_when_device_absent(monkeypatch):
    monkeypatch.setattr(nhb.hid, "enumerate", lambda vid=None, pid=None: [])
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    with pytest.raises(RuntimeError, match="No MSI LED HID"):
        b.initialize()


def test_release_closes_device_and_is_idempotent(fake_hid):
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    b.initialize()
    b.release()
    assert fake_hid.closed
    assert not b.initialized
    b.release()  # second call is a no-op


def test_set_area_uninitialised_raises(fake_hid):
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    with pytest.raises(RuntimeError):
        b.set_area(0x01, mode=1, r=0, g=0, b=0, brightness=10, speed=1, color_selection=1)


def test_set_area_single_offset_writes_one_feature_report(fake_hid):
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    b.initialize()
    fake_hid.feature_writes.clear()
    b.set_area(0x2A, mode=LIGHTING_MODES["NoAnimation"],
               r=0, g=255, b=0, brightness=10, speed=1, color_selection=1)
    assert len(fake_hid.feature_writes) == 1
    sent = fake_hid.feature_writes[0]
    assert len(sent) == 185
    assert sent[0] == 0x52
    assert sent[42] == 1                            # JRAINBOW2 mode
    assert sent[43:46] == bytes([0, 255, 0])         # Color1 green
    assert sent[46] == 0x29                          # brightness=10, speed=1
    assert sent[47:50] == bytes([0, 255, 0])         # Color2 green
    assert sent[50] & 0x80                            # ColorSel UserDefined
    # Sync bits cleared:
    assert sent[82] == 0x80
    assert sent[83] == 0x00
    assert sent[184] == 0                            # Save=false


def test_set_area_list_of_offsets_writes_all_in_one_frame(fake_hid):
    # PCH on MS-7D93 = [0x54, 0x5E, 0x68, 0x72]
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    b.initialize()
    fake_hid.feature_writes.clear()
    b.set_area([0x54, 0x5E, 0x68, 0x72],
               mode=LIGHTING_MODES["NoAnimation"],
               r=255, g=0, b=0, brightness=10, speed=1, color_selection=1)
    assert len(fake_hid.feature_writes) == 1
    sent = fake_hid.feature_writes[0]
    assert sent[0x54] == 1 and sent[0x55] == 255 and sent[0x56] == 0 and sent[0x57] == 0
    assert sent[0x5E] == 1 and sent[0x5F] == 255
    assert sent[0x68] == 1 and sent[0x69] == 255
    assert sent[0x72] == 1 and sent[0x73] == 255
    # Untouched areas stay at the initial-buffer state (Disabled, mode=0).
    assert sent[0x2A] == 0    # JARGB_V2_2 mode = Disable
    assert sent[0x01] == 0    # JRGB1 mode = Disable


def test_initial_buffer_has_all_areas_disabled(fake_hid):
    """After initialize(), an untouched area write must show every OTHER
    area at mode=Disable, NOT at SDK-default colours. Otherwise the bridge
    would unexpectedly turn on every header on the first write."""
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    b.initialize()
    fake_hid.feature_writes.clear()
    # One write to the smallest possible area to flush the buffer
    b.set_area(0x01, mode=1, r=0, g=0, b=255, brightness=10, speed=1, color_selection=1)
    sent = fake_hid.feature_writes[0]
    # Every other area must be mode=0 (Disable), not the SDK default mode 1
    for off in ALL_AREA_OFFSETS:
        if off == 0x01:
            continue
        assert sent[off] == 0, (
            f"area 0x{off:02X} mode is 0x{sent[off]:02X}, expected 0 (Disable)"
        )


def test_consecutive_set_area_calls_accumulate_state(fake_hid):
    """Setting PCH then JARGB_V2_2 must leave both visible in the SECOND
    write -- not reset PCH to its initial state. This is the bug fix for
    the issue where every set_area call clobbered the others."""
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    b.initialize()
    fake_hid.feature_writes.clear()
    # First: PCH red
    b.set_area([0x54, 0x5E, 0x68, 0x72],
               mode=1, r=255, g=0, b=0, brightness=10, speed=1, color_selection=1)
    # Second: JARGB_V2_2 green
    b.set_area(0x2A, mode=1, r=0, g=255, b=0, brightness=10, speed=1, color_selection=1)
    assert len(fake_hid.feature_writes) == 2
    second = fake_hid.feature_writes[1]
    # PCH still red:
    assert second[0x54] == 1 and second[0x55] == 255 and second[0x56] == 0 and second[0x57] == 0
    assert second[0x5E] == 1 and second[0x5F] == 255
    assert second[0x68] == 1 and second[0x69] == 255
    assert second[0x72] == 1 and second[0x73] == 255
    # JARGB_V2_2 now green:
    assert second[0x2A] == 1
    assert second[0x2B:0x2E] == bytes([0, 255, 0])


def test_set_global_switch_writes_64_byte_output_report(fake_hid):
    b = nhb.NativeHidBackend(board_pid=0x7D93)
    b.initialize()
    fake_hid.output_writes.clear()
    b.set_global_switch(on=True)
    assert len(fake_hid.output_writes) == 1
    sent = fake_hid.output_writes[0]
    assert len(sent) == 64
    assert sent[0] == 0x01
    assert sent[1] == 0xBB
    assert sent[6] == 0x01

    b.set_global_switch(on=False)
    sent2 = fake_hid.output_writes[1]
    assert sent2[6] == 0x00
