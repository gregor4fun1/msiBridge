def test_ws_hello_includes_areas(client):
    with client.websocket_connect("/mystic-light/ws") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "hello"
        assert len(msg["areas"]) == 7  # fake rig has 7 areas (5 MB + 1 VGA + 1 DRAM)
        assert msg["areas"][0]["type"] == "MSI_MB"


def test_ws_ping_pong(client):
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()  # hello
        ws.send_json({"type": "ping", "req_id": "abc"})
        pong = ws.receive_json()
        assert pong["type"] == "pong" and pong["req_id"] == "abc"


def test_ws_color_command_acks(client, fake_backend):
    from tests.mystic_light.api.conftest import wait_for
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()  # hello
        ws.send_json({
            "type": "color", "req_id": "x",
            "area": {"type": "MSI_MB", "index": 0},
            "r": 1, "g": 2, "b": 3,
        })
        ack = ws.receive_json()
        assert ack["type"] == "ack" and ack["req_id"] == "x"
    bulk = wait_for(lambda: [c for c in fake_backend.calls if c[0] == "apply_bulk"])
    assert bulk and ("MSI_MB", 0) in bulk[-1][1]


def test_ws_style_command_acks(client, fake_backend):
    from tests.mystic_light.api.conftest import wait_for
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "style", "req_id": "y",
            "area": {"type": "MSI_MB", "index": 0},
            "style": "Breathing",
        })
        ack = ws.receive_json()
        assert ack["type"] == "ack" and ack["req_id"] == "y"
    bulk = wait_for(lambda: [c for c in fake_backend.calls if c[0] == "apply_bulk"])
    assert bulk and ("MSI_MB", 0) in bulk[-1][1]


def test_ws_unknown_area_sends_error(client):
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "color", "req_id": "z",
            "area": {"type": "MSI_FAN", "index": 0},
            "r": 0, "g": 0, "b": 0,
        })
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["req_id"] == "z"
        assert err["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_ws_invalid_message_shape_sends_error(client):
    with client.websocket_connect("/mystic-light/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "color"})  # missing fields
        err = ws.receive_json()
        assert err["type"] == "error"
