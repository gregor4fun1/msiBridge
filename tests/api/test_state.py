def test_state_returns_live_color(client):
    # First set a known color via the POST endpoint
    client.post("/led/color", json={"type": "MSI_MB", "index": 0,
                                    "r": 50, "g": 100, "b": 150})
    r = client.get("/led/state", params={"type": "MSI_MB", "index": 0})
    assert r.status_code == 200
    body = r.json()
    assert body["color"] == {"r": 50, "g": 100, "b": 150}
    # set_color always resets to NoAnimation
    assert body["style"] == "NoAnimation"


def test_state_unknown_area_returns_404(client):
    r = client.get("/led/state", params={"type": "MSI_VGA", "index": 0})
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_state_returns_brightness_and_speed(client):
    # All areas on MS-7D93 have max_bright=10 and max_speed=2; brightness/speed
    # are always returned (never None) by the new native-HID backend.
    r = client.get("/led/state", params={"type": "MSI_MB", "index": 0})
    assert r.status_code == 200
    body = r.json()
    assert body["brightness"] is not None
    assert body["speed"] is not None
