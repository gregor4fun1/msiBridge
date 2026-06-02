def test_ws_hello_includes_areas(client):
    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "hello"
        assert len(msg["areas"]) == 2
        assert msg["areas"][0]["type"] == "MSI_MB"


def test_ws_ping_pong(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()  # hello
        ws.send_json({"type": "ping", "req_id": "abc"})
        pong = ws.receive_json()
        assert pong["type"] == "pong" and pong["req_id"] == "abc"


def test_ws_color_command_acks(client, fake_dll):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()  # hello
        ws.send_json({
            "type": "color", "req_id": "x",
            "area": {"type": "MSI_MB", "index": 0},
            "r": 1, "g": 2, "b": 3,
        })
        ack = ws.receive_json()
        assert ack["type"] == "ack" and ack["req_id"] == "x"
        assert fake_dll.current_color[("MSI_MB", 0)] == (1, 2, 3)


def test_ws_style_command_acks(client, fake_dll):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "style", "req_id": "y",
            "area": {"type": "MSI_MB", "index": 0},
            "style": "Breathing",
        })
        ack = ws.receive_json()
        assert ack["type"] == "ack" and ack["req_id"] == "y"
        assert fake_dll.current_style[("MSI_MB", 0)] == "Breathing"


def test_ws_unknown_area_sends_error(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({
            "type": "color", "req_id": "z",
            "area": {"type": "MSI_VGA", "index": 0},
            "r": 0, "g": 0, "b": 0,
        })
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["req_id"] == "z"
        assert err["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_ws_invalid_message_shape_sends_error(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "color"})  # missing fields
        err = ws.receive_json()
        assert err["type"] == "error"
