def test_state_returns_live_color(client, fake_dll):
    # Seed the fake's state directly so this test doesn't depend on the POST
    # endpoints (which are added in Task 19).
    fake_dll.current_style[("MSI_MB", 0)] = "No animation"
    fake_dll.current_color[("MSI_MB", 0)] = (50, 100, 150)
    r = client.get("/led/state", params={"type": "MSI_MB", "index": 0})
    assert r.status_code == 200
    body = r.json()
    assert body["color"] == {"r": 50, "g": 100, "b": 150}
    assert body["style"] == "No animation"


def test_state_unknown_area_returns_404(client):
    r = client.get("/led/state", params={"type": "MSI_VGA", "index": 0})
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_state_unsupported_brightness_returns_null(client):
    r = client.get("/led/state", params={"type": "MSI_MB", "index": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["brightness"] is None
    assert body["speed"] is None
