def test_post_color_returns_204(client, fake_backend):
    r = client.post("/led/color", json={"type": "MSI_MB", "index": 0,
                                         "r": 10, "g": 20, "b": 30})
    assert r.status_code == 204
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) >= 1
    # Tuple: ("set_area", area, mode, r, g, b, brightness, speed, color_selection)
    _, _area, _mode, r_val, g_val, b_val, *_ = set_area_calls[-1]
    assert (r_val, g_val, b_val) == (10, 20, 30)


def test_post_color_validates_rgb_range(client):
    r = client.post("/led/color", json={"type": "MSI_MB", "index": 0,
                                         "r": 256, "g": 0, "b": 0})
    assert r.status_code == 422


def test_post_color_unknown_area_404(client):
    r = client.post("/led/color", json={"type": "MSI_FAN", "index": 0,
                                         "r": 0, "g": 0, "b": 0})
    assert r.status_code == 404
    assert r.json()["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_post_style(client, fake_backend):
    r = client.post("/led/style", json={"type": "MSI_MB", "index": 0,
                                         "style": "Breathing"})
    assert r.status_code == 204
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) >= 1
    # Tuple: ("set_area", area, mode, r, g, b, brightness, speed, color_selection)
    _, _area, mode, *_ = set_area_calls[-1]
    # Breathing is at index 5 in the MSI_MB style list
    assert mode == 5


def test_post_style_unsupported_returns_409(client):
    r = client.post("/led/style", json={"type": "MSI_MB", "index": 0,
                                         "style": "NotAReal Style"})
    assert r.status_code == 409
    assert r.json()["code"] == "MLAPI_NOT_SUPPORTED"
