def test_post_color_returns_204(client, fake_dll):
    r = client.post("/led/color", json={"type": "MSI_MB", "index": 0,
                                         "r": 10, "g": 20, "b": 30})
    assert r.status_code == 204
    assert fake_dll.current_color[("MSI_MB", 0)] == (10, 20, 30)


def test_post_color_validates_rgb_range(client):
    r = client.post("/led/color", json={"type": "MSI_MB", "index": 0,
                                         "r": 256, "g": 0, "b": 0})
    assert r.status_code == 422


def test_post_color_unknown_area_404(client):
    r = client.post("/led/color", json={"type": "MSI_VGA", "index": 0,
                                         "r": 0, "g": 0, "b": 0})
    assert r.status_code == 404
    assert r.json()["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_post_style(client, fake_dll):
    r = client.post("/led/style", json={"type": "MSI_MB", "index": 0,
                                         "style": "Breathing"})
    assert r.status_code == 204
    assert fake_dll.current_style[("MSI_MB", 0)] == "Breathing"


def test_post_style_unsupported_returns_409(client):
    r = client.post("/led/style", json={"type": "MSI_MB", "index": 0,
                                         "style": "NotAReal Style"})
    assert r.status_code == 409
    assert r.json()["code"] == "MLAPI_NOT_SUPPORTED"
