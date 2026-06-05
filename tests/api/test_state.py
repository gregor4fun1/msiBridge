def test_state_returns_live_color(client):
    client.post("/led/color", json={"type": "MSI_MB", "index": 0,
                                    "r": 50, "g": 100, "b": 150})
    r = client.get("/led/state", params={"type": "MSI_MB", "index": 0})
    assert r.status_code == 200
    assert r.json()["color"] == {"r": 50, "g": 100, "b": 150}


def test_state_unknown_area_returns_404(client):
    r = client.get("/led/state", params={"type": "MSI_FAN", "index": 0})
    assert r.status_code == 404
    assert r.json()["code"] == "MLAPI_DEVICE_NOT_FOUND"
