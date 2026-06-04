def test_post_brightness_ok(client, fake_backend):
    r = client.post("/led/brightness", json={"type": "MSI_MB", "index": 0, "level": 5})
    assert r.status_code == 204
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) >= 1
    # Tuple: ("set_area", area, mode, r, g, b, brightness, speed, color_selection)
    _, _area, _mode, _r, _g, _b, brightness, *_ = set_area_calls[-1]
    assert brightness == 5


def test_post_brightness_above_max_returns_422(client):
    r = client.post("/led/brightness", json={"type": "MSI_MB", "index": 0, "level": 99})
    assert r.status_code == 422
    body = r.json()
    assert "max" in body["detail"][0]["msg"].lower()


def test_post_brightness_unknown_area_404(client):
    r = client.post("/led/brightness", json={"type": "MSI_VGA", "index": 0, "level": 0})
    assert r.status_code == 404


def test_post_speed_ok(client, fake_backend):
    r = client.post("/led/speed", json={"type": "MSI_MB", "index": 0, "speed": 2})
    assert r.status_code == 204
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) >= 1
    # Tuple: ("set_area", area, mode, r, g, b, brightness, speed, color_selection)
    _, _area, _mode, _r, _g, _b, _brightness, speed, *_ = set_area_calls[-1]
    assert speed == 2


def test_post_speed_above_max_returns_422(client):
    r = client.post("/led/speed", json={"type": "MSI_MB", "index": 0, "speed": 99})
    assert r.status_code == 422


def test_unknown_area_brightness_404(client):
    r = client.post("/led/brightness", json={"type": "MSI_VGA", "index": 0, "level": 0})
    assert r.status_code == 404
