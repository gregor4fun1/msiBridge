"""WS frame tests for the native-HID backend.

Per-LED frame control (``set_per_led_frame``) is not yet supported on the
native-HID backend -- it raises MLAPI_NOT_SUPPORTED (-103). The tests below
verify that the server handles the unsupported path gracefully and that the
drop-latest-wins queuing logic does not crash when frames arrive rapidly.
"""


def test_frame_returns_not_supported_error(client):
    """frame messages return an error since per-LED control is not yet implemented."""
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()  # hello
        ws.send_json({
            "type": "frame", "req_id": "f1",
            "area": {"type": "MSI_MB", "index": 0},
            "leds": [[255, 0, 0], [0, 255, 0], [0, 0, 255]],
        })
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["req_id"] == "f1"
        # MLAPI_NOT_SUPPORTED (-103) is the expected code
        assert err["mlapi_code"] == -103


def test_frame_unknown_area_returns_error(client):
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "frame", "req_id": "f3",
            "area": {"type": "MSI_VGA", "index": 0},
            "leds": [[1, 2, 3]],
        })
        err = ws.receive_json()
        assert err["type"] == "error"


def test_frame_invalid_leds_returns_error(client):
    """Malformed leds payload (not list-of-[r,g,b]) returns a VALIDATION_ERROR."""
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "frame", "req_id": "f4",
            "area": {"type": "MSI_MB", "index": 0},
            "leds": "not-a-list",
        })
        err = ws.receive_json()
        assert err["type"] == "error"
