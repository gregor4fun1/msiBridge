import asyncio
import time


def test_control_lost_event_broadcast_to_ws(client, fake_dll, app_with_fake):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()  # hello

        # Fire the SDK control-notify callback from outside the asyncio loop
        fake_dll.fire_control_notify()

        # The broadcaster forwards it to the WS — receive_json blocks until then.
        # TestClient runs the asyncio loop in a worker thread; we may need a
        # small delay tolerance via ws.receive_json() blocking.
        msg = ws.receive_json()
        assert msg["type"] == "control_lost"
        assert "ts" in msg


def test_control_lost_clears_style_cache(client, fake_dll, app_with_fake):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        # Establish a known style cache entry
        ws.send_json({"type": "color", "req_id": "1",
                       "area": {"type": "MSI_MB", "index": 0},
                       "r": 1, "g": 2, "b": 3})
        ws.receive_json()  # ack

        ctrl = app_with_fake.state.controller
        assert ctrl._style_cache.get(("MSI_MB", 0)) == "No animation"

        fake_dll.fire_control_notify()
        ws.receive_json()  # control_lost

        # Allow broadcaster handler to clear cache
        time.sleep(0.1)
        assert ctrl._style_cache == {}
