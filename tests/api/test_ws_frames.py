import time


def test_frame_acks(client, fake_dll):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()  # hello
        ws.send_json({
            "type": "frame", "req_id": "f1",
            "area": {"type": "MSI_MB", "index": 0},
            "leds": [[255, 0, 0], [0, 255, 0], [0, 0, 255]],
        })
        ack = ws.receive_json()
        assert ack["type"] == "ack" and ack["req_id"] == "f1"
        names = [c[0] for c in fake_dll.calls]
        assert "MLAPI_SetLedColorsSync" in names


def test_frame_wrong_length_returns_error(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "frame", "req_id": "f2",
            "area": {"type": "MSI_MB", "index": 0},
            "leds": [[1, 1, 1]],  # area has 3 LEDs
        })
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["mlapi_code"] == -101


def test_frame_unknown_area_returns_error(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "frame", "req_id": "f3",
            "area": {"type": "MSI_VGA", "index": 0},
            "leds": [[1, 2, 3]],
        })
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_frame_latest_wins_under_slow_sdk(client, fake_dll):
    """When SDK is slow, only the most recent frame per area is executed."""
    fake_dll.register_delay("MLAPI_SetLedColorsSync", 0.05)
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        for i in range(10):
            ws.send_json({
                "type": "frame", "req_id": f"f{i}",
                "area": {"type": "MSI_MB", "index": 0},
                "leds": [[i, 0, 0]] * 3,
            })
        # Wait long enough for all queued/coalesced frames to drain
        time.sleep(1.0)
    n_calls = sum(1 for c in fake_dll.calls if c[0] == "MLAPI_SetLedColorsSync")
    assert n_calls < 10, f"expected dropping, got {n_calls} SDK calls for 10 frames"
    assert n_calls >= 1
