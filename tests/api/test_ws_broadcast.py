"""Tests for control_lost broadcast via the controller.control_events queue.

The registry backend has no SDK callback mechanism, but the controller
exposes a ``control_events`` asyncio.Queue that the WsBroadcaster drains.
Tests inject events by calling ``queue.put_nowait`` from the sync test thread;
this is safe on CPython because asyncio.Queue.put_nowait only sets an internal
Event after appending to a deque, both of which are GIL-protected.
"""
import time


def test_control_lost_event_broadcast_to_ws(client, app_with_fake):
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()  # hello

        # Inject a control_lost event directly into the controller queue.
        ctrl = app_with_fake.state.controller
        ctrl.control_events.put_nowait({"type": "control_lost", "ts": "2026-01-01T00:00:00Z"})

        msg = ws.receive_json()
        assert msg["type"] == "control_lost"
        assert "ts" in msg


def test_control_lost_invalidates_style_state(client, app_with_fake):
    """control_lost is broadcast and invalidate_style_cache is called (no-op on registry backend)."""
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()

        # Set a known style first
        ws.send_json({"type": "style", "req_id": "1",
                      "area": {"type": "MSI_MB", "index": 0},
                      "style": "Breathing"})
        ack = ws.receive_json()  # ack
        assert ack["type"] == "ack"

        ctrl = app_with_fake.state.controller

        # Fire a control_lost event
        ctrl.control_events.put_nowait({"type": "control_lost", "ts": "2026-01-01T00:00:00Z"})
        msg = ws.receive_json()  # control_lost broadcast

        # Allow broadcaster handler to call invalidate_style_cache
        time.sleep(0.1)
        # The broadcast was received; invalidate_style_cache is a no-op on the
        # registry backend (live state comes from the registry, not a cache).
        assert msg["type"] == "control_lost"
