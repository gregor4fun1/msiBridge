from tests.mystic_light.api.conftest import wait_for


def test_state_returns_live_color_after_pacer(client):
    client.post("/mystic-light/color", json={"type": "MSI_MB", "index": 0,
                                    "r": 50, "g": 100, "b": 150})

    def state_color():
        r = client.get("/mystic-light/state", params={"type": "MSI_MB", "index": 0})
        return r.json()["color"] == {"r": 50, "g": 100, "b": 150}

    assert wait_for(state_color) is True


def test_state_unknown_area_returns_404(client):
    r = client.get("/mystic-light/state", params={"type": "MSI_FAN", "index": 0})
    assert r.status_code == 404
    assert r.json()["code"] == "MLAPI_DEVICE_NOT_FOUND"
