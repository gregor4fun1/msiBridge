def test_post_brightness_ok(client, fake_dll):
    r = client.post("/led/brightness", json={"type": "MSI_MB", "index": 0, "level": 5})
    assert r.status_code == 204
    assert fake_dll.current_bright[("MSI_MB", 0)] == 5


def test_post_brightness_above_max_returns_422(client):
    r = client.post("/led/brightness", json={"type": "MSI_MB", "index": 0, "level": 99})
    assert r.status_code == 422
    body = r.json()
    assert "max" in body["detail"][0]["msg"].lower()


def test_post_brightness_unsupported_area_409(client):
    r = client.post("/led/brightness", json={"type": "MSI_MB", "index": 1, "level": 0})
    assert r.status_code == 409


def test_post_speed_ok(client, fake_dll):
    r = client.post("/led/speed", json={"type": "MSI_MB", "index": 0, "speed": 2})
    assert r.status_code == 204
    assert fake_dll.current_speed[("MSI_MB", 0)] == 2


def test_post_speed_above_max_returns_422(client):
    r = client.post("/led/speed", json={"type": "MSI_MB", "index": 0, "speed": 99})
    assert r.status_code == 422


def test_unknown_area_brightness_404(client):
    r = client.post("/led/brightness", json={"type": "MSI_VGA", "index": 0, "level": 0})
    assert r.status_code == 404
